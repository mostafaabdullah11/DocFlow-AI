
"""Persist extracted invoice and purchase order data in PostgreSQL.

B-03: Extracted Data Persistence.

- Uses the shared ExtractionResult contract.
- Saves parent records and line items atomically.
- Enforces company/document ownership.
- Prevents modification of reviewed or approved documents.
- Supports safe replacement of prior extracted data.
- Does not modify the database schema.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text

from app.db.session import get_session_factory
from app.schemas.documents import (
    DocumentType,
    ExtractionOutcome,
    ExtractionResult,
)


class ExtractionPersistenceError(Exception):
    """Extraction cannot be persisted safely."""


@dataclass(frozen=True)
class PersistenceSummary:
    document_id: UUID
    record_id: UUID
    record_type: DocumentType
    line_items_saved: int


def persist_extraction(
    document_id: UUID,
    company_id: UUID,
    extraction: ExtractionResult,
) -> PersistenceSummary:
    """Persist structured extraction in a single transaction.

    Repeating a valid persistence operation updates the parent
    and replaces its line items instead of duplicating them.
    """

    if extraction.outcome == ExtractionOutcome.FAILED:
        raise ExtractionPersistenceError(
            "Failed extraction has no data to persist."
        )

    if extraction.document_type == DocumentType.INVOICE:
        if extraction.invoice is None:
            raise ExtractionPersistenceError(
                "Invoice extraction payload is missing."
            )

    elif extraction.document_type == DocumentType.PO:
        if extraction.purchase_order is None:
            raise ExtractionPersistenceError(
                "Purchase order extraction payload is missing."
            )

    else:
        raise ExtractionPersistenceError(
            "Unsupported document type."
        )

    session_factory = get_session_factory()

    with session_factory.begin() as session:

        # Lock and validate the original document.
        document = session.execute(
            text(
                """
                SELECT doc_type, status
                FROM documents
                WHERE id = :document_id
                  AND company_id = :company_id
                FOR UPDATE
                """
            ),
            {
                "document_id": document_id,
                "company_id": company_id,
            },
        ).mappings().first()

        if document is None:
            raise ExtractionPersistenceError(
                "Document not found for this company."
            )

        if document["doc_type"] != extraction.document_type.value:
            raise ExtractionPersistenceError(
                "Extracted document type does not match "
                "the stored document type."
            )

        if document["status"] not in {
            "PROCESSING",
            "PENDING_REVIEW",
        }:
            raise ExtractionPersistenceError(
                "Document is not eligible for extraction persistence."
            )

        confidences_json = json.dumps(
            [
                confidence.model_dump(mode="json")
                for confidence in extraction.confidences
            ]
        )

        if extraction.document_type == DocumentType.INVOICE:
            return _persist_invoice(
                session=session,
                document_id=document_id,
                company_id=company_id,
                extraction=extraction,
                confidences_json=confidences_json,
            )

        return _persist_purchase_order(
            session=session,
            document_id=document_id,
            company_id=company_id,
            extraction=extraction,
            confidences_json=confidences_json,
        )


def _persist_invoice(
    session,
    document_id: UUID,
    company_id: UUID,
    extraction: ExtractionResult,
    confidences_json: str,
) -> PersistenceSummary:
    """Insert or update an invoice and replace its line items."""

    invoice = extraction.invoice
    assert invoice is not None

    invoice_id = session.execute(
        text(
            """
            INSERT INTO invoices (
                company_id,
                document_id,
                invoice_number,
                supplier_name,
                invoice_date,
                currency,
                subtotal,
                tax_amount,
                discount_amount,
                total_amount,
                field_confidence
            )
            VALUES (
                :company_id,
                :document_id,
                :invoice_number,
                :supplier_name,
                :invoice_date,
                :currency,
                :subtotal,
                :tax_amount,
                :discount_amount,
                :total_amount,
                CAST(:field_confidence AS JSONB)
            )
            ON CONFLICT (document_id)
            DO UPDATE SET
                invoice_number = EXCLUDED.invoice_number,
                supplier_name = EXCLUDED.supplier_name,
                invoice_date = EXCLUDED.invoice_date,
                currency = EXCLUDED.currency,
                subtotal = EXCLUDED.subtotal,
                tax_amount = EXCLUDED.tax_amount,
                discount_amount = EXCLUDED.discount_amount,
                total_amount = EXCLUDED.total_amount,
                field_confidence = EXCLUDED.field_confidence
            WHERE invoices.company_id = EXCLUDED.company_id
            RETURNING id
            """
        ),
        {
            "company_id": company_id,
            "document_id": document_id,
            "invoice_number": invoice.invoice_number,
            "supplier_name": invoice.supplier_name,
            "invoice_date": invoice.invoice_date,
            "currency": (
                invoice.currency.upper()
                if invoice.currency
                else None
            ),
            "subtotal": invoice.subtotal,
            "tax_amount": invoice.tax_amount,
            "discount_amount": invoice.discount_amount,
            "total_amount": invoice.total_amount,
            "field_confidence": confidences_json,
        },
    ).scalar_one_or_none()

    if invoice_id is None:
        raise ExtractionPersistenceError(
            "Invoice could not be saved."
        )

    # Delete previous extracted items within the same transaction.
    session.execute(
        text(
            """
            DELETE FROM invoice_items
            WHERE invoice_id = :invoice_id
              AND company_id = :company_id
            """
        ),
        {
            "invoice_id": invoice_id,
            "company_id": company_id,
        },
    )

    # Insert the current extracted items.
    for line_no, item in enumerate(invoice.line_items, start=1):
        session.execute(
            text(
                """
                INSERT INTO invoice_items (
                    company_id,
                    invoice_id,
                    line_no,
                    description,
                    quantity,
                    unit_price,
                    line_total
                )
                VALUES (
                    :company_id,
                    :invoice_id,
                    :line_no,
                    :description,
                    :quantity,
                    :unit_price,
                    :line_total
                )
                """
            ),
            {
                "company_id": company_id,
                "invoice_id": invoice_id,
                "line_no": line_no,
                "description": item.description,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.line_total,
            },
        )

    return PersistenceSummary(
        document_id=document_id,
        record_id=invoice_id,
        record_type=DocumentType.INVOICE,
        line_items_saved=len(invoice.line_items),
    )


def _persist_purchase_order(
    session,
    document_id: UUID,
    company_id: UUID,
    extraction: ExtractionResult,
    confidences_json: str,
) -> PersistenceSummary:
    """Insert or update a PO and replace its line items."""

    po = extraction.purchase_order
    assert po is not None

    po_id = session.execute(
        text(
            """
            INSERT INTO purchase_orders (
                company_id,
                document_id,
                po_number,
                supplier_name,
                order_date,
                currency,
                total_amount,
                field_confidence
            )
            VALUES (
                :company_id,
                :document_id,
                :po_number,
                :supplier_name,
                :order_date,
                :currency,
                :total_amount,
                CAST(:field_confidence AS JSONB)
            )
            ON CONFLICT (document_id)
            DO UPDATE SET
                po_number = EXCLUDED.po_number,
                supplier_name = EXCLUDED.supplier_name,
                order_date = EXCLUDED.order_date,
                currency = EXCLUDED.currency,
                total_amount = EXCLUDED.total_amount,
                field_confidence = EXCLUDED.field_confidence
            WHERE purchase_orders.company_id = EXCLUDED.company_id
            RETURNING id
            """
        ),
        {
            "company_id": company_id,
            "document_id": document_id,
            "po_number": po.po_number,
            "supplier_name": po.supplier_name,
            "order_date": po.order_date,
            "currency": (
                po.currency.upper()
                if po.currency
                else None
            ),
            "total_amount": po.total_amount,
            "field_confidence": confidences_json,
        },
    ).scalar_one_or_none()

    if po_id is None:
        raise ExtractionPersistenceError(
            "Purchase order could not be saved."
        )

    session.execute(
        text(
            """
            DELETE FROM po_items
            WHERE purchase_order_id = :po_id
              AND company_id = :company_id
            """
        ),
        {
            "po_id": po_id,
            "company_id": company_id,
        },
    )

    for line_no, item in enumerate(po.line_items, start=1):
        session.execute(
            text(
                """
                INSERT INTO po_items (
                    company_id,
                    purchase_order_id,
                    line_no,
                    description,
                    quantity,
                    unit_price,
                    line_total
                )
                VALUES (
                    :company_id,
                    :po_id,
                    :line_no,
                    :description,
                    :quantity,
                    :unit_price,
                    :line_total
                )
                """
            ),
            {
                "company_id": company_id,
                "po_id": po_id,
                "line_no": line_no,
                "description": item.description,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.line_total,
            },
        )

    return PersistenceSummary(
        document_id=document_id,
        record_id=po_id,
        record_type=DocumentType.PO,
        line_items_saved=len(po.line_items),
    )
