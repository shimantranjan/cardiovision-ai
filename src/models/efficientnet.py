"""EfficientNet-B0 architecture shared by the training and inference paths."""

import torch
from torch import nn
from torchvision.models import EfficientNet_B0_Weights, efficientnet_b0

from src.config import CLASS_NAMES as CLASS_MAPPING

ARCHITECTURE = "efficientnet_b0"


def resolve_device(requested="auto"):
    if requested == "auto":
        if torch.cuda.is_available():
            return torch.device("cuda")
        if torch.backends.mps.is_available():
            return torch.device("mps")
        return torch.device("cpu")
    if requested == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA is unavailable on this host.")
    if requested == "mps" and not torch.backends.mps.is_available():
        raise ValueError("Apple MPS is unavailable on this host.")
    if requested not in {"cpu", "mps", "cuda"}:
        raise ValueError("Device must be auto, cpu, mps or cuda.")
    return torch.device(requested)


def build_model(*, pretrained=False, freeze_backbone=False):
    weights = EfficientNet_B0_Weights.IMAGENET1K_V1 if pretrained else None
    model = efficientnet_b0(weights=weights)
    if freeze_backbone:
        model.features.requires_grad_(False)
    model.classifier[1] = nn.Linear(model.classifier[1].in_features, len(CLASS_MAPPING))
    return model


def embeddings(model, images):
    return torch.flatten(model.avgpool(model.features(images)), 1)
