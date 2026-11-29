from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.documents import ExtractionResult


Kind = Literal["INVOICE", "PO"]

State = Literal[
    "UPLOADED",
    "PROCESSING",
    "PROCESSED",
    "REVIEW_REQUIRED",
    "PENDING_REVIEW",
    "REVIEWED",
    "APPROVED",
    "DUPLICATE",
    "FAILED",
]

Bucket = Literal[
    "processed",
    "review",
    "duplicates",
    "warnings",
]


class WorkspaceDocument(BaseModel):
    document_id: UUID
    company_id: UUID
    uploaded_by: UUID

    document_type: Kind
    status: State = "UPLOADED"

    file_name: str
    content_type: str
    file_size: int
    page_count: int = 1

    created_at: datetime
    updated_at: datetime

    extraction: ExtractionResult | None = None

    is_fixture: bool = False


class WorkspaceList(BaseModel):
    items: list[WorkspaceDocument]
    total: int
    page: int
    page_size: int


class ValidationIssue(BaseModel):
    id: UUID
    document_id: UUID

    rule_code: str
    severity: Literal["ERROR", "WARNING"]
    field_key: str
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
    note: str = Field(default="", max_length=500)


class ResolveRequest(NoteRequest):
    resolution: Literal["CONFIRMED", "DISMISSED"]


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