"""Audit raw China-Fundus-CIMT metadata and images without modifying them."""

import hashlib
import io
import json
import math
import os
import re
import struct
import tempfile
from collections import Counter, defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from PIL import Image

from src.config import CLASS_NAMES

from .manifest import SPLIT_STRATEGY, make_split

SCHEMA_VERSION = 1
CLASS_MAPPING = {str(label): name for label, name in CLASS_NAMES.items()}
EYE_SUFFIXES = {"left_eye": "L", "right_eye": "R"}
INTEGER_FIELDS = ("gender", "group", "True_age")
NUMERIC_FIELDS = ("age", "thickness")
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".avif"}
PNG_END_CHUNK = bytes.fromhex("0000000049454e44ae426082")


class _UnexpectedImage(ValueError):
    """An image that opens but violates the configured source format."""


def discover_metadata(root: Path) -> Path:
    """Find the unique metadata file under the configured dataset root."""
    matches = sorted(path for path in root.rglob("data_info.json") if path.is_file() or path.is_symlink())
    if not matches:
        raise FileNotFoundError("No data_info.json was found in the configured dataset directory.")
    if len(matches) != 1:
        raise ValueError(f"The configured dataset directory contains {len(matches)} data_info.json files.")
    if matches[0].is_symlink():
        raise ValueError("The dataset metadata must be a regular file within the configured directory.")
    return matches[0]


def audit_dataset(
    root: Path,
    *,
    expected_patients: int = 2903,
    expected_image_size: tuple[int, int] = (512, 512),
    seed: int = 42,
    split_sizes: Mapping[str, int] | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Audit one file at a time and only produce a manifest after validation."""
    root = Path(root).resolve()
    report = {
        "schema_version": SCHEMA_VERSION,
        "passed": False,
        "metadata_path": None,
        "metadata_sha256": None,
        "dataset_sha256": None,
        "manifest_sha256": None,
        "class_mapping": CLASS_MAPPING.copy(),
        "counts": {},
        "issues": [],
        "split_summary": {},
    }
    issues = report["issues"]

    def issue(code: str, *, severity: str = "error", **details: Any) -> None:
        issues.append({"code": code, "severity": severity, **details})

    metadata_path = None
    metadata = {}
    try:
        metadata_path = discover_metadata(root)
        report["metadata_path"] = metadata_path.relative_to(root).as_posix()
        raw_metadata = metadata_path.read_bytes()
        report["metadata_sha256"] = hashlib.sha256(raw_metadata).hexdigest()
        metadata = _parse_metadata(raw_metadata, issue)
    except (OSError, ValueError) as error:
        issue("invalid_metadata", detail=str(error))

    if len(metadata) != expected_patients:
        issue("unexpected_patient_count", expected=expected_patients, found=len(metadata))

    patient_records = {}
    referenced = defaultdict(list)
    class_counts = Counter()
    thickness_bounds = {}
    schemas = Counter()
    for patient_id, record in metadata.items():
        if not re.fullmatch(r"[0-9]+", patient_id):
            issue("invalid_patient_id", patient_id=patient_id)
            continue
        if not isinstance(record, dict):
            issue("invalid_patient_record", patient_id=patient_id)
            continue

        schemas[tuple(sorted(record))] += 1
        issue_count = len(issues)
        label = record.get("label")
        if type(label) is not int or label not in (0, 1):
            issue("invalid_class_label", patient_id=patient_id)
        else:
            class_counts[label] += 1

        for field in INTEGER_FIELDS:
            if type(record.get(field)) is not int:
                issue("invalid_record_field", patient_id=patient_id, field=field)
        for field in NUMERIC_FIELDS:
            value = record.get(field)
            if not _is_finite_number(value):
                issue("invalid_record_field", patient_id=patient_id, field=field)
        if type(label) is int and label in (0, 1) and _is_finite_number(record.get("thickness")):
            thickness = record["thickness"]
            lower, upper = thickness_bounds.get(label, (thickness, thickness))
            thickness_bounds[label] = (min(lower, thickness), max(upper, thickness))

        eyes = {}
        for eye, suffix in EYE_SUFFIXES.items():
            filename = record.get(eye)
            if not isinstance(filename, str) or not re.fullmatch(r"[0-9]+_[LR]\.png", filename):
                issue("invalid_image_filename", patient_id=patient_id, eye=eye)
                continue
            relative_path = (metadata_path.parent / filename).relative_to(root).as_posix()
            referenced[relative_path].append((patient_id, eye))
            if filename != f"{patient_id}_{suffix}.png":
                issue("incorrect_eye_pair", patient_id=patient_id, eye=eye, filename=filename)
            eyes[eye] = relative_path
        if len(issues) == issue_count:
            patient_records[patient_id] = {"label": label, **eyes}

    if class_counts.keys() != {0, 1}:
        issue("class_labels_missing", observed=sorted(class_counts))
    report["class_counts"] = {label: class_counts[int(label)] for label in CLASS_MAPPING}
    report["metadata_schemas"] = [
        {"fields": list(fields), "records": count} for fields, count in sorted(schemas.items())
    ]
    report["label_thickness_ranges"] = {
        str(label): {"min": bounds[0], "max": bounds[1]}
        for label, bounds in sorted(thickness_bounds.items())
    }

    image_paths = {
        path.relative_to(root).as_posix(): path
        for path in root.rglob("*")
        if path.suffix.lower() in IMAGE_EXTENSIONS and (path.is_file() or path.is_symlink())
    }
    missing = sorted(referenced.keys() - image_paths.keys())
    unreferenced = sorted(image_paths.keys() - referenced.keys())
    for relative_path in missing:
        issue("missing_image", path=relative_path, references=referenced[relative_path])
    for relative_path in unreferenced:
        issue("unreferenced_image", path=relative_path)
    for relative_path, owners in sorted(referenced.items()):
        if len(owners) > 1:
            issue("duplicate_image_reference", path=relative_path, references=owners)

    image_sizes = Counter()
    image_modes = Counter()
    hashes = {}
    valid_hashes = {}
    byte_groups = defaultdict(list)
    pixel_groups = defaultdict(list)
    for relative_path, path in sorted(image_paths.items()):
        if path.is_symlink():
            issue("invalid_image", path=relative_path, detail="Image is a symbolic link.")
            continue
        try:
            raw = path.read_bytes()
            image_hash = hashlib.sha256(raw).hexdigest()
            hashes[relative_path] = image_hash
            byte_groups[image_hash].append(relative_path)
            size, mode, pixel_hash = _validate_image(raw, expected_image_size)
        except _UnexpectedImage as error:
            issue("invalid_image", path=relative_path, detail=str(error))
            continue
        except (OSError, ValueError, SyntaxError, EOFError, struct.error, Image.DecompressionBombError) as error:
            issue("corrupt_image", path=relative_path, detail=type(error).__name__)
            continue
        image_sizes[f"{size[0]}x{size[1]}"] += 1
        image_modes[mode] += 1
        valid_hashes[relative_path] = image_hash
        pixel_groups[pixel_hash].append(relative_path)

    duplicate_bytes = [paths for paths in byte_groups.values() if len(paths) > 1]
    duplicate_pixels = [paths for paths in pixel_groups.values() if len(paths) > 1]
    for paths in duplicate_bytes:
        issue("duplicate_image_bytes", severity="warning", paths=paths)
    for paths in duplicate_pixels:
        issue("duplicate_image_pixels", severity="warning", paths=paths)
    report["image_sizes"] = dict(image_sizes)
    report["image_modes"] = dict(image_modes)
    if report["metadata_sha256"] is not None:
        report["dataset_sha256"] = hashlib.sha256(
            _json_bytes({"metadata_sha256": report["metadata_sha256"], "images": hashes})
        ).hexdigest()

    patients = _manifest_patients(patient_records, valid_hashes)
    manifest = None
    quarantined = []
    duplicate_members = [
        [owner for path in group for owner in referenced.get(path, ())]
        for group in duplicate_pixels
    ]
    affected_patients = {patient_id for group in duplicate_members for patient_id, _ in group}
    moves = 0
    if not any(item["severity"] == "error" for item in issues):
        try:
            rows, summary, moves = make_split(patients, duplicate_members, seed=seed, split_sizes=split_sizes)
            quarantined = [row for row in rows if not row["eligible"]]
            for row in quarantined:
                issue(row["exclusion_reason"], severity="warning", patient_id=row["patient_id"], split=row["split"])
            manifest = {
                "schema_version": SCHEMA_VERSION,
                "metadata_path": report["metadata_path"],
                "metadata_sha256": report["metadata_sha256"],
                "dataset_sha256": report["dataset_sha256"],
                "seed": seed,
                "split_sizes": {split: part["patients"] for split, part in summary.items()},
                "split_strategy": SPLIT_STRATEGY,
                "patients": rows,
            }
            report["split_summary"] = summary
            report["manifest_sha256"] = hashlib.sha256(_json_bytes(manifest)).hexdigest()
            report["passed"] = True
        except ValueError as error:
            issue("invalid_patient_split", detail=str(error))

    issue_counts = Counter(item["code"] for item in issues)
    report["counts"] = {
        "expected_patients": expected_patients,
        "expected_images": expected_patients * len(EYE_SUFFIXES),
        "patient_records": len(metadata),
        "valid_patients": len(patients),
        "metadata_expected_images": len(metadata) * len(EYE_SUFFIXES),
        "referenced_images": len(referenced),
        "discovered_images": len(image_paths),
        "valid_images": len(valid_hashes.keys() & referenced.keys()),
        "missing_images": len(missing),
        "unreferenced_images": len(unreferenced),
        "corrupt_images": issue_counts["corrupt_image"],
        "invalid_images": issue_counts["invalid_image"],
        "duplicate_byte_groups": len(duplicate_bytes),
        "duplicate_pixel_groups": len(duplicate_pixels),
        "quarantined_patients": len(quarantined),
    }
    report["duplicate_disposition"] = {
        "strategy": SPLIT_STRATEGY,
        "affected_patients": len(affected_patients),
        "quarantined_by_reason": dict(Counter(row["exclusion_reason"] for row in quarantined)),
        "reassigned_patients": moves,
    }
    report["issue_counts"] = dict(issue_counts)
    report["blocking_issue_count"] = sum(item["severity"] == "error" for item in issues)
    report["warning_count"] = len(issues) - report["blocking_issue_count"]
    return report, manifest


def _parse_metadata(raw: bytes, issue) -> dict[str, Any]:
    repeated_keys = []

    def check_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        values = {}
        duplicates = []
        for key, value in pairs:
            if key in values:
                duplicates.append(key)
            else:
                values[key] = value
        repeated_keys.append(duplicates)
        return values

    metadata = json.loads(raw, object_pairs_hook=check_keys)
    if not isinstance(metadata, dict):
        raise ValueError("Dataset metadata must be an object keyed by patient ID.")
    for patient_id in repeated_keys.pop():
        issue("duplicate_patient_id", patient_id=patient_id)
    for duplicates in repeated_keys:
        for key in duplicates:
            issue("duplicate_metadata_key", key=key)
    return metadata


def _is_finite_number(value: Any) -> bool:
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _validate_image(raw: bytes, expected_size: tuple[int, int]) -> tuple[tuple[int, int], str, str]:
    with Image.open(io.BytesIO(raw)) as image:
        if image.format != "PNG":
            raise _UnexpectedImage("Expected a PNG image.")
        if image.size != expected_size:
            raise _UnexpectedImage(f"Expected dimensions {expected_size}, found {image.size}.")
        if getattr(image, "n_frames", 1) != 1:
            raise _UnexpectedImage("Expected a single-frame image.")
        # Pillow's verifier stops at the IEND chunk without reading its CRC.
        if not raw.endswith(PNG_END_CHUNK):
            raise SyntaxError("The PNG has a missing or invalid final chunk.")
        image.verify()
    with Image.open(io.BytesIO(raw)) as image:
        image.load()
        with image.convert("RGB") as rgb:
            pixel_hash = hashlib.sha256(rgb.tobytes()).hexdigest()
        return image.size, image.mode, pixel_hash


def _manifest_patients(
    patient_records: dict[str, dict[str, Any]], valid_hashes: dict[str, str]
) -> list[dict[str, Any]]:
    patients = []
    for patient_id, record in patient_records.items():
        if all(record[eye] in valid_hashes for eye in EYE_SUFFIXES):
            row = {"patient_id": patient_id, "label": record["label"]}
            for eye in EYE_SUFFIXES:
                row[eye] = Path(record[eye]).name
                row[f"{eye}_sha256"] = valid_hashes[record[eye]]
            patients.append(row)
    return patients


def _json_bytes(document: dict[str, Any]) -> bytes:
    return (json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def write_audit_artifacts(
    report: dict[str, Any],
    manifest: dict[str, Any] | None,
    *,
    report_path: Path,
    manifest_path: Path,
    dataset_root: Path,
) -> None:
    """Publish private artifacts outside raw data; the report binds the manifest digest."""
    dataset_root = Path(dataset_root).resolve()
    report_path, manifest_path = Path(report_path), Path(manifest_path)
    resolved = [path.resolve() for path in (report_path, manifest_path)]
    if resolved[0] == resolved[1] or any(path.is_relative_to(dataset_root) for path in resolved):
        raise ValueError("The audit and manifest need distinct destinations outside the raw dataset.")
    if any(path.is_symlink() for path in (report_path, manifest_path)):
        raise ValueError("Audit artifact destinations must not be symbolic links.")
    if report["passed"] != (manifest is not None):
        raise ValueError("The manifest must match the audit status.")
    if manifest is not None:
        data = _json_bytes(manifest)
        if hashlib.sha256(data).hexdigest() != report["manifest_sha256"]:
            raise ValueError("The manifest content differs from the audited manifest.")
        _atomic_write(manifest_path, data)
    _atomic_write(report_path, _json_bytes(report))


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_path = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
    finally:
        Path(temporary_path).unlink(missing_ok=True)
