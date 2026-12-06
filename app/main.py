"""FastAPI entry point for the CardioVision local research platform."""

import asyncio
from contextlib import asynccontextmanager, suppress
import json
import logging
import platform
import shutil
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
import torch

from src.config import Config, load_config
from src.data.dataset import DatasetNotReady, load_audited_manifest
from src.models.efficientnet import ARCHITECTURE, resolve_device
from src.models.registry import model_status, promote, read_experiment, selected_experiment
from src.models.vision import VASCULAR_FEATURES, VESSEL_METHOD, analyze_vessels

from .database import ActiveTrainingJobError, Store
from .reports import prediction_report
from .schemas import (
    BatchResult, EvaluationResult, Health, Label, PredictionHistory, PredictionResult, TrainingJob, TrainingLog,
    TrainingOptions,
)
from .services import Predictions, dataset_report, form_data, form_file, form_options, read_image
from .settings import Settings
from .training import TrainingRunner


VERSION = "0.1.0"
logger = logging.getLogger(__name__)
EXPERIMENT_FIELDS = (
    "experiment_id", "architecture", "completed_at", "model", "training", "history", "validation", "test",
    "threshold_selection", "checkpoint_sha256", "training_duration_seconds", "notes", "vascular_statistics",
)
CURVES = {
    "confusion-matrix": "confusion_matrix",
    "roc-curve": "roc_curve",
    "precision-recall": "precision_recall",
    "calibration-curve": "calibration_curve",
}
UPLOAD_SCHEMA = {
    "requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
        "type": "object",
        "required": ["file"],
        "properties": {
            "file": {"type": "string", "format": "binary"},
            "eye": {"type": "string", "enum": ["left", "right", "unknown"]},
            "explain": {"type": "boolean"},
            "vascular": {"type": "boolean"},
        },
    }}}},
}
BATCH_UPLOAD_SCHEMA = {
    "requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
        "type": "object",
        "required": ["files"],
        "properties": {
            **{key: value for key, value in UPLOAD_SCHEMA["requestBody"]["content"]["multipart/form-data"]["schema"][
                "properties"
            ].items() if key != "file"},
            "files": {"type": "array", "items": {"type": "string", "format": "binary"}},
        },
    }}}},
}


def _public_experiment(record: dict) -> dict:
    return {"source": "local_training", **{key: record[key] for key in EXPERIMENT_FIELDS if key in record}}


def create_app(config: Config | None = None, settings: Settings | None = None) -> FastAPI:
    config = config or load_config()
    settings = settings or Settings.from_env(config)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        store = Store(settings.runtime_dir / "research.sqlite3")
        runner = TrainingRunner(store, config, settings.runtime_dir)
        application.state.store = store
        application.state.predictions = Predictions(config, settings, store)
        application.state.runner = runner

        async def clean_media():
            while True:
                await asyncio.sleep(60)
                try:
                    await run_in_threadpool(store.purge_expired_media)
                except Exception:
                    logger.exception("Expired media cleanup failed")

        await run_in_threadpool(store.purge_expired_media)
        cleanup_task = asyncio.create_task(clean_media())
        try:
            yield
        finally:
            cleanup_task.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup_task
            await run_in_threadpool(runner.close)
            store.close()

    application = FastAPI(title="CardioVision AI Research API", version=VERSION, lifespan=lifespan)
    application.add_middleware(
        CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )
    router = APIRouter(prefix="/api/v1")

    @application.middleware("http")
    async def protect_local_actions(request: Request, call_next):
        origin = request.headers.get("origin")
        same_origin = f"{request.url.scheme}://{request.url.netloc}"
        if request.method in {"POST", "DELETE"} and origin and origin not in (*settings.cors_origins, same_origin):
            return JSONResponse({"detail": "The request origin is outside this research workspace."}, status_code=403)
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    application.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.trusted_hosts), www_redirect=False)

    def prediction_by_id(prediction_id: UUID) -> dict:
        prediction = application.state.store.get_prediction(str(prediction_id))
        if prediction is None:
            raise HTTPException(404, "Prediction not found.")
        return prediction

    def job_by_id(job_id: UUID) -> dict:
        application.state.runner.active_job()
        job = application.state.store.get_job(str(job_id))
        if job is None:
            raise HTTPException(404, "Training job not found.")
        return job

    def experiment_by_id(experiment_id: str) -> dict:
        try:
            return read_experiment(config, experiment_id)
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise HTTPException(404, "Experiment not found.") from error

    def experiment_records() -> list[dict]:
        records = []
        for path in config.experiments_dir.glob("*/experiment.json"):
            try:
                records.append(read_experiment(config, path.parent.name))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return sorted(records, key=lambda record: record.get("completed_at", ""), reverse=True)

    def database_ready(store: Store) -> bool:
        try:
            store.check_ready()
        except (OSError, SQLAlchemyError):
            return False
        return True

    @router.get("/health", response_model=Health, tags=["System"])
    def health():
        if not database_ready(application.state.store):
            raise HTTPException(503, "The workspace database or its storage is not writable.")
        return {"version": VERSION, "database_initialized": True}

    @router.get("/system/status", tags=["System"])
    def system_status(verify_model: bool = False):
        try:
            device = str(resolve_device(config.device))
        except ValueError:
            device = "unavailable"
        store = application.state.store
        active = application.state.runner.active_job()
        disk = shutil.disk_usage(settings.runtime_dir)
        dataset = dataset_report(config)
        model = model_status(config)
        if verify_model and model["available"]:
            try:
                application.state.predictions.load_model()
                model["load_status"] = "loaded"
            except HTTPException:
                model.update(status="unavailable", available=False, load_status="failed",
                             reason="The selected checkpoint passed its file check but could not load for inference.")
        if settings.research_enabled and dataset.get("passed"):
            mode = "full-research"
        else:
            mode = "quick-demo" if model["available"] else "application-only"
        return {
            "status": "ok", "version": VERSION, "python": platform.python_version(), "pytorch": str(torch.__version__),
            "device": device, "accelerators": {"cpu": True, "mps": torch.backends.mps.is_available(),
                                               "cuda": torch.cuda.is_available()},
            "dataset": dataset, "model": model, "mode": mode, "research_enabled": settings.research_enabled,
            "database_initialized": database_ready(store),
            "completed_predictions": store.prediction_count(), "active_training_job": active["id"] if active else None,
            "storage": {"free_bytes": disk.free, "total_bytes": disk.total,
                        "media_retention_hours": settings.media_retention_hours,
                        "max_upload_bytes": settings.max_upload_bytes},
        }

    @router.get("/model/status", tags=["System"])
    def model():
        return model_status(config)

    @router.get("/dataset/summary", tags=["Dataset"])
    @router.get("/dataset/audit", tags=["Dataset"])
    def dataset():
        return dataset_report(config)

    @router.get("/dataset/distribution", tags=["Dataset"])
    def dataset_distribution():
        report = dataset_report(config)
        return {key: report[key] for key in (
            "available", "status", "message", "class_mapping", "class_counts", "split_summary",
        ) if key in report}

    @router.post("/predictions", response_model=PredictionResult, tags=["Predictions"], openapi_extra=UPLOAD_SCHEMA)
    async def predict(request: Request):
        form = await form_data(request, settings, 1)
        try:
            upload = form_file(form.get("file"))
            eye, explain, vascular = form_options(form)
            return await run_in_threadpool(application.state.predictions.analyze, upload, eye, explain, vascular)
        finally:
            await form.close()

    @router.post("/predictions/batch", response_model=BatchResult, tags=["Predictions"], openapi_extra=BATCH_UPLOAD_SCHEMA)
    async def batch_predict(request: Request):
        form = await form_data(request, settings, settings.max_batch)
        try:
            uploads = form.getlist("files")
            if not uploads:
                raise HTTPException(422, "Add at least one file to the batch.")
            eye, explain, vascular = form_options(form)
            results = []
            for index, item in enumerate(uploads):
                try:
                    upload = form_file(item)
                    result = await run_in_threadpool(application.state.predictions.analyze, upload, eye, explain, vascular)
                    results.append({"index": index, "result": result})
                except HTTPException as error:
                    results.append({"index": index, "error": error.detail, "status_code": error.status_code})
            return {"items": results}
        finally:
            await form.close()

    @router.get("/predictions/history", response_model=PredictionHistory, tags=["Predictions"])
    def history(
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0)] = 0,
        label: Label | None = None,
        search: Annotated[str | None, Query(max_length=100)] = None,
    ):
        return application.state.store.history(limit, offset, label, search)

    @router.get("/predictions/{prediction_id}", response_model=PredictionResult, tags=["Predictions"])
    def get_prediction(prediction_id: UUID):
        return prediction_by_id(prediction_id)

    @router.delete("/predictions/{prediction_id}", status_code=204, tags=["Predictions"])
    def delete_prediction(prediction_id: UUID):
        if not application.state.store.delete_prediction(str(prediction_id)):
            raise HTTPException(404, "Prediction not found.")
        return Response(status_code=204)

    @router.get("/predictions/{prediction_id}/explainability", tags=["Predictions"])
    def explanation(prediction_id: UUID):
        result = prediction_by_id(prediction_id)
        if not result.get("explanation"):
            raise HTTPException(404, "This analysis has no retained Grad-CAM explanation.")
        return {"prediction_id": str(prediction_id), **result["explanation"]}

    @router.get("/predictions/{prediction_id}/report", response_class=HTMLResponse, tags=["Predictions"])
    def report(prediction_id: UUID):
        result = prediction_by_id(prediction_id)
        return HTMLResponse(prediction_report(result), headers={
            "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; frame-ancestors 'none'",
        })

    @router.post("/vascular/analyze", tags=["Vascular"], openapi_extra=UPLOAD_SCHEMA)
    async def vascular_analysis(request: Request):
        form = await form_data(request, settings, 1)
        try:
            upload = form_file(form.get("file"))

            def measure():
                with read_image(upload, settings.max_upload_bytes) as image:
                    return analyze_vessels(image)

            return await run_in_threadpool(measure)
        finally:
            await form.close()

    @router.get("/vascular/features", tags=["Vascular"])
    def vascular_features():
        response = {"features": list(VASCULAR_FEATURES), "method": VESSEL_METHOD, "status": "exploratory"}
        audit = dataset_report(config)
        if audit.get("passed"):
            fingerprints = ("dataset_sha256", "manifest_sha256")
            for record in experiment_records():
                experiment_model = record.get("model", {})
                if isinstance(record.get("vascular_statistics"), dict) and all(
                    audit.get(key) and experiment_model.get(key) == audit[key] for key in fingerprints
                ):
                    response.update(statistics=record["vascular_statistics"], experiment_id=record["experiment_id"])
                    break
        return response

    @router.post("/training/jobs", response_model=TrainingJob, status_code=202, tags=["Training"])
    def start_training(options: TrainingOptions):
        if not settings.research_enabled:
            raise HTTPException(409, "Start the full research deployment to run training jobs.")
        try:
            load_audited_manifest(config)
        except DatasetNotReady as error:
            raise HTTPException(409, "Run the dataset audit successfully before starting training.") from error
        try:
            resolve_device(options.device or config.device)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        try:
            return application.state.runner.start(str(uuid4()), options)
        except ActiveTrainingJobError as error:
            raise HTTPException(409, str(error)) from error

    @router.get("/training/jobs/{job_id}", response_model=TrainingJob, tags=["Training"])
    def training_job(job_id: UUID):
        job = job_by_id(job_id)
        try:
            with (config.experiments_dir / str(job_id) / "history.json").open(encoding="utf-8") as source:
                job["history"] = json.load(source)
        except (OSError, ValueError):
            pass
        return job

    @router.get("/training/jobs/{job_id}/logs", response_model=TrainingLog, tags=["Training"])
    def training_logs(
        job_id: UUID,
        offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
    ):
        return application.state.runner.logs(job_by_id(job_id), offset, limit)

    @router.get("/experiments", tags=["Experiments"])
    def experiments():
        records = [_public_experiment(record) for record in experiment_records()]
        return {"items": records, "total": len(records)}

    @router.get("/experiments/{experiment_id}", tags=["Experiments"])
    def experiment(experiment_id: str):
        return _public_experiment(experiment_by_id(experiment_id))

    @router.post("/experiments/{experiment_id}/promote", tags=["Experiments"])
    def promote_experiment(experiment_id: str):
        experiment_record = experiment_by_id(experiment_id)
        if experiment_record.get("architecture") != ARCHITECTURE or (
            experiment_record.get("model", {}).get("eye_mode") not in {"left", "right"}
        ):
            raise HTTPException(409, "Choose a completed single-eye EfficientNet experiment for inference.")
        try:
            promote(config, experiment_id)
        except (OSError, KeyError, TypeError, RuntimeError, ValueError) as error:
            raise HTTPException(409, "The experiment checkpoint failed validation or could not be activated.") from error
        return model_status(config)

    @router.get("/evaluation/{view}", response_model=EvaluationResult, tags=["Evaluation"])
    def evaluation(
        view: Literal["metrics", "confusion-matrix", "roc-curve", "precision-recall", "calibration-curve", "thresholds"],
        split: Literal["validation", "test"] = "test",
        experiment_id: str | None = None,
    ):
        if experiment_id:
            record = experiment_by_id(experiment_id)
        else:
            record = selected_experiment(config) or next(iter(experiment_records()), None)
        if view == "thresholds":
            split = "validation"
            data = record.get("threshold_selection") if record else None
        else:
            data = record.get(split) if record else None
            if data is not None and view == "metrics":
                data = {key: value for key, value in data.items() if key not in CURVES.values()}
            elif data is not None:
                data = data.get(CURVES[view])
        return {"available": data is not None, "experiment_id": record["experiment_id"] if record else None,
                "split": split, "data": data}

    application.include_router(router)
    return application


app = create_app()
