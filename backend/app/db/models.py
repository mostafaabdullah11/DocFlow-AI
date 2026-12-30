"""ORM read mappings for the migrated database. Migrations own the schema.

Existing transactional repositories use bound SQLAlchemy text statements.
Never call Base.metadata.create_all/drop_all for this application.
"""
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    FetchedValue,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    Uuid,
)

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Identity:
    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
    )


class CompanyOwned(Identity):
    company_id: Mapped[UUID] = mapped_column(
        Uuid,
        nullable=False,
    )


class Created:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class Company(Identity, Created, Base):
    __tablename__ = "companies"

    name: Mapped[str] = mapped_column(Text)

    default_currency: Mapped[str] = mapped_column(
        String(3),
    )

    # Registration state
    registration_pending: Mapped[bool] = mapped_column(
        Boolean,
        server_default=FetchedValue()
    )

    registration_activated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    status: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    suspended_by: Mapped[UUID | None] = mapped_column(Uuid)
    suspended_reason: Mapped[str | None] = mapped_column(Text)


class User(CompanyOwned, Created, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(Text)

    full_name: Mapped[str] = mapped_column(Text)

    password_hash: Mapped[str] = mapped_column(
        Text,
        deferred=True,
    )

    role: Mapped[str] = mapped_column(Text)

    is_active: Mapped[bool] = mapped_column(Boolean)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # M1 schema v2 (migrations 100-119). Server defaults are owned by the DB.
    approval_limit: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    phone: Mapped[str | None] = mapped_column(Text)

    theme_preference: Mapped[str] = mapped_column(Text, server_default=FetchedValue())

    mfa_enabled: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())

    mfa_secret_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)

    mfa_enrolled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Migration 139: pending TOTP setup deadline and last accepted time step.
    mfa_setup_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    mfa_last_step: Mapped[int] = mapped_column(BigInteger, server_default=FetchedValue())

    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    must_change_password: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())

    failed_login_count: Mapped[int] = mapped_column(Integer, server_default=FetchedValue())

    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Email verification
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    email_verified_address: Mapped[str | None] = mapped_column(
        Text
    )

    registration_pending: Mapped[bool] = mapped_column(
        Boolean,
        server_default=FetchedValue()
    )


class Document(CompanyOwned, Created, Base):
    __tablename__ = "documents"

    uploaded_by: Mapped[UUID] = mapped_column(Uuid)

    doc_type: Mapped[str] = mapped_column(Text)

    status: Mapped[str] = mapped_column(Text)

    extraction_outcome: Mapped[str | None] = mapped_column(Text)

    original_filename: Mapped[str] = mapped_column(Text)

    mime_type: Mapped[str] = mapped_column(Text)

    size_bytes: Mapped[int] = mapped_column(BigInteger)

    sha256: Mapped[str] = mapped_column(Text)

    file_data: Mapped[bytes] = mapped_column(
        LargeBinary,
        deferred=True,
    )

    ocr_text: Mapped[str | None] = mapped_column(
        Text,
        deferred=True,
    )

    ai_raw: Mapped[dict | None] = mapped_column(
        JSONB,
        deferred=True,
    )

    error_message: Mapped[str | None] = mapped_column(Text)

    reviewed_by: Mapped[UUID | None] = mapped_column(Uuid)

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )

    approved_by: Mapped[UUID | None] = mapped_column(Uuid)

    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
    )

    page_count: Mapped[int | None] = mapped_column(Integer)

    # M1 schema v2: lifecycle, language, risk, archive, provenance, project.
    rejected_by: Mapped[UUID | None] = mapped_column(Uuid)

    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    rejection_reason: Mapped[str | None] = mapped_column(Text)

    revision: Mapped[int] = mapped_column(Integer, server_default=FetchedValue())

    # Migration 139: NOT_RUN | READY | FAILED; approval requires READY.
    analysis_status: Mapped[str] = mapped_column(Text, server_default=FetchedValue())

    language: Mapped[str | None] = mapped_column(Text)

    risk_score: Mapped[int | None] = mapped_column(SmallInteger)

    risk_level: Mapped[str | None] = mapped_column(Text)

    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    archived_by: Mapped[UUID | None] = mapped_column(Uuid)

    source_version: Mapped[int] = mapped_column(Integer, server_default=FetchedValue())

    source_part: Mapped[dict | None] = mapped_column(JSONB)

    project_id: Mapped[UUID | None] = mapped_column(Uuid)

    counterparty_id: Mapped[UUID | None] = mapped_column(Uuid)


class BusinessHeader(CompanyOwned, Created):

    document_id: Mapped[UUID] = mapped_column(Uuid)

    supplier_name: Mapped[str | None] = mapped_column(Text)

    currency: Mapped[str | None] = mapped_column(String(3))

    total_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2),
    )

    field_confidence: Mapped[dict | None] = mapped_column(JSONB)

    normalized_number: Mapped[str | None] = mapped_column(Text)

    normalized_supplier: Mapped[str | None] = mapped_column(Text)

    supplier_id: Mapped[UUID | None] = mapped_column(Uuid)


class Invoice(BusinessHeader, Base):
    __tablename__ = "invoices"

    invoice_number: Mapped[str | None] = mapped_column(Text)

    invoice_date: Mapped[date | None] = mapped_column(Date)

    subtotal: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2),
    )

    tax_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2),
    )

    discount_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2),
    )

    po_reference: Mapped[str | None] = mapped_column(Text)

    due_date: Mapped[date | None] = mapped_column(Date)


class PurchaseOrder(BusinessHeader, Base):
    __tablename__ = "purchase_orders"

    po_number: Mapped[str | None] = mapped_column(Text)

    order_date: Mapped[date | None] = mapped_column(Date)


class Line(CompanyOwned):

    line_no: Mapped[int] = mapped_column(Integer)

    description: Mapped[str | None] = mapped_column(Text)

    quantity: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 3),
    )

    unit_price: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 4),
    )

    line_total: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2),
    )


class InvoiceItem(Line, Base):
    __tablename__ = "invoice_items"

    invoice_id: Mapped[UUID] = mapped_column(Uuid)


class POItem(Line, Base):
    __tablename__ = "po_items"

    purchase_order_id: Mapped[UUID] = mapped_column(Uuid)


class POMatch(CompanyOwned, Created, Base):
    __tablename__ = "po_matches"

    invoice_id: Mapped[UUID] = mapped_column(Uuid)

    purchase_order_id: Mapped[UUID] = mapped_column(Uuid)

    result: Mapped[str] = mapped_column(Text)

    differences: Mapped[dict | None] = mapped_column(JSONB)

    created_by: Mapped[UUID | None] = mapped_column(Uuid)


class ValidationIssue(CompanyOwned, Base):
    __tablename__ = "validation_issues"

    document_id: Mapped[UUID] = mapped_column(Uuid)

    rule_code: Mapped[str] = mapped_column(Text)

    severity: Mapped[str] = mapped_column(Text)

    field_key: Mapped[str | None] = mapped_column(Text)

    line_no: Mapped[int | None] = mapped_column(Integer)

    message: Mapped[str] = mapped_column(Text)

    is_acknowledged: Mapped[bool] = mapped_column(Boolean)

    acknowledged_by: Mapped[UUID | None] = mapped_column(Uuid)

    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )

    note: Mapped[str | None] = mapped_column(Text)

    workspace_managed: Mapped[bool] = mapped_column(Boolean)


class DuplicateFlag(CompanyOwned, Base):
    __tablename__ = "duplicate_flags"

    document_id: Mapped[UUID] = mapped_column(Uuid)

    matched_document_id: Mapped[UUID] = mapped_column(Uuid)

    basis: Mapped[str] = mapped_column(Text)

    resolution: Mapped[str] = mapped_column(Text)

    resolved_by: Mapped[UUID | None] = mapped_column(Uuid)

    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )

    resolution_note: Mapped[str | None] = mapped_column(Text)

    workspace_managed: Mapped[bool] = mapped_column(Boolean)

    similarity_score: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))

    explanation: Mapped[dict | None] = mapped_column(JSONB)
