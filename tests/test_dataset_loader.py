import json
from dataclasses import replace

import pytest
import yaml
from PIL import Image

from src.config import load_config
from src.data.audit import audit_dataset, write_audit_artifacts
from src.data.dataset import DatasetNotReady, FundusDataset, load_audited_manifest, make_loader, read_audited_metadata


@pytest.fixture
def audited_dataset(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    dataset_path = raw / "Fundus data"
    dataset_path.mkdir(parents=True)
    records = {}
    for index in range(1, 13):
        patient_id = str(100 + index)
        label = index % 2
        record = {"label": label, "gender": 0, "group": 1, "True_age": 50, "age": 0.5, "thickness": 0.7 + 0.4 * label}
        for eye, suffix in (("left_eye", "L"), ("right_eye", "R")):
            filename = f"{patient_id}_{suffix}.png"
            record[eye] = filename
            with Image.new("RGB", (16, 16), (index, ord(suffix), 57)) as image:
                image.save(dataset_path / filename)
        records[patient_id] = record
    for eye in ("left_eye", "right_eye"):
        (dataset_path / records["104"][eye]).write_bytes((dataset_path / records["102"][eye]).read_bytes())
    metadata = dataset_path / "data_info.json"
    metadata.write_text(json.dumps(records))

    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump({
        "dataset_root": str(tmp_path / "overridden"),
        "audit_report": str(tmp_path / "processed" / "audit.json"),
        "manifest_path": str(tmp_path / "processed" / "manifest.json"),
        "expected_patients": 12,
        "source_image_size": [16, 16],
        "image_size": 64,
        "split_sizes": {"train": 8, "validation": 2, "test": 2},
    }))
    monkeypatch.setenv("CARDIOVISION_CONFIG", str(config_path))
    monkeypatch.setenv("CARDIOVISION_DATASET_ROOT", str(raw))
    config = load_config()
    assert config.dataset_root == raw.resolve()
    report, manifest = audit_dataset(
        config.dataset_root,
        expected_patients=config.expected_patients,
        expected_image_size=config.source_image_size,
        seed=config.split_seed,
        split_sizes=config.split_sizes,
    )
    assert report["passed"]
    write_audit_artifacts(
        report, manifest, report_path=config.audit_report,
        manifest_path=config.manifest_path, dataset_root=config.dataset_root,
    )
    return config, metadata


def test_loader_keeps_eligible_eye_pairs_in_their_split_and_batches_images(audited_dataset):
    config, _ = audited_dataset
    manifest = load_audited_manifest(config)
    eligible = {
        split: {row["patient_id"] for row in manifest["patients"] if row["split"] == split and row["eligible"]}
        for split in config.split_sizes
    }
    assert {split: len(ids) for split, ids in eligible.items()} == {"train": 7, "validation": 2, "test": 2}
    assert "102" in eligible["train"] and all("104" not in ids for ids in eligible.values())
    assert len(set.union(*eligible.values())) == sum(len(ids) for ids in eligible.values())

    for split, patients in eligible.items():
        loader = make_loader(config, split, eye_mode="bilateral", batch_size=4)
        samples = []
        for batch in loader:
            assert tuple(batch["image"].shape[1:]) == (3, 64, 64)
            assert 0 < batch["image"].shape[0] <= 4
            samples.extend(zip(batch["patient_id"], batch["eye"]))
        assert len(samples) == 2 * len(patients)
        assert set(samples) == {(patient_id, eye) for patient_id in patients for eye in ("left", "right")}
    right_only = FundusDataset(config, "train", eye_mode="right")
    assert len(right_only) == len(eligible["train"]) and right_only[0]["eye"] == "right"


def test_loader_rejects_stale_metadata(audited_dataset):
    config, metadata = audited_dataset
    manifest = load_audited_manifest(config)
    assert len(read_audited_metadata(config, manifest)) == config.expected_patients
    metadata.write_bytes(metadata.read_bytes() + b"\n")
    with pytest.raises(DatasetNotReady, match="no matching successful audit"):
        FundusDataset(config, "train")
    with pytest.raises(DatasetNotReady, match="Audited metadata changed"):
        read_audited_metadata(config, manifest)


def test_loader_rejects_changed_audit_options(audited_dataset):
    config, _ = audited_dataset
    for changes in ({"source_image_size": (32, 32)}, {"split_seed": config.split_seed + 1}):
        with pytest.raises(DatasetNotReady, match="no matching successful audit"):
            load_audited_manifest(replace(config, **changes))


def test_loader_rejects_changed_manifest(audited_dataset):
    config, _ = audited_dataset
    config.manifest_path.write_bytes(config.manifest_path.read_bytes() + b"\n")
    with pytest.raises(DatasetNotReady, match="no matching successful audit"):
        load_audited_manifest(config)


def test_loader_rejects_a_changed_raw_image_on_access(audited_dataset):
    config, metadata = audited_dataset
    dataset = FundusDataset(config, "train", eye_mode="right")
    sample = dataset[0]
    image_path = metadata.parent / f"{sample['patient_id']}_R.png"
    with Image.new("RGB", (16, 16), (250, 250, 250)) as changed:
        changed.save(image_path)
    with pytest.raises(DatasetNotReady, match="audited image changed"):
        dataset[0]
