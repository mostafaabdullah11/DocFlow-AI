"""Sprint 1.1 schema-only tests; no database or HTTP required."""

import pytest
from pydantic import ValidationError

from app.schemas.documents import (
    DocumentType, ExtractionMethod, ExtractionOutcome, ExtractionResult,
    FieldConfidence, InvoiceData, LineItem, PurchaseOrderData,
)


def test_invoice_round_trip_decimal_strings():
    result = ExtractionResult(
        document_type=DocumentType.INVOICE,
        outcome=ExtractionOutcome.SUCCESS,
        method=ExtractionMethod.MOCK,
        invoice=InvoiceData(
            invoice_number="INV-1",
            line_items=[LineItem(description="Part", quantity="2", unit_price="10.25", line_total="20.50")],
            total_amount="20.50",
        ),
        confidences=[FieldConfidence(field="invoice_number", score=0.8)],
    )
    payload = result.model_dump(mode="json")
    assert payload["invoice"]["total_amount"] == "20.50"
    assert payload["invoice"]["line_items"][0]["quantity"] == "2"
    assert payload["purchase_order"] is None


def test_po_success():
    result = ExtractionResult(
        document_type="PO", outcome="SUCCESS", method="MOCK",
        purchase_order=PurchaseOrderData(po_number="PO-22", total_amount="100.00"),
    )
    assert result.document_type == DocumentType.PO


def test_mismatched_data_rejected():
    with pytest.raises(ValidationError):
        ExtractionResult(document_type="INVOICE", outcome="SUCCESS", method="MOCK", purchase_order=PurchaseOrderData())


def test_success_requires_payload():
    with pytest.raises(ValidationError):
        ExtractionResult(document_type="PO", outcome="SUCCESS", method="MOCK")


def test_invalid_confidence_rejected():
    with pytest.raises(ValidationError):
        FieldConfidence(field="supplier_name", score=1.2)


def test_negative_amount_rejected():
    with pytest.raises(ValidationError):
        LineItem(description="Part", unit_price="-5")
