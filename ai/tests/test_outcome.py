
"""Tests for final document outcome decisions in DocFlow AI."""

from types import SimpleNamespace

import pytest

from ai.pipeline import process_document
from ai.schemas import DocumentType, Outcome


@pytest.fixture
def run_document(monkeypatch):
    """Run the real extraction logic without Gemini or file I/O."""

    # Disable live Gemini API during these tests.
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "0")

    def run(text, document_type="INVOICE"):
        # Replace PDF/OCR reading with predefined text.
        monkeypatch.setattr(
            "ai.pipeline.extract_document_text",
            lambda path: SimpleNamespace(text=text),
        )

        return process_document(
            "test.pdf",
            document_type,
        )

    return run


def test_success_with_complete_invoice(run_document):
    """Complete invoice should return SUCCESS."""

    text = """
Invoice No: INV-105
Supplier: ABC Supplies
Date: 20/10/2026
Currency: EGP
Description Qty Unit Price Total
Laptop 2 1500.00 3000.00
Subtotal: 3000.00
Total: 3000.00
"""

    result = run_document(text)

    assert result.outcome == Outcome.SUCCESS
    assert result.document_type == DocumentType.INVOICE
    assert len(result.items) == 1
    assert result.items[0].description == "Laptop"
    assert "LINE_ITEMS_NOT_FOUND" not in result.warnings


def test_partial_when_core_field_missing(run_document):
    """Missing a required core field should return PARTIAL."""

    text = """
Invoice No: INV-106
Supplier: ABC Supplies
Currency: EGP
Description Qty Unit Price Total
Mouse 2 100.00 200.00
Total: 200.00
"""

    result = run_document(text)

    assert result.outcome == Outcome.PARTIAL
    assert len(result.items) == 1
    assert result.header.date is None
    assert "MISSING:header.date" in result.warnings


def test_partial_when_items_missing(run_document):
    """Complete header alone is not enough for SUCCESS."""

    text = """
Invoice No: INV-107
Supplier: ABC Supplies
Date: 20/10/2026
Currency: EGP
Total: 3420.00
"""

    result = run_document(text)

    assert result.outcome == Outcome.PARTIAL
    assert result.items == []
    assert "LINE_ITEMS_NOT_FOUND" in result.warnings


def test_failed_when_no_useful_data(run_document):
    """Unrecognized text should produce FAILED."""

    result = run_document(
        "An unrelated document without invoice fields"
    )

    assert result.outcome == Outcome.FAILED
    assert result.items == []
    assert result.header.number is None


def test_calculation_mismatch_prevents_success(run_document):
    """Inconsistent item totals should produce PARTIAL."""

    text = """
Invoice No: INV-108
Supplier: ABC Supplies
Date: 20/10/2026
Currency: EGP
Description Qty Unit Price Total
Laptop 2 1500.00 2800.00
Subtotal: 2800.00
Total: 2800.00
"""

    result = run_document(text)

    assert result.outcome == Outcome.PARTIAL
    assert "LINE_ITEM_CALCULATION_MISMATCH:1" in result.warnings
    assert result.field_confidence["items.0.line_total"] == 0.40


def test_complete_purchase_order_succeeds(run_document):
    """Purchase orders use the same final outcome policy."""

    text = """
Purchase Order Number: PO-105
Supplier: ABC Supplies
Order Date: 20/10/2026
Currency: EGP
Description Qty Unit Price Total
Monitor 2 500.00 1000.00
Subtotal: 1000.00
Total: 1000.00
"""

    result = run_document(text, "PO")

    assert result.document_type == DocumentType.PO
    assert result.outcome == Outcome.SUCCESS
    assert result.header.number == "PO-105"
    assert len(result.items) == 1


def test_gemini_failure_does_not_block_rules_success(
    monkeypatch,
    run_document,
):
    """A failed LLM should not prevent valid rules-only extraction."""

    class FailingGemini:
        def extract_header(self, text, document_type):
            raise RuntimeError("Simulated Gemini failure")

    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "1")

    monkeypatch.setattr(
        "ai.hybrid_extractor.default_header_model",
        lambda: FailingGemini(),
    )

    text = """
Invoice No: INV-109
Supplier: ABC Supplies
Date: 20/10/2026
Currency: EGP
Description Qty Unit Price Total
Laptop 1 1000.00 1000.00
Subtotal: 1000.00
Total: 1000.00
"""

    result = run_document(text)

    assert result.outcome == Outcome.SUCCESS
    assert len(result.items) == 1
    assert result.header.number == "INV-109"
