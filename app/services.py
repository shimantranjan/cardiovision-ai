"""Dataset summaries, input checks and cached model inference."""

import json
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, Request
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import TypeAdapter, ValidationError
from starlette.datastructures import FormData, UploadFile

from src.config import Config
from src.data.dataset import DatasetNotReady, load_audited_manifest
from src.models.registry import ModelUnavailableError, experiment_path, load_current_model, selected_experiment
from src.models.vision import analyze_vessels, png_data_url

from .database import Store, timestamp
from .schemas import Eye, PredictionResult
from .settings import Settings


AUDIT_PUBLIC_FIELDS = (
    "schema_version", "passed", "metadata_sha256", "dataset_sha256", "manifest_sha256", "class_mapping", "counts",
    "class_counts", "image_sizes", "issue_counts", "split_summary", "duplicate_disposition", "image_modes",
    "metadata_schemas", "blocking_issue_count", "warning_count",
)


def dataset_report(config: Config) -> dict:
    try:
        with config.audit_report.open(encoding="utf-8") as source:
            report = json.load(source)
        if not isinstance(report, dict) or type(report.get("passed")) is not bool:
            raise ValueError("Invalid audit report")
    except (OSError, ValueError):
        return {"available": False, "status": "unavailable", "message": "Run the dataset audit to publish a report."}
    public = {key: report[key] for key in AUDIT_PUBLIC_FIELDS if key in report}
    if report["passed"]:
        try:
            load_audited_manifest(config)
        except DatasetNotReady:
            return {"available": True, "status": "stale", **public, "passed": False,
                    "message": "The saved audit does not match the current dataset configuration or manifest."}
    return {"available": True, "status": "verified" if report["passed"] else "failed", **public}


async def form_data(request: Request, settings: Settings, max_files: int) -> FormData:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise HTTPException(415, "Submit images as multipart/form-data.")
    length = request.headers.get("content-length", "")
    if not length.isdecimal() or len(length) > 12:
        raise HTTPException(411, "A valid Content-Length header is required for image uploads.")
    body_limit = max_files * settings.max_upload_bytes + 64 * 1024
    if int(length) > body_limit:
        raise HTTPException(413, "The upload exceeds the configured request size limit.")
    return await request.form(max_files=max_files, max_fields=4, max_part_size=1024)


def form_file(value: Any) -> UploadFile:
    if not isinstance(value, UploadFile):
        raise HTTPException(422, "A fundus image file is required.")
    return value


def form_options(form: FormData) -> tuple[Eye, bool, bool]:
    try:
        return (
            TypeAdapter(Eye).validate_python(form.get("eye", "unknown")),
            TypeAdapter(bool).validate_python(form.get("explain", False)),
            TypeAdapter(bool).validate_python(form.get("vascular", False)),
        )
    except ValidationError as error:
        raise HTTPException(422, "Invalid eye, explain, or vascular option.") from error


def read_image(upload: UploadFile, max_bytes: int) -> Image.Image:
    if upload.size is not None and upload.size > max_bytes:
        raise HTTPException(413, "The image exceeds the configured file size limit.")
    stream = upload.file
    magic = stream.read(8)
    stream.seek(0)
    if not (magic.startswith(b"\xff\xd8\xff") or magic == b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(415, "Upload a readable JPEG or PNG image.")
    try:
        with Image.open(stream, formats=["JPEG", "PNG"]) as image:
            width, height = image.size
            if min(width, height) < 32 or max(width, height) > 8192 or width * height > 20_000_000:
                raise HTTPException(422, "Image dimensions exceed the supported range.")
            if getattr(image, "n_frames", 1) != 1:
                raise HTTPException(422, "Upload a single still image.")
            image.verify()
        stream.seek(0)
        with Image.open(stream, formats=["JPEG", "PNG"]) as image:
            image.load()
            return ImageOps.exif_transpose(image).convert("RGB")
    except (OSError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError) as error:
        raise HTTPException(422, "The image is corrupt or unreadable.") from error


def _file_signature(path: Path) -> tuple[int, int, int]:
    stat = path.stat()
    return stat.st_ino, stat.st_mtime_ns, stat.st_size


class Predictions:
    def __init__(self, config: Config, settings: Settings, store: Store):
        self.config = config
        self.settings = settings
        self.store = store
        self.lock = Lock()
        self.predictor: Any = None
        self.signature: tuple | None = None

    def load_model(self):
        with self.lock:
            try:
                selected = selected_experiment(self.config)
                if selected is None:
                    raise ModelUnavailableError("No verified checkpoint is selected.")
                experiment_id = selected["experiment_id"]
                marker = self.config.model_dir / "current.json"
                checkpoint = experiment_path(self.config, experiment_id) / "checkpoint.pt"
                signature = (
                    experiment_id, selected["checkpoint_sha256"], _file_signature(marker), _file_signature(checkpoint),
                )
                if signature != self.signature:
                    self.predictor = load_current_model(self.config)
                    self.signature = signature
                return self.predictor
            except (ModelUnavailableError, KeyError, OSError, ValueError) as error:
                self.predictor = None
                self.signature = None
                raise HTTPException(503, "Train an audited single-eye model and select its checkpoint.") from error

    def analyze(self, upload: UploadFile, eye: Eye, explain: bool, vascular: bool) -> PredictionResult:
        with read_image(upload, self.settings.max_upload_bytes) as image:
            predictor = self.load_model()
            model_eye = predictor.metadata["eye_mode"]
            if eye != "unknown" and eye != model_eye:
                raise HTTPException(422, f"The selected model was trained on the {model_eye} eye.")
            analysis = predictor.predict(image, explain=explain)
            explanation = analysis.pop("explanation", None)
            media = {"explanation": explanation} if explanation else {}
            if vascular:
                analysis["vascular"] = analyze_vessels(image, include_images=False, include_quality=False)
            if self.settings.media_retention_hours and not explanation:
                preview = image.copy()
                preview.thumbnail((512, 512))
                media["image"] = png_data_url(np.asarray(preview))
        result = {"id": str(uuid4()), "created_at": timestamp(), "eye": eye, **analysis}
        public_result = PredictionResult.model_validate({**result, **media, "explanation_available": bool(explanation)})
        self.store.add_prediction(
            result, analysis["prediction"]["label"], predictor.metadata["experiment_id"], media,
            self.settings.media_retention_hours,
        )
        return public_result
