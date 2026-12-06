"""Evaluate one explicitly selected experiment on an audited held-out cohort."""

import argparse
import fcntl
import json
from collections import defaultdict
from dataclasses import replace
from datetime import datetime, timezone

import numpy as np
import torch

from src.config import load_config
from src.data.dataset import load_audited_manifest, make_loader, read_audited_metadata
from src.evaluation.metrics import classification_metrics, evaluate_probabilities, probabilities
from src.evaluation.plots import write_plots
from src.models.efficientnet import ARCHITECTURE, build_model, resolve_device
from src.models.registry import experiment_path, load_checkpoint, read_experiment, sha256_file, write_json
from src.training.classical import load_classical_checkpoint, score_classical_holdout
from src.training.train import collect_patient_scores


def subgroup_metrics(metadata, patient_ids, labels, scores, threshold):
    groups = defaultdict(list)
    for index, patient_id in enumerate(patient_ids):
        data = metadata[patient_id]
        age = data.get("True_age")
        if isinstance(age, int) and 0 < age <= 120:
            group = "under 18" if age < 18 else "18–44" if age < 45 else "45–59" if age < 60 else "60+"
            groups[f"age {group}"].append(index)
        gender = data.get("gender")
        if type(gender) is int and gender in (0, 1):
            groups[f"metadata gender code {gender}"].append(index)
    output = {}
    for group, indexes in sorted(groups.items()):
        count_by_label = np.bincount(labels[indexes], minlength=2)
        if len(indexes) >= 30 and min(count_by_label) >= 5:
            output[group] = classification_metrics(labels[indexes], scores[indexes], threshold)
    return output


def _score_efficientnet(config, checkpoint):
    metadata = checkpoint["metadata"]
    test_config = replace(
        config, image_size=metadata["image_size"], mean=tuple(metadata["mean"]), std=tuple(metadata["std"])
    )
    device = resolve_device(test_config.device)
    model = build_model()
    model.load_state_dict(checkpoint["model_state_dict"])
    model.to(device)
    if device.type == "cpu":
        model.to(memory_format=torch.channels_last)
    test_loader = make_loader(test_config, "test", eye_mode=metadata["eye_mode"])
    patient_ids, labels, logits, _ = collect_patient_scores(model, test_loader, device)
    scores = probabilities(logits, metadata["temperature"])
    return patient_ids, labels, scores


def _evaluate(config, experiment, manifest, checkpoint, bootstrap):
    metadata = checkpoint["metadata"]
    if experiment["architecture"] == ARCHITECTURE:
        patient_ids, labels, scores = _score_efficientnet(config, checkpoint)
    else:
        patient_ids, labels, scores = score_classical_holdout(config, manifest, checkpoint)
    threshold = metadata["threshold"]
    result = evaluate_probabilities(labels, scores, threshold, bootstrap=bootstrap, seed=config.seed)
    source_metadata = read_audited_metadata(config, manifest)
    result["subgroups"] = subgroup_metrics(source_metadata, patient_ids, labels, scores, threshold)
    result["evaluation"] = {
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "threshold": threshold,
        "bootstrap_samples": bootstrap,
        "bootstrap_seed": config.seed,
        "checkpoint_sha256": experiment["checkpoint_sha256"],
    }
    return result


def evaluate(config, experiment_id, *, bootstrap=1000):
    if not 0 <= bootstrap <= 10000:
        raise ValueError("Bootstrap samples must be between 0 and 10000.")
    manifest = load_audited_manifest(config)
    manifest_hash = sha256_file(config.manifest_path)
    record = read_experiment(config, experiment_id)
    loader = load_checkpoint if record["architecture"] == ARCHITECTURE else load_classical_checkpoint
    checkpoint = loader(config, experiment_id)
    if (
        checkpoint["metadata"]["dataset_sha256"] != manifest["dataset_sha256"]
        or checkpoint["metadata"]["manifest_sha256"] != manifest_hash
    ):
        raise ValueError("Checkpoint was trained with a different audit or patient split.")
    ledger_path = config.experiments_dir / "heldout" / f"{manifest_hash}.json"
    ledger_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with ledger_path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if ledger_path.exists():
            with ledger_path.open(encoding="utf-8") as handle:
                ledger = json.load(handle)
            if ledger["experiment_id"] != experiment_id or ledger["checkpoint_sha256"] != record["checkpoint_sha256"]:
                raise ValueError("This holdout is already reserved for a different final checkpoint.")
        else:
            ledger = {
                "experiment_id": experiment_id,
                "checkpoint_sha256": record["checkpoint_sha256"],
                "bootstrap_samples": bootstrap,
                "manifest_sha256": manifest_hash,
                "status": "selected",
            }
            write_json(ledger_path, ledger)
        if "result" not in ledger:
            result = _evaluate(config, record, manifest, checkpoint, ledger["bootstrap_samples"])
            if sha256_file(config.manifest_path) != manifest_hash:
                raise ValueError("Dataset manifest changed during evaluation.")
            ledger.update(status="complete", result=result)
            write_json(ledger_path, ledger)
        record["test"] = ledger["result"]
        output = experiment_path(config, experiment_id)
        write_json(output / "experiment.json", record)
        write_plots(ledger["result"], record["threshold_selection"]["comparison"], output / "heldout_plots")
    return ledger["result"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config")
    parser.add_argument("--experiment-id", required=True)
    parser.add_argument("--bootstrap", type=int, default=1000)
    args = parser.parse_args()
    result = evaluate(load_config(args.config), args.experiment_id, bootstrap=args.bootstrap)
    print(f"Completed held-out evaluation for {result['patients']} patients.")


if __name__ == "__main__":
    main()
