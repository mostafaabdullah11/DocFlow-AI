
"""Integration tests for line items inside the DocFlow AI pipeline."""

from types import SimpleNamespace

from ai.pipeline import process_document
from ai.schemas import (
    DocumentType,
    ExtractionResult,
    Header,
    Outcome,
)


def run_pipeline_with_mocked_header(
    monkeypatch,
    text,
    document_type=DocumentType.INVOICE,
    warnings=None,
):
    """Run the real line-item pipeline without calling Gemini."""

    # Simulate the text returned by the PDF/OCR stage.
    monkeypatch.setattr(
        "ai.pipeline.extract_document_text",
        lambda path: SimpleNamespace(text=text),
    )

    # Simulate the existing hybrid header extractor.
    def fake_process_text(ocr_text, doc_type):
        return ExtractionResult(
            document_type=doc_type,
            header=Header(
                number="INV-105" if doc_type == DocumentType.INVOICE
                else "PO-105",
                supplier_name="ABC Supplies",
            ),
            items=[],
            field_confidence={"header.number": 0.75},
            ocr_text=ocr_text,
            outcome=Outcome.PARTIAL,
            warnings=(
                ["PHASE1_LINE_ITEMS_NOT_IMPLEMENTED"]
                + list(warnings or [])
            ),
        )

    monkeypatch.setattr(
        "ai.pipeline.process_text",
        fake_process_text,
    )

    return process_document("test.pdf", document_type)


def test_pipeline_extracts_line_items(monkeypatch):
    """The final JSON should contain all recognized products."""

    text = """
Description Qty Unit Price Total
Laptop 2 1500.00 3000.00
Mouse 3 100.00 300.00
Subtotal: 3300.00
"""

    result = run_pipeline_with_mocked_header(
        monkeypatch, text
    )

    assert len(result.items) == 2

    assert result.items[0].line_no == 1
    assert result.items[0].description == "Laptop"
    assert result.items[0].quantity == "2"
    assert result.items[0].line_total == "3000.00"

    assert result.items[1].line_no == 2
    assert result.items[1].description == "Mouse"

    # Rows whose quantity x price = total (AI-01 M2-10 evidence-based score).
    assert result.field_confidence["items.0.line_total"] == 0.85
    assert result.field_confidence["items.1.line_total"] == 0.85

    assert "PHASE1_LINE_ITEMS_NOT_IMPLEMENTED" not in result.warnings


def test_pipeline_detects_calculation_mismatch(monkeypatch):
    """Suspicious row totals should lower confidence and add a warning."""

    text = """
Description Qty Unit Price Total
Laptop 2 1500.00 2800.00
Subtotal: 2800.00
"""

    result = run_pipeline_with_mocked_header(
        monkeypatch, text
    )

    assert len(result.items) == 1
    assert result.items[0].line_total == "2800.00"

    assert result.field_confidence["items.0.line_total"] == 0.40
    assert "LINE_ITEM_CALCULATION_MISMATCH:1" in result.warnings


def test_pipeline_handles_missing_line_items(monkeypatch):
    """A document without recognized rows should produce a warning."""

    text = """
Invoice No: INV-105
Supplier: ABC Supplies
Total: 3420 EGP
"""

    result = run_pipeline_with_mocked_header(
        monkeypatch, text
    )

    assert result.items == []
    assert "LINE_ITEMS_NOT_FOUND" in result.warnings


def test_pipeline_preserves_existing_warnings(monkeypatch):
    """Line-item processing must preserve unrelated warnings."""

    text = """
Description Qty Unit Price Total
Laptop 1 100.00 100.00
Subtotal: 100.00
"""

    result = run_pipeline_with_mocked_header(
        monkeypatch,
        text,
        warnings=["LLM_FALLBACK:ServerError"],
    )

    assert "LLM_FALLBACK:ServerError" in result.warnings
    assert result.header.number == "INV-105"
    assert result.field_confidence["header.number"] == 0.75


def test_pipeline_supports_purchase_orders(monkeypatch):
    """The same line-item extractor should work with purchase orders."""

    text = """
Purchase Order Number: PO-105
Description Qty Unit Price Total
Monitor 2 500.00 1000.00
Subtotal: 1000.00
"""

    result = run_pipeline_with_mocked_header(
        monkeypatch,
        text,
        document_type=DocumentType.PO,
    )

    assert result.document_type == DocumentType.PO
    assert result.header.number == "PO-105"
    assert len(result.items) == 1
    assert result.items[0].description == "Monitor"
    assert result.items[0].line_total == "1000.00"
