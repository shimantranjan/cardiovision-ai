from dataclasses import replace
from io import BytesIO
import json
import sys
import time

from fastapi.testclient import TestClient
from PIL import Image
import pytest
import torch

from app.main import create_app
from app.settings import Settings
from src.config import Config
from src.data.dataset import DatasetNotReady
from src.models.efficientnet import build_model
from src.models.registry import sha256_file


API = "/api/v1"
BASE_URL = "http://127.0.0.1:8000"


def encoded_image(fmt="PNG", size=(64, 64)):
    buffer = BytesIO()
    Image.new("RGB", size, (79, 60, 40)).save(buffer, format=fmt)
    return buffer.getvalue()


@pytest.fixture
def configuration(tmp_path):
    return replace(
        Config(), dataset_root=tmp_path / "raw", audit_report=tmp_path / "audit.json",
        manifest_path=tmp_path / "manifest.json", model_dir=tmp_path / "models",
        experiments_dir=tmp_path / "experiments", device="cpu",
    )


def test_status_and_public_actual_audit_shape(configuration, tmp_path, monkeypatch):
    configuration.audit_report.write_text(json.dumps({
        "passed": True, "counts": {"patient_records": 2903}, "class_counts": {"0": 849, "1": 2054},
        "issues": [{"patient_id": "private-123", "file": "private.png"}],
    }))
    def stale_manifest(config):
        raise DatasetNotReady("Fixture changed")

    monkeypatch.setattr("app.services.load_audited_manifest", lambda config: {})
    with TestClient(create_app(configuration, Settings(runtime_dir=tmp_path / "runtime")), base_url=BASE_URL) as client:
        health = client.get(f"{API}/health")
        assert health.json()["status"] == "ok"
        assert health.headers["Cache-Control"] == "no-store"
        audit = client.get(f"{API}/dataset/audit")
        assert audit.json()["status"] == "verified"
        assert audit.json()["counts"]["patient_records"] == 2903
        assert "issues" not in audit.json()
        assert "private" not in audit.text
        assert client.get(f"{API}/dataset/distribution").json()["class_counts"] == {"0": 849, "1": 2054}
        status = client.get(f"{API}/system/status").json()
        assert status["device"] == "cpu"
        assert status["completed_predictions"] == 0
        assert status["model"]["available"] is False
        assert client.get(f"{API}/health", headers={"Host": "untrusted.example"}).status_code == 400
        monkeypatch.setattr("app.services.load_audited_manifest", stale_manifest)
        stale = client.get(f"{API}/dataset/audit").json()
        assert stale["status"] == "stale" and stale["passed"] is False
        assert stale["counts"]["patient_records"] == 2903


def test_validation_and_missing_checkpoint(configuration, tmp_path):
    settings = Settings(runtime_dir=tmp_path / "runtime", max_upload_bytes=1024)
    with TestClient(create_app(configuration, settings), base_url=BASE_URL) as client:
        path = f"{API}/predictions"
        assert client.post(path, json={}).status_code == 415
        assert client.post(path, files={"file": ("sample.png", b"bad")}).status_code == 415
        assert client.post(path, files={"file": ("sample.png", b"\x89PNG\r\n\x1a\n")}).status_code == 422
        assert client.post(path, files={"file": ("sample.png", encoded_image(size=(16, 16)))}).status_code == 422
        assert client.post(path, files={"file": ("sample.png", b"a" * 1025)}).status_code == 413
        assert client.post(path, files={"file": ("sample.jpg", encoded_image("JPEG"))}).status_code == 503
        assert client.post(
            path, files={"file": ("sample.png", encoded_image())}, headers={"Origin": "https://outside.example"},
        ).status_code == 403
        assert client.post(f"{API}/training/jobs", json={}).status_code == 409
        assert client.get(f"{API}/dataset/summary").json()["available"] is False


def test_readiness_detects_readonly_sqlite(configuration, tmp_path):
    application = create_app(configuration, Settings(runtime_dir=tmp_path / "runtime"))
    with TestClient(application, base_url=BASE_URL) as client:
        assert client.get(f"{API}/health").status_code == 200
        with application.state.store.engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA query_only = ON")
        try:
            failed = client.get(f"{API}/health")
            assert failed.status_code == 503
            assert "not writable" in failed.json()["detail"]
            assert client.get(f"{API}/system/status").json()["database_initialized"] is False
        finally:
            with application.state.store.engine.connect() as connection:
                connection.exec_driver_sql("PRAGMA query_only = OFF")


@pytest.mark.parametrize("retention", (0, 1))
def test_prediction_history_explanation_report_and_vascular(configuration, tmp_path, monkeypatch, retention):
    experiment_id = "fixture"
    artifact = configuration.experiments_dir / experiment_id
    artifact.mkdir(parents=True)
    (artifact / "checkpoint.pt").write_bytes(b"only used for cache keys in this test")
    (artifact / "experiment.json").write_text(json.dumps({
        "experiment_id": experiment_id, "checkpoint_sha256": "test", "validation": {"accuracy": 0.8},
    }))
    configuration.model_dir.mkdir()
    (configuration.model_dir / "current.json").write_text(json.dumps({"experiment_id": experiment_id}))
    engine_loads = []

    class PredictorFixture:
        metadata = {"experiment_id": experiment_id, "architecture": "efficientnet_b0", "eye_mode": "right"}

        def predict(self, retinal_image, explain=False):
            assert retinal_image.mode == "RGB"
            source = "data:image/png;base64,aw=="
            return {
                "probabilities": {"normal": 0.3, "abnormal": 0.7}, "prediction": {"class_id": 1, "label": "Abnormal"},
                "threshold": 0.6, "entropy": 0.88, "uncertainty": {"entropy_bits": 0.88},
                "quality": {"warnings": ["possible_blur"]}, "model": self.metadata,
                "explanation": {"method": "gradcam", "target_class": 1, "original": source, "heatmap": source,
                                "overlay": source, "limitations": "Exploratory attribution."} if explain else None,
            }

    def load_fixture(config):
        engine_loads.append(config)
        return PredictorFixture()

    monkeypatch.setattr("app.services.load_current_model", load_fixture)
    settings = Settings(runtime_dir=tmp_path / "runtime", media_retention_hours=retention)
    with TestClient(create_app(configuration, settings), base_url=BASE_URL) as client:
        path = f"{API}/predictions"
        files = {"file": ("private-name.png", encoded_image(), "image/png")}
        wrong_eye = client.post(path, files=files, data={"eye": "left"})
        assert wrong_eye.status_code == 422
        response = client.post(path, files=files, data={"eye": "right", "explain": "true", "vascular": "true"})
        assert response.status_code == 200, response.text
        prediction = response.json()
        assert prediction["explanation_available"] is True
        assert prediction["vascular"]["features"]["vessel_density"] >= 0
        assert prediction["prediction"]["label"] == "Abnormal"
        assert "private-name.png" not in response.text
        history = client.get(path + "/history", params={"label": "Abnormal", "search": experiment_id}).json()
        assert history["total"] == 1
        assert history["items"][0]["explanation"] is None
        item_url = path + "/" + prediction["id"]
        assert client.get(item_url + "/explainability").status_code == (200 if retention else 404)
        report = client.get(item_url + "/report")
        assert report.status_code == 200
        assert "CardioVision AI research report" in report.text
        assert ("data:image/png" in report.text) == bool(retention)
        assert "private-name.png" not in report.text
        assert client.post(f"{API}/vascular/analyze", files=files).json()["mask"].startswith("data:image/png;")
        batch = client.post(path + "/batch", files=[("files", files["file"]), ("files", ("bad.png", b"bad"))]).json()
        assert batch["items"][0]["result"]["prediction"]["label"] == "Abnormal"
        assert batch["items"][1]["status_code"] == 415
        assert len(engine_loads) == 1
        evaluation = client.get(f"{API}/evaluation/metrics", params={"split": "validation"}).json()
        assert evaluation["available"] and evaluation["data"]["accuracy"] == 0.8
        assert client.get(f"{API}/evaluation/metrics").json()["available"] is False
        assert client.delete(item_url).status_code == 204
        assert client.get(item_url).status_code == 404


def test_training_failure_and_private_logs(configuration, tmp_path, monkeypatch):
    monkeypatch.setattr("app.main.load_audited_manifest", lambda config: {})
    monkeypatch.setattr("app.training.training_command", lambda path, job_id, options: [
        sys.executable, "-c",
        "import sys; print('Epoch 1 batch 2/3 train loss 0.9222'); print('private/input.png'); sys.exit(4)",
    ])
    with TestClient(create_app(configuration, Settings(runtime_dir=tmp_path / "runtime")), base_url=BASE_URL) as client:
        response = client.post(f"{API}/training/jobs", json={"epochs": 1, "device": "cpu"})
        assert response.status_code == 202, response.text
        job_url = f"{API}/training/jobs/{response.json()['id']}"
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            job = client.get(job_url).json()
            if job["status"] in {"completed", "failed"}:
                break
            time.sleep(0.03)
        assert job["status"] == "failed"
        assert "code 4" in job["error"]
        lines = client.get(job_url + "/logs").json()["lines"]
        assert "Epoch 1 batch 2/3 train loss 0.9222" in lines
        assert all("private/input.png" not in line for line in lines)


def test_supervised_shutdown_releases_active_job(configuration, tmp_path, monkeypatch):
    monkeypatch.setattr("app.main.load_audited_manifest", lambda config: {})
    monkeypatch.setattr("app.training.training_command", lambda path, job_id, options: [
        sys.executable, "-u", "-c", "import time; print('Epoch 1 batch 1/2 train loss 0.4'); time.sleep(30)",
    ])
    settings = Settings(runtime_dir=tmp_path / "runtime")
    with TestClient(create_app(configuration, settings), base_url=BASE_URL) as client:
        response = client.post(f"{API}/training/jobs", json={"epochs": 1})
        assert response.status_code == 202
        job_url = f"{API}/training/jobs/{response.json()['id']}"
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            log = client.get(job_url + "/logs").json()
            if "Epoch 1 batch 1/2 train loss 0.4" in log["lines"]:
                break
            time.sleep(0.03)
        assert log["status"] == "running"
        assert "Epoch 1 batch 1/2 train loss 0.4" in log["lines"]
    with TestClient(create_app(configuration, settings), base_url=BASE_URL) as client:
        assert client.get(job_url).json()["status"] == "failed"
        assert client.get(f"{API}/system/status").json()["active_training_job"] is None
        assert "Epoch 1 batch 1/2 train loss 0.4" in client.get(job_url + "/logs").json()["lines"]


def test_explicit_model_promotion(configuration, tmp_path):
    experiment_id = "promotion-fixture"
    artifact = configuration.experiments_dir / experiment_id
    artifact.mkdir(parents=True)
    model_metadata = {
        "experiment_id": experiment_id, "architecture": "efficientnet_b0", "eye_mode": "right", "schema_version": 1,
        "threshold": 0.5, "temperature": 1.0, "class_mapping": {"0": "Normal", "1": "Abnormal"},
    }
    checkpoint = artifact / "checkpoint.pt"
    torch.save({"metadata": model_metadata, "model_state_dict": build_model().state_dict()}, checkpoint)
    (artifact / "experiment.json").write_text(json.dumps({
        "experiment_id": experiment_id, "model": model_metadata, "architecture": "efficientnet_b0",
        "checkpoint_sha256": sha256_file(checkpoint),
    }))
    settings = Settings(runtime_dir=tmp_path / "runtime")
    with TestClient(create_app(configuration, settings), base_url=BASE_URL) as client:
        assert client.post(f"{API}/experiments/missing/promote").status_code == 404
        assert not client.get(f"{API}/model/status").json()["available"]
        response = client.post(f"{API}/experiments/{experiment_id}/promote")
        assert response.status_code == 200, response.text
        assert response.json()["experiment_id"] == experiment_id
        assert client.get(f"{API}/model/status").json()["available"]
