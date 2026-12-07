
"""Unified text extraction from PDF, JPG and PNG documents."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pymupdf
from PIL import Image

from ai.pdf_reader import read_pdf
from ai.ocr_engine import (
    build_confidence_index,
    extract_text_from_image,
    extract_words_with_confidence,
)


# Accepted document formats.
SUPPORTED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}

# Resolution used to convert scanned PDF pages into images.
OCR_DPI = 200


@dataclass(frozen=True)
class ExtractedPage:
    """Text extracted from one document page."""

    page_number: int
    text: str
    source: Literal["embedded", "ocr", "empty"]
    # (word, OCR confidence 0-100) for OCR pages; empty when unavailable.
    words: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class TextExtractionResult:
    """Complete document text extraction result."""

    file_path: str
    pages: list[ExtractedPage]

    @property
    def text(self) -> str:
        """Combine recognized text from all pages."""
        return "\n\n".join(
            page.text
            for page in self.pages
            if page.text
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
    def used_ocr(self) -> bool:
        """Whether OCR produced text for any page."""
        return any(
            page.source == "ocr"
            for page in self.pages
        )


def _ocr_words(image: Image.Image) -> tuple[tuple[str, float], ...]:
    """Best-effort word confidences; a failure never affects the extracted text."""

    try:
        return tuple(extract_words_with_confidence(image))
    except Exception:
        return ()


def _extract_pdf(path: Path) -> TextExtractionResult:
    """Read embedded text and OCR pages needing recognition."""

    pdf_result = read_pdf(path)
    extracted_pages = []

    with pymupdf.open(str(path)) as document:
        for page_data in pdf_result.pages:

            text = page_data.text
            source = "embedded" if text else "empty"
            words: tuple[tuple[str, float], ...] = ()

            if page_data.needs_ocr:
                pdf_page = document[page_data.page_number - 1]

                # Convert the PDF page to a Pillow image.
                pixmap = pdf_page.get_pixmap(
                    dpi=OCR_DPI,
                    colorspace=pymupdf.csRGB,
                    alpha=False,
                )

                image = Image.frombytes(
                    "RGB",
                    (pixmap.width, pixmap.height),
                    pixmap.samples,
                )

                # OCR engine handles image preprocessing.
                ocr_text = extract_text_from_image(image)

                if ocr_text:
                    text = ocr_text
                    source = "ocr"
                    words = _ocr_words(image)

            extracted_pages.append(
                ExtractedPage(
                    page_number=page_data.page_number,
                    text=text,
                    source=source,
                    words=words,
                )
            )

    return TextExtractionResult(
        file_path=str(path),
        pages=extracted_pages,
    )


def _extract_image(path: Path) -> TextExtractionResult:
    """Extract text from a JPG or PNG image."""

    with Image.open(path) as image:
        rgb = image.convert("RGB")
        text = extract_text_from_image(rgb)
        words = _ocr_words(rgb) if text else ()

    return TextExtractionResult(
        file_path=str(path),
        pages=[
            ExtractedPage(
                page_number=1,
                text=text,
                source="ocr" if text else "empty",
                words=words,
            )
        ],
    )


def extract_document_text(
    file_path: str | Path,
) -> TextExtractionResult:
    """Extract text from supported PDF and image documents."""

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(
            f"Document not found: {path}"
        )

    extension = path.suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type: {extension}"
        )

    if extension == ".pdf":
        return _extract_pdf(path)

    return _extract_image(path)
