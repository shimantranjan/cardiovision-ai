"""Patient-level binary classification, threshold selection and calibration."""

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import expit
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)


def _validate_labels(labels):
    labels = np.asarray(labels)
    if labels.ndim != 1 or set(np.unique(labels)) != {0, 1}:
        raise ValueError("Evaluation needs one-dimensional labels with both classes.")
    return labels


def probabilities(scores, temperature=1.0):
    if not np.isfinite(temperature) or temperature <= 0:
        raise ValueError("Calibration temperature must be finite and positive.")
    return expit(np.asarray(scores, dtype=float) / temperature)


def fit_temperature(labels, scores):
    labels = _validate_labels(labels)
    scores = np.asarray(scores, dtype=float)
    if scores.shape != labels.shape or not np.isfinite(scores).all():
        raise ValueError("Validation scores must be finite and aligned with labels.")

    def log_loss(log_temperature):
        scaled = scores / np.exp(log_temperature)
        return np.mean(np.logaddexp(0, scaled) - labels * scaled)

    fitted = minimize_scalar(log_loss, bounds=(-4.0, 4.0), method="bounded")
    return float(np.exp(fitted.x)) if fitted.success else 1.0


def choose_threshold(labels, scores, objective="f1", target_sensitivity=0.90):
    labels = _validate_labels(labels)
    if objective not in {"f1", "sensitivity"}:
        raise ValueError("Threshold objective must be f1 or sensitivity.")
    if not 0 < target_sensitivity <= 1:
        raise ValueError("Target sensitivity must be between 0 (exclusive) and 1.")
    scores = np.asarray(scores, dtype=float)
    if scores.shape != labels.shape or not np.isfinite(scores).all() or np.any((scores < 0) | (scores > 1)):
        raise ValueError("Threshold scores must be valid probabilities aligned with labels.")
    fpr, sensitivity, thresholds = roc_curve(labels, scores, drop_intermediate=False)
    eligible = np.isfinite(thresholds)
    tp, fp = sensitivity * labels.sum(), fpr * (len(labels) - labels.sum())
    denominator = tp + fp + labels.sum()
    f1 = 2 * tp / denominator
    if objective == "sensitivity":
        eligible &= sensitivity >= target_sensitivity
        primary = 1 - fpr
        secondary = f1
    else:
        primary = f1
        secondary = 1 - fpr
    indexes = np.flatnonzero(eligible)
    best = max(indexes, key=lambda i: (primary[i], secondary[i], thresholds[i]))
    return {
        "threshold": float(thresholds[best]),
        "objective": objective,
        "target_sensitivity": target_sensitivity if objective == "sensitivity" else None,
        "comparison": [
            {
                "threshold": float(thresholds[i]),
                "sensitivity": float(sensitivity[i]),
                "specificity": float(1 - fpr[i]),
                "f1": float(f1[i]),
            }
            for i in np.flatnonzero(np.isfinite(thresholds))
        ],
    }


def classification_metrics(labels, scores, threshold):
    calls = scores >= threshold
    tn, fp, fn, tp = confusion_matrix(labels, calls, labels=[0, 1]).ravel()
    return {
        "patients": len(labels),
        "accuracy": float(accuracy_score(labels, calls)),
        "balanced_accuracy": float(balanced_accuracy_score(labels, calls)),
        "precision": float(precision_score(labels, calls, zero_division=0)),
        "recall": float(recall_score(labels, calls, zero_division=0)),
        "sensitivity": float(recall_score(labels, calls, zero_division=0)),
        "specificity": float(tn / (tn + fp)),
        "f1": float(f1_score(labels, calls, zero_division=0)),
        "macro_f1": float(f1_score(labels, calls, average="macro", zero_division=0)),
        "roc_auc": float(roc_auc_score(labels, scores)),
        "pr_auc": float(average_precision_score(labels, scores)),
        "brier_score": float(brier_score_loss(labels, scores)),
        "confusion_matrix": [[int(tn), int(fp)], [int(fn), int(tp)]],
    }


def calibration_curve(labels, scores, bins=10):
    groups = np.minimum((scores * bins).astype(int), bins - 1)
    points = []
    error = 0.0
    for index in np.unique(groups):
        selected = groups == index
        predicted = float(scores[selected].mean())
        observed = float(labels[selected].mean())
        count = int(selected.sum())
        error += abs(predicted - observed) * count / len(labels)
        points.append({"predicted": predicted, "observed": observed, "patients": count})
    return points, error


def _intervals(labels, scores, threshold, *, seed, samples):
    rng = np.random.default_rng(seed)
    target = {"accuracy": [], "roc_auc": [], "pr_auc": []}
    groups = [np.flatnonzero(labels == value) for value in (0, 1)]
    for _ in range(samples):
        rows = np.concatenate([rng.choice(group, len(group), replace=True) for group in groups])
        target["accuracy"].append(accuracy_score(labels[rows], scores[rows] >= threshold))
        target["roc_auc"].append(roc_auc_score(labels[rows], scores[rows]))
        target["pr_auc"].append(average_precision_score(labels[rows], scores[rows]))
    return {name: np.quantile(values, [0.025, 0.975]).tolist() for name, values in target.items()}


def evaluate_probabilities(labels, scores, threshold, *, bootstrap=0, seed=42):
    labels = _validate_labels(labels)
    scores = np.asarray(scores, dtype=float)
    if scores.shape != labels.shape or not np.isfinite(scores).all() or np.any((scores < 0) | (scores > 1)):
        raise ValueError("Evaluation scores must be valid probabilities aligned with labels.")
    if not 0 <= threshold <= 1:
        raise ValueError("Classification threshold must be a probability.")
    result = classification_metrics(labels, scores, threshold)
    fpr, tpr, _ = roc_curve(labels, scores)
    precision, recall, _ = precision_recall_curve(labels, scores)
    result["roc_curve"] = [
        {"false_positive_rate": float(x), "true_positive_rate": float(y)} for x, y in zip(fpr, tpr)
    ]
    result["precision_recall"] = [
        {"recall": float(x), "precision": float(y)} for x, y in zip(recall, precision)
    ]
    result["calibration_curve"], result["expected_calibration_error"] = calibration_curve(labels, scores)
    if bootstrap:
        result["bootstrap_95_ci"] = _intervals(labels, scores, threshold, seed=seed, samples=bootstrap)
    return result
