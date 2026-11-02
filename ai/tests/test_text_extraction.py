
"""Automated tests for Phase 2 document text extraction."""

from io import BytesIO

import pymupdf
import pytest
from PIL import Image

from ai.text_extraction import extract_document_text


def create_test_image():
    """Create a PNG image for testing."""

    image = Image.new("RGB", (500, 200), "white")

    buffer = BytesIO()
    image.save(buffer, format="PNG")

    return buffer.getvalue()


def test_text_pdf_uses_embedded_text(tmp_path):
    """Text PDFs should not require OCR."""

    path = tmp_path / "invoice.pdf"

    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text(
            (72, 72),
            "Invoice No: INV-105\nSupplier: ABC Supplies\nTotal: 3420 EGP",
        )
        document.save(path)

    result = extract_document_text(path)

    assert len(result.pages) == 1
    assert result.pages[0].source == "embedded"
    assert result.used_ocr is False
    assert "INV-105" in result.text
    assert "3420 EGP" in result.text


def test_scanned_pdf_uses_ocr(tmp_path, monkeypatch):
    """Image-only PDF pages should be sent to OCR."""

    path = tmp_path / "scanned.pdf"

    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_image(
            page.rect,
            stream=create_test_image(),
        )
        document.save(path)

    calls = []

    def fake_ocr(image):
        calls.append(image.size)
        return "Invoice No: SCAN-105"

    monkeypatch.setattr(
        "ai.text_extraction.extract_text_from_image",
        fake_ocr,
    )

    result = extract_document_text(path)

    assert len(calls) == 1
    assert result.used_ocr is True
    assert result.pages[0].source == "ocr"
    assert "SCAN-105" in result.text


def test_png_image_uses_ocr(tmp_path, monkeypatch):
    """PNG files should be processed through OCR."""

    path = tmp_path / "invoice.png"
    path.write_bytes(create_test_image())

    def fake_ocr(image):
        assert isinstance(image, Image.Image)
        return "Total: 3420 EGP"

    monkeypatch.setattr(
        "ai.text_extraction.extract_text_from_image",
        fake_ocr,
    )

    result = extract_document_text(path)

    assert result.used_ocr is True
    assert len(result.pages) == 1
    assert result.pages[0].source == "ocr"
    assert result.text == "Total: 3420 EGP"


def test_mixed_pdf_uses_both_methods(tmp_path, monkeypatch):
    """Mixed PDFs should process pages independently."""

    path = tmp_path / "mixed.pdf"

    with pymupdf.open() as document:
        text_page = document.new_page()
        text_page.insert_text(
            (72, 72),
            "Invoice Number: INV-2026-105\nSupplier: ABC Supplies",
        )

        scan_page = document.new_page()
        scan_page.insert_image(
            scan_page.rect,
            stream=create_test_image(),
        )

        document.save(path)

    calls = []

    def fake_ocr(image):
        calls.append(image.size)
        return "Total: 3420 EGP"

    monkeypatch.setattr(
        "ai.text_extraction.extract_text_from_image",
        fake_ocr,
    )

    result = extract_document_text(path)

    assert len(result.pages) == 2
    assert result.pages[0].source == "embedded"
    assert result.pages[1].source == "ocr"
    assert len(calls) == 1
    assert result.used_ocr is True
    assert "INV-2026-105" in result.text
    assert "3420 EGP" in result.text


def test_empty_ocr_result(tmp_path, monkeypatch):
    """Empty OCR output should be represented explicitly."""

    path = tmp_path / "blank.png"
    path.write_bytes(create_test_image())

    monkeypatch.setattr(
        "ai.text_extraction.extract_text_from_image",
        lambda image: "",
    )

    result = extract_document_text(path)

    assert result.pages[0].source == "empty"
    assert result.text == ""
    assert result.used_ocr is False


def test_unsupported_file_type(tmp_path):
    """Reject file formats outside the supported set."""

    path = tmp_path / "document.txt"
    path.write_text("Invoice No: INV-105")

    with pytest.raises(ValueError, match="Unsupported file type"):
        extract_document_text(path)


def test_missing_file():
    """Missing documents should raise a clear error."""

    with pytest.raises(FileNotFoundError):
        extract_document_text(
            "__docflow_missing_document__.pdf"
        )


def test_invalid_pdf(tmp_path):
    """Damaged PDFs should be rejected."""

    path = tmp_path / "damaged.pdf"
    path.write_bytes(b"This is not a real PDF")

    with pytest.raises(ValueError, match="Invalid or damaged PDF"):
        extract_document_text(path)
