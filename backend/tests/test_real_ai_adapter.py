
"""Tests for the real AI-to-backend adapter."""

from pathlib import Path
from unittest.mock import patch

import pytest

from ai.schemas import (
    DocumentType as AIDocumentType,
    ExtractionResult as AIExtractionResult,
    Header,
    LineItem as AILineItem,
    Outcome,
)
from app.integrations.real_ai_adapter import RealAIAdapter
from app.schemas.documents import (
    DocumentType,
    ExtractionOutcome,
)


def make_ai_result(document_type=AIDocumentType.INVOICE):
    """Create a valid AI extraction result for testing."""
    return AIExtractionResult(
        document_type=document_type,
        header=Header(
            number="TEST-001",
            supplier_name="Test Supplier",
            date="2026-10-20",
            currency="EGP",
            subtotal="200.00",
            tax_amount="28.00",
            total_amount="228.00",
        ),
        items=[
            AILineItem(
                line_no=1,
                description="Test Item",
                quantity="2",
                unit_price="100.00",
                line_total="200.00",
            )
        ],
        field_confidence={"header.number": 0.95},
        ocr_text="Test extracted text",
        outcome=Outcome.SUCCESS,
        warnings=[],
    )


@pytest.mark.parametrize(
    "document_type",
    [DocumentType.INVOICE, DocumentType.PO],
)
def test_extract_maps_document_correctly(document_type):
    ai_result = make_ai_result(
        AIDocumentType(document_type.value)
    )

    with patch(
        "app.integrations.real_ai_adapter.process_document",
        return_value=ai_result,
    ) as mock_pipeline:
        result = RealAIAdapter().extract(
            file_content=b"sample file content",
            file_name="sample.pdf",
            document_type=document_type,
        )

    assert result.outcome == ExtractionOutcome.SUCCESS
    assert result.document_type == document_type
    assert result.ocr_text == "Test extracted text"
    assert result.confidences[0].score == 0.95

    if document_type == DocumentType.INVOICE:
        assert result.invoice is not None
        assert result.invoice.invoice_number == "TEST-001"
        assert len(result.invoice.line_items) == 1
        assert result.purchase_order is None
    else:
        assert result.purchase_order is not None
        assert result.purchase_order.po_number == "TEST-001"
        assert len(result.purchase_order.line_items) == 1
        assert result.invoice is None

    assert mock_pipeline.call_count == 1


@pytest.mark.parametrize(
    "file_content,file_name",
    [
        (b"", "invoice.pdf"),
        (b"content", ""),
        (b"content", "document.txt"),
    ],
)
def test_invalid_inputs_are_rejected(file_content, file_name):
    with pytest.raises(ValueError):
        RealAIAdapter().extract(
            file_content=file_content,
            file_name=file_name,
            document_type=DocumentType.INVOICE,
        )


def test_file_size_limit():
    with pytest.raises(ValueError):
        RealAIAdapter().extract(
            file_content=b"x" * (10 * 1024 * 1024 + 1),
            file_name="large.pdf",
            document_type=DocumentType.INVOICE,
        )


def test_temporary_file_is_removed_after_success():
    captured_path = None

    def fake_pipeline(file_path, document_type):
        nonlocal captured_path
        captured_path = Path(file_path)

        assert captured_path.exists()
        assert captured_path.read_bytes() == b"test data"

        return make_ai_result()

    with patch(
        "app.integrations.real_ai_adapter.process_document",
        side_effect=fake_pipeline,
    ):
        result = RealAIAdapter().extract(
            file_content=b"test data",
            file_name="invoice.pdf",
            document_type=DocumentType.INVOICE,
        )

    assert result.outcome == ExtractionOutcome.SUCCESS
    assert captured_path is not None
    assert not captured_path.exists()


def test_temporary_file_is_removed_after_failure():
    captured_path = None

    def failing_pipeline(file_path, document_type):
        nonlocal captured_path
        captured_path = Path(file_path)

        assert captured_path.exists()
        raise ValueError("Unreadable PDF")

    with patch(
        "app.integrations.real_ai_adapter.process_document",
        side_effect=failing_pipeline,
    ):
        result = RealAIAdapter().extract(
            file_content=b"invalid pdf content",
            file_name="broken.pdf",
            document_type=DocumentType.INVOICE,
        )

    assert result.outcome == ExtractionOutcome.FAILED
    assert result.review_required is True
    assert result.extraction_metadata["error_type"] == "UNREADABLE_DOCUMENT"

    assert captured_path is not None
    assert not captured_path.exists()


@pytest.mark.parametrize(
    "outcome",
    [Outcome.PARTIAL, Outcome.FAILED],
)
def test_partial_and_failed_outcomes(outcome):
    ai_result = make_ai_result()
    ai_result = ai_result.model_copy(
        update={"outcome": outcome}
    )

    with patch(
        "app.integrations.real_ai_adapter.process_document",
        return_value=ai_result,
    ):
        result = RealAIAdapter().extract(
            file_content=b"sample content",
            file_name="invoice.pdf",
            document_type=DocumentType.INVOICE,
        )

    assert result.outcome.value == outcome.value

    if outcome == Outcome.FAILED:
        assert result.invoice is None
    else:
        assert result.invoice is not None


def test_warnings_are_mapped():
    ai_result = make_ai_result()
    ai_result = ai_result.model_copy(
        update={
            "outcome": Outcome.PARTIAL,
            "warnings": [
                "MISSING:header.supplier_name",
                "OCR_UNCERTAIN:header.number",
                "FIELD_CONFLICT:header.total_amount",
            ],
        }
    )

    with patch(
        "app.integrations.real_ai_adapter.process_document",
        return_value=ai_result,
    ):
        result = RealAIAdapter().extract(
            file_content=b"sample content",
            file_name="invoice.pdf",
            document_type=DocumentType.INVOICE,
        )

    assert result.outcome == ExtractionOutcome.PARTIAL
    assert len(result.warnings) == 3
    assert result.warnings[0].code.value == "MISSING_FIELD"
    assert result.warnings[1].code.value == "OCR_QUALITY"
    assert result.warnings[2].code.value == "VALIDATION_WARNING"


def test_missing_line_item_description_requires_review():
    ai_result = make_ai_result()

    incomplete_item = AILineItem(
        line_no=2,
        description=None,
        quantity="3",
        unit_price="50.00",
        line_total="150.00",
    )

    ai_result = ai_result.model_copy(
        update={
            "items": [
                *ai_result.items,
                incomplete_item,
            ]
        }
    )

    with patch(
        "app.integrations.real_ai_adapter.process_document",
        return_value=ai_result,
    ):
        result = RealAIAdapter().extract(
            file_content=b"sample content",
            file_name="invoice.pdf",
            document_type=DocumentType.INVOICE,
        )

    assert result.outcome == ExtractionOutcome.PARTIAL
    assert result.review_required is True

    assert result.invoice is not None
    assert len(result.invoice.line_items) == 1

    skipped = result.extraction_metadata["skipped_line_items"]

    assert len(skipped) == 1
    assert skipped[0]["line_no"] == 2
    assert skipped[0]["original_data"]["quantity"] == "3"

    assert any(
        warning.field == "items.1.description"
        for warning in result.warnings
    )

    assert any(
        "line item 2" in reason.lower()
        for reason in result.review_reasons
    )


@pytest.mark.parametrize(
    "exception,expected_error_type",
    [
        (
            ValueError("Unreadable document"),
            "UNREADABLE_DOCUMENT",
        ),
        (
            RuntimeError("AI pipeline crashed"),
            "PIPELINE_ERROR",
        ),
        (
            TimeoutError("AI extraction timed out"),
            "TIMEOUT",
        ),
    ],
)
def test_pipeline_errors_cleanup_temporary_files(
    exception,
    expected_error_type,
):
    captured_path = None

    def failing_pipeline(file_path, document_type):
        nonlocal captured_path
        captured_path = Path(file_path)

        assert captured_path.exists()
        raise exception

    with patch(
        "app.integrations.real_ai_adapter.process_document",
        side_effect=failing_pipeline,
    ):
        result = RealAIAdapter().extract(
            file_content=b"invalid document content",
            file_name="document.pdf",
            document_type=DocumentType.INVOICE,
        )

    assert result.outcome == ExtractionOutcome.FAILED
    assert result.invoice is None
    assert result.purchase_order is None
    assert result.review_required is True
    assert len(result.warnings) == 1

    assert (
        result.extraction_metadata["error_type"]
        == expected_error_type
    )

    assert (
        result.extraction_metadata["exception_class"]
        == type(exception).__name__
    )

    assert captured_path is not None
    assert not captured_path.exists()


@pytest.mark.parametrize(
    "document_type",
    [DocumentType.INVOICE, DocumentType.PO],
)
def test_extraction_method_is_marked_as_provisional(document_type):
    ai_result = make_ai_result(
        AIDocumentType(document_type.value)
    )

    with patch(
        "app.integrations.real_ai_adapter.process_document",
        return_value=ai_result,
    ):
        result = RealAIAdapter().extract(
            file_content=b"sample content",
            file_name="sample.pdf",
            document_type=document_type,
        )

    assert result.method.value == "HYBRID"
    assert result.extraction_metadata["text_source_verified"] is False
    assert result.extraction_metadata["method_mapping_pending"] is True
