"""Typed errors for documents that cannot be read, with stable codes. No I/O.

Two families, deliberately kept apart:

* ``DocumentError`` (a ``ValueError``): the *file* is the problem - missing,
  empty, damaged, encrypted, too large, or not the format it claims to be.
* ``OCRError`` (a ``RuntimeError``): the *OCR runtime* failed - Tesseract is
  missing, timed out, or crashed.

``ai.pipeline.process_document`` turns both into a schema-valid ``FAILED``
result carrying the code (see docs/ai/extraction-contract.md). Lower-level
functions such as ``ai.text_extraction.extract_document_text`` raise them.

The codes are part of the Backend contract. Messages are for logs only: they
may contain a file path and must not be shown to end users verbatim.
"""
from __future__ import annotations

# Document (input) failure codes.
FILE_NOT_FOUND = "FILE_NOT_FOUND"
READ_ERROR = "READ_ERROR"
EMPTY_FILE = "EMPTY_FILE"
FILE_TOO_LARGE = "FILE_TOO_LARGE"
TOO_MANY_PAGES = "TOO_MANY_PAGES"
UNSUPPORTED_FORMAT = "UNSUPPORTED_FORMAT"
FORMAT_MISMATCH = "FORMAT_MISMATCH"
CORRUPT_FILE = "CORRUPT_FILE"
ENCRYPTED_PDF = "ENCRYPTED_PDF"
NO_TEXT_FOUND = "NO_TEXT_FOUND"

# OCR runtime failure codes.
OCR_UNAVAILABLE = "OCR_UNAVAILABLE"
OCR_TIMEOUT = "OCR_TIMEOUT"
OCR_FAILED = "OCR_FAILED"

DOCUMENT_ERROR_CODES = frozenset({
    FILE_NOT_FOUND, READ_ERROR, EMPTY_FILE, FILE_TOO_LARGE, TOO_MANY_PAGES,
    UNSUPPORTED_FORMAT, FORMAT_MISMATCH, CORRUPT_FILE, ENCRYPTED_PDF, NO_TEXT_FOUND,
})
OCR_ERROR_CODES = frozenset({OCR_UNAVAILABLE, OCR_TIMEOUT, OCR_FAILED})


class DocumentError(ValueError):
    """The document cannot be processed. ``code`` is a stable failure code."""

    default_code = CORRUPT_FILE

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code or self.default_code


class DocumentNotFoundError(DocumentError, FileNotFoundError):
    """The path does not exist or is not a regular file."""

    default_code = FILE_NOT_FOUND


class UnsupportedFormatError(DocumentError):
    """The extension is not PDF/JPG/JPEG/PNG."""

    default_code = UNSUPPORTED_FORMAT


class FormatMismatchError(DocumentError):
    """The content is a supported format, but not the one the extension claims."""

    default_code = FORMAT_MISMATCH


class CorruptDocumentError(DocumentError):
    """The file is empty, truncated, or cannot be parsed as its format."""

    default_code = CORRUPT_FILE


class EncryptedDocumentError(DocumentError):
    """The PDF needs a password to open."""

    default_code = ENCRYPTED_PDF


class DocumentTooLargeError(DocumentError):
    """The file, image or page count exceeds the configured limit."""

    default_code = FILE_TOO_LARGE


class OCRError(RuntimeError):
    """Tesseract could not produce text. ``code`` is a stable failure code."""

    def __init__(self, message: str, code: str = OCR_FAILED) -> None:
        super().__init__(message)
        self.code = code
