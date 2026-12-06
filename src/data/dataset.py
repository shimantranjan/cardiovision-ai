"""Open individual audited images on demand for PyTorch and research jobs."""

import hashlib
import io
import json
import random
import re
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torch.utils.data import DataLoader, Dataset

from src.config import SPLITS, Config
from src.data.audit import SCHEMA_VERSION, discover_metadata
from src.data.preprocessing import build_transform


class DatasetNotReady(ValueError):
    """The dataset does not match a successful audit."""


def _verified_metadata_bytes(config: Config, manifest: dict) -> bytes:
    root = config.dataset_root.resolve()
    metadata = discover_metadata(root)
    raw = metadata.read_bytes()
    if (
        manifest["metadata_path"] != metadata.relative_to(root).as_posix()
        or hashlib.sha256(raw).hexdigest() != manifest["metadata_sha256"]
    ):
        raise ValueError("Raw metadata changed after the audit")
    return raw


def read_audited_metadata(config: Config, manifest: dict) -> dict:
    """Read structured fields using the exact bytes bound to the manifest."""
    try:
        return json.loads(_verified_metadata_bytes(config, manifest))
    except (KeyError, OSError, ValueError) as error:
        raise DatasetNotReady("Audited metadata changed. Run the dataset audit again.") from error


def load_audited_manifest(config: Config) -> dict:
    try:
        report = json.loads(config.audit_report.read_bytes())
        manifest_bytes = config.manifest_path.read_bytes()
        manifest = json.loads(manifest_bytes)
        width, height = config.source_image_size
        if (
            report["passed"] is not True
            or report["schema_version"] != SCHEMA_VERSION
            or manifest["schema_version"] != SCHEMA_VERSION
            or report["blocking_issue_count"] != 0
            or report["image_sizes"] != {f"{width}x{height}": 2 * config.expected_patients}
            or hashlib.sha256(manifest_bytes).hexdigest() != report["manifest_sha256"]
            or report["dataset_sha256"] != manifest["dataset_sha256"]
            or report["metadata_path"] != manifest["metadata_path"]
            or report["metadata_sha256"] != manifest["metadata_sha256"]
            or manifest["seed"] != config.split_seed
            or manifest["split_sizes"] != config.split_sizes
        ):
            raise ValueError("Audit artifacts or dataset configuration changed")
        _verified_metadata_bytes(config, manifest)

        split_counts = Counter()
        seen_patients = set()
        eligible_image_hashes = set()
        image_splits = {}
        for patient in manifest["patients"]:
            patient_id = patient["patient_id"]
            split = patient["split"]
            if (
                not isinstance(patient_id, str)
                or not patient_id.isascii()
                or not patient_id.isdecimal()
                or patient_id in seen_patients
                or split not in SPLITS
                or type(patient["label"]) is not int
                or patient["label"] not in (0, 1)
                or type(patient["eligible"]) is not bool
                or (split != "train" and not patient["eligible"])
            ):
                raise ValueError("Invalid or repeated patient in manifest")
            seen_patients.add(patient_id)
            split_counts[split] += 1
            for eye, suffix in (("left_eye", "L"), ("right_eye", "R")):
                if patient[eye] != f"{patient_id}_{suffix}.png":
                    raise ValueError("Invalid eye pairing in manifest")
                image_hash = patient[f"{eye}_sha256"]
                if not isinstance(image_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", image_hash):
                    raise ValueError("Invalid image fingerprint in manifest")
                if image_splits.setdefault(image_hash, split) != split:
                    raise ValueError("Duplicate image assigned to different splits")
                if patient["eligible"]:
                    if image_hash in eligible_image_hashes:
                        raise ValueError("Duplicate image assigned to multiple eligible samples")
                    eligible_image_hashes.add(image_hash)
        if split_counts != config.split_sizes:
            raise ValueError("Unexpected patient split counts")
    except (KeyError, TypeError, OSError, ValueError) as error:
        raise DatasetNotReady(
            "Dataset has no matching successful audit. Run python -m src.data first."
        ) from error
    return manifest


def open_audited_image(dataset_dir: Path, filename: str, digest: str) -> Image.Image:
    path = dataset_dir / filename
    if path.is_symlink() or path.resolve().parent != dataset_dir.resolve():
        raise DatasetNotReady("An audited image path changed. Run the dataset audit again.")
    try:
        payload = path.read_bytes()
        if hashlib.sha256(payload).hexdigest() != digest:
            raise DatasetNotReady("An audited image changed. Run the dataset audit again.")
        with Image.open(io.BytesIO(payload)) as image:
            return image.convert("RGB")
    except OSError as error:
        raise DatasetNotReady("An audited image cannot be read. Run the dataset audit again.") from error


class FundusDataset(Dataset):
    def __init__(self, config: Config, split: str, *, eye_mode="right", augment=False):
        split = "validation" if split == "val" else split
        if split not in SPLITS or eye_mode not in {"left", "right", "bilateral"}:
            raise ValueError("Invalid split or eye mode")
        if augment and split != "train":
            raise ValueError("Image augmentation is only supported for the training split")
        manifest = load_audited_manifest(config)
        self.dataset_dir = (config.dataset_root / manifest["metadata_path"]).parent
        self.patients = tuple(
            row for row in manifest["patients"] if row["split"] == split and row["eligible"]
        )
        self.eyes = ("left", "right") if eye_mode == "bilateral" else (eye_mode,)
        self.transform = build_transform(config.image_size, config.mean, config.std, augment=augment)

    def __len__(self):
        return len(self.patients) * len(self.eyes)

    def __getitem__(self, index):
        patient_index, eye_index = divmod(index, len(self.eyes))
        patient = self.patients[patient_index]
        eye = self.eyes[eye_index]
        field = f"{eye}_eye"
        image = open_audited_image(self.dataset_dir, patient[field], patient[f"{field}_sha256"])
        return {
            "image": self.transform(image),
            "label": patient["label"],
            "patient_id": patient["patient_id"],
            "eye": eye,
        }


def _seed_worker(worker_id):
    seed = torch.initial_seed() % 2**32
    random.seed(seed)
    np.random.seed(seed)


def make_loader(
    config: Config,
    split: str,
    eye_mode="right",
    shuffle=False,
    augment=False,
    batch_size=None,
    workers=None,
):
    return DataLoader(
        FundusDataset(config, split, eye_mode=eye_mode, augment=augment),
        batch_size=config.batch_size if batch_size is None else batch_size,
        shuffle=shuffle,
        num_workers=config.workers if workers is None else workers,
        generator=torch.Generator().manual_seed(config.seed),
        worker_init_fn=_seed_worker,
    )
