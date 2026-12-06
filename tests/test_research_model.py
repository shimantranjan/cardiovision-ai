from types import SimpleNamespace

import numpy as np
import pytest
import torch
from PIL import Image

from src.evaluation import evaluate as evaluator
from src.evaluation.metrics import choose_threshold, evaluate_probabilities, fit_temperature, probabilities
from src.models.efficientnet import build_model
from src.models.registry import Predictor, ModelUnavailableError, load_current_model, model_status
from src.models.vision import VASCULAR_FEATURES, analyze_vessels
from src.training.classical import summarize_vascular_features
from src.training.train import collect_patient_scores


def test_validation_controls_threshold_and_calibration():
    labels = [0, 0, 1, 1]
    margins = [-3, 0.5, -0.5, 3]
    temperature = fit_temperature(labels, margins)
    scores = probabilities(margins, temperature)
    selection = choose_threshold(labels, scores, "sensitivity", 1.0)
    result = evaluate_probabilities(labels, scores, selection["threshold"], bootstrap=30)
    assert selection["threshold"] == pytest.approx(scores[2])
    assert result["confusion_matrix"] == [[1, 1], [0, 2]]
    assert result["roc_auc"] == 0.75
    assert result["sensitivity"] == 1
    assert result["specificity"] == 0.5
    assert result["bootstrap_95_ci"]["roc_auc"][0] <= result["roc_auc"]


def test_bilateral_predictions_average_eye_logits_and_detect_missing_eyes():
    class TestBatches(list):
        dataset = SimpleNamespace(eyes=("left", "right"))

    def batch(eyes):
        return {
            "label": torch.tensor([1] * len(eyes)),
            "image": torch.tensor([1.0, 3.0][:len(eyes)]).reshape(-1, 1, 1, 1),
            "patient_id": ["patient"] * len(eyes),
            "eye": eyes,
        }

    class Model(torch.nn.Module):
        def forward(self, images):
            margins = images.flatten(1)[:, 0]
            return torch.stack((torch.zeros_like(margins), margins), dim=1)

    device = torch.device("cpu")
    patients, labels, scores, _ = collect_patient_scores(Model(), TestBatches([batch(["left", "right"])]), device)
    assert patients == ["patient"]
    assert labels.tolist() == [1]
    assert scores.tolist() == [2.0]
    with pytest.raises(ValueError, match="missing"):
        collect_patient_scores(Model(), TestBatches([batch(["left"])]), device)


@pytest.mark.parametrize(
    ("source_size", "input_check_method", "resolution_flag"),
    [
        (None, "technical_image_quality", False),
        ([512, 512], "technical_image_quality_and_source_resolution", True),
    ],
)
def test_explanation_and_inference_use_persisted_configuration(source_size, input_check_method, resolution_flag):
    model = build_model().eval()
    image = Image.new("RGB", (80, 96), (120, 100, 80))
    metadata = {
        "threshold": 0.0, "temperature": 2.0, "image_size": 64,
        "mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225],
    }
    if source_size is not None:
        metadata["source_image_size"] = source_size
    predictor = Predictor(model, metadata, torch.device("cpu"))
    with torch.inference_mode():
        result = predictor.predict(image, explain=True)
    assert result["prediction"] == {"class_id": 1, "label": "Abnormal"}
    assert result["threshold"] == metadata["threshold"]
    assert sum(result["probabilities"].values()) == pytest.approx(1)
    input_check = result["uncertainty"]["input_domain_check"]
    assert input_check["method"] == input_check_method
    assert ("resolution_outside_audited_source" in input_check["flags"]) is resolution_flag
    assert result["explanation"]["target_class"] == 1
    assert result["explanation"]["overlay"].startswith("data:image/png;base64,")
    assert not model.features[-1]._forward_hooks


def test_blank_image_is_flagged_with_empty_vascular_results():
    result = analyze_vessels(Image.new("RGB", (256, 256)))
    assert list(result["features"]) == list(VASCULAR_FEATURES)
    assert list(result["features"].values()) == [0] * len(VASCULAR_FEATURES)
    assert "limited_retinal_field" in result["quality"]["warnings"]
    assert result["extraction_status"] == "review"


def test_historical_weights_on_disk_do_not_serve_without_registration(tmp_path):
    config = SimpleNamespace(model_dir=tmp_path, experiments_dir=tmp_path, device="cpu")
    torch.save({"tensor": np.zeros(2).tolist()}, tmp_path / "efficientnet_b0_best.pt")
    assert model_status(config)["available"] is False
    with pytest.raises(ModelUnavailableError):
        load_current_model(config)


def test_heldout_scores_one_frozen_checkpoint_per_manifest(tmp_path, monkeypatch):
    config = SimpleNamespace(experiments_dir=tmp_path, manifest_path=tmp_path / "manifest.json")
    config.manifest_path.write_text("{}")
    manifest_hash = evaluator.sha256_file(config.manifest_path)
    metadata = {"dataset_sha256": "dataset", "manifest_sha256": manifest_hash}
    calls = []

    def read_experiment(_config, experiment_id):
        return {
            "experiment_id": experiment_id,
            "architecture": "efficientnet_b0",
            "checkpoint_sha256": experiment_id,
            "threshold_selection": {"comparison": []},
        }

    def score(_config, experiment, _manifest, _checkpoint, bootstrap):
        calls.append((experiment["experiment_id"], bootstrap))
        return {"patients": 291}

    monkeypatch.setattr(evaluator, "load_audited_manifest", lambda _config: {"dataset_sha256": "dataset"})
    monkeypatch.setattr(evaluator, "load_checkpoint", lambda _config, _experiment_id: {"metadata": metadata})
    monkeypatch.setattr(evaluator, "read_experiment", read_experiment)
    monkeypatch.setattr(evaluator, "_evaluate", score)
    monkeypatch.setattr(evaluator, "write_plots", lambda *_args: None)
    assert evaluator.evaluate(config, "first", bootstrap=30) == {"patients": 291}
    assert evaluator.evaluate(config, "first", bootstrap=50) == {"patients": 291}
    with pytest.raises(ValueError, match="different final checkpoint"):
        evaluator.evaluate(config, "second")
    assert calls == [("first", 30)]


def test_vascular_summary_omits_constant_column_correlations():
    names = ["embedding_0", *VASCULAR_FEATURES]
    data = np.zeros((4, len(names)))
    data[:, 1] = [0.1, 0.3, 0.5, 0.7]
    labels = np.asarray([0, 0, 1, 1])
    result = summarize_vascular_features(data, labels, names)
    assert result["split"] == "train"
    assert [row["patients"] for row in result["by_class"]] == [2, 2]
    assert result["by_class"][0]["means"]["vessel_density"] == pytest.approx(0.2)
    assert result["correlation"]["matrix"][0][0] == pytest.approx(1.0)
    assert result["correlation"]["matrix"][0][1] is None
