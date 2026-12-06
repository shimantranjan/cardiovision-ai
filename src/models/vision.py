"""Exploratory fundus quality, vessel morphology and Grad-CAM."""

import base64
from io import BytesIO

import cv2
import numpy as np
import torch
from PIL import Image

VASCULAR_FEATURES = (
    "vessel_density",
    "vessel_pixels",
    "skeleton_pixels",
    "endpoint_count",
    "branch_point_count",
    "skeleton_density",
    "branch_point_density",
)
VESSEL_METHOD = "green_channel_clahe_adaptive_threshold_zhang_suen_v1"


def png_data_url(array):
    output = BytesIO()
    Image.fromarray(array).save(output, format="PNG")
    return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii")


def _field_of_view(rgb):
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    initial = (gray > 12).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(initial, connectivity=8)
    if count == 1:
        return np.zeros_like(initial, dtype=bool)
    largest = max(range(1, count), key=lambda i: stats[i, cv2.CC_STAT_AREA])
    contours, _ = cv2.findContours(
        (labels == largest).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    field = np.zeros_like(initial)
    cv2.drawContours(field, contours, -1, 1, cv2.FILLED)
    return field.astype(bool)


def measure_quality(image):
    rgb = np.asarray(image.convert("RGB").resize((384, 384), Image.Resampling.BILINEAR))
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    field = _field_of_view(rgb)
    interior = cv2.erode(field.astype(np.uint8), np.ones((7, 7), dtype=np.uint8)).astype(bool)
    values = gray[interior]
    brightness = float(values.mean()) if values.size else 0.0
    contrast = float(values.std()) if values.size else 0.0
    focus = float(cv2.Laplacian(gray, cv2.CV_64F)[interior].var()) if values.size else 0.0
    coverage = float(field.mean())
    warnings = []
    if min(image.size) < 224:
        warnings.append("low_resolution")
    if not 30 <= brightness <= 220:
        warnings.append("atypical_brightness")
    if contrast < 15:
        warnings.append("low_contrast")
    if focus < 15:
        warnings.append("possible_blur")
    if coverage < 0.30:
        warnings.append("limited_retinal_field")
    return {
        "width": image.width,
        "height": image.height,
        "brightness": brightness,
        "contrast": contrast,
        "laplacian_variance": focus,
        "field_coverage": coverage,
        "status": "warning" if warnings else "acceptable",
        "warnings": warnings,
        "method": "technical_heuristics_v1",
    }


def _neighbors(binary):
    padded = np.pad(binary, 1)
    return (
        padded[:-2, 1:-1],
        padded[:-2, 2:],
        padded[1:-1, 2:],
        padded[2:, 2:],
        padded[2:, 1:-1],
        padded[2:, :-2],
        padded[1:-1, :-2],
        padded[:-2, :-2],
    )


def _transitions(neighbors):
    return sum((~a & b).astype(np.uint8) for a, b in zip(neighbors, neighbors[1:] + neighbors[:1]))


def _thin(mask):
    skeleton = mask.copy()
    changed = True
    while changed:
        changed = False
        for first_step in (True, False):
            neighbors = _neighbors(skeleton)
            north, east, south, west = neighbors[::2]
            count = sum(part.astype(np.uint8) for part in neighbors)
            if first_step:
                corners = ~(north & east & south) & ~(east & south & west)
            else:
                corners = ~(north & east & west) & ~(north & south & west)
            remove = skeleton & (count >= 2) & (count <= 6) & (_transitions(neighbors) == 1) & corners
            changed |= bool(remove.any())
            skeleton[remove] = False
    return skeleton


def analyze_vessels(image, *, include_images=True, include_quality=True):
    rgb = np.asarray(image.convert("RGB").resize((512, 512), Image.Resampling.BILINEAR))
    field = cv2.erode(
        _field_of_view(rgb).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19))
    ).astype(bool)
    green = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(rgb[:, :, 1])
    enhanced = cv2.GaussianBlur(green, (3, 3), 0)
    thresholded = cv2.adaptiveThreshold(
        enhanced, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 5
    )
    thresholded[~field] = 0
    _, labels, stats, _ = cv2.connectedComponentsWithStats(thresholded, connectivity=8)
    kept = stats[:, cv2.CC_STAT_AREA] >= 30
    kept[0] = False
    mask = kept[labels]
    skeleton = _thin(mask)
    crossings = _transitions(_neighbors(skeleton))
    endpoints = int((skeleton & (crossings == 1)).sum())
    branches = int((skeleton & (crossings >= 3)).sum())
    vessel_pixels = int(mask.sum())
    skeleton_pixels = int(skeleton.sum())
    area = int(field.sum())
    denominator = max(area, 1)
    result = {
        "features": {
            "vessel_density": vessel_pixels / denominator,
            "vessel_pixels": vessel_pixels,
            "skeleton_pixels": skeleton_pixels,
            "endpoint_count": endpoints,
            "branch_point_count": branches,
            "skeleton_density": skeleton_pixels / denominator,
            "branch_point_density": branches / denominator,
        },
        "method": VESSEL_METHOD,
        "retinal_field_pixels": area,
        "limitations": "Exploratory threshold-based vessel candidates and topology at 512 × 512.",
    }
    if include_quality:
        quality = measure_quality(image)
        result["quality"] = quality
        result["extraction_status"] = "review" if quality["warnings"] or not vessel_pixels else "available"
    if include_images:
        overlay = rgb.copy()
        overlay[mask] = (0.4 * rgb[mask] + 0.6 * np.array([37, 219, 189])).astype(np.uint8)
        result["mask"] = png_data_url(mask.astype(np.uint8) * 255)
        result["overlay"] = png_data_url(overlay)
    return result


def gradcam(model, input_tensor, image, target_class):
    activations = []
    handle = model.features[-1].register_forward_hook(
        lambda _module, _inputs, output: activations.append(output)
    )
    try:
        with torch.inference_mode(False), torch.enable_grad():
            supplied = input_tensor.detach().clone().requires_grad_(True)
            score = model(supplied)[0, target_class]
            features = activations[0]
            gradients, = torch.autograd.grad(score, features)
            weights = gradients.mean(dim=(2, 3), keepdim=True)
            heat = torch.relu((weights * features).sum(dim=1))[0]
            heat = (heat / heat.max().clamp_min(1e-12)).detach().cpu().numpy()
    finally:
        handle.remove()
    view = image.convert("RGB").copy()
    view.thumbnail((512, 512))
    heat = cv2.resize(heat, view.size, interpolation=cv2.INTER_LINEAR)
    colored = cv2.cvtColor(cv2.applyColorMap((heat * 255).astype(np.uint8), cv2.COLORMAP_TURBO), cv2.COLOR_BGR2RGB)
    rgb = np.asarray(view)
    alpha = 0.55 * heat[:, :, None]
    overlay = ((1 - alpha) * rgb + alpha * colored).astype(np.uint8)
    return {
        "method": "gradcam",
        "target_class": target_class,
        "original": png_data_url(rgb),
        "heatmap": png_data_url(colored),
        "overlay": png_data_url(overlay),
        "limitations": "Gradient attribution indicates support for a model class score and does not identify a lesion or establish causality.",
    }
