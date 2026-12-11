
"""Document extraction and lifecycle contracts."""

from datetime import date
from decimal import Decimal
from enum import Enum
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class ContractModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class DocumentType(str, Enum):

    INVOICE = "INVOICE"
    PO = "PO"


class DocumentStatus(str, Enum):

    UPLOADED = "UPLOADED"
    PROCESSING = "PROCESSING"

    PENDING_REVIEW = "PENDING_REVIEW"
    REVIEWED = "REVIEWED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    DUPLICATE = "DUPLICATE"

    PROCESSED = "PROCESSED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    FAILED = "FAILED"


class ExtractionOutcome(str, Enum):

    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class ExtractionMethod(str, Enum):

    PDF_TEXT = "PDF_TEXT"
    OCR = "OCR"
    HYBRID = "HYBRID"
    MOCK = "MOCK"
    XLSX = "XLSX"


class WarningCode(str, Enum):

    MISSING_FIELD = "MISSING_FIELD"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    OCR_QUALITY = "OCR_QUALITY"
    UNREADABLE_DOCUMENT = "UNREADABLE_DOCUMENT"
    VALIDATION_WARNING = "VALIDATION_WARNING"


class ExtractionWarning(ContractModel):

    code: WarningCode

    message: str = Field(
        min_length=1,
        max_length=500,
    )

    field: str | None = None


class FieldConfidence(ContractModel):

    field: str = Field(min_length=1)

    score: float = Field(
        ge=0.0,
        le=1.0,
    )


class LineItem(ContractModel):

    description: str = Field(min_length=1)

    quantity: Decimal | None = Field(
        default=None,
        ge=0,
    )

    unit_price: Decimal | None = Field(
        default=None,
        ge=0,
    )

    line_total: Decimal | None = Field(
        default=None,
        ge=0,
    )


class InvoiceData(ContractModel):

    invoice_number: str | None = None
    supplier_name: str | None = None

    invoice_date: date | None = None

    currency: str | None = Field(
        default=None,
        min_length=3,
        max_length=3,
    )

    line_items: list[LineItem] = Field(
        default_factory=list,
    )

    subtotal: Decimal | None = Field(
        default=None,
        ge=0,
    )

    tax_amount: Decimal | None = Field(
        default=None,
        ge=0,
    )

    discount_amount: Decimal | None = Field(
        default=None,
        ge=0,
    )

    total_amount: Decimal | None = Field(
        default=None,
        ge=0,
    )


class PurchaseOrderData(ContractModel):

    po_number: str | None = None

    supplier_name: str | None = None

    order_date: date | None = None

    currency: str | None = Field(
        default=None,
        min_length=3,
        max_length=3,
    )

    line_items: list[LineItem] = Field(
        default_factory=list,
    )

    total_amount: Decimal | None = Field(
        default=None,
        ge=0,
    )


class ExtractionResult(ContractModel):

    document_type: DocumentType

    outcome: ExtractionOutcome

    method: ExtractionMethod

    invoice: InvoiceData | None = None

    purchase_order: PurchaseOrderData | None = None

    confidences: list[FieldConfidence] = Field(
        default_factory=list,
    )

    warnings: list[ExtractionWarning] = Field(
        default_factory=list,
    )

    @model_validator(mode="after")
    def check_payload_type(self):

        if (
            self.document_type == DocumentType.INVOICE
            and self.purchase_order is not None
        ):
            raise ValueError(
                "Invoice extraction cannot contain purchase_order data."
            )

        if (
            self.document_type == DocumentType.PO
            and self.invoice is not None
        ):
            raise ValueError(
                "PO extraction cannot contain invoice data."
            )

        if self.outcome == ExtractionOutcome.SUCCESS:

            if (
                self.document_type == DocumentType.INVOICE
                and self.invoice is None
            ):
                raise ValueError(
                    "Successful invoice extraction requires invoice data."
                )

            if (
                self.document_type == DocumentType.PO
                and self.purchase_order is None
            ):
                raise ValueError(
                    "Successful PO extraction requires PO data."
                )

        return self


class DocumentResponse(ContractModel):

    document_id: UUID
    company_id: UUID
    uploaded_by: UUID

    document_type: DocumentType

    status: DocumentStatus

    file_name: str = Field(min_length=1)

    content_type: str = Field(min_length=1)

    file_size: int = Field(ge=0)

    created_at: AwareDatetime
    updated_at: AwareDatetime

    extraction: ExtractionResult | None = None


class DocumentListResponse(ContractModel):

    items: list[DocumentResponse]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    page_size: int = Field(
        ge=1,
        le=100,
    )


class DocumentStatusResponse(ContractModel):

    document_id: UUID

    status: DocumentStatus

    updated_at: AwareDatetime

    message: str | None = None
