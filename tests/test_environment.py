import torch
import numpy as np
import cv2

from src.models.efficientnet import resolve_device


def test_core_libraries():
    assert torch.__version__
    assert np.__version__
    assert cv2.__version__


def test_device_selection_supports_cpu():
    assert resolve_device("cpu").type == "cpu"
    assert resolve_device("auto").type in {"cpu", "mps", "cuda"}
