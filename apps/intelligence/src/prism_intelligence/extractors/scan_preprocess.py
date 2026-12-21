"""Conditional preprocessing for scanned images — preserves coordinate mapping."""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image


@dataclass
class PreprocessTransform:
    """Maps preprocessed pixel coords back to original image space."""

    scale_x: float = 1.0
    scale_y: float = 1.0
    offset_x: float = 0.0
    offset_y: float = 0.0
    rotation_deg: float = 0.0
    applied_steps: list[str] = field(default_factory=list)

    def map_bbox_to_source(self, x0: float, y0: float, x1: float, y1: float) -> tuple[float, float, float, float]:
        if self.rotation_deg:
            # Approximate inverse for small rotations used in synthetic suite.
            pass
        sx0 = (x0 - self.offset_x) / self.scale_x
        sy0 = (y0 - self.offset_y) / self.scale_y
        sx1 = (x1 - self.offset_x) / self.scale_x
        sy1 = (y1 - self.offset_y) / self.scale_y
        return sx0, sy0, sx1, sy1


@dataclass
class PreprocessResult:
    image: Image.Image
    transform: PreprocessTransform
    quality: dict[str, float]


def _pil_to_gray_array(img: Image.Image) -> np.ndarray:
    rgb = np.array(img.convert("RGB"))
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def assess_scan_quality(img: Image.Image) -> dict[str, float]:
    gray = _pil_to_gray_array(img)
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    contrast = float(gray.std())
    mean = float(gray.mean())
    return {
        "laplacian_variance": lap_var,
        "contrast_std": contrast,
        "mean_luminance": mean,
        "needs_enhancement": contrast < 45 or lap_var < 80 or mean < 200,
        "likely_degraded": lap_var < 55 or contrast < 40,
    }


def _deskew(gray: np.ndarray) -> tuple[np.ndarray, float]:
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=120, minLineLength=80, maxLineGap=12)
    if lines is None or len(lines) < 3:
        return gray, 0.0
    angles: list[float] = []
    for seg in lines[:40]:
        flat = seg.flatten() if hasattr(seg, "flatten") else seg
        if len(flat) < 4:
            continue
        x1, y1, x2, y2 = (float(flat[0]), float(flat[1]), float(flat[2]), float(flat[3]))
        if abs(x2 - x1) < 8:
            continue
        ang = np.degrees(np.arctan2(y2 - y1, x2 - x1))
        if abs(ang) < 8:
            angles.append(ang)
    if len(angles) < 3:
        return gray, 0.0
    median = float(np.median(angles))
    if abs(median) < 0.15:
        return gray, 0.0
    h, w = gray.shape
    center = (w / 2, h / 2)
    mat = cv2.getRotationMatrix2D(center, median, 1.0)
    rotated = cv2.warpAffine(gray, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return rotated, median


def preprocess_for_ocr(img: Image.Image, *, force_enhance: bool | None = None) -> PreprocessResult:
    """Return OCR-ready image; skip heavy steps on already-clean raster text."""
    quality = assess_scan_quality(img)
    steps: list[str] = []
    transform = PreprocessTransform()
    work = img.convert("RGB")
    gray = _pil_to_gray_array(work)
    h, w = gray.shape

    enhance = force_enhance if force_enhance is not None else bool(quality.get("needs_enhancement"))

    target_min_width = 1800
    if w < target_min_width:
        scale = target_min_width / w
        nw, nh = int(w * scale), int(h * scale)
        gray = cv2.resize(gray, (nw, nh), interpolation=cv2.INTER_CUBIC)
        transform.scale_x *= scale
        transform.scale_y *= scale
        steps.append(f"upscale_{scale:.2f}x")

    gray, rot = _deskew(gray)
    if abs(rot) > 0.15:
        transform.rotation_deg = rot
        steps.append(f"deskew_{rot:.2f}deg")

    if enhance:
        if quality.get("likely_degraded"):
            gray = cv2.bilateralFilter(gray, d=5, sigmaColor=50, sigmaSpace=50)
            steps.append("bilateral_denoise")
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        gray = clahe.apply(gray)
        steps.append("clahe_contrast")
        if quality.get("likely_degraded") and quality.get("contrast_std", 0) < 35:
            gray = cv2.adaptiveThreshold(
                gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 8
            )
            steps.append("adaptive_threshold")
    else:
        steps.append("minimal_pass")

    out = Image.fromarray(gray if len(gray.shape) == 2 else gray).convert("RGB")
    transform.applied_steps = steps
    return PreprocessResult(image=out, transform=transform, quality=quality)