"""Content-aware validation of input documents (PDF, JPEG, PNG).

Never trusts the file name or a MIME label. A document is accepted only when:

1. the path is a regular, non-empty file within the size limit;
2. the extension is .pdf, .jpg, .jpeg or .png;
3. the leading bytes carry the signature of that same format
   (PDF ``%PDF-``, PNG ``\\x89PNG\\r\\n\\x1a\\n``, JPEG ``\\xff\\xd8\\xff``);
4. the content really parses as that format: a PDF opens, is not
   password-protected, has 1..MAX_PDF_PAGES pages; an image decodes completely
   and stays within the pixel limit.

The checks are cheap (no OCR, no extraction), so the Backend can call
``validate_document_file`` at upload time and apply exactly the rules the
pipeline applies, without importing the extraction engine:

    from ai.file_validation import validate_document_file, sniff_format

Limits default to the project upload limits (10 MB, 10 PDF pages) and can be
changed with DOCFLOW_MAX_FILE_BYTES / DOCFLOW_MAX_PDF_PAGES.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from ai.errors import (
    CORRUPT_FILE,
    EMPTY_FILE,
    FILE_TOO_LARGE,
    READ_ERROR,
    TOO_MANY_PAGES,
    CorruptDocumentError,
    DocumentError,
    DocumentNotFoundError,
    DocumentTooLargeError,
    EncryptedDocumentError,
    FormatMismatchError,
    UnsupportedFormatError,
)

# Extension -> the only content format it may hold.
EXTENSION_FORMATS = {
    ".pdf": "PDF",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
}
SUPPORTED_EXTENSIONS = frozenset(EXTENSION_FORMATS)

DEFAULT_MAX_FILE_BYTES = 10 * 1024 * 1024
DEFAULT_MAX_PDF_PAGES = 10
# A 600-dpi A4 page is about 35 million pixels; anything far beyond that is
# not a scanned business document and would make OCR slow or memory-hungry.
MAX_IMAGE_PIXELS = 60_000_000

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_JPEG_SIGNATURE = b"\xff\xd8\xff"
_PDF_SIGNATURE = b"%PDF-"
# The PDF specification tolerates junk before the header within the first KB.
_PDF_HEADER_WINDOW = 1024


@dataclass(frozen=True)
class ValidatedDocument:
    """A file that passed every check. ``format`` is PDF, JPEG or PNG."""

    path: Path
    format: str
    extension: str
    size_bytes: int
    page_count: int


def _limit(name: str, default: int) -> int:
    value = os.getenv(name, "").strip()

    return int(value) if value.isdigit() and int(value) > 0 else default


def max_file_bytes() -> int:
    return _limit("DOCFLOW_MAX_FILE_BYTES", DEFAULT_MAX_FILE_BYTES)


def max_pdf_pages() -> int:
    return _limit("DOCFLOW_MAX_PDF_PAGES", DEFAULT_MAX_PDF_PAGES)


def sniff_format(head: bytes) -> str | None:
    """'PDF', 'PNG' or 'JPEG' from the leading bytes, or None if unrecognized."""

    if head.startswith(_PNG_SIGNATURE):
        return "PNG"

    if head.startswith(_JPEG_SIGNATURE):
        return "JPEG"

    if _PDF_SIGNATURE in head[:_PDF_HEADER_WINDOW]:
        return "PDF"

    return None


def _check_pdf(path: Path) -> int:
    """Open the PDF for real; return its page count."""

    import pymupdf

    try:
        document = pymupdf.open(str(path), filetype="pdf")
    except Exception as exc:  # pymupdf raises several unrelated types
        raise CorruptDocumentError("Invalid or damaged PDF file") from exc

    with document:
        if document.needs_pass:
            raise EncryptedDocumentError(
                "Password-protected PDF files are not supported"
            )

        pages = document.page_count

    if pages < 1:
        raise CorruptDocumentError("Invalid or damaged PDF file: no pages")

    if pages > max_pdf_pages():
        raise DocumentTooLargeError(
            f"PDF has {pages} pages; the limit is {max_pdf_pages()}",
            code=TOO_MANY_PAGES,
        )

    return pages


def _check_image(path: Path, expected: str) -> int:
    """Decode the whole image, so truncated or garbled files are caught here."""

    from PIL import Image

    try:
        with Image.open(path) as image:
            if image.format != expected:
                raise FormatMismatchError(
                    f"Image content is {image.format}, not {expected}"
                )

            width, height = image.size

            if width < 1 or height < 1:
                raise CorruptDocumentError("Image has no pixels")

            if width * height > MAX_IMAGE_PIXELS:
                raise DocumentTooLargeError(
                    f"Image of {width}x{height} pixels exceeds the limit",
                    code=FILE_TOO_LARGE,
                )

            image.load()
    except DocumentError:
        raise
    except Image.DecompressionBombError as exc:
        raise DocumentTooLargeError(
            "Image exceeds the decompression limit", code=FILE_TOO_LARGE
        ) from exc
    except Exception as exc:  # truncated data, bad chunks, unknown codec ...
        raise CorruptDocumentError(
            f"Invalid or damaged {expected} image", code=CORRUPT_FILE
        ) from exc

    return 1


def validate_document_file(file_path: str | Path, *, deep: bool = True) -> ValidatedDocument:
    """Check a document before any extraction. Raises a ``DocumentError``.

    ``deep=False`` skips parsing (signature and size checks only).
    """

    path = Path(file_path)

    if not path.is_file():
        raise DocumentNotFoundError(f"Document not found: {path}")

    extension = path.suffix.lower()
    expected = EXTENSION_FORMATS.get(extension)

    if expected is None:
        raise UnsupportedFormatError(f"Unsupported file type: {extension or '(none)'}")

    try:
        size = path.stat().st_size

        with path.open("rb") as handle:
            head = handle.read(_PDF_HEADER_WINDOW + 8)
    except OSError as exc:
        raise DocumentError(f"Document cannot be read: {exc.strerror}", code=READ_ERROR) from exc

    if size == 0:
        raise CorruptDocumentError("Document is empty", code=EMPTY_FILE)

    if size > max_file_bytes():
        raise DocumentTooLargeError(
            f"Document of {size} bytes exceeds the {max_file_bytes()}-byte limit",
            code=FILE_TOO_LARGE,
        )

    actual = sniff_format(head)

    if actual is None:
        if expected == "PDF":
            raise CorruptDocumentError("Invalid or damaged PDF file: no PDF header")

        raise CorruptDocumentError(f"Invalid or damaged {expected} image: bad signature")

    if actual != expected:
        raise FormatMismatchError(
            f"File extension {extension} does not match its {actual} content"
        )

    pages = 1

    if deep:
        pages = _check_pdf(path) if actual == "PDF" else _check_image(path, actual)

    return ValidatedDocument(
        path=path,
        format=actual,
        extension=extension,
        size_bytes=size,
        page_count=pages,
    )
