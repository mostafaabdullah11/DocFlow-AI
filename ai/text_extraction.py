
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

import os

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pymupdf
from PIL import Image

from ai import arabic_ocr
from ai.errors import CorruptDocumentError, DocumentError, OCRError
from ai.file_validation import (
    SUPPORTED_EXTENSIONS,
    ValidatedDocument,
    validate_document_file,
)
from ai.ocr_engine import (
    build_confidence_index,
    detect_script,
    extract_text_from_image,
    extract_words_with_confidence,
    ocr_languages_for,
)
from ai.pdf_reader import read_pdf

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
    # AI-02 (contract v2): word boxes normalized to the page (0-1, top-left
    # origin) as dicts {text, conf, bbox, line}; empty when unavailable.
    boxes: tuple = ()
    # Tesseract languages used for this page ('eng', 'ara+eng'); None if no OCR.
    ocr_language: str | None = None
    # A language model the page needed but that is not installed ('ara').
    missing_language: str | None = None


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


# Mean OCR word confidence below which a page is checked for a non-Latin script.
SCRIPT_CHECK_CONFIDENCE = 75.0


def _ocr_words(image: Image.Image, language: str | None = None,
               tessdata_dir: str = "") -> tuple[tuple[tuple[str, float], ...], tuple]:
    """Best-effort (word confidences, word boxes); a failure never affects the text."""

    boxes: list = []
    folder = {"tessdata_dir": tessdata_dir} if tessdata_dir else {}

    try:
        if language is None:
            words = extract_words_with_confidence(image, boxes_out=boxes)
        else:
            words = extract_words_with_confidence(image, language=language, boxes_out=boxes, **folder)
        return tuple(words), tuple(boxes)
    except Exception:
        return (), ()


def _arabic_retry(image: Image.Image, words) -> tuple[str | None, str | None]:
    """(languages to re-run OCR with, missing language) for a page that may be Arabic.

    Only pages read poorly by the English model are checked (one OSD call),
    so clean English pages cost nothing extra.
    """

    if not words:
        return None, None

    mean = sum(score for _, score in words) / len(words)

    if mean >= SCRIPT_CHECK_CONFIDENCE:
        return None, None

    script = detect_script(image)

    if script != "Arabic":
        return None, None

    languages, missing = ocr_languages_for(script)
    return (languages if languages != "eng" else None), missing


# AI-02-C (docs/ARABIC_OCR_AI_02_C_FINAL_FIX_REPORT.md), each measured on
# train/dev and a development pool, never on the held-out split:
# * the Arabic pass reads with the repository's standard tessdata 'ara'
#   (arabic_ocr.ARABIC_MODEL) in place of the system's variant;
# * USE_NUMERAL_MODEL: the numeral model reads Arabic-Indic digits;
# * MERGE_SPLIT_NUMBERS: Arabic-digit amounts split into several words are
#   joined and their separators regrouped;
# * FUSE_LATIN_NUMBERS: digits the Arabic model dropped from Latin numbers are
#   restored from the English pass of the same page.
USE_NUMERAL_MODEL = True
MERGE_SPLIT_NUMBERS = True
FUSE_LATIN_NUMBERS = True


def _arabic_pass(image: Image.Image, text: str, words, boxes):
    """(text, language, words, boxes, missing language) after the Arabic retry.

    ``text``, ``words`` and ``boxes`` are the English pass. Pages that are
    not Arabic, or whose Arabic re-read fails, keep the English pass.
    """

    language, missing = "eng", None

    if not boxes:
        return text, language, words, boxes, missing

    retry, missing = _arabic_retry(image, words)

    if not retry:
        return text, language, words, boxes, missing

    from ai.ocr_engine import pytesseract

    choice = arabic_ocr.arabic_tessdata_dir(str(pytesseract.pytesseract.tesseract_cmd),
                                            tuple(retry.split("+")), numeral=USE_NUMERAL_MODEL)
    folder = ""
    if choice is not None:
        folder, numeral = choice
        if numeral:
            retry = f"{retry}+{arabic_ocr.NUMERAL_LANGUAGE}"
    options = {"tessdata_dir": folder} if folder else {}

    try:
        arabic_text = extract_text_from_image(image, language=retry, **options)
    except OCRError:
        arabic_text = ""

    if not arabic_text:
        return text, language, words, boxes, missing

    arabic_words, arabic_boxes = _ocr_words(image, language=retry, tessdata_dir=folder or "")

    arabic_text, arabic_words, arabic_boxes = arabic_ocr.correct_arabic_page(
        arabic_text, arabic_words, arabic_boxes, boxes,
        fuse=FUSE_LATIN_NUMBERS, merge=MERGE_SPLIT_NUMBERS,
    )

    return arabic_text, retry, arabic_words, arabic_boxes, missing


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
        words, boxes = _ocr_words(image)
        ocr_text, language, words, boxes, missing = _arabic_pass(image, ocr_text, words, boxes)

        return ExtractedPage(
            page_number=page_number,
            text=ocr_text,
            source="ocr",
            words=words,
            boxes=boxes,
            ocr_language=language,
            missing_language=missing,
        )

    return ExtractedPage(
        page_number=page_number,
        text=fallback_text,
        source="embedded" if fallback_text else "empty",
    )


def _is_arabic_letter(ch: str) -> bool:
    code = ord(ch)
    return 0x0621 <= code <= 0x064A or 0xFB50 <= code <= 0xFDFF or 0xFE70 <= code <= 0xFEFC


def _pdf_word_boxes(page) -> tuple:
    """Word boxes of an embedded text layer, normalized like the OCR boxes.

    Built from character positions rather than ``get_text("words")``:

    * PDF producers often place a label and its value as separate text
      objects with no space character between them, which ``words`` joins
      into one word spanning the gap. Here a word ends where the gap
      between neighbouring characters exceeds 0.15 x the font size.
    * Right-to-left text is stored in logical order by some producers and in
      visual order by others, and mixed Arabic/number runs are often stored
      out of order. Characters are therefore ordered by position: words with
      Arabic letters right-to-left, numbers and Latin words left-to-right,
      which is how the page reads.
    """

    try:
        width, height = page.rect.width, page.rect.height
        if not width or not height:
            return ()
        boxes = []
        raw = page.get_text("rawdict", sort=False)

        for block_number, block in enumerate(raw.get("blocks", [])):
            for line_number, line in enumerate(block.get("lines", [])):
                chars = []
                for span in line.get("spans", []):
                    size = span.get("size") or 10.0
                    for char in span.get("chars", []):
                        if char.get("c"):
                            chars.append((char["c"], tuple(char["bbox"]), size, len(chars)))
                if line.get("dir", (1, 0))[0] < 0.9:      # rotated text: keep stored order
                    ordered = chars
                else:
                    ordered = sorted(chars, key=lambda item: ((item[1][0] + item[1][2]) / 2, item[3]))

                words: list[list] = []
                current: list = []
                previous = None
                for c, bbox, size, index in ordered:
                    # Space characters are not used as separators: their boxes
                    # can overlap neighbouring glyphs in shaped right-to-left
                    # runs. A word ends at a visible gap instead (a space is
                    # about 0.28 em wide, letters of a word touch).
                    if c.isspace():
                        continue
                    if previous is not None and bbox[0] - previous[2] > 0.15 * size:
                        words.append(current)
                        current = []
                    current.append((c, bbox, index))
                    previous = bbox if previous is None or bbox[2] > previous[2] else previous
                if current:
                    words.append(current)

                for word in words:
                    letters = sum(_is_arabic_letter(c) for c, _, _ in word)
                    if letters and letters * 2 >= sum(c.isalpha() for c, _, _ in word):
                        # right-to-left: from the right edge; a ligature's
                        # characters share a box and keep their stored order
                        word = sorted(word, key=lambda item: (-(item[1][0] + item[1][2]) / 2, item[2]))
                    text = "".join(c for c, _, _ in word)
                    if not text.strip():
                        continue
                    x0 = min(b[0] for _, b, _ in word); y0 = min(b[1] for _, b, _ in word)
                    x1 = max(b[2] for _, b, _ in word); y1 = max(b[3] for _, b, _ in word)
                    boxes.append({
                        "text": text,
                        "conf": None,
                        "bbox": (
                            round(max(0.0, x0 / width), 5), round(max(0.0, y0 / height), 5),
                            round(min(1.0, x1 / width), 5), round(min(1.0, y1 / height), 5),
                        ),
                        "line": (block_number, 0, line_number),
                    })

        return tuple(boxes)
    except Exception:  # boxes are best-effort evidence, never a reason to fail
        return ()


OCR_WORKERS_DEFAULT = 2


def _ocr_workers(jobs: int) -> int:
    """Bounded OCR parallelism: DOCFLOW_OCR_WORKERS (default 2, max 8), never more than the pages."""

    try:
        configured = int(os.getenv("DOCFLOW_OCR_WORKERS", OCR_WORKERS_DEFAULT))
    except ValueError:
        configured = OCR_WORKERS_DEFAULT
    return max(1, min(configured, 8, jobs))


def _extract_pdf(document: ValidatedDocument) -> TextExtractionResult:
    """Read embedded text and OCR pages needing recognition."""

    path = document.path

    try:
        pdf_result = read_pdf(path)
        extracted_pages = []

        ocr_jobs: list[tuple[int, Image.Image, int, str]] = []   # (slot, image, page, embedded text)

        with pymupdf.open(str(path), filetype="pdf") as pdf:
            for page_data in pdf_result.pages:
                text = page_data.text

                if not page_data.needs_ocr:
                    # Only pages without a usable text layer are OCRed (AI-02-K).
                    extracted_pages.append(ExtractedPage(
                        page_number=page_data.page_number,
                        text=text,
                        source="embedded" if text else "empty",
                        boxes=_pdf_word_boxes(pdf[page_data.page_number - 1]),
                    ))
                    continue

                # Convert the PDF page to a Pillow image, once, at OCR_DPI.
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
                extracted_pages.append(None)   # filled below, page order is kept
                ocr_jobs.append((len(extracted_pages) - 1, image, page_data.page_number, text))

        # OCR the rendered pages; several pages run in a bounded thread pool
        # (Tesseract is a separate process, so threads overlap real work).
        workers = _ocr_workers(len(ocr_jobs))
        if workers > 1:
            from concurrent.futures import ThreadPoolExecutor

            with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="docflow-ocr") as pool:
                futures = [(slot, pool.submit(_ocr_page, number, image, text))
                           for slot, image, number, text in ocr_jobs]
                for slot, future in futures:
                    extracted_pages[slot] = future.result()
        else:
            for slot, image, number, text in ocr_jobs:
                extracted_pages[slot] = _ocr_page(number, image, text)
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
    words, boxes = _ocr_words(rgb) if text else ((), ())
    language, missing = ("eng" if text else None), None

    if text:
        text, language, words, boxes, missing = _arabic_pass(rgb, text, words, boxes)

    return TextExtractionResult(
        file_path=str(document.path),
        pages=[
            ExtractedPage(
                page_number=1,
                text=text,
                source="ocr" if text else "empty",
                words=words,
                boxes=boxes,
                ocr_language=language,
                missing_language=missing,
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
