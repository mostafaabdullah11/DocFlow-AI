from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from pydantic import ValidationError

from app.integrations.real_ai_adapter import map_ai_output
from app.schemas.workflow import EditableDocumentData
from app.schemas.workspace import (
    StoredExtraction,
    StoredInvoice,
    StoredLineItem,
    StoredPurchaseOrder,
)
from app.services.matching_service import compare_documents, fingerprint
from app.services.processing_service import failure_output, fake_output


def sample_ai_payload():
    return {
        "document_type": "INVOICE",
        "outcome": "SUCCESS",
        "header": {
            "number": "INV-100",
            "supplier_name": "Test Supplier",
            "date": "2026-11-30",
            "currency": "EGP",
            "subtotal": "100.00",
            "tax_amount": "10.00",
            "discount_amount": "0.00",
            "total_amount": "110.00",
        },
        "items": [
            {
                "line_no": 1,
                "description": "Office supplies",
                "quantity": "2",
                "unit_price": "50.00",
                "line_total": "100.00",
            }
        ],
        "field_confidence": {
            "number": 0.96,
            "total_amount": 0.92,
            "supplier_name": 0.88,
        },
        "warnings": [],
        "ocr_text": "Synthetic test document",
        "extraction": {
            "document": {
                "text_source": "PDF_TEXT",
            },
            "review_reasons": [],
        },
    }


def test_real_adapter_mapping():

    output = map_ai_output(sample_ai_payload(), "INVOICE")

    assert output.outcome == "SUCCESS"
    assert output.method == "PDF_TEXT"
    assert output.data is not None
    assert output.data.number == "INV-100"
    assert output.data.total_amount == Decimal("110.00")
    assert output.confidences["invoice_number"] == 0.96
    assert output.data.items[0].quantity == Decimal("2")
    assert output.raw["is_mock"] is False
    assert "ocr_text" not in output.raw["ai_payload"]


def test_ai_adapter_uses_ocr_method():

    payload = sample_ai_payload()
    payload["extraction"]["document"]["text_source"] = "OCR"

    output = map_ai_output(payload, "INVOICE")

    assert output.method == "OCR"


def test_ai_adapter_preserves_negative_values():

    payload = sample_ai_payload()
    payload["header"]["total_amount"] = "-20.00"

    output = map_ai_output(payload, "INVOICE")

    assert output.data is not None
    assert output.data.total_amount == Decimal("-20.00")


def test_ai_adapter_rejects_wrong_document_type():

    with pytest.raises(ValueError):
        map_ai_output(sample_ai_payload(), "PO")


def test_failed_extraction_supports_manual_entry():

    payload = sample_ai_payload()
    payload["outcome"] = "FAILED"
    payload["warnings"] = ["UNREADABLE_DOCUMENT:OCR_FAILED"]

    output = map_ai_output(payload, "INVOICE")

    assert output.data is None
    assert output.outcome == "FAILED"
    assert output.warnings[0]["code"] == "UNREADABLE_DOCUMENT"


def test_processing_failure_contract():

    result = failure_output()

    assert result.outcome == "FAILED"
    assert result.data is None
    assert result.raw["is_mock"] is False


def test_fake_adapter_is_explicitly_marked():

    result = fake_output(
        b"mock content",
        "invoice.pdf",
        "INVOICE",
    )

    assert result.method == "MOCK"
    assert result.raw["is_mock"] is True
    assert result.data is not None


def test_decimal_precision_is_validated():

    with pytest.raises(ValidationError):
        EditableDocumentData(total_amount="100.123")

    with pytest.raises(ValidationError):
        EditableDocumentData(total_amount="NaN")


def test_currency_normalization():

    data = EditableDocumentData(currency="egp")

    assert data.currency == "EGP"

    with pytest.raises(ValidationError):
        EditableDocumentData(currency="123")


def documents(
    *,
    invoice_price="50.00",
    invoice_total="100.00",
    po_price="50.00",
    po_total="100.00",
):

    company = uuid4()

    invoice = SimpleNamespace(
        company_id=company,
        document_type="INVOICE",
        extraction=StoredExtraction(
            document_type="INVOICE",
            outcome="SUCCESS",
            invoice=StoredInvoice(
                invoice_number="INV-100",
                supplier_name="Test Supplier",
                invoice_date=date(2026, 11, 30),
                currency="EGP",
                total_amount=Decimal(invoice_total),
                line_items=[
                    StoredLineItem(
                        description="Office supplies",
                        quantity=Decimal("2"),
                        unit_price=Decimal(invoice_price),
                        line_total=Decimal(invoice_total),
                    )
                ],
            ),
        ),
    )

    po = SimpleNamespace(
        company_id=company,
        document_type="PO",
        extraction=StoredExtraction(
            document_type="PO",
            outcome="SUCCESS",
            purchase_order=StoredPurchaseOrder(
                po_number="PO-100",
                supplier_name=" test supplier ",
                order_date=date(2026, 11, 29),
                currency="EGP",
                total_amount=Decimal(po_total),
                line_items=[
                    StoredLineItem(
                        description="OFFICE SUPPLIES",
                        quantity=Decimal("2"),
                        unit_price=Decimal(po_price),
                        line_total=Decimal(po_total),
                    )
                ],
            ),
        ),
    )

    return invoice, po


def test_identical_business_data_matches():

    invoice, po = documents()

    result = compare_documents(invoice, po)

    assert result["result"] == "MATCHED"
    assert result["differences"] == []


def test_matching_detects_price_and_total_differences():

    invoice, po = documents(
        invoice_price="55.00",
        invoice_total="110.00",
    )

    result = compare_documents(invoice, po)

    assert result["result"] == "HAS_DIFFERENCES"

    price = next(
        item
        for item in result["differences"]
        if item["field"].endswith("Unit price")
    )

    assert Decimal(price["difference"]) == Decimal("5.00")

    total = next(
        item
        for item in result["differences"]
        if item["field"] == "Total amount"
    )

    assert Decimal(total["difference"]) == Decimal("10.00")


def test_matching_detects_missing_line_items():

    invoice, po = documents()

    po.extraction.purchase_order.line_items = []

    result = compare_documents(invoice, po)

    assert result["result"] == "HAS_DIFFERENCES"


def test_matching_rejects_other_companies():

    invoice, po = documents()

    po.company_id = uuid4()

    with pytest.raises(ValueError):
        compare_documents(invoice, po)


def test_fingerprint_changes_after_edit():

    invoice, _ = documents()

    before = fingerprint(invoice)

    invoice.extraction.invoice.total_amount = Decimal("500")

    after = fingerprint(invoice)

    assert before != after


def test_mixed_text_is_ocr_not_hybrid():

    payload = sample_ai_payload()

    payload["extraction"]["document"]["text_source"] = "MIXED"
    payload["extraction"]["execution"] = "RULES_ONLY"

    assert map_ai_output(payload, "INVOICE").method == "OCR"


def test_completed_hybrid_method():

    payload = sample_ai_payload()
    payload["extraction"]["execution"] = "HYBRID_COMPLETED"

    assert map_ai_output(payload, "INVOICE").method == "HYBRID"


def test_ai_line_item_confidence_keys():

    payload = sample_ai_payload()

    payload["field_confidence"]["items.0.quantity"] = 0.91

    output = map_ai_output(payload, "INVOICE")

    assert output.confidences["items[0].quantity"] == 0.91


def test_persistence_failure_does_not_write_failed_extraction(
    monkeypatch,
):

    from unittest.mock import Mock
    from app.services import processing_service as service

    workflow = Mock()
    workspace = Mock()

    workflow.status.return_value = {
        "status": "PROCESSING",
        "updated_at": "revision",
    }

    workspace.original.return_value = (
        SimpleNamespace(
            file_name="invoice.pdf",
            document_type="INVOICE",
        ),
        b"pdf",
    )

    workflow.finish_processing.side_effect = RuntimeError(
        "storage unavailable"
    )

    monkeypatch.setattr(
        service,
        "PostgresWorkflow",
        lambda *_: workflow,
    )

    monkeypatch.setattr(
        service,
        "PostgresWorkspace",
        lambda *_: workspace,
    )

    monkeypatch.setattr(
        service,
        "verify_processing_configuration",
        lambda: None,
    )

    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: SimpleNamespace(
            AI_PROCESSING_MODE="fake",
        ),
    )

    monkeypatch.setattr(
        service,
        "fake_output",
        lambda *_: object(),
    )

    service.run_processing(
        uuid4(),
        uuid4(),
        "revision",
    )

    workflow.finish_processing.assert_called_once()


def test_legacy_ai_contract_uses_source_hint():

    payload = sample_ai_payload()

    payload["extraction"] = {
        "execution": "RULES_ONLY",
    }

    assert map_ai_output(
        payload,
        "INVOICE",
        source_hint="OCR",
    ).method == "OCR"

    assert map_ai_output(
        payload,
        "INVOICE",
        source_hint="PDF_TEXT",
    ).method == "PDF_TEXT"


def test_optional_tax_discount_do_not_prevent_review():

    from app.repositories.postgres_workflow_repository import (
        required_fields_missing,
    )

    invoice, _ = documents()

    invoice.extraction.invoice.subtotal = Decimal("100")

    assert not required_fields_missing(invoice)

    invoice.extraction.invoice.subtotal = None

    assert required_fields_missing(invoice)