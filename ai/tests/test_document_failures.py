"""AI-01 M2-2 / M2-12: content-aware validation and the controlled-failure contract.

Every problem with the DOCUMENT gives a schema-valid FAILED result with
UNREADABLE_DOCUMENT:<CODE>; only problems with the CALL raise.
"""

import io
import json

import pymupdf
import pytesseract
import pytest
from PIL import Image

from ai import errors
from ai.errors import (
    CorruptDocumentError,
    DocumentError,
    DocumentNotFoundError,
    DocumentTooLargeError,
    EncryptedDocumentError,
    FormatMismatchError,
    OCRError,
    UnsupportedFormatError,
)
from ai.file_validation import sniff_format, validate_document_file
from ai.ocr_engine import extract_text_from_image
from ai.pipeline import process_document
from ai.schemas import ExecutionStatus, ExtractionResult, Outcome

TEXT_LINES = [
    "Invoice No: INV-1", "Supplier: ABC Supplies", "Invoice Date: 20/10/2026",
    "Currency: EGP", "Description Qty Unit Price Total", "Laptop 2 1500.00 3000.00",
    "Subtotal: 3000.00", "Total: 3000.00",
]


def png_bytes(size=(300, 200)):
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, format="PNG")
    return buffer.getvalue()


def jpg_bytes(size=(300, 200)):
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, format="JPEG")
    return buffer.getvalue()


def text_pdf(path, pages=1, lines=TEXT_LINES):
    with pymupdf.open() as document:
        for _ in range(pages):
            page = document.new_page()
            for index, line in enumerate(lines):
                page.insert_text((56, 60 + index * 16), line, fontsize=10)
        document.save(path)
    return path


def make(tmp_path, name, content):
    path = tmp_path / name
    path.write_bytes(content)
    return path


def encrypted_pdf(tmp_path):
    path = tmp_path / "encrypted.pdf"
    with pymupdf.open() as document:
        document.new_page().insert_text((72, 72), "Invoice No: INV-1")
        document.save(str(path), encryption=pymupdf.PDF_ENCRYPT_AES_256,
                      user_pw="user", owner_pw="owner")
    return path


def blank_pdf(tmp_path):
    path = tmp_path / "blank.pdf"
    with pymupdf.open() as document:
        document.new_page()
        document.save(path)
    return path


# Each case: (builder(tmp_path) -> path, expected code)
CASES = {
    "corrupted_png": (lambda t: make(t, "bad.png", b"\x89PNG\r\n\x1a\n" + b"garbage" * 20), "CORRUPT_FILE"),
    "truncated_png": (lambda t: make(t, "cut.png", png_bytes((800, 600))[:120]), "CORRUPT_FILE"),
    "corrupted_jpg": (lambda t: make(t, "bad.jpg", b"\xff\xd8\xff\xe0" + b"garbage" * 20), "CORRUPT_FILE"),
    "truncated_jpg": (lambda t: make(t, "cut.jpeg", jpg_bytes((800, 600))[:200]), "CORRUPT_FILE"),
    "pdf_disguised_as_png": (lambda t: make(t, "fake.png", text_pdf(t / "real.pdf").read_bytes()), "FORMAT_MISMATCH"),
    "png_disguised_as_pdf": (lambda t: make(t, "fake.pdf", png_bytes()), "FORMAT_MISMATCH"),
    "png_disguised_as_jpg": (lambda t: make(t, "fake.jpg", png_bytes()), "FORMAT_MISMATCH"),
    "jpg_disguised_as_png": (lambda t: make(t, "fake2.png", jpg_bytes()), "FORMAT_MISMATCH"),
    "empty_pdf": (lambda t: make(t, "empty.pdf", b""), "EMPTY_FILE"),
    "empty_png": (lambda t: make(t, "empty.png", b""), "EMPTY_FILE"),
    "garbage_pdf": (lambda t: make(t, "garbage.pdf", b"this is not a pdf at all"), "CORRUPT_FILE"),
    "pdf_header_garbage_body": (lambda t: make(t, "broken.pdf", b"%PDF-1.7\n" + b"\x00garbage" * 50), "CORRUPT_FILE"),
    "encrypted_pdf": (encrypted_pdf, "ENCRYPTED_PDF"),
    "text_file": (lambda t: make(t, "invoice.txt", b"Invoice No: INV-1"), "UNSUPPORTED_FORMAT"),
    "gif_file": (lambda t: make(t, "invoice.gif", b"GIF89a" + b"\x00" * 20), "UNSUPPORTED_FORMAT"),
    "no_extension": (lambda t: make(t, "invoice", png_bytes()), "UNSUPPORTED_FORMAT"),
    "missing_file": (lambda t: t / "does_not_exist.pdf", "FILE_NOT_FOUND"),
    "directory": (lambda t: (t / "folder.pdf").mkdir() or (t / "folder.pdf"), "FILE_NOT_FOUND"),
    "blank_pdf_without_text": (blank_pdf, "NO_TEXT_FOUND"),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_invalid_document_gives_a_controlled_failed_result(tmp_path, case):
    build, code = CASES[case]
    path = build(tmp_path)

    result = process_document(path, "INVOICE")            # never raises

    assert isinstance(result, ExtractionResult)
    assert result.outcome == Outcome.FAILED
    assert result.warnings == [f"UNREADABLE_DOCUMENT:{code}"]
    assert result.extraction.document.error == code
    assert result.extraction.execution == ExecutionStatus.NOT_EXECUTED
    assert result.extraction.review_required is True
    assert "UNREADABLE_DOCUMENT" in result.extraction.review_reasons
    assert all(value is None for value in result.header.model_dump().values())
    assert result.items == [] and result.field_confidence == {}
    # The contract survives a JSON round trip.
    assert ExtractionResult.model_validate_json(result.model_dump_json()) == result


def test_every_failure_code_is_documented_in_the_errors_module():
    codes = {code for _, code in CASES.values()} | {"OCR_UNAVAILABLE", "OCR_TIMEOUT"}

    assert codes <= errors.DOCUMENT_ERROR_CODES | errors.OCR_ERROR_CODES


def test_blank_image_without_text_is_no_text_found(tmp_path, monkeypatch):
    monkeypatch.setattr("ai.text_extraction.extract_text_from_image", lambda image: "")
    path = make(tmp_path, "blank.png", png_bytes())

    result = process_document(path, "PO")

    assert result.warnings == ["UNREADABLE_DOCUMENT:NO_TEXT_FOUND"]
    assert result.extraction.document.format == "PNG"


def test_size_limit_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCFLOW_MAX_FILE_BYTES", "1000")
    path = text_pdf(tmp_path / "big.pdf")

    assert process_document(path, "INVOICE").warnings == ["UNREADABLE_DOCUMENT:FILE_TOO_LARGE"]


def test_page_limit_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCFLOW_MAX_PDF_PAGES", "2")
    path = text_pdf(tmp_path / "long.pdf", pages=3)

    assert process_document(path, "INVOICE").warnings == ["UNREADABLE_DOCUMENT:TOO_MANY_PAGES"]


def test_default_limits_match_the_project_upload_limits(tmp_path):
    from ai.file_validation import max_file_bytes, max_pdf_pages

    assert max_file_bytes() == 10 * 1024 * 1024
    assert max_pdf_pages() == 10
    assert validate_document_file(text_pdf(tmp_path / "ten.pdf", pages=10)).page_count == 10


# ----------------------------------------------------------------------
# OCR failures through the pipeline
# ----------------------------------------------------------------------

@pytest.mark.parametrize("code", ["OCR_UNAVAILABLE", "OCR_TIMEOUT", "OCR_FAILED"])
def test_ocr_failure_on_an_image_is_a_failed_result(tmp_path, monkeypatch, code):
    def broken(image):
        raise OCRError("simulated", code)

    monkeypatch.setattr("ai.text_extraction.extract_text_from_image", broken)

    result = process_document(make(tmp_path, "scan.png", png_bytes()), "INVOICE")

    assert result.outcome == Outcome.FAILED
    assert result.warnings == [f"UNREADABLE_DOCUMENT:{code}"]


def test_ocr_failure_on_one_pdf_page_keeps_the_other_pages_but_blocks_success(tmp_path, monkeypatch):
    path = tmp_path / "mixed.pdf"
    with pymupdf.open() as document:
        page = document.new_page()
        for index, line in enumerate(TEXT_LINES):
            page.insert_text((56, 60 + index * 16), line, fontsize=10)
        document.new_page().insert_image(pymupdf.Rect(50, 50, 350, 250), stream=png_bytes())
        document.save(path)

    def timed_out(image):
        raise OCRError("simulated timeout", "OCR_TIMEOUT")

    monkeypatch.setattr("ai.text_extraction.extract_text_from_image", timed_out)

    result = process_document(path, "INVOICE")

    assert result.header.number == "INV-1"
    assert "OCR_PAGE_FAILED:2:OCR_TIMEOUT" in result.warnings
    assert result.outcome == Outcome.PARTIAL
    assert "INCOMPLETE_TEXT" in result.extraction.review_reasons
    assert result.extraction.document.failed_pages == [2]


@pytest.mark.parametrize(
    ("raised", "code"),
    [
        (pytesseract.TesseractNotFoundError(), "OCR_UNAVAILABLE"),
        (RuntimeError("Tesseract process timeout"), "OCR_TIMEOUT"),
        (pytesseract.TesseractError(1, "engine crashed"), "OCR_FAILED"),
    ],
)
def test_tesseract_errors_map_to_stable_codes(monkeypatch, raised, code):
    def fail(*args, **kwargs):
        raise raised

    monkeypatch.setattr(pytesseract, "image_to_string", fail)

    with pytest.raises(OCRError) as caught:
        extract_text_from_image(Image.new("RGB", (100, 100), "white"))

    assert caught.value.code == code
    assert isinstance(caught.value, RuntimeError)   # backward compatible


# ----------------------------------------------------------------------
# Caller errors raise (they are bugs in the caller, not bad documents)
# ----------------------------------------------------------------------

@pytest.mark.parametrize("document_type", ["RECEIPT", "", None, 7])
def test_invalid_document_type_raises_value_error(tmp_path, document_type):
    with pytest.raises(ValueError):
        process_document(text_pdf(tmp_path / "a.pdf"), document_type)


def test_invalid_mode_raises_value_error(tmp_path):
    with pytest.raises(ValueError):
        process_document(text_pdf(tmp_path / "a.pdf"), "INVOICE", mode="both")


def test_a_non_path_argument_raises_type_error():
    with pytest.raises(TypeError):
        process_document(None, "INVOICE")


# ----------------------------------------------------------------------
# Content-aware validation (usable by the Backend at upload time)
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    ("head", "expected"),
    [
        (b"%PDF-1.7\n", "PDF"),
        (b"\n\n%PDF-1.4", "PDF"),                  # junk before the header is allowed
        (b"\x89PNG\r\n\x1a\n\x00", "PNG"),
        (b"\xff\xd8\xff\xe0\x00", "JPEG"),
        (b"GIF89a", None),
        (b"PK\x03\x04", None),                     # zip / docx
        (b"", None),
    ],
)
def test_sniff_format(head, expected):
    assert sniff_format(head) == expected


@pytest.mark.parametrize("case", sorted(CASES))
def test_validation_raises_a_typed_document_error(tmp_path, case):
    build, code = CASES[case]

    if code == "NO_TEXT_FOUND":
        pytest.skip("a blank but valid PDF passes validation; emptiness is found by reading")

    with pytest.raises(DocumentError) as caught:
        validate_document_file(build(tmp_path))

    assert caught.value.code == code


def test_typed_errors_keep_their_builtin_bases():
    assert issubclass(DocumentNotFoundError, FileNotFoundError)
    for cls in (UnsupportedFormatError, FormatMismatchError, CorruptDocumentError,
                EncryptedDocumentError, DocumentTooLargeError):
        assert issubclass(cls, ValueError)


@pytest.mark.parametrize("name", ["upper.PDF", "upper.Png", "photo.JPEG", "photo.jpeg"])
def test_extensions_are_case_insensitive(tmp_path, name):
    content = text_pdf(tmp_path / "x.pdf").read_bytes() if name.lower().endswith(".pdf") else (
        png_bytes() if name.lower().endswith(".png") else jpg_bytes()
    )

    assert validate_document_file(make(tmp_path, name, content)).size_bytes == len(content)


def test_valid_documents_report_format_and_pages(tmp_path):
    assert validate_document_file(text_pdf(tmp_path / "a.pdf", pages=2)).page_count == 2
    assert validate_document_file(make(tmp_path, "a.png", png_bytes())).format == "PNG"
    assert validate_document_file(make(tmp_path, "a.jpg", jpg_bytes())).format == "JPEG"


def test_failed_results_serialize_to_plain_json(tmp_path):
    result = process_document(tmp_path / "missing.pdf", "PO")
    payload = json.loads(result.model_dump_json())

    assert payload["outcome"] == "FAILED"
    assert payload["extraction"]["document"]["error"] == "FILE_NOT_FOUND"
    assert payload["extraction"]["execution"] == "NOT_EXECUTED"
