
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    Field,
    model_validator,
)

from app.schemas.documents import (
    DocumentType,
    ExtractionMethod,
    ExtractionOutcome,
    ExtractionResult,
    ExtractionWarning,
    FieldConfidence,
)


Kind = Literal["INVOICE", "PO"]

State = Literal[
    "UPLOADED",
    "PROCESSING",
    "PENDING_REVIEW",
    "REVIEWED",
    "APPROVED",
    "REJECTED",
    "DUPLICATE",
    "PROCESSED",
    "REVIEW_REQUIRED",
    "FAILED",
]

Bucket = Literal[
    "processed",
    "review",
    "duplicates",
    "warnings",
]

RiskLevel = Literal[
    "LOW",
    "MEDIUM",
    "HIGH",
    "CRITICAL",
]

DocumentLanguage = Literal[
    "en",
    "ar",
    "mixed",
]


class StoredLineItem(BaseModel):

    description: str = ""

    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    line_total: Decimal | None = None


class StoredInvoice(BaseModel):

    invoice_number: str | None = None
    po_reference: str | None = None
    supplier_name: str | None = None
    invoice_date: date | None = None
    currency: str | None = None

    subtotal: Decimal | None = None
    tax_amount: Decimal | None = None
    discount_amount: Decimal | None = None
    total_amount: Decimal | None = None

    line_items: list[StoredLineItem] = Field(
        default_factory=list
    )


class StoredPurchaseOrder(BaseModel):

    po_number: str | None = None
    supplier_name: str | None = None
    order_date: date | None = None
    currency: str | None = None

    total_amount: Decimal | None = None

    line_items: list[StoredLineItem] = Field(
        default_factory=list
    )


class StoredExtraction(BaseModel):

    document_type: DocumentType

    outcome: ExtractionOutcome | None = None
    method: ExtractionMethod | None = None

    invoice: StoredInvoice | None = None
    purchase_order: StoredPurchaseOrder | None = None

    confidences: list[FieldConfidence] = Field(
        default_factory=list
    )

    warnings: list[ExtractionWarning] = Field(
        default_factory=list
    )


class WorkspaceDocument(BaseModel):

    document_id: UUID
    company_id: UUID
    uploaded_by: UUID

    document_type: Kind

    status: State = "UPLOADED"

    file_name: str
    content_type: str
    file_size: int

    page_count: int | None = 1

    created_at: datetime
    updated_at: datetime

    extraction: (
        ExtractionResult
        | StoredExtraction
        | None
    ) = None

    is_fixture: bool = False


class AdvancedDocument(WorkspaceDocument):

    risk_level: RiskLevel | None = None

    language: DocumentLanguage | None = None

    archived_at: datetime | None = None

    archived_by: UUID | None = None

    risk_score: int | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    has_open_flags: bool = False


class WorkspaceList(BaseModel):

    items: list[WorkspaceDocument]

    total: int
    page: int
    page_size: int


class AdvancedWorkspaceList(WorkspaceList):

    items: list[AdvancedDocument]


class ValidationIssue(BaseModel):

    id: UUID
    document_id: UUID

    rule_code: str

    severity: Literal[
        "ERROR",
        "WARNING",
    ]

    field_key: str
    line_no: int | None = None

    message: str

    acknowledged: bool = False

    note: str | None = None

    acknowledged_by: UUID | None = None

    acknowledged_at: datetime | None = None


class DuplicateFlag(BaseModel):

    id: UUID

    document_id: UUID
    matched_document_id: UUID

    matched_file_name: str

    basis: list[str]

    resolution: Literal[
        "UNRESOLVED",
        "CONFIRMED",
        "DISMISSED",
    ] = "UNRESOLVED"

    note: str | None = None

    resolved_by: UUID | None = None

    resolved_at: datetime | None = None


class DocumentChecks(BaseModel):

    issues: list[ValidationIssue]

    duplicates: list[DuplicateFlag]


class NoteRequest(BaseModel):

    note: str = Field(
        default="",
        max_length=500,
    )


class ResolveRequest(NoteRequest):

    resolution: Literal[
        "CONFIRMED",
        "DISMISSED",
    ]


class DashboardCounts(BaseModel):

    uploaded: int
    processed: int
    awaiting_review: int
    approved: int
    potential_duplicates: int
    with_warnings: int


class ExportRequest(BaseModel):

    format: Literal["csv", "xlsx"]

    date_from: date | None = None

    date_to: date | None = None

    supplier: str = Field(
        default="",
        max_length=255,
    )

    document_type: Kind | None = None

    @model_validator(mode="after")
    def validate_dates(self):

        if (
            self.date_from
            and self.date_to
            and self.date_from > self.date_to
        ):

            raise ValueError(
                "Start date must not follow end date."
            )

        return self


class ArchiveRequest(BaseModel):

    revision: datetime

    note: str = Field(
        min_length=3,
        max_length=500,
    )

    @model_validator(mode="after")
    def validate_revision(self):

        if self.revision.utcoffset() is None:

            raise ValueError(
                "Revision must be timezone-aware."
            )

        self.note = self.note.strip()

        if len(self.note) < 3:

            raise ValueError(
                "A meaningful reason is required."
            )

        return self


class BulkRequest(BaseModel):

    action: Literal[
        "archive",
        "restore",
        "reprocess",
        "export",
    ]

    ids: list[UUID] = Field(
        min_length=1,
        max_length=100,
    )

    note: str = Field(
        default="Bulk document operation",
        max_length=500,
    )

    format: Literal[
        "csv",
        "xlsx",
    ] = "csv"

    @model_validator(mode="after")
    def validate_ids(self):

        if len(set(self.ids)) != len(self.ids):

            raise ValueError(
                "Document IDs must be unique."
            )

        self.note = self.note.strip()

        if len(self.note) < 3:

            raise ValueError(
                "A meaningful reason is required."
            )

        return self


class BulkItemResult(BaseModel):

    document_id: UUID

    success: bool

    message: str


class BulkResponse(BaseModel):

    action: str

    total: int
    succeeded: int
    failed: int

    results: list[BulkItemResult]

    export_base64: str | None = None

    export_filename: str | None = None
