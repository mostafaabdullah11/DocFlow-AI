
"""Tests for the Sprint 1.1 Fake AI Adapter."""

import pytest
from pydantic import ValidationError

from app.integrations.ai_adapter import AIAdapter
from app.integrations.fake_ai_adapter import FakeAIAdapter
from app.schemas.documents import (
    DocumentType,
    ExtractionMethod,
    ExtractionOutcome,
    ExtractionResult,
    WarningCode,
)


@pytest.mark.parametrize("document_type", [
    DocumentType.INVOICE,
    DocumentType.PO,
])
def test_successful_extraction(document_type):
    adapter = FakeAIAdapter()

    result = adapter.extract(
        b"sample document",
        "sample.pdf",
        document_type,
    )

    assert isinstance(result, ExtractionResult)
    assert result.document_type == document_type
    assert result.outcome == ExtractionOutcome.SUCCESS
    assert result.method == ExtractionMethod.MOCK
    assert result.warnings == []

    if document_type == DocumentType.INVOICE:
        assert result.invoice is not None
        assert result.purchase_order is None
        assert result.invoice.invoice_number == "INV-MOCK-001"
        assert str(result.invoice.total_amount) == "342.00"
    else:
        assert result.purchase_order is not None
        assert result.invoice is None
        assert result.purchase_order.po_number == "PO-MOCK-001"
        assert str(result.purchase_order.total_amount) == "300.00"


@pytest.mark.parametrize("document_type", [
    DocumentType.INVOICE,
    DocumentType.PO,
])
def test_partial_extraction(document_type):
    adapter = FakeAIAdapter(scenario="PARTIAL")

    result = adapter.extract(
        b"sample document",
        "sample.pdf",
        document_type,
    )

    assert result.outcome == ExtractionOutcome.PARTIAL
    assert result.method == ExtractionMethod.MOCK
    assert len(result.warnings) == 1
    assert result.warnings[0].code == WarningCode.MISSING_FIELD
    assert result.warnings[0].field == "supplier_name"

    payload = (
        result.invoice
        if document_type == DocumentType.INVOICE
        else result.purchase_order
    )

    assert payload is not None
    assert payload.supplier_name is None


@pytest.mark.parametrize("document_type", [
    DocumentType.INVOICE,
    DocumentType.PO,
])
def test_failed_extraction(document_type):
    adapter = FakeAIAdapter(scenario="FAILED")

    result = adapter.extract(
        b"sample document",
        "sample.pdf",
        document_type,
    )

    assert result.outcome == ExtractionOutcome.FAILED
    assert result.method == ExtractionMethod.MOCK
    assert result.invoice is None
    assert result.purchase_order is None
    assert result.warnings[0].code == WarningCode.UNREADABLE_DOCUMENT


def test_empty_document_rejected():
    adapter = FakeAIAdapter()

    with pytest.raises(ValueError, match="Document content cannot be empty"):
        adapter.extract(b"", "invoice.pdf", DocumentType.INVOICE)


def test_empty_filename_rejected():
    adapter = FakeAIAdapter()

    with pytest.raises(ValueError, match="File name cannot be empty"):
        adapter.extract(b"data", "  ", DocumentType.INVOICE)


def test_invalid_scenario_rejected():
    with pytest.raises(ValueError, match="Unsupported scenario"):
        FakeAIAdapter(scenario="UNKNOWN")


def test_invalid_document_type_rejected():
    adapter = FakeAIAdapter()

    with pytest.raises(ValueError):
        adapter.extract(b"data", "invoice.pdf", "UNKNOWN")


def test_adapter_implements_interface():
    adapter = FakeAIAdapter()

    assert isinstance(adapter, AIAdapter)


def test_decimal_serialization():
    adapter = FakeAIAdapter()

    result = adapter.extract(
        b"data",
        "invoice.pdf",
        DocumentType.INVOICE,
    )

    payload = result.model_dump(mode="json")

    assert payload["invoice"]["total_amount"] == "342.00"
    assert payload["invoice"]["line_items"][0]["unit_price"] == "150.00"
    assert payload["method"] == "MOCK"
