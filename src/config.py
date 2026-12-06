"""Configuration shared by the dataset, research commands, and application."""

import os
from dataclasses import dataclass, field, fields
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "configs/baseline.yaml"
CLASS_NAMES = {0: "Normal", 1: "Abnormal"}
SPLITS = ("train", "validation", "test")


@dataclass(frozen=True)
class Config:
    dataset_root: Path = (
        PROJECT_ROOT / "data/raw/china_fundus_cimt/Fundus_CIMT_2903 Dataset"
    )
    audit_report: Path = PROJECT_ROOT / "data/processed/china_fundus_cimt/audit.json"
    manifest_path: Path = PROJECT_ROOT / "data/processed/china_fundus_cimt/manifest.json"
    model_dir: Path = PROJECT_ROOT / "models"
    experiments_dir: Path = PROJECT_ROOT / "experiments"
    expected_patients: int = 2903
    source_image_size: tuple[int, int] = (512, 512)
    split_sizes: dict[str, int] = field(
        default_factory=lambda: {"train": 2322, "validation": 290, "test": 291}
    )
    seed: int = 42
    split_seed: int = 42
    image_size: int = 224
    mean: tuple[float, float, float] = (0.485, 0.456, 0.406)
    std: tuple[float, float, float] = (0.229, 0.224, 0.225)
    batch_size: int = 32
    workers: int = 0
    epochs: int = 10
    learning_rate: float = 0.0001
    weight_decay: float = 0.0001
    patience: int = 3
    device: str = "auto"
    pretrained: bool = True
    model: str = "efficientnet_b0"
    num_classes: int = 2
    monitor: str = "roc_auc"

    def __post_init__(self):
        if (
            set(self.split_sizes) != set(SPLITS)
            or any(type(size) is not int or size <= 0 for size in self.split_sizes.values())
            or sum(self.split_sizes.values()) != self.expected_patients
        ):
            raise ValueError("Split sizes must be positive and sum to expected_patients")
        if (
            len(self.source_image_size) != 2
            or min(self.source_image_size) < 1
            or self.image_size < 32
            or len(self.mean) != 3
            or len(self.std) != 3
            or min(self.std) <= 0
        ):
            raise ValueError("Invalid image dimensions or RGB normalization")
        if self.device not in {"auto", "cpu", "mps", "cuda"}:
            raise ValueError("Device must be auto, cpu, mps, or cuda")
        if self.workers < 0 or min(self.batch_size, self.epochs, self.patience) < 1:
            raise ValueError("Invalid worker, batch, epoch, or patience setting")
        if self.learning_rate <= 0 or self.weight_decay < 0:
            raise ValueError("Invalid learning rate or weight decay")


def load_config(path: str | Path | None = None) -> Config:
    config_path = Path(path or os.environ.get("CARDIOVISION_CONFIG") or DEFAULT_CONFIG)
    with config_path.open(encoding="utf-8") as source:
        values = yaml.safe_load(source) or {}
    if not isinstance(values, dict):
        raise ValueError("Configuration must be a YAML mapping")
    unknown = values.keys() - {item.name for item in fields(Config)}
    if unknown:
        raise ValueError(f"Unknown configuration keys: {', '.join(sorted(unknown))}")
    for name in ("dataset_root", "audit_report", "manifest_path", "model_dir", "experiments_dir"):
        value = os.environ.get(f"CARDIOVISION_{name.upper()}") or values.get(name)
        if value is not None:
            values[name] = (PROJECT_ROOT / Path(value).expanduser()).resolve()
    for name in ("source_image_size", "mean", "std"):
        if name in values:
            values[name] = tuple(values[name])
    return Config(**values)
