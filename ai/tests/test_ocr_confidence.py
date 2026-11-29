
"""OCR word confidence: real Tesseract where installed, best-effort everywhere."""

import os
import shutil
from pathlib import Path

import pymupdf
import pytest
from PIL import Image

from ai import text_extraction
from ai.ocr_engine import extract_words_with_confidence
from ai.text_extraction import extract_document_text

ROOT = Path(__file__).resolve().parents[2]
DOCUMENTS = ROOT / "ai-eval" / "documents"


def tesseract_installed():
    return bool(
        os.getenv("TESSERACT_CMD")
        or shutil.which("tesseract")
        or Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe").is_file()
    )


requires_tesseract = pytest.mark.skipif(
    not tesseract_installed(), reason="Tesseract OCR is not installed",
)


def page_image(lines, size=12):
    with pymupdf.open() as document:
        page = document.new_page(width=595, height=842)

        for index, line in enumerate(lines):
            page.insert_text((56, 80 + index * 24), line, fontsize=size)

        pixmap = page.get_pixmap(dpi=200, colorspace=pymupdf.csRGB, alpha=False)

    return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)


@requires_tesseract
def test_words_come_back_with_confidences_between_0_and_100():
    words = extract_words_with_confidence(
        page_image(["Invoice No: INV-SCAN-777", "Total: 285.00"])
    )

    texts = [word for word, _ in words]
    assert "INV-SCAN-777" in texts
    assert "285.00" in texts
    assert all(0 <= confidence <= 100 for _, confidence in words)


@requires_tesseract
def test_clean_text_is_read_with_high_confidence():
    words = dict(extract_words_with_confidence(page_image(["Invoice No: INV-SCAN-777"])))

    assert words["INV-SCAN-777"] >= 80


@requires_tesseract
def test_blank_page_has_no_words():
    assert extract_words_with_confidence(Image.new("RGB", (800, 600), "white")) == []


def test_non_images_are_rejected():
    with pytest.raises(TypeError):
        extract_words_with_confidence("page.png")


@requires_tesseract
def test_scanned_document_exposes_word_confidence_and_embedded_text_does_not():
    scanned = extract_document_text(DOCUMENTS / "po_scanned_05.pdf")
    embedded = extract_document_text(DOCUMENTS / "po_01.pdf")

    assert scanned.used_ocr is True
    index = scanned.ocr_word_confidence
    assert index["PO-SCAN-005"] >= 50
    assert "Electronics" in index
    assert embedded.used_ocr is False
    assert embedded.ocr_word_confidence == {}


@requires_tesseract
def test_words_are_stored_per_page_with_the_page_text():
    page = extract_document_text(DOCUMENTS / "invoice_scanned_02.pdf").pages[0]

    assert page.source == "ocr"
    assert len(page.words) > 5
    assert {word for word, _ in page.words} & set(page.text.split())


def test_a_failing_confidence_pass_never_affects_the_extracted_text(monkeypatch, tmp_path):
    """Confidence is best-effort: the text must still come back."""

    path = tmp_path / "scan.pdf"

    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_image(page.rect, stream=_png_bytes())
        document.save(path)

    monkeypatch.setattr(text_extraction, "extract_text_from_image", lambda image: "Total: 5")

    def broken(image):
        raise RuntimeError("tesseract crashed")

    monkeypatch.setattr(text_extraction, "extract_words_with_confidence", broken)

    result = extract_document_text(path)

    assert result.text == "Total: 5"
    assert result.pages[0].words == ()
    assert result.ocr_word_confidence == {}


def _png_bytes():
    from io import BytesIO

    buffer = BytesIO()
    Image.new("RGB", (500, 200), "white").save(buffer, format="PNG")

    return buffer.getvalue()
