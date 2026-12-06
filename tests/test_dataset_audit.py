import hashlib
import json
import stat

import pytest
from PIL import Image, PngImagePlugin
from sklearn.model_selection import train_test_split

from src.data.audit import audit_dataset, discover_metadata, write_audit_artifacts


@pytest.fixture
def local_dataset(tmp_path):
    root = tmp_path / "raw"
    dataset = root / "nested" / "Fundus data"
    dataset.mkdir(parents=True)
    records = {}
    for index in range(1, 21):
        patient_id = str(100 + index)
        label = index % 2
        record = {"gender": 1, "thickness": 0.7 + 0.4 * label, "label": label, "group": 1, "True_age": 47, "age": 0.5}
        for eye, suffix in (("left_eye", "L"), ("right_eye", "R")):
            filename = f"{patient_id}_{suffix}.png"
            record[eye] = filename
            with Image.new("RGB", (8, 8), (index, ord(suffix), 43)) as image:
                image.save(dataset / filename)
        records[patient_id] = record
    metadata = dataset / "data_info.json"
    metadata.write_text(json.dumps(records))
    return root, metadata, records


def _audit(root):
    return audit_dataset(root, expected_patients=20, expected_image_size=(8, 8))


def test_recursively_discovers_and_audits_bilateral_patients(local_dataset, tmp_path):
    root, metadata, records = local_dataset
    assert discover_metadata(root) == metadata
    assert discover_metadata(metadata.parent) == metadata
    report, manifest = _audit(root)
    assert report["passed"]
    assert report["counts"]["valid_patients"] == 20
    assert report["counts"]["valid_images"] == 40
    assert report["class_counts"] == {"0": 10, "1": 10}
    assert manifest["metadata_path"] == "nested/Fundus data/data_info.json"
    assert manifest["split_sizes"] == {"train": 16, "validation": 2, "test": 2}
    assert {p["patient_id"] for p in manifest["patients"]} == records.keys()
    assert all(row["eligible"] for row in manifest["patients"])
    assert {k: len(v) for k, v in _split_ids(manifest).items()} == manifest["split_sizes"]
    for row in manifest["patients"]:
        for eye in ("left_eye", "right_eye"):
            assert row[eye] == records[row["patient_id"]][eye]
            assert row[f"{eye}_sha256"] == hashlib.sha256((metadata.parent / row[eye]).read_bytes()).hexdigest()
        assert "thickness" not in row
    assert _audit(root) == (report, manifest)

    report_file, manifest_file = tmp_path / "audit.json", tmp_path / "manifest.json"
    write_audit_artifacts(report, manifest, report_path=report_file, manifest_path=manifest_file, dataset_root=root)
    assert hashlib.sha256(manifest_file.read_bytes()).hexdigest() == report["manifest_sha256"]
    assert stat.S_IMODE(report_file.stat().st_mode) == stat.S_IMODE(manifest_file.stat().st_mode) == 0o600


def test_reports_structural_failures_and_protects_raw_data(local_dataset, tmp_path):
    root, metadata, records = local_dataset
    original_path = metadata.parent / records["101"]["left_eye"]
    original_path.unlink()
    (metadata.parent / records["102"]["right_eye"]).write_bytes(b"not an image")
    truncated = metadata.parent / records["106"]["right_eye"]
    truncated.write_bytes(truncated.read_bytes()[:-1])
    with Image.new("RGB", (10, 10)) as unreferenced:
        unreferenced.save(metadata.parent / "extra.png")
    records["103"]["left_eye"] = records["104"]["left_eye"]
    records["105"]["label"] = True
    metadata.write_text(json.dumps(records))
    metadata_bytes = metadata.read_bytes()
    report, manifest = _audit(root)
    assert not report["passed"] and manifest is None
    assert report["counts"]["missing_images"] == 1
    assert report["counts"]["corrupt_images"] == 2
    assert report["counts"]["unreferenced_images"] == 2
    assert report["issue_counts"]["incorrect_eye_pair"] == 1
    assert report["issue_counts"]["duplicate_image_reference"] == 1
    assert report["issue_counts"]["invalid_class_label"] == 1
    with pytest.raises(ValueError, match="outside the raw dataset"):
        write_audit_artifacts(report, manifest, report_path=metadata, manifest_path=tmp_path / "split.json", dataset_root=root)
    assert metadata.read_bytes() == metadata_bytes


def test_rejects_duplicate_json_patient_keys(local_dataset):
    root, metadata, records = local_dataset
    valid = json.dumps(records)
    duplicate = json.dumps({"101": records["101"]})
    metadata.write_text(valid[:-1] + ", " + duplicate[1:])
    report, manifest = _audit(root)
    assert manifest is None
    assert report["issue_counts"]["duplicate_patient_id"] == 1


def test_quarantines_identical_pixels_and_keeps_duplicates_in_training(local_dataset):
    root, metadata, records = local_dataset
    original_train, held_out = train_test_split(
        list(records), test_size=4, stratify=[record["label"] for record in records.values()], random_state=42,
    )
    held_out_patient = held_out[0]
    same_label_train = next(patient for patient in original_train if records[patient]["label"] == records[held_out_patient]["label"])
    mixed_pair = [next(patient for patient in original_train if patient != same_label_train and records[patient]["label"] == label) for label in (0, 1)]

    for source, target, reencode in ((same_label_train, held_out_patient, True), (*mixed_pair, False)):
        for eye in ("left_eye", "right_eye"):
            source_path = metadata.parent / records[source][eye]
            target_path = metadata.parent / records[target][eye]
            if reencode:
                annotation = PngImagePlugin.PngInfo()
                annotation.add_text("marker", "identical decoded pixels")
                with Image.open(source_path) as image:
                    image.save(target_path, pnginfo=annotation)
            else:
                target_path.write_bytes(source_path.read_bytes())

    report, manifest = _audit(root)
    assert report["passed"]
    assert report["counts"]["duplicate_byte_groups"] == 2
    assert report["counts"]["duplicate_pixel_groups"] == 4
    assert report["counts"]["quarantined_patients"] == 3
    assert report["duplicate_disposition"]["reassigned_patients"] == 2
    assert report["duplicate_disposition"]["quarantined_by_reason"] == {
        "duplicate_with_conflicting_labels": 2, "redundant_duplicate_images": 1,
    }
    assert report["split_summary"]["train"]["eligible_patients"] == 13
    assert report["split_summary"]["train"]["class_counts"] == {"0": 8, "1": 8}
    assert {held_out_patient, same_label_train, *mixed_pair} <= _split_ids(manifest)["train"]
    assert _audit(root) == (report, manifest)


def _split_ids(manifest):
    return {
        split: {patient["patient_id"] for patient in manifest["patients"] if patient["split"] == split}
        for split in manifest["split_sizes"]
    }
