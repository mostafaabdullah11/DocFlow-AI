
"""OCR edge cases: scan-noise clean-up, preprocessing, skew and error handling.

Tests that need the Tesseract executable run the real preprocessing and OCR;
they are skipped only when Tesseract is not installed.
"""

import os
import shutil
from pathlib import Path

import numpy as np
import pymupdf
import pytest
import pytesseract
from PIL import Image

from ai.ocr_engine import clean_ocr_text, extract_text_from_image
from ai.preprocessing import estimate_skew, preprocess_image
from ai.rules_extractor import extract_rule_candidates
from ai.schemas import DocumentType


def tesseract_installed():
    return bool(
        os.getenv("TESSERACT_CMD")
        or shutil.which("tesseract")
        or Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe").is_file()
    )


requires_tesseract = pytest.mark.skipif(
    not tesseract_installed(),
    reason="Tesseract OCR is not installed",
)


def render_lines(lines, size=12, dpi=200):
    """Render lines of text to a clean RGB page image through PyMuPDF."""

    with pymupdf.open() as document:
        page = document.new_page(width=595, height=842)

        for index, line in enumerate(lines):
            page.insert_text((56, 80 + index * 24), line, fontsize=size)

        pixmap = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)

    return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)


def degrade(image, angle=0.0, sigma=0.0, seed=7):
    """Tilt the page and add gaussian pixel noise (deterministic)."""

    if angle:
        image = image.rotate(angle, resample=Image.BICUBIC, fillcolor=(255, 255, 255))

    pixels = np.asarray(image, dtype=np.float32)

    if sigma:
        noise = np.random.default_rng(seed).normal(0.0, sigma, pixels.shape[:2])
        pixels = pixels + noise[:, :, None]

    return Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8), "RGB")


LINES = [
    "INVOICE",
    "Invoice No: INV-SCAN-777",
    "Supplier: Nile Packaging",
    "Invoice Date: 18/10/2026",
    "Subtotal: 250.00",
    "VAT: 35.00",
    "Total: 285.00",
]


# ----------------------------------------------------------------------
# clean_ocr_text
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    ("noisy", "clean"),
    [
        ("Subtotal: 250.00 .", "Subtotal: 250.00"),
        (". . Subtotal: 250.00 .", "Subtotal: 250.00"),
        (": VAT: 35.00", "VAT: 35.00"),
        ("; Total: 285.00", "Total: 285.00"),
        ("- Total: 441.00", "Total: 441.00"),
        ("Vendor: Al Noor Electronics : .", "Vendor: Al Noor Electronics"),
        ("Vendor: Al Noor Electronics -", "Vendor: Al Noor Electronics"),
        ("Vendor: Al Noor Electronics - .", "Vendor: Al Noor Electronics"),
        ("Currency: EGP :", "Currency: EGP"),
        ("PURCHASE ORDER |", "PURCHASE ORDER"),
        ("Power Adapter, : : 6 20.00 120.00 .", "Power Adapter, 6 20.00 120.00"),
        ("LED Panel 4 _ 75.00 300.00", "LED Panel 4 75.00 300.00"),
        ("Description ~ : Qty Unit Price", "Description : Qty Unit Price"),
    ],
)
def test_isolated_scan_noise_is_removed(noisy, clean):
    assert clean_ocr_text(noisy) == clean


@pytest.mark.parametrize(
    "line",
    [
        "Total   285.00",
        "Invoice No: INV-1",
        "Currency : AED",
        "Vendor :",
        "Acme Co. Ltd",
        "Qty - Price",
        "Net 30 days.",
        "Meeting at 10:30",
        "Unit Price    Line Total",
        "Subtotal: 1.234,50",
        "(125.00)",
        "Smith & Sons",
    ],
)
def test_legitimate_text_is_left_exactly_as_it_was(line):
    assert clean_ocr_text(line) == line


def test_clean_ocr_text_is_idempotent():
    once = clean_ocr_text(". . Subtotal: 250.00 .\n: VAT : 35.00\nVendor: ACME - .")

    assert clean_ocr_text(once) == once


def test_clean_ocr_text_keeps_every_line():
    text = "INVOICE\n.\nTotal: 5\n"

    assert clean_ocr_text(text).splitlines() == ["INVOICE", "", "Total: 5"]


def test_clean_ocr_text_handles_empty_input():
    assert clean_ocr_text("") == ""


def test_a_second_colon_is_not_a_label_separator():
    assert clean_ocr_text("Supplier: Nile Packaging :") == "Supplier: Nile Packaging"


def test_cleaned_noisy_ocr_text_yields_header_values():
    noisy = (
        'INVOICE |\nInvoice No: INV-SCAN-007 .\nSupplier: Nile Packaging ,\n'
        ". . Subtotal: 250.00 .\n: VAT: 35.00\n; Total: 285.00\n"
    )

    values = {
        field: value
        for field, (value, _) in extract_rule_candidates(
            clean_ocr_text(noisy), DocumentType.INVOICE
        ).items()
    }

    assert values["number"] == "INV-SCAN-007"
    assert values["supplier_name"] == "Nile Packaging"
    assert values["subtotal"] == "250.00"
    assert values["tax_amount"] == "35.00"
    assert values["total_amount"] == "285.00"


# ----------------------------------------------------------------------
# Preprocessing
# ----------------------------------------------------------------------

def test_preprocessing_returns_a_black_and_white_image():
    processed = preprocess_image(render_lines(LINES))

    assert processed.mode == "L"
    assert set(np.unique(np.asarray(processed))) <= {0, 255}


def test_legacy_preprocessing_upscales_small_images_only():
    from ai.preprocessing import VARIANTS

    legacy = VARIANTS["legacy"]
    small = preprocess_image(Image.new("RGB", (400, 300), "white"), legacy)
    large = preprocess_image(Image.new("RGB", (1500, 900), "white"), legacy)

    assert small.size == (800, 600)
    assert large.size == (1500, 900)


def test_default_preprocessing_brings_pages_to_about_300_dpi():
    """The measured default (AI-01 M2-8) enlarges a page to ~2400 px width,
    at most 3x, and leaves pages that are already that large alone."""

    a4_200dpi = preprocess_image(Image.new("RGB", (1654, 2339), "white"))
    tiny = preprocess_image(Image.new("RGB", (400, 300), "white"))
    large = preprocess_image(Image.new("RGB", (2480, 3508), "white"))

    assert a4_200dpi.width == 2400
    assert tiny.size == (1200, 900)
    assert large.size == (2480, 3508)


def test_preprocessing_rejects_empty_images():
    with pytest.raises(ValueError, match="non-zero"):
        preprocess_image(Image.new("RGB", (0, 10)))


def test_preprocessing_accepts_skewed_noisy_input():
    page = degrade(render_lines(LINES), angle=1.5, sigma=10)

    processed = preprocess_image(page)

    # Same page proportions (possibly enlarged), still black-and-white.
    assert abs(processed.width / processed.height - page.width / page.height) < 0.01
    assert processed.width >= page.width
    assert np.asarray(processed).min() == 0


# ----------------------------------------------------------------------
# Real OCR on tilted and noisy pages
# ----------------------------------------------------------------------

@requires_tesseract
def test_ocr_reads_a_clean_page():
    text = extract_text_from_image(render_lines(LINES))

    for line in LINES:
        assert line in text


@requires_tesseract
@pytest.mark.parametrize("angle", [-3.0, -2.0, -1.0, 1.0, 2.0, 3.0])
def test_ocr_tolerates_mild_skew(angle):
    """A tilted scan still yields every label line and every exact value.

    Label capitalization is not an acceptance requirement: the rules match
    labels case-insensitively, and Tesseract versions differ on the first
    letter of a tilted line (5.5.0 read 'invoice No:' at 2 degrees before the
    deskew step existed). Labels are therefore compared case-insensitively;
    the values (identifier, name, amounts, date) are compared exactly, both in
    the text and as extracted fields.
    """

    text = extract_text_from_image(degrade(render_lines(LINES), angle=angle))
    lines = [" ".join(line.split()).casefold() for line in text.splitlines()]

    for expected in LINES:
        assert expected.casefold() in lines, f"{expected!r} not read at {angle} degrees"

    for value in ("INV-SCAN-777", "Nile Packaging", "18/10/2026", "250.00", "35.00", "285.00"):
        assert value in text

    values = {
        field: value
        for field, (value, _) in extract_rule_candidates(text, DocumentType.INVOICE).items()
    }
    assert values["number"] == "INV-SCAN-777"
    assert values["supplier_name"] == "Nile Packaging"
    assert values["date"] == "2026-10-18"
    assert values["subtotal"] == "250.00"
    assert values["tax_amount"] == "35.00"
    assert values["total_amount"] == "285.00"


def test_deskew_estimates_the_tilt_and_leaves_level_pages_untouched():
    page = np.asarray(render_lines(LINES).convert("L"))

    assert estimate_skew(page) == 0.0
    assert np.array_equal(preprocess_image(Image.fromarray(page), ("grayscale", "deskew")), page)

    for angle in (-4.0, -2.5, 2.5, 4.0):
        tilted = np.asarray(degrade(render_lines(LINES), angle=angle).convert("L"))
        # PIL turns counter-clockwise by `angle`; the correction is the opposite.
        assert abs(estimate_skew(tilted) + angle) <= 0.2


def test_deskew_leaves_small_tilts_to_tesseract():
    """Below MIN_SKEW the page is not resampled (measured: it hurt more than helped)."""

    tilted = np.asarray(degrade(render_lines(LINES), angle=1.0).convert("L"))

    assert np.array_equal(
        np.asarray(preprocess_image(Image.fromarray(tilted), ("grayscale", "deskew"))), tilted)


@requires_tesseract
def test_ocr_tolerates_mild_pixel_noise():
    text = extract_text_from_image(degrade(render_lines(LINES), sigma=14))

    assert "Invoice No: INV-SCAN-777" in text
    assert "Total: 285.00" in text


@requires_tesseract
def test_ocr_tolerates_skew_and_noise_together_for_header_extraction():
    page = degrade(render_lines(LINES), angle=1.5, sigma=10)

    text = extract_text_from_image(page)
    values = {
        field: value
        for field, (value, _) in extract_rule_candidates(
            text, DocumentType.INVOICE
        ).items()
    }

    assert values["number"] == "INV-SCAN-777"
    assert values["supplier_name"] == "Nile Packaging"
    assert values["date"] == "2026-10-18"
    assert values["subtotal"] == "250.00"
    assert values["tax_amount"] == "35.00"
    assert values["total_amount"] == "285.00"


@requires_tesseract
def test_ocr_of_a_blank_page_is_empty():
    assert extract_text_from_image(Image.new("RGB", (800, 600), "white")) == ""


# ----------------------------------------------------------------------
# Error handling
# ----------------------------------------------------------------------

def test_ocr_rejects_non_images():
    with pytest.raises(TypeError, match="Pillow Image"):
        extract_text_from_image("invoice.png")


def test_missing_tesseract_gives_a_clear_error(monkeypatch):
    def not_found(*args, **kwargs):
        raise pytesseract.TesseractNotFoundError()

    monkeypatch.setattr(pytesseract, "image_to_string", not_found)

    with pytest.raises(RuntimeError, match="not installed"):
        extract_text_from_image(Image.new("RGB", (100, 100), "white"))


def test_ocr_timeout_is_reported_as_an_ocr_failure(monkeypatch):
    def timed_out(*args, **kwargs):
        raise RuntimeError("Tesseract process timeout")

    monkeypatch.setattr(pytesseract, "image_to_string", timed_out)

    with pytest.raises(RuntimeError, match="OCR processing failed"):
        extract_text_from_image(Image.new("RGB", (100, 100), "white"))


def test_ocr_runs_with_a_time_limit(monkeypatch):
    captured = {}

    def fake(image, **kwargs):
        captured.update(kwargs)
        return "Total: 5"

    monkeypatch.setattr(pytesseract, "image_to_string", fake)

    assert extract_text_from_image(Image.new("RGB", (100, 100), "white")) == "Total: 5"
    assert captured["timeout"] > 0


def test_ocr_output_is_cleaned_before_it_is_returned(monkeypatch):
    monkeypatch.setattr(
        pytesseract, "image_to_string", lambda *a, **k: ". . Subtotal: 5.00 .\n"
    )

    assert extract_text_from_image(Image.new("RGB", (100, 100), "white")) == "Subtotal: 5.00"
