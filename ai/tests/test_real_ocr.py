"""AI-01 M2-11: the REAL Tesseract engine on JPG, PNG, scanned, mixed and
multi-page documents, and real OCR failure modes.

Every test here is marked ``ocr`` and runs the installed Tesseract; it is
skipped, with the reason shown, only when Tesseract is not installed. Nothing
here calls Gemini.
"""

import io
import os
import shutil
from pathlib import Path

import numpy as np
import pymupdf
import pytest
from PIL import Image, ImageFilter

from ai.pipeline import process_document
from ai.schemas import Outcome, TextSource
from ai.text_extraction import extract_document_text


def tesseract_installed():
    return bool(
        os.getenv("TESSERACT_CMD")
        or shutil.which("tesseract")
        or Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe").is_file()
    )


pytestmark = [
    pytest.mark.ocr,
    pytest.mark.skipif(not tesseract_installed(), reason="Tesseract OCR is not installed"),
]

INVOICE = [
    "INVOICE",
    "Invoice No: INV-OCR-501",
    "Supplier: Granite Office Supply",
    "Invoice Date: 14/11/2026",
    "Currency: USD",
    "",
    "Description            Qty    Unit Price    Line Total",
    "Desk Organizer           3         12.00         36.00",
    "Printer Toner            2         45.00         90.00",
    "",
    "Subtotal: 126.00",
    "Tax: 12.60",
    "Total: 138.60",
]
EXPECTED_HEADER = {
    "number": "INV-OCR-501", "supplier_name": "Granite Office Supply",
    "date": "2026-11-14", "currency": "USD", "subtotal": "126.00",
    "tax_amount": "12.60", "discount_amount": None, "total_amount": "138.60",
}
EXPECTED_ROWS = [
    ("Desk Organizer", "3", "12.00", "36.00"),
    ("Printer Toner", "2", "45.00", "90.00"),
]


def page_with(document, lines, *, fontname="cour"):
    page = document.new_page(width=595, height=842)
    for index, line in enumerate(lines):
        page.insert_text((56, 80 + index * 22), line, fontsize=11, fontname=fontname)
    return page


def render(lines, dpi=200):
    with pymupdf.open() as document:
        pixmap = page_with(document, lines).get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB)
        return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)


def save(image, path, **options):
    image.save(path, **options)
    return path


def rows(result):
    return [(i.description, i.quantity, i.unit_price, i.line_total) for i in result.items]


def scanned_pdf(path, images):
    with pymupdf.open() as document:
        for image in images:
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=85)   # like a real scanner
            page = document.new_page(width=595, height=842)
            page.insert_image(page.rect, stream=buffer.getvalue())
        document.save(path)
    return path


# ----------------------------------------------------------------------
# Images
# ----------------------------------------------------------------------

def test_real_png_ocr_extracts_the_invoice(tmp_path):
    path = save(render(INVOICE), tmp_path / "invoice.png")

    result = process_document(path, "INVOICE")

    assert result.extraction.document.format == "PNG"
    assert result.extraction.document.text_source == TextSource.OCR
    assert result.header.model_dump() == EXPECTED_HEADER
    assert rows(result) == EXPECTED_ROWS
    assert result.outcome == Outcome.SUCCESS


def test_real_jpg_ocr_extracts_the_invoice(tmp_path):
    path = save(render(INVOICE), tmp_path / "invoice.jpg", quality=90)

    result = process_document(path, "INVOICE")

    assert result.extraction.document.format == "JPEG"
    assert result.header.model_dump() == EXPECTED_HEADER
    assert rows(result) == EXPECTED_ROWS


def test_ocr_scores_are_capped_below_text_layer_scores(tmp_path):
    png = process_document(save(render(INVOICE), tmp_path / "i.png"), "INVOICE")

    with pymupdf.open() as document:
        page_with(document, INVOICE)
        document.save(tmp_path / "i.pdf")
    pdf = process_document(tmp_path / "i.pdf", "INVOICE")

    # 'Invoice No' is a specific label in both; OCR text is capped at 0.80.
    assert pdf.field_confidence["header.number"] == 0.85
    assert png.field_confidence["header.number"] <= 0.80


def test_low_quality_image_is_read_or_flagged_never_silently_wrong(tmp_path):
    image = render(INVOICE, dpi=110).convert("L").rotate(1.3, fillcolor=255)
    image = image.filter(ImageFilter.GaussianBlur(0.7))
    pixels = np.asarray(image, dtype=np.float32)
    pixels += np.random.default_rng(11).normal(0, 14, pixels.shape)
    path = save(Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8)),
                tmp_path / "poor.jpg", quality=45)

    result = process_document(path, "INVOICE")
    exact = result.header.model_dump() == EXPECTED_HEADER and rows(result) == EXPECTED_ROWS

    assert result.outcome in (Outcome.SUCCESS, Outcome.PARTIAL, Outcome.FAILED)
    if not exact:
        assert result.outcome != Outcome.SUCCESS or result.extraction.review_required


def test_blank_image_gives_no_text_found_with_real_ocr(tmp_path):
    path = save(Image.new("RGB", (1200, 1600), "white"), tmp_path / "blank.png")

    result = process_document(path, "INVOICE")

    assert result.warnings == ["UNREADABLE_DOCUMENT:NO_TEXT_FOUND"]


def test_corrupted_image_never_reaches_tesseract(tmp_path):
    path = tmp_path / "broken.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)

    assert process_document(path, "INVOICE").warnings == ["UNREADABLE_DOCUMENT:CORRUPT_FILE"]


def test_correct_image_with_the_wrong_extension_is_rejected(tmp_path):
    path = save(render(INVOICE), tmp_path / "invoice.jpg", format="PNG")

    assert process_document(path, "INVOICE").warnings == ["UNREADABLE_DOCUMENT:FORMAT_MISMATCH"]


# ----------------------------------------------------------------------
# PDFs
# ----------------------------------------------------------------------

def test_searchable_pdf_is_read_without_ocr(tmp_path, monkeypatch):
    def no_ocr(image):
        raise AssertionError("a PDF with a text layer must not be OCR'd")

    monkeypatch.setattr("ai.text_extraction.extract_text_from_image", no_ocr)

    with pymupdf.open() as document:
        page_with(document, INVOICE)
        document.save(tmp_path / "text.pdf")

    result = process_document(tmp_path / "text.pdf", "INVOICE")

    assert result.extraction.document.text_source == TextSource.PDF_TEXT
    assert result.header.model_dump() == EXPECTED_HEADER


def test_scanned_pdf_is_ocrd(tmp_path):
    path = scanned_pdf(tmp_path / "scan.pdf", [render(INVOICE)])

    result = process_document(path, "INVOICE")

    assert result.extraction.document.text_source == TextSource.OCR
    assert result.extraction.document.ocr_pages == 1
    assert result.header.model_dump() == EXPECTED_HEADER


def test_mixed_multi_page_pdf_uses_text_layer_and_ocr_per_page(tmp_path):
    """Page 1 has a text layer (header + table start); page 2 is a scan."""

    first = INVOICE[:8]                         # header, heading, first row
    second = ["Description            Qty    Unit Price    Line Total",
              "Printer Toner            2         45.00         90.00",
              "", *INVOICE[10:]]
    path = tmp_path / "mixed.pdf"
    buffer = io.BytesIO()
    render(second).save(buffer, format="JPEG", quality=85)

    with pymupdf.open() as document:
        page_with(document, first)
        page = document.new_page(width=595, height=842)
        page.insert_image(page.rect, stream=buffer.getvalue())
        document.save(path)

    text = extract_document_text(path)
    result = process_document(path, "INVOICE")

    assert [page.source for page in text.pages] == ["embedded", "ocr"]
    assert result.extraction.document.text_source == TextSource.MIXED
    assert result.extraction.document.pages == 2
    assert result.header.model_dump() == EXPECTED_HEADER
    assert rows(result) == EXPECTED_ROWS


def test_multi_page_scanned_pdf_keeps_row_order(tmp_path):
    page_one = INVOICE[:8]                                       # first row only
    page_two = ["Description            Qty    Unit Price    Line Total",
                "Printer Toner            2         45.00         90.00", "", *INVOICE[10:]]
    path = scanned_pdf(tmp_path / "two.pdf", [render(page_one), render(page_two)])

    result = process_document(path, "INVOICE")

    assert result.extraction.document.ocr_pages == 2
    assert rows(result) == EXPECTED_ROWS


# ----------------------------------------------------------------------
# Real engine failures
# ----------------------------------------------------------------------

def test_missing_tesseract_executable_gives_ocr_unavailable(tmp_path, monkeypatch):
    """No mock: point the engine at an executable that does not exist."""

    monkeypatch.setenv("TESSERACT_CMD", str(tmp_path / "no-such-tesseract.exe"))
    path = save(render(INVOICE), tmp_path / "invoice.png")

    result = process_document(path, "INVOICE")

    assert result.outcome == Outcome.FAILED
    assert result.warnings == ["UNREADABLE_DOCUMENT:OCR_UNAVAILABLE"]


def test_tesseract_timeout_gives_ocr_timeout(tmp_path, monkeypatch):
    import pytesseract

    def slow(*args, **kwargs):
        raise RuntimeError("Tesseract process timeout")   # what pytesseract raises

    monkeypatch.setattr(pytesseract, "image_to_string", slow)
    path = save(render(INVOICE), tmp_path / "invoice.png")

    assert process_document(path, "INVOICE").warnings == ["UNREADABLE_DOCUMENT:OCR_TIMEOUT"]


def test_ocr_time_limit_is_configurable(monkeypatch):
    from ai.ocr_engine import DEFAULT_OCR_TIMEOUT_SECONDS, ocr_timeout_seconds

    monkeypatch.delenv("DOCFLOW_OCR_TIMEOUT_SECONDS", raising=False)

    assert ocr_timeout_seconds() == DEFAULT_OCR_TIMEOUT_SECONDS
    monkeypatch.setenv("DOCFLOW_OCR_TIMEOUT_SECONDS", "5")
    assert ocr_timeout_seconds() == 5
    monkeypatch.setenv("DOCFLOW_OCR_TIMEOUT_SECONDS", "nonsense")
    assert ocr_timeout_seconds() == DEFAULT_OCR_TIMEOUT_SECONDS