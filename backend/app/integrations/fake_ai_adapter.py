
"""Deterministic fake AI adapter for Sprint 1.1 testing.

This adapter does not perform OCR or inspect document content.
It returns mock extraction results for integration testing.
"""

from decimal import Decimal

from app.schemas.documents import (
    DocumentType,
    ExtractionMethod,
    ExtractionOutcome,
    ExtractionResult,
    ExtractionWarning,
    FieldConfidence,
    InvoiceData,
    LineItem,
    PurchaseOrderData,
    WarningCode,
)


class FakeAIAdapter:
    """Fake implementation of the AIAdapter interface."""

    def __init__(self, scenario: str = "SUCCESS") -> None:
        if scenario not in {"SUCCESS", "PARTIAL", "FAILED"}:
            raise ValueError(f"Unsupported scenario: {scenario}")
        self.scenario = scenario

    def extract(
        self,
        file_content: bytes,
        file_name: str,
        document_type: DocumentType,
    ) -> ExtractionResult:
        """Return predictable fake extraction data."""

        if not file_content:
            raise ValueError("Document content cannot be empty")

        if not file_name.strip():
            raise ValueError("File name cannot be empty")

        document_type = DocumentType(document_type)

        if self.scenario == "FAILED":
            return ExtractionResult(
                document_type=document_type,
                outcome=ExtractionOutcome.FAILED,
                method=ExtractionMethod.MOCK,
                warnings=[
                    ExtractionWarning(
                        code=WarningCode.UNREADABLE_DOCUMENT,
                        message="Mock document extraction failed.",
                    )
                ],
            )

        is_partial = self.scenario == "PARTIAL"

        warnings = []
        if is_partial:
            warnings.append(
                ExtractionWarning(
                    code=WarningCode.MISSING_FIELD,
                    message="Supplier name could not be extracted.",
                    field="supplier_name",
                )
            )

        confidences = [
            FieldConfidence(
                field="supplier_name",
                score=0.0 if is_partial else 0.98,
            ),
            FieldConfidence(
                field="total_amount",
                score=0.95,
            ),
        ]

        items = [
            LineItem(
                description="Office supplies",
                quantity=Decimal("2"),
                unit_price=Decimal("150.00"),
                line_total=Decimal("300.00"),
            )
        ]

        if document_type == DocumentType.INVOICE:
            return ExtractionResult(
                document_type=DocumentType.INVOICE,
                outcome=(
                    ExtractionOutcome.PARTIAL
                    if is_partial
                    else ExtractionOutcome.SUCCESS
                ),
                method=ExtractionMethod.MOCK,
                invoice=InvoiceData(
                    invoice_number="INV-MOCK-001",
                    supplier_name=None if is_partial else "Demo Supplier",
                    invoice_date="2026-10-30",
                    currency="EGP",
                    line_items=items,
                    subtotal=Decimal("300.00"),
                    tax_amount=Decimal("42.00"),
                    discount_amount=Decimal("0.00"),
                    total_amount=Decimal("342.00"),
                ),
                confidences=confidences,
                warnings=warnings,
            )

        return ExtractionResult(
            document_type=DocumentType.PO,
            outcome=(
                ExtractionOutcome.PARTIAL
                if is_partial
                else ExtractionOutcome.SUCCESS
            ),
            method=ExtractionMethod.MOCK,
            purchase_order=PurchaseOrderData(
                po_number="PO-MOCK-001",
                supplier_name=None if is_partial else "Demo Supplier",
                order_date="2026-10-30",
                currency="EGP",
                line_items=items,
                total_amount=Decimal("300.00"),
            ),
            confidences=confidences,
            warnings=warnings,
        )
