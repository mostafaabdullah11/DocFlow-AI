
"""Read PDF files and identify pages that may require OCR."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pymupdf


MIN_TEXT_CHARS = 20


@dataclass(frozen=True)
class PDFPage:
    """Text extraction result for one PDF page."""

    page_number: int
    text: str
    needs_ocr: bool


@dataclass(frozen=True)
class PDFReadResult:
    """Result of reading an entire PDF document."""

    file_path: str
    pages: list[PDFPage]

    @property
    def total_pages(self) -> int:
        return len(self.pages)


def read_pdf(file_path: str | Path) -> PDFReadResult:
    """Extract embedded text from each PDF page.

    Pages with very little extractable text are marked for OCR.
    This function does not perform OCR itself.
    """

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"PDF file not found: {path}")

    if path.suffix.lower() != ".pdf":
        raise ValueError("Expected a PDF file")

    pages: list[PDFPage] = []

    try:
        with pymupdf.open(str(path)) as document:
            if document.needs_pass:
                raise ValueError(
                    "Password-protected PDF files are not supported yet"
                )

            for index, page in enumerate(document):
                text = page.get_text("text", sort=True).strip()

                # Ignore whitespace when measuring usable text.
                character_count = len("".join(text.split()))

                needs_ocr = character_count < MIN_TEXT_CHARS

                pages.append(
                    PDFPage(
                        page_number=index + 1,
                        text=text,
                        needs_ocr=needs_ocr,
                    )
                )

    except pymupdf.FileDataError as exc:
        raise ValueError("Invalid or damaged PDF file") from exc

    return PDFReadResult(
        file_path=str(path),
        pages=pages,
    )
