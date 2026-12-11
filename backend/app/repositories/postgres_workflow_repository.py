from __future__ import annotations

import json
from contextlib import nullcontext

from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from app.db.session import get_session_factory

from app.repositories.extraction_v2_repository import persist_extraction_v2
from app.repositories.field_corrections_repository import record_field_corrections
from app.repositories.processing_jobs_repository import enqueue, tenant

from app.repositories.postgres_workspace_repository import (
    document_row,
    full_document,
    lock_company,
    refresh_document_checks,
    reopen_changed_duplicate_decisions,
)

from app.schemas.auth import is_admin_role

from app.services.duplicate_service import (
    normalize,
    normalize_number,
)

from app.services.matching_service import (
    compare_documents,
    fingerprint,
)

from app.services.validation_service import get_extracted_data


PROCESSING_TIMEOUT = timedelta(minutes=20)

READ_ONLY_STATES = {
    "APPROVED",
    "DUPLICATE",
}


def encode_json(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
    )


def require_revision(row, expected):

    if row["updated_at"] != expected:
        raise HTTPException(
            409,
            "Document changed. Refresh before continuing.",
        )


def require_editable(row):

    if row["status"] in READ_ONLY_STATES:
        raise HTTPException(
            409,
            "This document is read-only.",
        )

    if row["status"] == "PROCESSING":
        raise HTTPException(
            409,
            "Document extraction is in progress.",
        )


def require_active_user(session, company, user):

    role = session.execute(
        text("""
            SELECT role
            FROM users
            WHERE company_id = :company
              AND id = :user
              AND is_active = TRUE
        """),
        {
            "company": company,
            "user": user,
        },
    ).scalar_one_or_none()

    if role is None:
        raise HTTPException(
            403,
            "An active company account is required.",
        )

    return role


def current_raw(session, company, document_id):

    value = session.execute(
        text("""
            SELECT ai_raw
            FROM documents
            WHERE company_id = :company
              AND id = :document
        """),
        {
            "company": company,
            "document": document_id,
        },
    ).scalar_one()

    return dict(value) if isinstance(value, dict) else {}


def ai_storage_available(session, signature):
    """True when the M1 schema provides the AI persistence function (migration 138)."""

    return session.execute(
        text("SELECT to_regprocedure(:signature) IS NOT NULL"),
        {"signature": signature},
    ).scalar_one()


def store_ai_result(session, document_id, raw, actor=None):
    """Keep the complete AI contract (fields, evidence, raw/calibrated confidence,
    methods, model versions, languages, review flags) as an immutable extraction
    run. documents.ai_raw keeps only the latest result and is overwritten on
    reprocessing; extraction_runs keeps every run."""

    payload = raw.get("ai_payload") if isinstance(raw, dict) else None

    if not isinstance(payload, dict) or not payload.get("document_type"):
        return None

    if not ai_storage_available(session, "ai_store_extraction(uuid,jsonb,uuid)"):
        return None

    return session.execute(
        text("SELECT ai_store_extraction(:document, CAST(:payload AS JSONB), :actor)"),
        {
            "document": document_id,
            "payload": encode_json(payload),
            "actor": actor,
        },
    ).scalar_one()


def correction_values(data):
    """Editable header values in the AI field vocabulary (extraction contract v2)."""

    def text_value(value):
        return None if value is None else str(value)

    return {
        "number": data.number,
        "supplier_name": data.supplier_name,
        "date": (
            data.business_date.isoformat()
            if data.business_date is not None
            else None
        ),
        "currency": data.currency,
        "subtotal": text_value(data.subtotal),
        "tax_amount": text_value(data.tax_amount),
        "discount_amount": text_value(data.discount_amount),
        "total_amount": text_value(data.total_amount),
    }


def record_merged_corrections(
    session, company, document_id, user, raw, data, kind,
):
    """Record canonical corrections without duplicating legacy rows."""

    if not ai_storage_available(
        session, "ai_record_correction(uuid,text,text,uuid)"
    ):
        return record_field_corrections(
            session, company, document_id, user, raw, data, kind,
        )

    run_id = raw.get("database_run_id")
    payload = raw.get("ai_payload")

    if (
        not run_id
        and not raw.get("extraction_history")
        and isinstance(payload, dict)
    ):
        run_id = session.execute(
            text("""
                SELECT id
                FROM extraction_runs
                WHERE company_id = :company
                  AND document_id = :document
                  AND payload = CAST(:payload AS JSONB) - 'ocr_text'
                ORDER BY run_no DESC
                LIMIT 1
            """),
            {
                "company": company,
                "document": document_id,
                "payload": encode_json(payload),
            },
        ).scalar_one_or_none()

    if not run_id:
        return record_field_corrections(
            session, company, document_id, user, raw, data, kind,
        )

    fields = set(
        session.execute(
            text("""
                SELECT field_name
                FROM extraction_field_results
                WHERE company_id = :company
                  AND document_id = :document
                  AND run_id = :run_id
            """),
            {
                "company": company,
                "document": document_id,
                "run_id": run_id,
            },
        ).scalars()
    )

    values = correction_values(data)
    values["po_reference"] = data.po_reference

    if kind == "PO":
        values = {
            name: values[name]
            for name in (
                "number", "supplier_name", "date",
                "currency", "total_amount",
            )
        }

    aliases = {
        "number": (
            "invoice_number" if kind == "INVOICE" else "po_number"
        ),
        "date": (
            "invoice_date" if kind == "INVOICE" else "order_date"
        ),
    }

    excluded = set()
    recorded = 0

    for field_name, value in values.items():
        alias = aliases.get(field_name, field_name)
        actual = field_name if field_name in fields else alias

        if actual not in fields:
            continue

        recorded += int(
            session.execute(
                text("""
                    SELECT ai_record_correction(
                        :document, :field, :value, :user
                    ) IS NOT NULL
                """),
                {
                    "document": document_id,
                    "field": actual,
                    "value": value,
                    "user": user,
                },
            ).scalar_one()
        )

        excluded.add(alias)

    return recorded + record_field_corrections(
        session, company, document_id, user, raw, data, kind,
        exclude_fields=excluded,
    )


def persist_data(
    session,
    company,
    document_id,
    kind,
    data,
    confidences,
):

    params = {
        "company": company,
        "document": document_id,
        "number": data.number,
        "supplier": data.supplier_name,
        "business_date": data.business_date,
        "currency": data.currency,
        "subtotal": data.subtotal,
        "tax": data.tax_amount,
        "discount": data.discount_amount,
        "total": data.total_amount,
        "confidence": encode_json(confidences),
        "normalized_number": normalize_number(data.number) or None,
        "normalized_supplier": normalize(data.supplier_name) or None,
    }

    if kind == "INVOICE":

        reopen_changed_duplicate_decisions(
            session,
            company,
            document_id,
            data.supplier_name,
            data.number,
        )

        parent = session.execute(
            text("""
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
                    field_confidence,
                    normalized_number,
                    normalized_supplier
                )
                VALUES (
                    :company,
                    :document,
                    :number,
                    :supplier,
                    :business_date,
                    :currency,
                    :subtotal,
                    :tax,
                    :discount,
                    :total,
                    CAST(:confidence AS JSONB),
                    :normalized_number,
                    :normalized_supplier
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
                    field_confidence = EXCLUDED.field_confidence,
                    normalized_number = EXCLUDED.normalized_number,
                    normalized_supplier = EXCLUDED.normalized_supplier
                WHERE invoices.company_id = EXCLUDED.company_id
                RETURNING id
            """),
            params,
        ).scalar_one()

        item_table = "invoice_items"
        parent_column = "invoice_id"

    else:

        parent = session.execute(
            text("""
                INSERT INTO purchase_orders (
                    company_id,
                    document_id,
                    po_number,
                    supplier_name,
                    order_date,
                    currency,
                    total_amount,
                    field_confidence,
                    normalized_number,
                    normalized_supplier
                )
                VALUES (
                    :company,
                    :document,
                    :number,
                    :supplier,
                    :business_date,
                    :currency,
                    :total,
                    CAST(:confidence AS JSONB),
                    :normalized_number,
                    :normalized_supplier
                )
                ON CONFLICT (document_id)
                DO UPDATE SET
                    po_number = EXCLUDED.po_number,
                    supplier_name = EXCLUDED.supplier_name,
                    order_date = EXCLUDED.order_date,
                    currency = EXCLUDED.currency,
                    total_amount = EXCLUDED.total_amount,
                    field_confidence = EXCLUDED.field_confidence,
                    normalized_number = EXCLUDED.normalized_number,
                    normalized_supplier = EXCLUDED.normalized_supplier
                WHERE purchase_orders.company_id = EXCLUDED.company_id
                RETURNING id
            """),
            params,
        ).scalar_one()

        item_table = "po_items"
        parent_column = "purchase_order_id"

    for line_no, item in enumerate(data.items, start=1):

        session.execute(
            text(f"""
                INSERT INTO {item_table} (
                    company_id,
                    {parent_column},
                    line_no,
                    description,
                    quantity,
                    unit_price,
                    line_total
                )
                VALUES (
                    :company,
                    :parent,
                    :line_no,
                    :description,
                    :quantity,
                    :unit_price,
                    :line_total
                )
                ON CONFLICT (
                    {parent_column},
                    line_no
                )
                DO UPDATE SET
                    description = EXCLUDED.description,
                    quantity = EXCLUDED.quantity,
                    unit_price = EXCLUDED.unit_price,
                    line_total = EXCLUDED.line_total
                WHERE {item_table}.company_id = EXCLUDED.company_id
            """),
            {
                "company": company,
                "parent": parent,
                "line_no": line_no,
                "description": item.description,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.line_total,
            },
        )

    session.execute(
        text(f"""
            DELETE FROM {item_table}
            WHERE company_id = :company
              AND {parent_column} = :parent
              AND line_no > :last_line
        """),
        {
            "company": company,
            "parent": parent,
            "last_line": len(data.items),
        },
    )

    return parent


def get_line_item_ids(session, company, parent_id, kind):
    if kind == "INVOICE":
        table = "invoice_items"
        parent_column = "invoice_id"
    elif kind == "PO":
        table = "po_items"
        parent_column = "purchase_order_id"
    else:
        raise ValueError("Unsupported document type.")

    rows = session.execute(
        text(f"""
            SELECT id, line_no
            FROM {table}
            WHERE company_id = :company
              AND {parent_column} = :parent
            ORDER BY line_no
        """),
        {"company": company, "parent": parent_id},
    ).mappings().all()
    return {row["line_no"]: row["id"] for row in rows}


def matching_rows(session, company, document_id):

    return session.execute(
        text("""
            SELECT m.id,
                   m.result,
                   m.differences,
                   m.created_at,
                   m.created_by,
                   p.document_id AS po_document_id,
                   p.po_number
            FROM po_matches m
            JOIN invoices i
                ON i.company_id = m.company_id
                AND i.id = m.invoice_id
            JOIN purchase_orders p
                ON p.company_id = m.company_id
                AND p.id = m.purchase_order_id
            WHERE m.company_id = :company
              AND i.document_id = :document
            ORDER BY m.created_at DESC, m.id
        """),
        {
            "company": company,
            "document": document_id,
        },
    ).mappings().all()


def match_is_stale(
    session,
    company,
    invoice,
    row,
):

    result = row["differences"]

    if not isinstance(result, dict):
        return True

    if not result.get("invoice_fingerprint"):
        return True

    po = full_document(
        session,
        document_row(
            session,
            company,
            row["po_document_id"],
        ),
    )

    return (
        result["invoice_fingerprint"] != fingerprint(invoice)
        or result.get("po_fingerprint") != fingerprint(po)
        or po.status in {"DUPLICATE", "PROCESSING"}
    )


def required_fields_missing(document):

    data = get_extracted_data(document)

    if data is None:
        return True

    number = (
        getattr(data, "invoice_number", None)
        or getattr(data, "po_number", None)
    )

    business_date = (
        getattr(data, "invoice_date", None)
        or getattr(data, "order_date", None)
    )

    if not (
        number
        and number.strip()
        and data.supplier_name
        and data.supplier_name.strip()
        and business_date
        and data.currency
        and data.total_amount is not None
        and data.line_items
    ):
        return True

    # Tax and discount are optional.
    # Financial validation handles their effect on totals.

    if document.document_type == "INVOICE":

        if data.subtotal is None:
            return True

    return any(
        not item.description.strip()
        or item.quantity is None
        or item.unit_price is None
        or item.line_total is None
        for item in data.line_items
    )


def build_extraction_history(previous, output):
    attempt = int(previous.get("attempt", 0)) + 1
    history = list(previous.get("extraction_history") or [])

    if not history and previous.get("attempt"):
        history.append({
            "attempt": previous["attempt"],
            "method": previous.get("method"),
            "warnings": previous.get("warnings", []),
            "ai_payload": previous.get("ai_payload"),
            "is_mock": previous.get("is_mock", False),
            "legacy": True,
        })

    raw = dict(output.raw)
    history.append({
        "attempt": attempt,
        "outcome": output.outcome,
        "method": output.method,
        "warnings": output.warnings,
        "ai_payload": raw.get("ai_payload"),
        "is_mock": raw.get("is_mock", False),
        "confidences": output.confidences,
        "data": (
            output.data.model_dump(mode="json")
            if output.data is not None else None
        ),
        "extraction_v2": (
            output.extraction_v2.model_dump(mode="json")
            if output.extraction_v2 is not None else None
        ),
    })
    raw["attempt"] = attempt
    raw["extraction_history"] = history
    return raw


class PostgresWorkflow:

    def __init__(self, session_factory=None):
        self._factory = session_factory

    def sessions(self):
        return (
            self._factory
            if self._factory is not None
            else get_session_factory()
        )

    def begin_processing(
        self,
        company,
        user,
        document_id,
        *,
        retry=False,
        durable=False,
    ):

        with self.sessions().begin() as session:

            tenant(session, company)
            lock_company(session, company)
            require_active_user(session, company, user)

            row = document_row(
                session,
                company,
                document_id,
                lock=True,
            )

            status = row["status"]

            if status in READ_ONLY_STATES:
                raise HTTPException(
                    409,
                    "Document cannot be reprocessed.",
                )

            if durable and status == "PROCESSING":
                active = session.execute(text("""
                    SELECT id FROM processing_jobs
                    WHERE company_id=:company AND document_id=:document
                      AND status IN ('QUEUED','RUNNING') LIMIT 1
                """), {"company": company, "document": document_id}).scalar_one_or_none()
                if active is not None:
                    return row["updated_at"]

            if status == "PROCESSING":

                current_time = session.execute(
                    text("SELECT clock_timestamp()")
                ).scalar_one()

                if (
                    not retry
                    or current_time - row["updated_at"]
                    < PROCESSING_TIMEOUT
                ):
                    raise HTTPException(
                        409,
                        "Document is already processing.",
                    )

            elif status != "UPLOADED" and not retry:
                raise HTTPException(
                    409,
                    "Use reprocess for an existing extraction.",
                )

            revision = session.execute(
                text("""
                    UPDATE documents
                    SET status = 'PROCESSING',
                        reviewed_by = NULL,
                        reviewed_at = NULL,
                        approved_by = NULL,
                        approved_at = NULL,
                        error_message = NULL,
                        updated_at = clock_timestamp()
                    WHERE company_id = :company
                      AND id = :document
                    RETURNING updated_at
                """),
                {
                    "company": company,
                    "document": document_id,
                },
            ).scalar_one()

            if durable:
                enqueue(session, company, document_id, "REPROCESS" if retry else "EXTRACT")
            return revision

    def finish_processing(
        self,
        company,
        document_id,
        revision,
        output,
        *,
        transaction=None,
    ):

        with (nullcontext(transaction) if transaction is not None
              else self.sessions().begin()) as session:

            session.execute(
                text("""
                    SELECT set_config('app.company_id', :company, true)
                """),
                {"company": str(company)},
            )

            lock_company(session, company)

            row = document_row(
                session,
                company,
                document_id,
                lock=True,
            )

            if (
                row["status"] != "PROCESSING"
                or row["updated_at"] != revision
            ):
                return False

            previous = current_raw(
                session,
                company,
                document_id,
            )

            raw = build_extraction_history(previous, output)
            parent_id = None

            if output.data is not None:

                parent_id = persist_data(
                    session,
                    company,
                    document_id,
                    row["doc_type"],
                    output.data,
                    output.confidences,
                )

            else:

                from app.schemas.workflow import EditableDocumentData

                if get_extracted_data(
                    full_document(session, row)
                ) is not None:

                    persist_data(
                        session,
                        company,
                        document_id,
                        row["doc_type"],
                        EditableDocumentData(),
                        {},
                    )

            line_item_ids = {}
            if output.extraction_v2 is not None:
                if parent_id is not None:
                    line_item_ids = get_line_item_ids(
                        session, company, parent_id, row["doc_type"],
                    )
                # AI line numbers can be non-contiguous; storage uses sorted positions.
                source_items = (output.raw.get("ai_payload") or {}).get("items") or []
                if source_items and all("line_no" in item for item in source_items):
                    line_item_ids = {
                        item["line_no"]: line_item_ids[position]
                        for position, item in enumerate(
                            sorted(source_items, key=lambda item: item["line_no"]), 1
                        )
                        if position in line_item_ids
                    }
            run_id = store_ai_result(session, document_id, raw)

            if run_id is not None:
                raw["database_run_id"] = str(run_id)
                raw["extraction_history"][-1]["database_run_id"] = str(run_id)

                for source_line, item_id in line_item_ids.items():
                    session.execute(
                        text("""
                            UPDATE extraction_evidence
                            SET line_item_id = :item
                            WHERE company_id = :company
                              AND document_id = :document
                              AND run_id = :run_id
                              AND target = 'LINE_ITEM'
                              AND line_no = :line_no
                        """),
                        {
                            "item": item_id,
                            "company": company,
                            "document": document_id,
                            "run_id": run_id,
                            "line_no": source_line,
                        },
                    )

            elif output.extraction_v2 is not None:
                raw["evidence_persistence"] = persist_extraction_v2(
                    session,
                    company,
                    document_id,
                    row["doc_type"],
                    output.extraction_v2,
                    raw["attempt"],
                    line_item_ids=line_item_ids,
                )

            session.execute(
                text("""
                    UPDATE documents
                    SET status = 'PENDING_REVIEW',
                        extraction_outcome = :outcome,
                        ai_raw = CAST(:raw AS JSONB),
                        ocr_text = :ocr_text,
                        error_message = :error,
                        updated_at = clock_timestamp()
                    WHERE company_id = :company
                      AND id = :document
                """),
                {
                    "company": company,
                    "document": document_id,
                    "outcome": output.outcome,
                    "raw": encode_json(raw),
                    "ocr_text": output.ocr_text,
                    "error": (
                        "Extraction failed. Manual entry is available."
                        if output.outcome == "FAILED"
                        else None
                    ),
                },
            )

            refresh_document_checks(
                session,
                company,
                document_id,
            )

            return True

    def status(self, company, document_id):

        with self.sessions()() as session:
            tenant(session, company)

            row = document_row(
                session,
                company,
                document_id,
            )

            details = session.execute(
                text("""
                    SELECT error_message,
                           reviewed_by,
                           reviewed_at,
                           approved_by,
                           approved_at,
                           ai_raw
                    FROM documents
                    WHERE company_id = :company
                      AND id = :document
                """),
                {
                    "company": company,
                    "document": document_id,
                },
            ).mappings().one()

            raw = details["ai_raw"] or {}

            if not isinstance(raw, dict):
                raw = {}

            return {
                "document_id": document_id,
                "status": row["status"],
                "outcome": row["extraction_outcome"],
                "updated_at": row["updated_at"],
                "message": details["error_message"],
                "reviewed_by": details["reviewed_by"],
                "reviewed_at": details["reviewed_at"],
                "approved_by": details["approved_by"],
                "approved_at": details["approved_at"],
                "is_mock": bool(raw.get("is_mock")),
                "manual_edit": raw.get("manual_edit"),
            }

    def save(
        self,
        company,
        user,
        document_id,
        request,
    ):

        with self.sessions().begin() as session:

            session.execute(
                text("SELECT set_config('app.company_id', :company, true)"),
                {"company": str(company)},
            )

            lock_company(session, company)
            require_active_user(session, company, user)

            row = document_row(
                session,
                company,
                document_id,
                lock=True,
            )

            require_editable(row)
            require_revision(row, request.revision)

            raw = current_raw(
                session,
                company,
                document_id,
            )

            data = request.data
            update_reference = "po_reference" in data.model_fields_set
            if row["doc_type"] == "PO" and data.po_reference is not None:
                raise HTTPException(422, "PO reference is only valid on invoices.")
            if row["doc_type"] == "INVOICE" and not update_reference:
                current_reference = session.execute(
                    text("""
                        SELECT to_jsonb(invoices)->>'po_reference'
                        FROM invoices
                        WHERE company_id = :company AND document_id = :document
                    """),
                    {"company": company, "document": document_id},
                ).scalar_one_or_none()
                data = data.model_copy(update={"po_reference": current_reference})

            raw["manual_edit"] = {
                "user_id": str(user),
                "note": request.note,
            }

            persist_data(
                session,
                company,
                document_id,
                row["doc_type"],
                data,
                {},
            )

            if row["doc_type"] == "INVOICE" and update_reference:
                session.execute(
                    text("""
                        UPDATE invoices SET po_reference = :po_reference
                        WHERE company_id = :company AND document_id = :document
                    """),
                    {"company": company, "document": document_id,
                     "po_reference": data.po_reference},
                )

            record_merged_corrections(
                session, company, document_id, user,
                raw, data, row["doc_type"],
            )

            session.execute(
                text("""
                    UPDATE documents
                    SET status = 'PENDING_REVIEW',
                        ai_raw = CAST(:raw AS JSONB),
                        reviewed_by = NULL,
                        reviewed_at = NULL,
                        approved_by = NULL,
                        approved_at = NULL,
                        updated_at = clock_timestamp()
                    WHERE company_id = :company
                      AND id = :document
                """),
                {
                    "company": company,
                    "document": document_id,
                    "raw": encode_json(raw),
                },
            )

            refresh_document_checks(
                session,
                company,
                document_id,
            )

            return full_document(
                session,
                document_row(
                    session,
                    company,
                    document_id,
                ),
            )

    def review(
        self,
        company,
        user,
        document_id,
        revision,
    ):

        with self.sessions().begin() as session:

            lock_company(session, company)
            require_active_user(session, company, user)

            row = document_row(
                session,
                company,
                document_id,
                lock=True,
            )

            require_revision(row, revision)

            if row["status"] != "PENDING_REVIEW":
                raise HTTPException(
                    409,
                    "Document is not awaiting review.",
                )

            document = full_document(session, row)

            if required_fields_missing(document):
                raise HTTPException(
                    409,
                    "Complete the required fields before review.",
                )

            refresh_document_checks(
                session,
                company,
                document_id,
            )

            session.execute(
                text("""
                    UPDATE documents
                    SET status = 'REVIEWED',
                        reviewed_by = :user,
                        reviewed_at = clock_timestamp(),
                        updated_at = clock_timestamp()
                    WHERE company_id = :company
                      AND id = :document
                """),
                {
                    "company": company,
                    "document": document_id,
                    "user": user,
                },
            )

            return full_document(
                session,
                document_row(
                    session,
                    company,
                    document_id,
                ),
            )

    def approve(
        self,
        company,
        user,
        document_id,
        revision,
    ):

        with self.sessions().begin() as session:

            lock_company(session, company)

            role = require_active_user(
                session,
                company,
                user,
            )

            if not is_admin_role(role):
                raise HTTPException(
                    403,
                    "Administrator approval is required.",
                )

            row = document_row(
                session,
                company,
                document_id,
                lock=True,
            )

            require_revision(row, revision)

            if row["status"] != "REVIEWED":
                raise HTTPException(
                    409,
                    "Review the document before approval.",
                )

            document = full_document(session, row)

            raw = current_raw(
                session,
                company,
                document_id,
            )

            if raw.get("is_mock") and not raw.get("manual_edit"):
                raise HTTPException(
                    409,
                    "Verify and save mock data manually before approval.",
                )

            if required_fields_missing(document):
                raise HTTPException(
                    409,
                    "Required document fields are missing.",
                )

            issues, duplicates = refresh_document_checks(
                session,
                company,
                document_id,
            )

            if any(
                issue.severity == "ERROR"
                and not issue.acknowledged
                for issue in issues
            ):
                raise HTTPException(
                    409,
                    "Unacknowledged financial errors prevent approval.",
                )

            if any(
                flag.resolution != "DISMISSED"
                for flag in duplicates
            ):
                raise HTTPException(
                    409,
                    "Unresolved or confirmed duplicates prevent approval.",
                )

            if row["doc_type"] == "INVOICE":

                for match in matching_rows(
                    session,
                    company,
                    document_id,
                ):

                    if match_is_stale(
                        session,
                        company,
                        document,
                        match,
                    ):
                        raise HTTPException(
                            409,
                            "A saved PO comparison is outdated. Run matching again.",
                        )

            session.execute(
                text("""
                    UPDATE documents
                    SET status = 'APPROVED',
                        approved_by = :user,
                        approved_at = clock_timestamp(),
                        updated_at = clock_timestamp()
                    WHERE company_id = :company
                      AND id = :document
                """),
                {
                    "company": company,
                    "document": document_id,
                    "user": user,
                },
            )

            return full_document(
                session,
                document_row(
                    session,
                    company,
                    document_id,
                ),
            )

    def candidates(
        self,
        company,
        invoice_document_id,
    ):

        with self.sessions()() as session:

            invoice = full_document(
                session,
                document_row(
                    session,
                    company,
                    invoice_document_id,
                ),
            )

            if invoice.document_type != "INVOICE":
                raise HTTPException(
                    422,
                    "Invoice document required.",
                )

            data = get_extracted_data(invoice)

            if not data or not data.supplier_name:
                return []

            rows = session.execute(
                text("""
                    SELECT p.document_id,
                           p.po_number,
                           p.supplier_name,
                           p.order_date,
                           p.currency,
                           p.total_amount,
                           d.status
                    FROM purchase_orders p
                    JOIN documents d
                        ON d.company_id = p.company_id
                        AND d.id = p.document_id
                    WHERE p.company_id = :company
                      AND d.status IN (
                          'PENDING_REVIEW',
                          'REVIEWED',
                          'APPROVED'
                      )
                    ORDER BY p.order_date DESC NULLS LAST
                """),
                {"company": company},
            ).mappings().all()

            supplier = normalize(data.supplier_name)

            return [
                dict(row)
                for row in rows
                if normalize(row["supplier_name"]) == supplier
            ]

    def match(self, company, user, request):

        with self.sessions().begin() as session:

            lock_company(session, company)
            require_active_user(session, company, user)

            invoice_row = document_row(
                session,
                company,
                request.invoice_document_id,
                lock=True,
            )

            po_row = document_row(
                session,
                company,
                request.po_document_id,
                lock=True,
            )

            require_editable(invoice_row)
            require_revision(invoice_row, request.revision)

            if (
                invoice_row["doc_type"] != "INVOICE"
                or po_row["doc_type"] != "PO"
            ):
                raise HTTPException(
                    422,
                    "An invoice and purchase order are required.",
                )

            if po_row["status"] not in {
                "PENDING_REVIEW",
                "REVIEWED",
                "APPROVED",
            }:
                raise HTTPException(
                    409,
                    "Purchase order is not ready for comparison.",
                )

            invoice = full_document(session, invoice_row)
            po = full_document(session, po_row)

            try:
                result = compare_documents(invoice, po)

            except ValueError as exc:
                raise HTTPException(
                    422,
                    str(exc),
                ) from exc

            params = {
                "company": company,
                "invoice_document": request.invoice_document_id,
                "po_document": request.po_document_id,
                "result": result["result"],
                "differences": encode_json(result),
                "user": user,
            }

            saved_id = session.execute(
                text("""
                    INSERT INTO po_matches (
                        company_id,
                        invoice_id,
                        purchase_order_id,
                        result,
                        differences,
                        created_by
                    )
                    SELECT :company,
                           i.id,
                           p.id,
                           :result,
                           CAST(:differences AS JSONB),
                           :user
                    FROM invoices i
                    CROSS JOIN purchase_orders p
                    WHERE i.company_id = :company
                      AND p.company_id = :company
                      AND i.document_id = :invoice_document
                      AND p.document_id = :po_document
                    ON CONFLICT (
                        invoice_id,
                        purchase_order_id
                    )
                    DO UPDATE SET
                        result = EXCLUDED.result,
                        differences = EXCLUDED.differences,
                        created_by = EXCLUDED.created_by,
                        created_at = clock_timestamp()
                    WHERE po_matches.company_id = EXCLUDED.company_id
                    RETURNING id
                """),
                params,
            ).scalar_one()

            session.execute(
                text("""
                    UPDATE documents
                    SET status = 'PENDING_REVIEW',
                        reviewed_by = NULL,
                        reviewed_at = NULL,
                        updated_at = clock_timestamp()
                    WHERE company_id = :company
                      AND id = :invoice_document
                """),
                params,
            )

            return {
                "id": saved_id,
                "po_document_id": request.po_document_id,
                **result,
            }

    def matches(
        self,
        company,
        invoice_document_id,
    ):

        with self.sessions()() as session:

            invoice = full_document(
                session,
                document_row(
                    session,
                    company,
                    invoice_document_id,
                ),
            )

            if invoice.document_type != "INVOICE":
                raise HTTPException(
                    422,
                    "Invoice document required.",
                )

            return [
                {
                    **dict(row),
                    "stale": match_is_stale(
                        session,
                        company,
                        invoice,
                        row,
                    ),
                }
                for row in matching_rows(
                    session,
                    company,
                    invoice_document_id,
                )
            ]

    def remove_match(
        self,
        company,
        user,
        document_id,
        match_id: UUID,
        revision,
    ):

        with self.sessions().begin() as session:

            lock_company(session, company)
            require_active_user(session, company, user)

            row = document_row(
                session,
                company,
                document_id,
                lock=True,
            )

            require_editable(row)
            require_revision(row, revision)

            deleted = session.execute(
                text("""
                    DELETE FROM po_matches m
                    USING invoices i
                    WHERE m.company_id = :company
                      AND i.company_id = m.company_id
                      AND i.id = m.invoice_id
                      AND i.document_id = :document
                      AND m.id = :match
                    RETURNING m.id
                """),
                {
                    "company": company,
                    "document": document_id,
                    "match": match_id,
                },
            ).scalar_one_or_none()

            if deleted is None:
                raise HTTPException(
                    404,
                    "Comparison not found.",
                )

            session.execute(
                text("""
                    UPDATE documents
                    SET status = 'PENDING_REVIEW',
                        reviewed_by = NULL,
                        reviewed_at = NULL,
                        updated_at = clock_timestamp()
                    WHERE company_id = :company
                      AND id = :document
                """),
                {
                    "company": company,
                    "document": document_id,
                },
            )

            return {"removed": True}
