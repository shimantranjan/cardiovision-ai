"""Export aggregate charts from a completed experiment."""


def write_plots(metrics, threshold_comparison, path):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    path.mkdir(parents=True, exist_ok=True)
    figure = Figure(figsize=(9, 8), layout="constrained")
    FigureCanvasAgg(figure)
    matrix, roc, precision_recall, calibration = figure.subplots(2, 2).flat
    matrix.imshow(metrics["confusion_matrix"], cmap="Blues")
    for actual, row in enumerate(metrics["confusion_matrix"]):
        for predicted, count in enumerate(row):
            matrix.text(predicted, actual, str(count), ha="center", va="center")
    matrix.set(
        title="Patient confusion matrix",
        xlabel="Predicted class",
        ylabel="Observed class",
        xticks=[0, 1],
        yticks=[0, 1],
        xticklabels=["Normal", "Abnormal"],
        yticklabels=["Normal", "Abnormal"],
    )
    roc.plot(
        [point["false_positive_rate"] for point in metrics["roc_curve"]],
        [point["true_positive_rate"] for point in metrics["roc_curve"]],
    )
    roc.plot([0, 1], [0, 1], linestyle="--", color="0.5")
    roc.set(title="ROC", xlabel="False-positive rate", ylabel="Sensitivity", xlim=(0, 1), ylim=(0, 1))
    precision_recall.step(
        [point["recall"] for point in metrics["precision_recall"]],
        [point["precision"] for point in metrics["precision_recall"]],
        where="post",
    )
    precision_recall.set(title="Precision-recall", xlabel="Recall", ylabel="Precision", xlim=(0, 1), ylim=(0, 1))
    calibration.plot(
        [point["predicted"] for point in metrics["calibration_curve"]],
        [point["observed"] for point in metrics["calibration_curve"]],
        marker="o",
    )
    calibration.plot([0, 1], [0, 1], linestyle="--", color="0.5")
    calibration.set(
        title="Calibration", xlabel="Mean predicted probability", ylabel="Observed positive fraction",
        xlim=(0, 1), ylim=(0, 1),
    )
    figure.savefig(path / "performance.png", dpi=150)

    figure = Figure(figsize=(7, 4), layout="constrained")
    FigureCanvasAgg(figure)
    comparisons = figure.subplots()
    thresholds = [point["threshold"] for point in threshold_comparison]
    for metric, label in [("sensitivity", "Sensitivity"), ("specificity", "Specificity"), ("f1", "F1")]:
        comparisons.plot(thresholds, [point[metric] for point in threshold_comparison], label=label)
    comparisons.set(title="Validation thresholds", xlabel="Decision threshold", xlim=(0, 1), ylim=(0, 1))
    comparisons.legend()
    figure.savefig(path / "thresholds.png", dpi=150)
