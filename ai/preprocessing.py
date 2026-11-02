
"""Image preprocessing before OCR in DocFlow AI."""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image


def preprocess_image(image: Image.Image) -> Image.Image:
    """Prepare a document image for Tesseract OCR.

    Steps:
    1. Convert to grayscale.
    2. Upscale small images.
    3. Reduce noise.
    4. Apply Otsu thresholding.

    Returns a processed Pillow image.
    """

    if image.width == 0 or image.height == 0:
        raise ValueError("Image must have non-zero dimensions")

    # Convert Pillow image into an OpenCV-compatible array.
    rgb_array = np.array(image.convert("RGB"))

    # Step 1: Convert RGB to grayscale.
    gray = cv2.cvtColor(
        rgb_array,
        cv2.COLOR_RGB2GRAY,
    )

    # Step 2: Enlarge small images for OCR.
    if max(gray.shape[:2]) < 1200:
        gray = cv2.resize(
            gray,
            None,
            fx=2.0,
            fy=2.0,
            interpolation=cv2.INTER_CUBIC,
        )

    # Step 3: Reduce small amounts of image noise.
    denoised = cv2.GaussianBlur(
        gray,
        (3, 3),
        0,
    )

    # Step 4: Convert to black and white using Otsu.
    _, binary = cv2.threshold(
        denoised,
        0,
        255,
        cv2.THRESH_BINARY + cv2.THRESH_OTSU,
    )

    # Convert the result back to a Pillow image.
    return Image.fromarray(binary)
