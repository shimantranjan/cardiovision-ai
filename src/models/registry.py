"""Local registry for selecting and serving provenance-bearing model artifacts."""

import argparse
import hashlib
import json
import math
import re
import tempfile
import threading
from pathlib import Path

import numpy as np
import torch

from src.evaluation.metrics import probabilities
from src.models.efficientnet import ARCHITECTURE, CLASS_MAPPING, build_model, resolve_device
from src.models.vision import gradcam, measure_quality

CHECKPOINT_SCHEMA = 1
_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}")


class ModelUnavailableError(RuntimeError):
    """A selected deployable model artifact is absent or inconsistent."""


def sha256_file(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(payload, handle, indent=2, allow_nan=False)
            handle.write("\n")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def experiment_path(config, experiment_id):
    if not isinstance(experiment_id, str) or not _ID.fullmatch(experiment_id):
        raise ValueError("Experiment ID must contain 1–80 letters, digits, underscores or hyphens.")
    return config.experiments_dir / experiment_id


def read_experiment(config, experiment_id):
    path = experiment_path(config, experiment_id)
    with (path / "experiment.json").open(encoding="utf-8") as handle:
        record = json.load(handle)
    if not isinstance(record, dict) or record.get("experiment_id") != experiment_id:
        raise ValueError("Experiment report identity does not match its directory.")
    return record


def _selected_id(config):
    with (config.model_dir / "current.json").open(encoding="utf-8") as handle:
        return json.load(handle)["experiment_id"]


def selected_experiment(config):
    try:
        return read_experiment(config, _selected_id(config))
    except (OSError, KeyError, TypeError, ValueError):
        return None


def load_checkpoint(config, experiment_id):
    experiment = read_experiment(config, experiment_id)
    path = experiment_path(config, experiment_id) / "checkpoint.pt"
    if experiment.get("architecture") != ARCHITECTURE or sha256_file(path) != experiment["checkpoint_sha256"]:
        raise ModelUnavailableError("The EfficientNet checkpoint does not match its experiment record.")
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    metadata = checkpoint["metadata"]
    report_metadata = experiment["model"]
    if metadata.get("schema_version") != CHECKPOINT_SCHEMA or metadata != report_metadata:
        raise ModelUnavailableError("The checkpoint metadata does not match its experiment record.")
    if metadata.get("experiment_id") != experiment_id or metadata.get("architecture") != ARCHITECTURE:
        raise ModelUnavailableError("Checkpoint model identity is inconsistent.")
    if metadata.get("class_mapping") != {str(k): v for k, v in CLASS_MAPPING.items()}:
        raise ModelUnavailableError("Checkpoint class mapping is unsupported.")
    if not 0 <= metadata["threshold"] <= 1 or not 0 < metadata["temperature"] < math.inf:
        raise ModelUnavailableError("Checkpoint calibration or threshold is invalid.")
    if metadata.get("eye_mode") not in {"left", "right", "bilateral"}:
        raise ModelUnavailableError("Checkpoint eye mode is unsupported.")
    return checkpoint


def promote(config, experiment_id):
    checkpoint = load_checkpoint(config, experiment_id)
    if checkpoint["metadata"]["eye_mode"] == "bilateral":
        raise ValueError("A bilateral model cannot serve the single-eye prediction endpoint.")
    build_model().load_state_dict(checkpoint["model_state_dict"])
    write_json(config.model_dir / "current.json", {"experiment_id": experiment_id})


def model_status(config):
    try:
        experiment_id = _selected_id(config)
        experiment = read_experiment(config, experiment_id)
        metadata = experiment["model"]
        path = experiment_path(config, experiment_id) / "checkpoint.pt"
        if metadata.get("eye_mode") == "bilateral" or sha256_file(path) != experiment["checkpoint_sha256"]:
            raise ValueError("The selected artifact cannot serve single-eye inference.")
        return {
            "status": "available",
            "available": True,
            "experiment_id": experiment_id,
            "model": metadata,
            "device": str(resolve_device(config.device)),
        }
    except (OSError, KeyError, TypeError, ValueError):
        return {
            "status": "unavailable",
            "available": False,
            "reason": "Train an audited single-eye model and select its checkpoint with the model registry.",
        }


class Predictor:
    def __init__(self, model, metadata, device):
        from src.data.preprocessing import build_transform

        self.model = model
        self.metadata = metadata
        self.device = device
        self.transform = build_transform(metadata["image_size"], metadata["mean"], metadata["std"])
        self.lock = threading.Lock()

    def predict(self, image, explain=False):
        tensor = self.transform(image.convert("RGB")).unsqueeze(0).to(self.device)
        if self.device.type == "cpu":
            tensor = tensor.contiguous(memory_format=torch.channels_last)
        with self.lock:
            with torch.inference_mode():
                logits = self.model(tensor)[0].cpu()
            score = float(logits[1] - logits[0])
            positive = float(probabilities(score, self.metadata["temperature"]))
            threshold = self.metadata["threshold"]
            target = int(positive >= threshold)
            explanation = gradcam(self.model, tensor, image, target) if explain else None

        class_probabilities = np.asarray([1 - positive, positive])
        nonzero = class_probabilities[class_probabilities > 0]
        entropy = float(-np.sum(nonzero * np.log2(nonzero)))
        quality = measure_quality(image)
        resolution = self.metadata.get("source_image_size")
        protocol_flags = list(quality["warnings"])
        if resolution and tuple(resolution) != image.size:
            protocol_flags.append("resolution_outside_audited_source")
        return {
            "probabilities": {"normal": 1 - positive, "abnormal": positive},
            "prediction": {"class_id": target, "label": CLASS_MAPPING[target]},
            "threshold": threshold,
            "entropy": entropy,
            "uncertainty": {
                "entropy_bits": entropy,
                "distance_to_threshold": abs(positive - threshold),
                "out_of_distribution": "unassessed",
                "input_domain_check": {
                    "method": (
                        "technical_image_quality_and_source_resolution" if resolution else "technical_image_quality"
                    ),
                    "flags": protocol_flags,
                },
            },
            "quality": quality,
            "model": self.metadata,
            "explanation": explanation,
        }


def load_current_model(config):
    try:
        checkpoint = load_checkpoint(config, _selected_id(config))
        metadata = checkpoint["metadata"]
        if metadata["eye_mode"] == "bilateral":
            raise ModelUnavailableError("The selected model requires both eyes per patient.")
        device = resolve_device(config.device)
        model = build_model()
        model.load_state_dict(checkpoint["model_state_dict"])
        model.to(device).eval()
        if device.type == "cpu":
            model.to(memory_format=torch.channels_last)
        return Predictor(model, metadata, device)
    except (OSError, KeyError, TypeError, RuntimeError, ValueError) as error:
        raise ModelUnavailableError("A verified single-eye checkpoint could not be loaded.") from error


def main():
    from src.config import load_config

    parser = argparse.ArgumentParser(description="Select a trained single-eye model for inference.")
    parser.add_argument("--config")
    parser.add_argument("--experiment-id", required=True)
    args = parser.parse_args()
    promote(load_config(args.config), args.experiment_id)
    print(f"Selected experiment {args.experiment_id}")


if __name__ == "__main__":
    main()
