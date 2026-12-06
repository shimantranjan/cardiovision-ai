"""Run audited validation-only classical, embedding, or fusion experiments."""

import argparse
import time
import uuid
from dataclasses import replace
from datetime import datetime, timezone

import joblib
import numpy as np
import torch
from scipy.special import logit
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from src.config import load_config
from src.data.dataset import load_audited_manifest, make_loader, open_audited_image, read_audited_metadata
from src.evaluation.metrics import choose_threshold, evaluate_probabilities
from src.models.efficientnet import CLASS_MAPPING, build_model, embeddings, resolve_device
from src.models.registry import experiment_path, load_checkpoint, read_experiment, sha256_file, write_json
from src.models.vision import VASCULAR_FEATURES, VESSEL_METHOD, analyze_vessels
from src.training.train import _images, set_seed

FEATURE_SETS = ("vascular", "structured", "embedding", "fusion")
ALGORITHMS = ("random_forest", "extra_trees", "gradient_boosting", "svm")
STRUCTURED_FEATURES = ("True_age", "gender")


def _fit_algorithm(algorithm, seed):
    if algorithm == "random_forest":
        return RandomForestClassifier(n_estimators=250, min_samples_leaf=3, class_weight="balanced", random_state=seed)
    if algorithm == "extra_trees":
        return ExtraTreesClassifier(n_estimators=250, min_samples_leaf=3, class_weight="balanced", random_state=seed)
    if algorithm == "gradient_boosting":
        return HistGradientBoostingClassifier(class_weight="balanced", random_state=seed)
    return make_pipeline(StandardScaler(), SVC(kernel="rbf", class_weight="balanced"))


def _embed_splits(config, eye_mode, encoder_id, manifest_hash, splits):
    model = build_model(pretrained=encoder_id is None)
    if encoder_id is not None:
        checkpoint = load_checkpoint(config, encoder_id)
        metadata = checkpoint["metadata"]
        if metadata["manifest_sha256"] != manifest_hash or metadata["eye_mode"] != eye_mode:
            raise ValueError("Encoder must use this audit manifest and matching eye protocol.")
        model.load_state_dict(checkpoint["model_state_dict"])
        config = replace(
            config, image_size=metadata["image_size"], mean=tuple(metadata["mean"]), std=tuple(metadata["std"])
        )
    device = resolve_device(config.device)
    model.to(device).eval()
    if device.type == "cpu":
        model.to(memory_format=torch.channels_last)
    embeddings_by_patient = {}
    with torch.inference_mode():
        for split in splits:
            loader = make_loader(config, split, eye_mode=eye_mode)
            for batch in loader:
                values = embeddings(model, _images(batch, device)).cpu().numpy()
                for patient_id, vector in zip(batch["patient_id"], values, strict=True):
                    embeddings_by_patient.setdefault(patient_id, []).append(vector)
    return {patient_id: np.mean(vectors, axis=0) for patient_id, vectors in embeddings_by_patient.items()}


def _collect_features(
    config,
    manifest,
    feature_set,
    eye_mode,
    encoder_id,
    manifest_hash,
    include_structured,
    splits,
):
    with_embedding = feature_set in ("embedding", "fusion")
    with_vascular = feature_set in ("vascular", "fusion")
    with_structured = feature_set == "structured" or include_structured
    vectors = _embed_splits(config, eye_mode, encoder_id, manifest_hash, splits) if with_embedding else {}
    metadata_path = config.dataset_root / manifest["metadata_path"]
    source = read_audited_metadata(config, manifest) if with_structured else {}
    tables = {split: ([], [], []) for split in splits}
    eyes = ("left", "right") if eye_mode == "bilateral" else (eye_mode,)
    names = []
    if with_embedding:
        names.extend(f"embedding_{i}" for i in range(len(next(iter(vectors.values())))))
    if with_vascular:
        names.extend(VASCULAR_FEATURES)
    if with_structured:
        names.extend(STRUCTURED_FEATURES)
    for index, row in enumerate(manifest["patients"], 1):
        if row["split"] not in tables or not row["eligible"]:
            continue
        patient_id = row["patient_id"]
        vector = []
        if with_embedding:
            vector.extend(vectors.pop(patient_id))
        if with_vascular:
            measurements = []
            for eye in eyes:
                key = f"{eye}_eye"
                image = open_audited_image(metadata_path.parent, row[key], row[f"{key}_sha256"])
                features = analyze_vessels(image, include_images=False, include_quality=False)["features"]
                measurements.append([features[name] for name in VASCULAR_FEATURES])
            vector.extend(np.mean(measurements, axis=0))
        if with_structured:
            record = source[patient_id]
            age, gender = record["True_age"], record["gender"]
            if type(age) is not int or not 0 < age <= 120 or type(gender) is not int or gender not in (0, 1):
                raise ValueError("Structured metadata age or gender is outside the supported encoding.")
            vector.extend([age, gender])
        patients, rows, labels = tables[row["split"]]
        patients.append(patient_id)
        rows.append(vector)
        labels.append(row["label"])
        if index % 500 == 0:
            print(f"Read features through manifest row {index}/{len(manifest['patients'])}", flush=True)
    arrays = {
        split: (patients, np.asarray(rows), np.asarray(labels))
        for split, (patients, rows, labels) in tables.items()
    }
    return arrays, names


def decision_scores(estimator, features):
    if hasattr(estimator, "decision_function"):
        return estimator.decision_function(features)
    return logit(np.clip(estimator.predict_proba(features)[:, 1], 1e-6, 1 - 1e-6))


def summarize_vascular_features(features, labels, names):
    indices = [names.index(name) for name in VASCULAR_FEATURES]
    vascular = features[:, indices]
    centered = vascular - vascular.mean(axis=0)
    magnitudes = np.linalg.norm(centered, axis=0)
    denominators = np.outer(magnitudes, magnitudes)
    correlation = np.full((len(indices), len(indices)), np.nan)
    np.divide(centered.T @ centered, denominators, out=correlation, where=denominators > 0)
    rows = []
    for class_id, class_name in CLASS_MAPPING.items():
        selected = vascular[labels == class_id]
        if selected.size:
            rows.append({
                "class_id": class_id,
                "label": class_name,
                "patients": len(selected),
                "means": dict(zip(VASCULAR_FEATURES, selected.mean(axis=0).tolist(), strict=True)),
            })
    return {
        "split": "train",
        "patients": len(vascular),
        "features": list(VASCULAR_FEATURES),
        "by_class": rows,
        "correlation": {
            "features": list(VASCULAR_FEATURES),
            "matrix": [
                [float(np.clip(value, -1, 1)) if np.isfinite(value) else None for value in row]
                for row in correlation
            ],
        },
        "method": VESSEL_METHOD,
    }


def _tree_attributions(estimator, features, names):
    import shap

    values = shap.TreeExplainer(estimator).shap_values(features[:128])
    if isinstance(values, list):
        values = values[1]
    if values.ndim == 3:
        values = values[..., 1]
    means = np.abs(values).mean(axis=0)
    return sorted(
        ({"feature": name, "mean_absolute_attribution": float(value)} for name, value in zip(names, means, strict=True)),
        key=lambda entry: entry["mean_absolute_attribution"],
        reverse=True,
    )


def run_classical(
    config,
    *,
    experiment_id,
    feature_set,
    algorithm,
    eye_mode,
    encoder_id=None,
    include_structured=False,
    with_shap=False,
):
    if feature_set not in FEATURE_SETS or algorithm not in ALGORITHMS:
        raise ValueError("Unknown feature set or classical algorithm.")
    if eye_mode not in {"right", "left", "bilateral"}:
        raise ValueError("Unknown eye mode.")
    if encoder_id and feature_set not in {"embedding", "fusion"}:
        raise ValueError("An encoder is used only for embedding or fusion experiments.")
    if include_structured and feature_set != "fusion":
        raise ValueError("This flag adds structured metadata to a fusion experiment.")
    if with_shap and (algorithm not in {"random_forest", "extra_trees"} or feature_set not in {"vascular", "structured"}):
        raise ValueError("SHAP is available for tree ensembles with structured or vascular features.")
    set_seed(config.seed)
    start = time.monotonic()
    manifest = load_audited_manifest(config)
    manifest_hash = sha256_file(config.manifest_path)
    path = experiment_path(config, experiment_id)
    path.mkdir(mode=0o700, parents=True, exist_ok=False)
    tables, names = _collect_features(
        config, manifest, feature_set, eye_mode, encoder_id, manifest_hash, include_structured,
        ("train", "validation"),
    )
    _, train_features, train_labels = tables["train"]
    _, validation_features, validation_labels = tables["validation"]
    estimator = _fit_algorithm(algorithm, config.seed).fit(train_features, train_labels)
    uncalibrated = decision_scores(estimator, validation_features).reshape(-1, 1)
    calibrator = LogisticRegression().fit(uncalibrated, validation_labels)
    scores = calibrator.predict_proba(uncalibrated)[:, 1]
    threshold_selection = choose_threshold(validation_labels, scores)
    threshold = threshold_selection["threshold"]
    validation = evaluate_probabilities(validation_labels, scores, threshold)
    metadata = {
        "schema_version": 1,
        "model_version": experiment_id,
        "architecture": algorithm,
        "class_mapping": {str(key): value for key, value in CLASS_MAPPING.items()},
        "features": names,
        "feature_set": feature_set,
        "eye_mode": eye_mode,
        "dataset_sha256": manifest["dataset_sha256"],
        "manifest_sha256": manifest_hash,
        "encoder_experiment_id": encoder_id,
        "uses_imagenet_embeddings": encoder_id is None and feature_set in {"embedding", "fusion"},
        "image_size": config.image_size,
        "mean": list(config.mean),
        "std": list(config.std),
        "vascular_method": VESSEL_METHOD if feature_set in {"vascular", "fusion"} else None,
        "structured_features": list(STRUCTURED_FEATURES) if feature_set == "structured" or include_structured else [],
        "threshold": threshold,
        "calibration": "validation_platt_scaling",
        "comparison_partition": "validation",
    }
    if sha256_file(config.manifest_path) != manifest_hash:
        raise ValueError("Dataset manifest changed during training.")
    joblib.dump({"estimator": estimator, "calibrator": calibrator, "metadata": metadata}, path / "classifier.joblib")
    report = {
        "experiment_id": experiment_id,
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "architecture": algorithm,
        "model": metadata,
        "training": {"training_patients": len(train_labels), "seed": config.seed},
        "history": [],
        "validation": validation,
        "threshold_selection": threshold_selection,
        "checkpoint_sha256": sha256_file(path / "classifier.joblib"),
        "training_duration_seconds": round(time.monotonic() - start, 2),
    }
    if with_shap:
        report["shap_attributions"] = _tree_attributions(estimator, validation_features, names)
        report["shap_method"] = "Mean absolute TreeSHAP attribution to the uncalibrated positive-class prediction."
    if feature_set in {"vascular", "fusion"}:
        report["vascular_statistics"] = summarize_vascular_features(train_features, train_labels, names)
    write_json(path / "experiment.json", report)
    return report


def load_classical_checkpoint(config, experiment_id):
    """Read an artifact from the configured trusted local experiment directory."""
    report = read_experiment(config, experiment_id)
    artifact = experiment_path(config, experiment_id) / "classifier.joblib"
    if report["architecture"] not in ALGORITHMS or sha256_file(artifact) != report["checkpoint_sha256"]:
        raise ValueError("Classical classifier does not match its experiment report.")
    checkpoint = joblib.load(artifact)
    metadata = checkpoint["metadata"]
    if metadata.get("schema_version") != 1 or metadata != report["model"]:
        raise ValueError("Classical metadata does not match its experiment report.")
    return checkpoint


def score_classical_holdout(config, manifest, checkpoint):
    metadata = checkpoint["metadata"]
    config = replace(
        config, image_size=metadata["image_size"], mean=tuple(metadata["mean"]), std=tuple(metadata["std"])
    )
    tables, names = _collect_features(
        config,
        manifest,
        metadata["feature_set"],
        metadata["eye_mode"],
        metadata["encoder_experiment_id"],
        metadata["manifest_sha256"],
        bool(metadata["structured_features"]) and metadata["feature_set"] == "fusion",
        ("test",),
    )
    if names != metadata["features"]:
        raise ValueError("Held-out feature schema does not match the classifier.")
    patients, features, labels = tables["test"]
    margins = decision_scores(checkpoint["estimator"], features).reshape(-1, 1)
    scores = checkpoint["calibrator"].predict_proba(margins)[:, 1]
    return patients, labels, scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config")
    parser.add_argument("--experiment-id")
    parser.add_argument("--features", choices=FEATURE_SETS, required=True)
    parser.add_argument("--algorithm", choices=ALGORITHMS, required=True)
    parser.add_argument("--eye-mode", choices=["right", "left", "bilateral"], default="right")
    parser.add_argument("--encoder-experiment-id")
    parser.add_argument("--include-structured", action="store_true")
    parser.add_argument("--shap", action="store_true")
    args = parser.parse_args()
    record = run_classical(
        load_config(args.config),
        experiment_id=args.experiment_id or uuid.uuid4().hex,
        feature_set=args.features,
        algorithm=args.algorithm,
        eye_mode=args.eye_mode,
        encoder_id=args.encoder_experiment_id,
        include_structured=args.include_structured,
        with_shap=args.shap,
    )
    print(f"Saved validation comparison {record['experiment_id']}.")


if __name__ == "__main__":
    main()
