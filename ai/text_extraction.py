
"""Unified text extraction from PDF, JPG and PNG documents.

Every document is validated by content first (ai.file_validation): the file
name is never trusted. PDF pages with an embedded text layer are read
directly; pages without one, and images, go through OCR.

Errors
------
* An unreadable *document* raises a ``DocumentError`` (a ``ValueError``).
* An OCR failure on an *image* raises an ``OCRError`` (a ``RuntimeError``).
* An OCR failure on one *PDF page* does not stop the other pages: that page is
  recorded with ``source="error"`` and its error code, and the caller decides
  (``ai.pipeline`` marks the result incomplete, or FAILED if no text remains).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pymupdf
from PIL import Image

from ai.errors import CorruptDocumentError, DocumentError, OCRError
from ai.file_validation import (
    SUPPORTED_EXTENSIONS,
    ValidatedDocument,
    validate_document_file,
)
from ai.pdf_reader import read_pdf
from ai.ocr_engine import (
    build_confidence_index,
    extract_text_from_image,
    extract_words_with_confidence,
)

__all__ = [
    "SUPPORTED_EXTENSIONS",
    "OCR_DPI",
    "ExtractedPage",
    "TextExtractionResult",
    "extract_document_text",
]

# Resolution used to convert scanned PDF pages into images.
OCR_DPI = 200


@dataclass(frozen=True)
class ExtractedPage:
    """Text extracted from one document page."""

    page_number: int
    text: str
    source: Literal["embedded", "ocr", "empty", "error"]
    # (word, OCR confidence 0-100) for OCR pages; empty when unavailable.
    words: tuple[tuple[str, float], ...] = ()
    # Failure code when source == "error" (OCR_UNAVAILABLE, OCR_TIMEOUT, ...).
    error: str | None = None


@dataclass(frozen=True)
class TextExtractionResult:
    """Complete document text extraction result."""

    file_path: str
    pages: list[ExtractedPage]
    # Content format confirmed by validation: PDF, JPEG or PNG.
    format: str | None = None

    @property
    def text(self) -> str:
        """Combine recognized text from all pages."""
        return "\n\n".join(
            page.text
            for page in self.pages
            if page.text
        )

    @property
    def ocr_text(self) -> str:
        """Text of the OCR pages only (used to judge where a value came from)."""
        return "\n\n".join(
            page.text for page in self.pages if page.source == "ocr" and page.text
        )

    @property
    def ocr_word_confidence(self) -> dict[str, float]:
        """word -> best OCR confidence over all OCR pages (empty if unavailable)."""
        index: dict[str, float] = {}

        for page in self.pages:
            for key, score in build_confidence_index(list(page.words)).items():
                index[key] = max(score, index.get(key, -1.0))

        return index

    @property
    def ocr_words(self) -> tuple[tuple[str, float], ...]:
        """(word, OCR confidence) of every OCR page, in reading order."""
        return tuple(word for page in self.pages for word in page.words)

    @property
    def used_ocr(self) -> bool:
        """Whether OCR produced text for any page."""
        return any(
            page.source == "ocr"
            for page in self.pages
        )

    @property
    def failed_pages(self) -> list[ExtractedPage]:
        """Pages whose OCR failed (their text, if any, is only a short text layer)."""
        return [page for page in self.pages if page.error]

    @property
    def text_source(self) -> str:
        """PDF_TEXT, OCR, MIXED or NONE - how the usable text was obtained."""
        sources = {page.source for page in self.pages if page.text}

        if not sources:
            return "NONE"

        if sources == {"embedded"}:
            return "PDF_TEXT"

        if sources == {"ocr"}:
            return "OCR"

        return "MIXED"


def _ocr_words(image: Image.Image) -> tuple[tuple[str, float], ...]:
    """Best-effort word confidences; a failure never affects the extracted text."""

    try:
        return tuple(extract_words_with_confidence(image))
    except Exception:
        return ()


def _ocr_page(page_number: int, image: Image.Image, fallback_text: str) -> ExtractedPage:
    """OCR one page image; an OCR failure is recorded on the page, not raised."""

    try:
        ocr_text = extract_text_from_image(image)
    except OCRError as exc:
        return ExtractedPage(
            page_number=page_number,
            text=fallback_text,
            source="embedded" if fallback_text else "error",
            error=exc.code,
        )

    if ocr_text:
        return ExtractedPage(
            page_number=page_number,
            text=ocr_text,
            source="ocr",
            words=_ocr_words(image),
        )

    return ExtractedPage(
        page_number=page_number,
        text=fallback_text,
        source="embedded" if fallback_text else "empty",
    )


def _extract_pdf(document: ValidatedDocument) -> TextExtractionResult:
    """Read embedded text and OCR pages needing recognition."""

    path = document.path

    try:
        pdf_result = read_pdf(path)
        extracted_pages = []

        with pymupdf.open(str(path), filetype="pdf") as pdf:
            for page_data in pdf_result.pages:
                text = page_data.text

                if not page_data.needs_ocr:
                    extracted_pages.append(ExtractedPage(
                        page_number=page_data.page_number,
                        text=text,
                        source="embedded" if text else "empty",
                    ))
                    continue

                # Convert the PDF page to a Pillow image.
                pixmap = pdf[page_data.page_number - 1].get_pixmap(
                    dpi=OCR_DPI,
                    colorspace=pymupdf.csRGB,
                    alpha=False,
                )
                image = Image.frombytes(
                    "RGB",
                    (pixmap.width, pixmap.height),
                    pixmap.samples,
                )

                # The OCR engine handles image preprocessing.
                extracted_pages.append(_ocr_page(page_data.page_number, image, text))
    except DocumentError:
        raise
    except Exception as exc:  # a page that cannot be loaded or rendered
        raise CorruptDocumentError("Invalid or damaged PDF file") from exc

    return TextExtractionResult(
        file_path=str(path),
        pages=extracted_pages,
        format=document.format,
    )


def _extract_image(document: ValidatedDocument) -> TextExtractionResult:
    """Extract text from a JPG or PNG image. An OCR failure raises OCRError."""

    try:
        with Image.open(document.path) as image:
            rgb = image.convert("RGB")
    except Exception as exc:  # validated already; a race or I/O fault
        raise CorruptDocumentError(f"Invalid or damaged {document.format} image") from exc

    text = extract_text_from_image(rgb)
    words = _ocr_words(rgb) if text else ()

    return TextExtractionResult(
        file_path=str(document.path),
        pages=[
            ExtractedPage(
                page_number=1,
                text=text,
                source="ocr" if text else "empty",
                words=words,
            )
        ],
        format=document.format,
    )


def extract_document_text(
    file_path: str | Path,
) -> TextExtractionResult:
    """Extract text from supported PDF and image documents.

    Raises DocumentError (ValueError) for an invalid document and OCRError
    (RuntimeError) when an image cannot be OCR'd. See the module docstring.
    """

    document = validate_document_file(file_path)

    if document.format == "PDF":
        return _extract_pdf(document)

    return _extract_image(document)
