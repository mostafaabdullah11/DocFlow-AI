"""AI-01 M2-14 / M2-15: the interface the Backend calls, exercised the way the
Backend adapter calls it (bytes -> temporary file with the upload's suffix ->
process_document(file_path=..., document_type=...)). No Backend code is
imported: the AI module must work without it and without a database.
"""

import ast
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

import pytest

from hybrid_helpers import StubModel, document, field, item

from ai import invoice_extractor, po_extractor
from ai.pipeline import process_document
from ai.schemas import (
    DocumentType,
    ExecutionStatus,
    ExtractionMode,
    ExtractionResult,
    Outcome,
    TextSource,
)

ROOT = Path(__file__).resolve().parents[2]
DOCUMENTS = ROOT / "ai-eval" / "documents"
SAMPLES = ROOT / "docs" / "ai" / "samples"
MONEY = re.compile(r"-?\d+\.\d{2}")


def tesseract_installed():
    return bool(
        os.getenv("TESSERACT_CMD")
        or shutil.which("tesseract")
        or Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe").is_file()
    )


requires_tesseract = pytest.mark.skipif(not tesseract_installed(), reason="Tesseract OCR is not installed")


def via_upload(content: bytes, file_name: str, document_type: str, **kwargs) -> ExtractionResult:
    """What the Backend adapter does: write the upload to a temp file and call the AI."""

    suffix = Path(file_name).suffix.lower()
    handle = tempfile.NamedTemporaryFile(suffix=suffix, prefix="docflow_ai_", delete=False)
    try:
        handle.write(content)
        handle.close()
        return process_document(file_path=Path(handle.name), document_type=document_type, **kwargs)
    finally:
        Path(handle.name).unlink(missing_ok=True)


def assert_contract(result: ExtractionResult) -> dict:
    payload = json.loads(result.model_dump_json())

    assert set(payload) == {
        "document_type", "header", "items", "field_confidence", "ocr_text",
        "outcome", "warnings", "extraction",
    }
    assert payload["outcome"] in {"SUCCESS", "PARTIAL", "FAILED"}
    for name in ("subtotal", "tax_amount", "discount_amount", "total_amount"):
        value = payload["header"][name]
        assert value is None or (isinstance(value, str) and MONEY.fullmatch(value))
    for item in payload["items"]:
        for name in ("unit_price", "line_total"):
            assert item[name] is None or MONEY.fullmatch(item[name])
        assert item["quantity"] is None or isinstance(item["quantity"], str)
    for key, score in payload["field_confidence"].items():
        assert re.fullmatch(r"header\.\w+|items\.\d+\.\w+", key)
        assert 0 <= score <= 1
    assert all(isinstance(warning, str) for warning in payload["warnings"])
    assert isinstance(payload["extraction"]["review_required"], bool)
    assert ExtractionResult.model_validate(payload) == result
    return payload


# ----------------------------------------------------------------------
# The documented call
# ----------------------------------------------------------------------

def test_valid_invoice_with_the_documented_keyword_call():
    result = process_document(file_path=str(DOCUMENTS / "invoice_noisy_09.pdf"),
                              document_type="INVOICE")
    payload = assert_contract(result)

    assert result.outcome == Outcome.SUCCESS
    assert payload["header"]["number"] == "INV-NOISE-009"
    assert payload["extraction"]["mode"] == "RULES_ONLY"
    assert payload["extraction"]["document"]["text_source"] == "PDF_TEXT"


def test_valid_purchase_order_via_an_upload():
    result = via_upload((DOCUMENTS / "po_discount_03.pdf").read_bytes(), "order.pdf", "PO")

    assert_contract(result)
    assert result.document_type == DocumentType.PO
    assert result.header.number == "PO-DISC-003"
    assert result.outcome == Outcome.SUCCESS


@requires_tesseract
def test_scanned_document_via_an_upload():
    result = via_upload((DOCUMENTS / "po_scanned_05.pdf").read_bytes(), "scan.pdf", "PO")

    assert_contract(result)
    assert result.extraction.document.text_source == TextSource.OCR
    assert result.header.total_amount == "441.00"


@requires_tesseract
def test_partial_extraction_is_reported_with_review():
    result = via_upload((DOCUMENTS / "invoice_jpg_lowq_13.jpg").read_bytes(), "photo.jpg", "INVOICE")

    assert_contract(result)
    assert result.outcome == Outcome.PARTIAL
    assert result.extraction.review_required
    assert any(w.startswith("MISSING:items.") for w in result.warnings)


def test_missing_fields_are_null_with_warnings(tmp_path):
    import pymupdf

    path = tmp_path / "sparse.pdf"
    with pymupdf.open() as document:
        page = document.new_page()
        for index, line in enumerate(["Invoice No: INV-77", "Description Qty Unit Price Total",
                                      "Cable 2 5.00 10.00", "Total: 10.00"]):
            page.insert_text((56, 60 + index * 16), line, fontsize=10)
        document.save(path)

    result = process_document(path, "INVOICE")
    assert_contract(result)

    assert result.header.supplier_name is None and result.header.date is None
    assert {"MISSING:header.supplier_name", "MISSING:header.date",
            "MISSING:header.currency"} <= set(result.warnings)
    assert result.outcome == Outcome.PARTIAL
    assert "MISSING_CORE_FIELD" in result.extraction.review_reasons


def test_failed_extraction_via_an_upload_does_not_raise():
    result = via_upload(b"%PDF-1.4 truncated", "broken.pdf", "INVOICE")
    payload = assert_contract(result)

    assert payload["outcome"] == "FAILED"
    assert payload["warnings"] == ["UNREADABLE_DOCUMENT:CORRUPT_FILE"]
    assert payload["extraction"]["execution"] == "NOT_EXECUTED"


def test_rules_only_is_the_default_and_hybrid_works_with_a_mocked_gemini():
    path = DOCUMENTS / "invoice_with_items_01.pdf"

    mocked = StubModel(document(
        document_type="INVOICE",
        number=field("INV-EVAL-001", "Invoice No: INV-EVAL-001"),
        supplier_name=field("ABC Supplies", "Supplier: ABC Supplies"),
        total_amount=field("3420.00", "Total: 3420.00"),
        items=[item("Laptop", "2", "1500.00", "3000.00")],
    ))

    rules = process_document(path, "INVOICE")
    hybrid = process_document(path, "INVOICE", mode="hybrid", llm=mocked)

    assert rules.extraction.execution == ExecutionStatus.RULES_ONLY
    assert mocked.calls == 1
    assert hybrid.extraction.mode == ExtractionMode.HYBRID
    assert hybrid.extraction.execution == ExecutionStatus.HYBRID_COMPLETED
    assert hybrid.extraction.field_sources["header.number"].value == "BOTH_AGREE"
    assert hybrid.header == rules.header and hybrid.items == rules.items
    assert_contract(hybrid)


def test_confidence_and_warning_metadata_are_consistent():
    result = process_document(DOCUMENTS / "invoice_noisy_09.pdf", "INVOICE")

    scored = {key.split(".")[1] for key in result.field_confidence if key.startswith("header.")}
    present = {name for name, value in result.header.model_dump().items() if value is not None}
    assert scored == present                     # a score exactly for every present value
    assert result.extraction.review_required == bool(result.extraction.review_reasons)


# ----------------------------------------------------------------------
# Invoice / PO entry points (M2-14)
# ----------------------------------------------------------------------

def without_timings(payload):
    """Wall-clock latencies differ between two identical runs; nothing else may."""

    for source in ("rules", "gemini"):
        payload["extraction"][source]["latency_ms"] = None
    return payload


def test_invoice_and_po_facades_are_thin_wrappers():
    invoice = invoice_extractor.extract_invoice(DOCUMENTS / "invoice_noisy_09.pdf")
    order = po_extractor.extract_purchase_order(DOCUMENTS / "po_discount_03.pdf")

    assert without_timings(invoice.model_dump(mode="json")) == without_timings(
        process_document(DOCUMENTS / "invoice_noisy_09.pdf", "INVOICE").model_dump(mode="json"))
    assert order.document_type == DocumentType.PO and order.header.number == "PO-DISC-003"
    assert invoice_extractor.extract_invoice_header("Invoice No: INV-9\n").header.number == "INV-9"
    assert po_extractor.extract_purchase_order_header("PO Number: PO-9\n").header.number == "PO-9"


def test_facades_contain_no_extraction_logic():
    for module in ("invoice_extractor.py", "po_extractor.py"):
        tree = ast.parse((ROOT / "ai" / module).read_text(encoding="utf-8"))
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
        assert all(len(function.body) <= 2 for function in functions), module
        assert not any(isinstance(node, (ast.For, ast.While)) for node in ast.walk(tree)), module


# ----------------------------------------------------------------------
# Independence and samples
# ----------------------------------------------------------------------

def test_the_ai_module_does_not_depend_on_backend_or_database_code():
    forbidden = re.compile(r"^\s*(?:from|import)\s+(?:app|backend|sqlalchemy|psycopg\w*|fastapi)\b",
                           re.MULTILINE)

    for path in (ROOT / "ai").glob("*.py"):
        assert not forbidden.search(path.read_text(encoding="utf-8")), path.name


@pytest.mark.parametrize("sample", sorted(p.name for p in SAMPLES.glob("*.json")))
def test_handoff_samples_are_valid_results(sample):
    data = json.loads((SAMPLES / sample).read_text(encoding="utf-8"))

    assert {"request", "response"} <= set(data)
    ExtractionResult.model_validate(data["response"])


@pytest.mark.parametrize("sample, file, kind", [
    ("invoice_pdf_success.json", "invoice_noisy_09.pdf", "INVOICE"),
    ("po_pdf_success.json", "po_discount_03.pdf", "PO"),
])
def test_text_layer_samples_match_what_the_pipeline_returns_today(sample, file, kind):
    """The samples are real outputs; drop timings, everything else must match."""

    stored = without_timings(json.loads((SAMPLES / sample).read_text(encoding="utf-8"))["response"])
    current = without_timings(process_document(DOCUMENTS / file, kind).model_dump(mode="json"))

    assert stored == current
