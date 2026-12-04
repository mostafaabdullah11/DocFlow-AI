
"""Image preprocessing before OCR in DocFlow AI.

Preprocessing is a sequence of named steps. The default sequence was chosen by
measurement on the evaluation fixtures (compare_preprocessing.py in the
evaluation folder, results in docs/ai/evaluation.md); more preprocessing is not automatically
better, so every step is optional and measured on its own.

The input image is never modified; each step returns a new array.

Steps
-----
grayscale        RGB -> 8-bit gray (always first)
upscale          2x when the longest side is under 1200 px (tiny images)
upscale_300dpi   enlarge so an A4-proportioned page is at least ~300 dpi
                 (2400 px wide), at most 3x
gaussian_blur    3x3 Gaussian blur (smooths sensor noise; softens strokes)
median_blur      3x3 median blur (removes salt-and-pepper specks)
clahe            local contrast equalization (uneven lighting)
deskew           level a tilted scan (projection-profile estimate); only a tilt
                 of 1.8-6 degrees is corrected, other pages are returned unchanged
otsu             global Otsu binarization
adaptive         adaptive Gaussian binarization (uneven background)

Select a named variant with DOCFLOW_OCR_PREPROCESSING (see VARIANTS); the
default is DEFAULT_VARIANT.
"""

from __future__ import annotations

import os

import cv2
import numpy as np
from PIL import Image


def _upscale(gray: np.ndarray) -> np.ndarray:
    if max(gray.shape[:2]) < 1200:
        return cv2.resize(gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
    return gray


def _upscale_300dpi(gray: np.ndarray) -> np.ndarray:
    width = gray.shape[1]
    factor = min(3.0, 2400 / width) if width else 1.0
    if factor <= 1.05:
        return gray
    return cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)


def _gaussian_blur(gray: np.ndarray) -> np.ndarray:
    return cv2.GaussianBlur(gray, (3, 3), 0)


def _median_blur(gray: np.ndarray) -> np.ndarray:
    return cv2.medianBlur(gray, 3)


def _clahe(gray: np.ndarray) -> np.ndarray:
    return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)


# Deskew range (degrees). Measured (docs/ai/evaluation.md, "Skew"): Tesseract
# reads pages tilted up to ~1.5 degrees well, and re-rotating a noisy scan
# that little costs more than it gains (5/9 fully correct OCR fixtures at a
# 1.0 threshold against 7/9 without deskew). From 2 degrees on, Tesseract
# starts misreading ('invoice' for 'Invoice', '18/1 0/2026'): Tesseract 5.5.0
# at 2 degrees, 5.5.3 at 3. Pages tilted more than MAX_SKEW are left alone:
# that is a rotated page, not a skewed one.
MIN_SKEW = 1.8
MAX_SKEW = 6.0
_DESKEW_WIDTH = 800


def _row_sharpness(ink: np.ndarray, angle: float) -> float:
    """How crisp the horizontal ink profile is after rotating by `angle`.

    Text lines that are level give tall, narrow peaks in the row sums, so
    the energy of the row-to-row differences is highest at the right angle.
    """

    height, width = ink.shape
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    rotated = cv2.warpAffine(ink, matrix, (width, height), flags=cv2.INTER_NEAREST,
                             borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    rows = rotated.sum(axis=1, dtype=np.float64)
    return float(np.square(np.diff(rows)).sum())


def estimate_skew(gray: np.ndarray) -> float:
    """Text skew in degrees (projection-profile search), 0.0 when unsure.

    Coarse search over +-MAX_SKEW in 0.5 degree steps, then 0.1 degree
    refinement. Works on a reduced copy, so it costs a few milliseconds.
    """

    height, width = gray.shape[:2]
    scale = min(1.0, _DESKEW_WIDTH / width) if width else 1.0
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)         if scale < 1.0 else gray
    _, ink = cv2.threshold(small, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    # Too little ink (blank page) or too much (photo, dark scan): no estimate.
    if not 0.002 <= ink.mean() <= 0.4:
        return 0.0

    def best(angles: np.ndarray) -> float:
        return float(max(angles, key=lambda angle: _row_sharpness(ink, angle)))

    coarse = best(np.arange(-MAX_SKEW, MAX_SKEW + 0.01, 0.5))
    fine = best(np.arange(coarse - 0.5, coarse + 0.51, 0.1))
    return round(fine, 1)


def _deskew(gray: np.ndarray) -> np.ndarray:
    """Rotate a tilted scan level; a page within +-MIN_SKEW is returned unchanged."""

    angle = estimate_skew(gray)

    if not MIN_SKEW <= abs(angle) <= MAX_SKEW:
        return gray

    height, width = gray.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)

    return cv2.warpAffine(
        gray, matrix, (width, height),
        flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=255,
    )


def _otsu(gray: np.ndarray) -> np.ndarray:
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return binary


def _adaptive(gray: np.ndarray) -> np.ndarray:
    return cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15,
    )


STEPS = {
    "upscale": _upscale,
    "upscale_300dpi": _upscale_300dpi,
    "gaussian_blur": _gaussian_blur,
    "median_blur": _median_blur,
    "clahe": _clahe,
    "deskew": _deskew,
    "otsu": _otsu,
    "adaptive": _adaptive,
}

# Named sequences compared by compare_preprocessing.py. 'none' sends
# the untouched image to Tesseract (which binarizes internally).
VARIANTS: dict[str, tuple[str, ...]] = {
    "none": (),
    "grayscale": ("grayscale",),
    "gray_upscale": ("grayscale", "upscale"),
    "legacy": ("grayscale", "upscale", "gaussian_blur", "otsu"),
    "gray_median_otsu": ("grayscale", "upscale", "median_blur", "otsu"),
    "gray_300dpi_gaussian_otsu": ("grayscale", "upscale_300dpi", "gaussian_blur", "otsu"),
    "gray_300dpi": ("grayscale", "upscale_300dpi"),
    "gray_300dpi_otsu": ("grayscale", "upscale_300dpi", "otsu"),
    "gray_300dpi_median_otsu": ("grayscale", "upscale_300dpi", "median_blur", "otsu"),
    "gray_300dpi_clahe_otsu": ("grayscale", "clahe", "upscale_300dpi", "otsu"),
    "gray_300dpi_adaptive": ("grayscale", "upscale_300dpi", "adaptive"),
    "gray_deskew_300dpi": ("grayscale", "deskew", "upscale_300dpi"),
    "gray_deskew_300dpi_median_otsu": (
        "grayscale", "deskew", "upscale_300dpi", "median_blur", "otsu",
    ),
    "gray_300dpi_deskew_median_otsu": (
        "grayscale", "upscale_300dpi", "deskew", "median_blur", "otsu",
    ),
}

# Chosen by measurement (docs/ai/evaluation.md, "Preprocessing"): on the nine
# OCR fixtures 'gray_300dpi_median_otsu' raised ground-truth values found in
# the OCR text from 93.8% to 96.3%, header accuracy from 95.3% to 100% and
# fully correct documents from 4 to 7 versus 'legacy'. The deskew step leaves
# those nine pages untouched (all tilted under 1.8 degrees: identical results)
# and levels pages tilted 2-5 degrees. Deskewing AFTER the upscale resamples
# finer strokes: on the stress set 90/105 fully correct against 86/105 when
# deskewing first (66/105 without deskew), and on scan_robustness.py 39/80 like
# no deskew, where deskewing first lost three variants at exactly 2 degrees.
DEFAULT_VARIANT = "gray_300dpi_deskew_median_otsu"


def selected_steps() -> tuple[str, ...]:
    """Steps of the variant named by DOCFLOW_OCR_PREPROCESSING (or the default)."""

    name = os.getenv("DOCFLOW_OCR_PREPROCESSING", "").strip() or DEFAULT_VARIANT

    if name not in VARIANTS:
        raise ValueError(f"Unknown OCR preprocessing variant: {name}")

    return VARIANTS[name]


def preprocess_image(image: Image.Image, steps: tuple[str, ...] | None = None) -> Image.Image:
    """Prepare a document image for Tesseract OCR.

    ``steps`` defaults to the configured variant (see the module docstring).
    Returns a new Pillow image; the input is not modified.
    """

    if image.width == 0 or image.height == 0:
        raise ValueError("Image must have non-zero dimensions")

    steps = selected_steps() if steps is None else steps

    if not steps:
        return image.copy()

    array = np.array(image.convert("RGB"))
    gray = cv2.cvtColor(array, cv2.COLOR_RGB2GRAY)

    for name in steps:
        if name == "grayscale":
            continue
        gray = STEPS[name](gray)

    return Image.fromarray(gray)
