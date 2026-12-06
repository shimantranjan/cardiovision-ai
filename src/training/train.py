"""Train EfficientNet on audited patients and finalize it with validation data."""

import argparse
import os
import random
import time
import uuid
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone

import numpy as np
import torch
from sklearn.metrics import roc_auc_score
from torch import nn

from src.config import load_config
from src.data.dataset import load_audited_manifest, make_loader
from src.evaluation.metrics import choose_threshold, evaluate_probabilities, fit_temperature, probabilities
from src.models.efficientnet import ARCHITECTURE, CLASS_MAPPING, build_model, resolve_device
from src.models.registry import CHECKPOINT_SCHEMA, experiment_path, sha256_file, write_json


def set_seed(seed):
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True, warn_only=True)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
        torch.backends.cudnn.benchmark = False


def _images(batch, device):
    return batch["image"].to(device, memory_format=torch.channels_last if device.type == "cpu" else torch.preserve_format)


def collect_patient_scores(model, loader, device, criterion=None):
    model.eval()
    accumulated = {}
    loss = 0.0
    n = 0
    with torch.inference_mode():
        for batch in loader:
            labels = batch["label"]
            logits = model(_images(batch, device))
            if criterion is not None:
                loss += float(criterion(logits, labels.to(device))) * len(labels)
            scores = (logits[:, 1] - logits[:, 0]).cpu().tolist()
            for patient_id, label, score, eye in zip(batch["patient_id"], labels.tolist(), scores, batch["eye"], strict=True):
                stored_label, eyes = accumulated.setdefault(patient_id, (label, {}))
                if stored_label != label or eye in eyes:
                    raise ValueError("Patient observations have conflicting labels or duplicate eyes.")
                eyes[eye] = score
            n += len(labels)
    if not accumulated or any(set(eyes) != set(loader.dataset.eyes) for _, eyes in accumulated.values()):
        raise ValueError("Patient predictions are missing expected observations.")
    patient_ids = sorted(accumulated)
    labels = np.asarray([accumulated[patient_id][0] for patient_id in patient_ids])
    scores = np.asarray([np.mean(list(accumulated[patient_id][1].values())) for patient_id in patient_ids])
    return patient_ids, labels, scores, loss / n if criterion is not None else None


def _train_epoch(model, loader, device, criterion, optimizer, epoch, freeze_backbone):
    model.train()
    if freeze_backbone:
        model.features.eval()
    loss = 0.0
    n = 0
    for step, batch in enumerate(loader, 1):
        images = _images(batch, device)
        labels = batch["label"].to(device)
        optimizer.zero_grad(set_to_none=True)
        current_loss = criterion(model(images), labels)
        current_loss.backward()
        optimizer.step()
        loss += float(current_loss.detach()) * len(labels)
        n += len(labels)
        if step % 25 == 0 or step == len(loader):
            print(f"Epoch {epoch} batch {step}/{len(loader)} train loss {loss / n:.4f}", flush=True)
    return loss / n


def train(
    config,
    *,
    experiment_id,
    eye_mode="right",
    freeze_backbone=False,
    threshold_objective="f1",
    target_sensitivity=0.90,
):
    if freeze_backbone and not config.pretrained:
        raise ValueError("Frozen-backbone training requires pretrained weights.")
    if threshold_objective not in {"f1", "sensitivity"} or not 0 < target_sensitivity <= 1:
        raise ValueError("Invalid validation threshold objective or target sensitivity.")
    set_seed(config.seed)
    start = time.monotonic()
    manifest = load_audited_manifest(config)
    manifest_hash = sha256_file(config.manifest_path)
    train_loader = make_loader(config, "train", eye_mode=eye_mode, shuffle=True, augment=True)
    validation_loader = make_loader(config, "validation", eye_mode=eye_mode)
    class_counts = Counter(row["label"] for row in train_loader.dataset.patients)
    if set(class_counts) != set(CLASS_MAPPING):
        raise ValueError("Training requires eligible patients from both classes.")
    device = resolve_device(config.device)
    path = experiment_path(config, experiment_id)
    path.mkdir(mode=0o700, parents=True, exist_ok=False)
    print(
        f"Experiment {experiment_id} on {device}, train {len(train_loader.dataset.patients)} patients, "
        f"validation {len(validation_loader.dataset.patients)} patients",
        flush=True,
    )
    model = build_model(pretrained=config.pretrained, freeze_backbone=freeze_backbone).to(device)
    if device.type == "cpu":
        model.to(memory_format=torch.channels_last)
    weights = torch.tensor(
        [sum(class_counts.values()) / (len(CLASS_MAPPING) * class_counts[label]) for label in CLASS_MAPPING],
        dtype=torch.float32,
        device=device,
    )
    criterion = nn.CrossEntropyLoss(weight=weights)
    optimizer = torch.optim.AdamW(
        (parameter for parameter in model.parameters() if parameter.requires_grad),
        lr=config.learning_rate,
        weight_decay=config.weight_decay,
    )
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="max", factor=0.5, patience=1)
    best_auc = -1.0
    best_epoch = 0
    history = []
    for epoch in range(1, config.epochs + 1):
        learning_rate = optimizer.param_groups[0]["lr"]
        train_loss = _train_epoch(model, train_loader, device, criterion, optimizer, epoch, freeze_backbone)
        _, labels, scores, validation_loss = collect_patient_scores(model, validation_loader, device, criterion)
        roc_auc = float(roc_auc_score(labels, scores))
        scheduler.step(roc_auc)
        history.append({
            "epoch": epoch,
            "learning_rate": learning_rate,
            "train_loss": train_loss,
            "validation_loss": validation_loss,
            "validation_roc_auc": roc_auc,
        })
        write_json(path / "history.json", history)
        print(f"Epoch {epoch} validation ROC-AUC {roc_auc:.4f}", flush=True)
        if roc_auc > best_auc:
            best_auc = roc_auc
            best_epoch = epoch
            best_labels, best_scores = labels, scores
            weights_at_best = {name: value.detach().cpu().clone() for name, value in model.state_dict().items()}
        if epoch - best_epoch >= config.patience:
            print(f"Early stopping at epoch {epoch}", flush=True)
            break

    if sha256_file(config.manifest_path) != manifest_hash:
        raise ValueError("Dataset manifest changed during training. Restart using a single audit.")
    temperature = fit_temperature(best_labels, best_scores)
    scores = probabilities(best_scores, temperature)
    threshold_selection = choose_threshold(best_labels, scores, threshold_objective, target_sensitivity)
    threshold = threshold_selection["threshold"]
    validation = evaluate_probabilities(best_labels, scores, threshold)
    metadata = {
        "schema_version": CHECKPOINT_SCHEMA,
        "experiment_id": experiment_id,
        "model_version": experiment_id,
        "architecture": ARCHITECTURE,
        "class_mapping": {str(key): value for key, value in CLASS_MAPPING.items()},
        "image_size": config.image_size,
        "source_image_size": list(config.source_image_size),
        "mean": list(config.mean),
        "std": list(config.std),
        "eye_mode": eye_mode,
        "patient_aggregation": "mean_eye_logit_difference" if eye_mode == "bilateral" else "single_eye_logit_difference",
        "dataset_sha256": manifest["dataset_sha256"],
        "manifest_sha256": manifest_hash,
        "split_seed": manifest["seed"],
        "split_sizes": manifest["split_sizes"],
        "threshold": threshold,
        "threshold_objective": threshold_objective,
        "temperature": temperature,
        "calibration": "validation_temperature_scaling",
        "best_epoch": best_epoch,
        "validation_roc_auc": validation["roc_auc"],
    }
    checkpoint = path / "checkpoint.pt"
    torch.save({"metadata": metadata, "model_state_dict": weights_at_best}, checkpoint)
    experiment = {
        "experiment_id": experiment_id,
        "architecture": ARCHITECTURE,
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "model": metadata,
        "training": {
            "training_patients": len(train_loader.dataset.patients),
            "batch_size": config.batch_size,
            "epochs": config.epochs,
            "learning_rate": config.learning_rate,
            "weight_decay": config.weight_decay,
            "seed": config.seed,
            "pretrained": config.pretrained,
            "freeze_backbone": freeze_backbone,
            "device": str(device),
            "train_augmentations": True,
        },
        "history": history,
        "validation": validation,
        "threshold_selection": threshold_selection,
        "checkpoint_sha256": sha256_file(checkpoint),
        "training_duration_seconds": round(time.monotonic() - start, 2),
    }
    write_json(path / "experiment.json", experiment)
    print(f"Saved experiment {experiment_id}", flush=True)
    return experiment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config")
    parser.add_argument("--experiment-id")
    parser.add_argument("--eye-mode", choices=["right", "left", "bilateral"], default="right")
    parser.add_argument("--device", choices=["auto", "cpu", "mps", "cuda"])
    parser.add_argument("--epochs", type=int)
    parser.add_argument("--batch-size", type=int)
    parser.add_argument("--learning-rate", type=float)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--pretrained", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--freeze-backbone", action="store_true")
    parser.add_argument("--threshold-objective", choices=["f1", "sensitivity"], default="f1")
    parser.add_argument("--target-sensitivity", type=float, default=0.90)
    args = parser.parse_args()
    updates = {
        key: getattr(args, key)
        for key in ("device", "epochs", "batch_size", "learning_rate", "seed", "pretrained")
        if getattr(args, key) is not None
    }
    train(
        replace(load_config(args.config), **updates),
        experiment_id=args.experiment_id or uuid.uuid4().hex,
        eye_mode=args.eye_mode,
        freeze_backbone=args.freeze_backbone,
        threshold_objective=args.threshold_objective,
        target_sensitivity=args.target_sensitivity,
    )


if __name__ == "__main__":
    main()
