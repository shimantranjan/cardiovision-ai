"""Reproduce the notebook split and keep repeated images out of held-out data."""

from collections import Counter, defaultdict
from collections.abc import Mapping
from typing import Any

from sklearn.model_selection import train_test_split

from src.config import SPLITS

SPLIT_STRATEGY = "notebook_seeded_stratification_with_training_duplicate_quarantine_v1"


def make_split(
    patients: list[dict[str, Any]],
    duplicate_groups: list[list[tuple[str, str]]],
    *,
    seed: int,
    split_sizes: Mapping[str, int] | None,
) -> tuple[list[dict[str, Any]], dict[str, Any], int]:
    """Allocate every patient and mark unresolved/redundant images ineligible."""
    total = len(patients)
    if split_sizes is None:
        held_out = (total + 4) // 5
        validation_size = held_out // 2
        split_sizes = dict(zip(SPLITS, (total - held_out, validation_size, held_out - validation_size)))
    if (
        set(split_sizes) != set(SPLITS)
        or any(type(size) is not int or size < 1 for size in split_sizes.values())
        or sum(split_sizes.values()) != total
    ):
        raise ValueError("Split sizes must allocate every patient to train, validation, or test.")

    # The notebooks stratified the metadata in JSON insertion order, first an
    # 80/20 split and then a 50/50 split of the held-out patients.
    labels = {patient["patient_id"]: patient["label"] for patient in patients}
    train, held_out_ids = train_test_split(
        list(labels),
        test_size=split_sizes["validation"] + split_sizes["test"],
        stratify=list(labels.values()),
        random_state=seed,
    )
    validation, test = train_test_split(
        held_out_ids,
        test_size=split_sizes["test"],
        stratify=[labels[patient_id] for patient_id in held_out_ids],
        random_state=seed,
    )
    assignments = {
        patient_id: split
        for split, members in zip(SPLITS, (train, validation, test))
        for patient_id in members
    }
    affected, exclusions = _screen_duplicates(duplicate_groups, labels)
    donors = defaultdict(list)
    for patient_id in sorted(train, reverse=True):
        if patient_id not in affected:
            donors[labels[patient_id]].append(patient_id)

    moves = 0
    for patient_id in sorted(affected):
        previous_split = assignments[patient_id]
        if previous_split != "train":
            available = donors[labels[patient_id]]
            if not available:
                raise ValueError("Too few unique training patients to retain stratification around duplicate images.")
            assignments[available.pop()] = previous_split
            assignments[patient_id] = "train"
            moves += 2

    rows = []
    for patient in patients:
        patient_id = patient["patient_id"]
        row = {**patient, "split": assignments[patient_id], "eligible": patient_id not in exclusions}
        if patient_id in exclusions:
            row["exclusion_reason"] = exclusions[patient_id]
        rows.append(row)

    summary = {}
    for split in SPLITS:
        allocated = Counter(row["label"] for row in rows if row["split"] == split)
        eligible = Counter(row["label"] for row in rows if row["split"] == split and row["eligible"])
        if not eligible[0] or not eligible[1]:
            raise ValueError(f"The {split} partition needs eligible patients from both classes.")
        summary[split] = {
            "patients": sum(allocated.values()),
            "class_counts": {str(label): allocated[label] for label in (0, 1)},
            "eligible_patients": sum(eligible.values()),
            "eligible_class_counts": {str(label): eligible[label] for label in (0, 1)},
        }
    return rows, summary, moves


def _screen_duplicates(
    groups: list[list[tuple[str, str]]], labels: dict[str, int]
) -> tuple[set[str], dict[str, str]]:
    image_groups = defaultdict(Counter)
    patients_by_group = []
    for index, group in enumerate(groups):
        patients_by_group.append({patient_id for patient_id, _ in group})
        for patient_id, _ in group:
            image_groups[patient_id][index] += 1

    unvisited = set(image_groups)
    exclusions = {}
    for patient_id in sorted(image_groups):
        if patient_id not in unvisited:
            continue
        pending = {patient_id}
        component = set()
        while pending:
            connected = pending.pop()
            component.add(connected)
            unvisited.remove(connected)
            for index in image_groups[connected]:
                pending.update(patients_by_group[index] & unvisited)

        if len({labels[member] for member in component}) > 1:
            exclusions.update(dict.fromkeys(component, "duplicate_with_conflicting_labels"))
            continue

        retained_groups = set()
        for member in sorted(component):
            group_counts = image_groups[member]
            if max(group_counts.values()) > 1:
                exclusions[member] = "identical_left_and_right_images"
            elif retained_groups.intersection(group_counts):
                exclusions[member] = "redundant_duplicate_images"
            else:
                retained_groups.update(group_counts)
    return set(image_groups), exclusions
