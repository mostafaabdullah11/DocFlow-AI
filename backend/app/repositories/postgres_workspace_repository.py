from __future__ import annotations

import math
import re

from hashlib import sha256
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import text

from app.db.session import get_session_factory
from app.repositories.processing_jobs_repository import enqueue, tenant
from app.repositories.tenant_scope import BoundTenantSessionFactory

from app.schemas.documents import (
    ExtractionMethod,
    ExtractionWarning,
    FieldConfidence,
)

from app.schemas.workspace import (
    DashboardCounts,
    DuplicateFlag,
    StoredExtraction,
    StoredInvoice,
    StoredLineItem,
    StoredPurchaseOrder,
    ValidationIssue,
    WorkspaceDocument,
    WorkspaceList,
)

from app.services.duplicate_service import (
    match_basis,
    normalize,
    normalize_number,
)

from app.services.file_service import inspect_file
from app.services.validation_service import validate_document


DOCUMENT_COLUMNS = """
    d.id,
    d.company_id,
    d.uploaded_by,
    d.doc_type,
    d.status,
    d.original_filename,
    d.mime_type,
    d.size_bytes,
    d.page_count,
    d.created_at,
    d.updated_at,
    d.extraction_outcome
"""

BUSINESS_JOINS = """
    LEFT JOIN invoices i
        ON i.company_id = d.company_id
        AND i.document_id = d.id

    LEFT JOIN purchase_orders p
        ON p.company_id = d.company_id
        AND p.document_id = d.id
"""

BUCKET_CONDITIONS = {
    "processed": """
        d.status IN (
            'PENDING_REVIEW',
            'REVIEWED',
            'APPROVED',
            'DUPLICATE'
        )
    """,

    "review": """
        d.status = 'PENDING_REVIEW'
    """,

    "duplicates": """
        (
            d.status = 'DUPLICATE'
            OR EXISTS (
                SELECT 1
                FROM duplicate_flags f
                WHERE f.company_id = d.company_id
                  AND f.document_id = d.id
                  AND f.resolution = 'UNRESOLVED'
            )
        )
    """,

    "warnings": """
        EXISTS (
            SELECT 1
            FROM validation_issues v
            WHERE v.company_id = d.company_id
              AND v.document_id = d.id
              AND v.severity = 'WARNING'
        )
    """,
}

LOCKED_STATES = {"APPROVED", "DUPLICATE"}


def lock_company(session, company_id):

    row = session.execute(
        text("""
            SELECT id
            FROM companies
            WHERE id = :company
            FOR UPDATE
        """),
        {"company": company_id},
    ).first()

    if row is None:
        raise HTTPException(404, "Company not found.")


def document_row(
    session,
    company_id,
    document_id,
    *,
    lock=False,
):

    suffix = " FOR UPDATE OF d" if lock else ""

    row = session.execute(
        text(f"""
            SELECT {DOCUMENT_COLUMNS}
            FROM documents d
            WHERE d.company_id = :company
              AND d.id = :document
            {suffix}
        """),
        {
            "company": company_id,
            "document": document_id,
        },
    ).mappings().first()

    if row is None:
        raise HTTPException(404, "Document not found.")

    return row


def document_metadata(row):

    return WorkspaceDocument(
        document_id=row["id"],
        company_id=row["company_id"],
        uploaded_by=row["uploaded_by"],
        document_type=row["doc_type"],
        status=row["status"],
        file_name=row["original_filename"],
        content_type=row["mime_type"],
        file_size=row["size_bytes"],
        page_count=row["page_count"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        extraction=(
            StoredExtraction(
                document_type=row["doc_type"],
                outcome=row["extraction_outcome"],
            )
            if row["extraction_outcome"]
            else None
        ),
        is_fixture=False,
    )


def parse_confidences(raw):

    if not isinstance(raw, dict):
        return []

    result = []

    for field, score in sorted(raw.items()):

        if isinstance(score, bool):
            continue

        try:
            score = float(score)

        except (ValueError, TypeError):
            continue

        if math.isfinite(score) and 0 <= score <= 1:

            result.append(
                FieldConfidence(
                    field=str(field),
                    score=score,
                )
            )

    return result


def parse_warnings(raw):

    if not isinstance(raw, dict):
        return []

    warnings = raw.get("warnings")

    if not isinstance(warnings, list):
        return []

    result = []

    for item in warnings:

        try:
            result.append(
                ExtractionWarning.model_validate(item)
            )

        except ValidationError:
            continue

    return result


def load_extraction(session, row):

    company_id = row["company_id"]
    document_id = row["id"]

    params = {
        "company": company_id,
        "document": document_id,
    }

    is_invoice = row["doc_type"] == "INVOICE"

    if is_invoice:

        header = session.execute(
            text("""
                SELECT id,
                       invoice_number,
                       to_jsonb(invoices)->>'po_reference' AS po_reference,
                       supplier_name,
                       invoice_date,
                       currency,
                       subtotal,
                       tax_amount,
                       discount_amount,
                       total_amount,
                       field_confidence
                FROM invoices
                WHERE company_id = :company
                  AND document_id = :document
            """),
            params,
        ).mappings().first()

        item_table = "invoice_items"
        parent_column = "invoice_id"

    else:

        header = session.execute(
            text("""
                SELECT id,
                       po_number,
                       supplier_name,
                       order_date,
                       currency,
                       total_amount,
                       field_confidence
                FROM purchase_orders
                WHERE company_id = :company
                  AND document_id = :document
            """),
            params,
        ).mappings().first()

        item_table = "po_items"
        parent_column = "purchase_order_id"

    if header is None and row["extraction_outcome"] is None:
        return None

    raw = session.execute(
        text("""
            SELECT ai_raw
            FROM documents
            WHERE company_id = :company
              AND id = :document
        """),
        params,
    ).scalar_one()

    method = None

    if isinstance(raw, dict):

        try:
            method = ExtractionMethod(raw.get("method"))

        except (TypeError, ValueError):
            pass

    extraction = StoredExtraction(
        document_type=row["doc_type"],
        outcome=row["extraction_outcome"],
        method=method,
        warnings=parse_warnings(raw),
    )

    if header is None:
        return extraction

    items = session.execute(
        text(f"""
            SELECT description,
                   quantity,
                   unit_price,
                   line_total
            FROM {item_table}
            WHERE company_id = :company
              AND {parent_column} = :parent
            ORDER BY line_no
        """),
        {
            "company": company_id,
            "parent": header["id"],
        },
    ).mappings().all()

    line_items = [
        StoredLineItem(
            description=item["description"] or "",
            quantity=item["quantity"],
            unit_price=item["unit_price"],
            line_total=item["line_total"],
        )
        for item in items
    ]

    extraction.confidences = parse_confidences(
        header["field_confidence"]
    )

    if is_invoice:

        extraction.invoice = StoredInvoice(
            invoice_number=header["invoice_number"],
            po_reference=header["po_reference"],
            supplier_name=header["supplier_name"],
            invoice_date=header["invoice_date"],
            currency=header["currency"],
            subtotal=header["subtotal"],
            tax_amount=header["tax_amount"],
            discount_amount=header["discount_amount"],
            total_amount=header["total_amount"],
            line_items=line_items,
        )

    else:

        extraction.purchase_order = StoredPurchaseOrder(
            po_number=header["po_number"],
            supplier_name=header["supplier_name"],
            order_date=header["order_date"],
            currency=header["currency"],
            total_amount=header["total_amount"],
            line_items=line_items,
        )

    return extraction


def full_document(session, row):

    document = document_metadata(row)

    document.extraction = load_extraction(
        session,
        row,
    )

    return document


def issue_model(row):

    return ValidationIssue(
        id=row["id"],
        document_id=row["document_id"],
        rule_code=row["rule_code"],
        severity=row["severity"],
        field_key=row["field_key"] or "document",
        line_no=row["line_no"],
        message=row["message"],
        acknowledged=row["is_acknowledged"],
        note=row["note"],
        acknowledged_by=row["acknowledged_by"],
        acknowledged_at=row["acknowledged_at"],
    )


def flag_model(row):

    basis = {
        "SAME_SUPPLIER_AND_NUMBER": "SUPPLIER_AND_NUMBER",
        "SAME_FILE": "SAME_FILE_HASH",
    }.get(row["basis"], row["basis"])

    return DuplicateFlag(
        id=row["id"],
        document_id=row["document_id"],
        matched_document_id=row["matched_document_id"],
        matched_file_name=row["matched_file_name"],
        basis=[basis],
        resolution=row["resolution"],
        note=row["resolution_note"],
        resolved_by=row["resolved_by"],
        resolved_at=row["resolved_at"],
    )


def read_checks(
    session,
    company_id,
    document_id,
):

    params = {
        "company": company_id,
        "document": document_id,
    }

    issues = session.execute(
        text("""
            SELECT *
            FROM validation_issues
            WHERE company_id = :company
              AND document_id = :document
            ORDER BY
                CASE severity
                    WHEN 'ERROR' THEN 0
                    ELSE 1
                END,
                rule_code,
                field_key,
                id
        """),
        params,
    ).mappings().all()

    flags = session.execute(
        text("""
            SELECT f.*,
                   d.original_filename AS matched_file_name
            FROM duplicate_flags f
            JOIN documents d
                ON d.company_id = f.company_id
                AND d.id = f.matched_document_id
            WHERE f.company_id = :company
              AND f.document_id = :document
            ORDER BY f.id
        """),
        params,
    ).mappings().all()

    return (
        [issue_model(row) for row in issues],
        [flag_model(row) for row in flags],
    )


def refresh_validation(session, document):

    generated = validate_document(document)

    expected_ids = {
        issue.id for issue in generated
    }

    params = {
        "company": document.company_id,
        "document": document.document_id,
    }

    existing_ids = session.execute(
        text("""
            SELECT id
            FROM validation_issues
            WHERE company_id = :company
              AND document_id = :document
              AND workspace_managed = TRUE
        """),
        params,
    ).scalars().all()

    # Preserve findings created by other team components.

    for issue_id in existing_ids:

        if issue_id not in expected_ids:

            session.execute(
                text("""
                    DELETE FROM validation_issues
                    WHERE company_id = :company
                      AND document_id = :document
                      AND id = :id
                      AND workspace_managed = TRUE
                """),
                {
                    **params,
                    "id": issue_id,
                },
            )

    for issue in generated:

        line = re.search(
            r"line_items\[(\d+)\]",
            issue.field_key,
        )

        line_no = int(line.group(1)) + 1 if line else None

        session.execute(
            text("""
                INSERT INTO validation_issues (
                    id,
                    company_id,
                    document_id,
                    rule_code,
                    severity,
                    field_key,
                    line_no,
                    message,
                    workspace_managed
                )
                VALUES (
                    :id,
                    :company,
                    :document,
                    :rule,
                    :severity,
                    :field,
                    :line,
                    :message,
                    TRUE
                )
                ON CONFLICT (id) DO NOTHING
            """),
            {
                **params,
                "id": issue.id,
                "rule": issue.rule_code,
                "severity": issue.severity,
                "field": issue.field_key,
                "line": line_no,
                "message": issue.message,
            },
        )


def reopen_changed_duplicate_decisions(
    session,
    company,
    document_id,
    supplier,
    number,
):
    """
    Reopen dismissed business duplicates when an invoice identity
    changes and the new identity matches another invoice.

    Must run under the existing company transaction lock.
    External findings and immutable file-hash decisions are preserved.
    """

    params = {
        "company": company,
        "document": document_id,
    }

    old = session.execute(
        text("""
            SELECT supplier_name, invoice_number
            FROM invoices
            WHERE company_id = :company
              AND document_id = :document
        """),
        params,
    ).mappings().first()

    if old is not None and (
        normalize(old["supplier_name"]),
        normalize_number(old["invoice_number"]),
    ) == (
        normalize(supplier),
        normalize_number(number),
    ):
        return

    rows = session.execute(
        text("""
            SELECT f.id,
                   f.document_id,
                   f.matched_document_id,
                   owner.status AS owner_status,
                   current_doc.sha256 AS current_hash,
                   other_doc.sha256 AS other_hash,
                   i.supplier_name,
                   i.invoice_number

            FROM duplicate_flags f

            JOIN documents owner
              ON owner.company_id = f.company_id
             AND owner.id = f.document_id

            JOIN documents current_doc
              ON current_doc.company_id = f.company_id
             AND current_doc.id = :document

            JOIN documents other_doc
              ON other_doc.company_id = f.company_id
             AND other_doc.id =
                 CASE
                     WHEN f.document_id = :document
                     THEN f.matched_document_id
                     ELSE f.document_id
                 END

            LEFT JOIN invoices i
              ON i.company_id = f.company_id
             AND i.document_id = other_doc.id

            WHERE f.company_id = :company
              AND f.workspace_managed = TRUE
              AND f.resolution = 'DISMISSED'
              AND f.basis = 'SAME_SUPPLIER_AND_NUMBER'
              AND (
                  f.document_id = :document
                  OR f.matched_document_id = :document
              )
        """),
        params,
    ).mappings().all()

    for row in rows:

        basis = match_basis(
            supplier,
            number,
            row["current_hash"],
            row["supplier_name"],
            row["invoice_number"],
            row["other_hash"],
        )

        if not basis:
            continue

        owner_id = row["document_id"]
        matched_id = row["matched_document_id"]

        if row["owner_status"] in LOCKED_STATES:

            if owner_id == document_id:
                continue

            owner_id, matched_id = document_id, owner_id

        session.execute(
            text("""
                UPDATE duplicate_flags
                SET document_id = :owner,
                    matched_document_id = :matched,
                    basis = :basis,
                    resolution = 'UNRESOLVED',
                    resolution_note = NULL,
                    resolved_by = NULL,
                    resolved_at = NULL
                WHERE company_id = :company
                  AND id = :id
                  AND workspace_managed = TRUE
                  AND resolution = 'DISMISSED'
            """),
            {
                **params,
                "id": row["id"],
                "owner": owner_id,
                "matched": matched_id,
                "basis": (
                    "SAME_FILE"
                    if "SAME_FILE_HASH" in basis
                    else "SAME_SUPPLIER_AND_NUMBER"
                ),
            },
        )


def refresh_duplicates(
    session,
    company_id,
    document_id,
    *,
    new_upload=False,
):

    rows = session.execute(
        text("""
            SELECT d.id,
                   d.status,
                   d.created_at,
                   d.sha256,
                   i.supplier_name,
                   i.invoice_number
            FROM documents d
            LEFT JOIN invoices i
                ON i.company_id = d.company_id
                AND i.document_id = d.id
            WHERE d.company_id = :company
              AND d.doc_type = 'INVOICE'
            ORDER BY d.created_at, d.id
        """),
        {"company": company_id},
    ).mappings().all()

    current = next(
        (
            row for row in rows
            if row["id"] == document_id
        ),
        None,
    )

    if current is None:
        return

    existing = session.execute(
        text("""
            SELECT *
            FROM duplicate_flags
            WHERE company_id = :company
              AND (
                  document_id = :document
                  OR matched_document_id = :document
              )
        """),
        {
            "company": company_id,
            "document": document_id,
        },
    ).mappings().all()

    existing_pairs = {
        frozenset((
            row["document_id"],
            row["matched_document_id"],
        )): row
        for row in existing
    }

    active_pairs = set()

    for other in rows:

        if other["id"] == document_id:
            continue

        basis = match_basis(
            current["supplier_name"],
            current["invoice_number"],
            current["sha256"],
            other["supplier_name"],
            other["invoice_number"],
            other["sha256"],
        )

        if not basis:
            continue

        pair = frozenset((
            current["id"],
            other["id"],
        ))

        active_pairs.add(pair)

        database_basis = (
            "SAME_FILE"
            if "SAME_FILE_HASH" in basis
            else "SAME_SUPPLIER_AND_NUMBER"
        )

        previous = existing_pairs.get(pair)

        if previous is not None:

            if (
                previous["workspace_managed"]
                and previous["resolution"] == "UNRESOLVED"
                and previous["basis"] != database_basis
            ):

                session.execute(
                    text("""
                        UPDATE duplicate_flags
                        SET basis = :basis
                        WHERE id = :id
                          AND company_id = :company
                          AND resolution = 'UNRESOLVED'
                    """),
                    {
                        "basis": database_basis,
                        "id": previous["id"],
                        "company": company_id,
                    },
                )

            continue

        if new_upload:
            newer, older = current, other

        elif other["status"] == "APPROVED":
            newer, older = current, other

        elif current["status"] == "APPROVED":
            newer, older = other, current

        elif (
            current["created_at"],
            str(current["id"]),
        ) >= (
            other["created_at"],
            str(other["id"]),
        ):
            newer, older = current, other

        else:
            newer, older = other, current

        session.execute(
            text("""
                INSERT INTO duplicate_flags (
                    id,
                    company_id,
                    document_id,
                    matched_document_id,
                    basis,
                    resolution,
                    workspace_managed
                )
                VALUES (
                    :id,
                    :company,
                    :document,
                    :matched,
                    :basis,
                    'UNRESOLVED',
                    TRUE
                )
                ON CONFLICT DO NOTHING
            """),
            {
                "id": uuid4(),
                "company": company_id,
                "document": newer["id"],
                "matched": older["id"],
                "basis": database_basis,
            },
        )

    for pair, previous in existing_pairs.items():

        if (
            pair not in active_pairs
            and previous["workspace_managed"]
            and previous["resolution"] == "UNRESOLVED"
        ):

            session.execute(
                text("""
                    DELETE FROM duplicate_flags
                    WHERE company_id = :company
                      AND id = :id
                      AND workspace_managed = TRUE
                      AND resolution = 'UNRESOLVED'
                """),
                {
                    "company": company_id,
                    "id": previous["id"],
                },
            )


def refresh_document_checks(
    session,
    company_id,
    document_id,
):

    lock_company(session, company_id)

    row = document_row(
        session,
        company_id,
        document_id,
        lock=True,
    )

    if row["status"] in LOCKED_STATES:

        return read_checks(
            session,
            company_id,
            document_id,
        )

    if row["status"] not in ("UPLOADED", "PROCESSING"):

        document = full_document(session, row)

        refresh_validation(
            session,
            document,
        )

    refresh_duplicates(
        session,
        company_id,
        document_id,
    )

    return read_checks(
        session,
        company_id,
        document_id,
    )


class PostgresWorkspace:

    def __init__(self, session_factory=None):
        self._sessions = session_factory

    def sessions(self):

        if self._sessions is not None:
            return self._sessions

        return get_session_factory()

    def add(
        self,
        company,
        user,
        kind,
        name,
        mime,
        content,
        *,
        page_count=1,
        durable=False,
    ):

        document_id = uuid4()

        with self.sessions().begin() as session:

            tenant(session, company)
            lock_company(session, company)

            session.execute(
                text("""
                    INSERT INTO documents (
                        id,
                        company_id,
                        uploaded_by,
                        doc_type,
                        status,
                        original_filename,
                        mime_type,
                        size_bytes,
                        sha256,
                        file_data,
                        page_count,
                        created_at,
                        updated_at
                    )
                    VALUES (
                        :id,
                        :company,
                        :user,
                        :kind,
                        'UPLOADED',
                        :name,
                        :mime,
                        :size,
                        :digest,
                        :content,
                        :pages,
                        clock_timestamp(),
                        clock_timestamp()
                    )
                """),
                {
                    "id": document_id,
                    "company": company,
                    "user": user,
                    "kind": kind,
                    "name": name,
                    "mime": mime,
                    "size": len(content),
                    "digest": sha256(content).hexdigest(),
                    "content": content,
                    "pages": page_count,
                },
            )

            refresh_duplicates(
                session,
                company,
                document_id,
                new_upload=True,
            )

            if durable:
                session.execute(text("""
                    UPDATE documents SET status='PROCESSING', updated_at=clock_timestamp()
                    WHERE company_id=:company AND id=:document
                """), {"company": company, "document": document_id})
                enqueue(session, company, document_id, "EXTRACT")

            return document_metadata(
                document_row(
                    session,
                    company,
                    document_id,
                )
            )

    def get(self, company, doc_id):

        with self.sessions()() as session:

            row = document_row(
                session,
                company,
                doc_id,
            )

            document = full_document(
                session,
                row,
            )

            if document.page_count is None:

                content = session.execute(
                    text("""
                        SELECT file_data
                        FROM documents
                        WHERE company_id = :company
                          AND id = :document
                    """),
                    {
                        "company": company,
                        "document": doc_id,
                    },
                ).scalar_one()

                try:

                    document.page_count = inspect_file(
                        document.file_name,
                        document.content_type,
                        bytes(content),
                        10,
                    )

                except HTTPException:
                    document.page_count = None

            return document

    def original(self, company, doc_id):

        with self.sessions()() as session:

            row = document_row(
                session,
                company,
                doc_id,
            )

            content = session.execute(
                text("""
                    SELECT file_data
                    FROM documents
                    WHERE company_id = :company
                      AND id = :document
                """),
                {
                    "company": company,
                    "document": doc_id,
                },
            ).scalar_one()

            return (
                document_metadata(row),
                bytes(content),
            )

    def list(
        self,
        company,
        page=1,
        page_size=5,
        search="",
        kind=None,
        status=None,
        start=None,
        end=None,
        bucket=None,
    ):

        conditions = [
            "d.company_id = :company",
        ]

        params = {
            "company": company,
            "limit": page_size,
            "offset": (page - 1) * page_size,
        }

        if search.strip():

            conditions.append("""
                (
                    strpos(
                        lower(d.original_filename),
                        lower(:search)
                    ) > 0
                    OR strpos(
                        lower(coalesce(i.invoice_number, p.po_number, '')),
                        lower(:search)
                    ) > 0
                    OR strpos(
                        lower(coalesce(i.supplier_name, p.supplier_name, '')),
                        lower(:search)
                    ) > 0
                )
            """)

            params["search"] = search.strip()

        if kind:
            conditions.append("d.doc_type = :kind")
            params["kind"] = kind

        if status == "FAILED":

            conditions.append(
                "d.extraction_outcome = 'FAILED'"
            )

        elif status == "PROCESSED":

            conditions.append(
                BUCKET_CONDITIONS["processed"]
            )

        elif status:

            conditions.append("d.status = :status")

            params["status"] = (
                "PENDING_REVIEW"
                if status == "REVIEW_REQUIRED"
                else status
            )

        if start:

            conditions.append("""
                d.created_at >= (CAST(CAST(:start AS date) AS timestamp) AT TIME ZONE 'UTC')
            """)

            params["start"] = start

        if end:

            conditions.append("""
                d.created_at < ((CAST(:end AS date) + INTERVAL '1 day') AT TIME ZONE 'UTC')
            """)

            params["end"] = end

        if bucket:
            conditions.append(BUCKET_CONDITIONS[bucket])

        where = " AND ".join(conditions)
        joins = BUSINESS_JOINS if search.strip() else ""

        with self.sessions()() as session:

            tenant(session, company)
            total = session.execute(
                text(f"""
                    SELECT COUNT(*)
                    FROM documents d
                    {joins}
                    WHERE {where}
                """),
                params,
            ).scalar_one()

            rows = session.execute(
                text(f"""
                    SELECT {DOCUMENT_COLUMNS}
                    FROM documents d
                    {joins}
                    WHERE {where}
                    ORDER BY d.created_at DESC, d.id DESC
                    LIMIT :limit OFFSET :offset
                """),
                params,
            ).mappings().all()

            return WorkspaceList(
                items=[
                    document_metadata(row)
                    for row in rows
                ],
                total=int(total),
                page=page,
                page_size=page_size,
            )

    def checks(self, company, doc_id):

        with self.sessions()() as session:

            document_row(
                session,
                company,
                doc_id,
            )

            return read_checks(
                session,
                company,
                doc_id,
            )

    def refresh_checks(self, company, doc_id):

        with self.sessions().begin() as session:

            return refresh_document_checks(
                session,
                company,
                doc_id,
            )

    def acknowledge(
        self,
        company,
        user,
        issue_id,
        note,
    ):

        with self.sessions().begin() as session:

            lock_company(session, company)

            params = {
                "company": company,
                "id": issue_id,
            }

            row = session.execute(
                text("""
                    SELECT *
                    FROM validation_issues
                    WHERE company_id = :company
                      AND id = :id
                    FOR UPDATE
                """),
                params,
            ).mappings().first()

            if row is None:
                raise HTTPException(404, "Issue not found.")

            document = document_row(
                session,
                company,
                row["document_id"],
                lock=True,
            )

            if document["status"] in LOCKED_STATES:
                raise HTTPException(409, "Document is locked.")

            if row["is_acknowledged"]:
                return issue_model(row)

            if row["severity"] == "ERROR" and not note.strip():

                raise HTTPException(
                    422,
                    "An acknowledgement note is required.",
                )

            updated = session.execute(
                text("""
                    UPDATE validation_issues
                    SET is_acknowledged = TRUE,
                        note = :note,
                        acknowledged_by = :user,
                        acknowledged_at = now()
                    WHERE company_id = :company
                      AND id = :id
                    RETURNING *
                """),
                {
                    **params,
                    "note": note.strip(),
                    "user": user,
                },
            ).mappings().one()

            return issue_model(updated)

    def resolve(
        self,
        company,
        user,
        flag_id,
        resolution,
        note,
    ):

        if not note.strip():

            raise HTTPException(
                422,
                "A resolution note is required.",
            )

        with self.sessions().begin() as session:

            lock_company(session, company)

            params = {
                "company": company,
                "id": flag_id,
            }

            row = session.execute(
                text("""
                    SELECT *
                    FROM duplicate_flags
                    WHERE company_id = :company
                      AND id = :id
                    FOR UPDATE
                """),
                params,
            ).mappings().first()

            if row is None:

                raise HTTPException(
                    404,
                    "Duplicate flag not found.",
                )

            if row["resolution"] != "UNRESOLVED":

                raise HTTPException(
                    409,
                    "Flag has already been resolved.",
                )

            document = document_row(
                session,
                company,
                row["document_id"],
                lock=True,
            )

            if (
                document["status"] == "APPROVED"
                and resolution == "CONFIRMED"
            ):

                raise HTTPException(
                    409,
                    "An approved document cannot be changed.",
                )

            session.execute(
                text("""
                    UPDATE duplicate_flags
                    SET resolution = :resolution,
                        resolution_note = :note,
                        resolved_by = :user,
                        resolved_at = now()
                    WHERE company_id = :company
                      AND id = :id
                """),
                {
                    **params,
                    "resolution": resolution,
                    "note": note.strip(),
                    "user": user,
                },
            )

            if resolution == "CONFIRMED":

                session.execute(
                    text("""
                        UPDATE documents
                        SET status = 'DUPLICATE',
                            updated_at = now()
                        WHERE company_id = :company
                          AND id = :document
                          AND status <> 'APPROVED'
                    """),
                    {
                        "company": company,
                        "document": row["document_id"],
                    },
                )

            updated = session.execute(
                text("""
                    SELECT f.*,
                           d.original_filename AS matched_file_name
                    FROM duplicate_flags f
                    JOIN documents d
                        ON d.company_id = f.company_id
                        AND d.id = f.matched_document_id
                    WHERE f.company_id = :company
                      AND f.id = :id
                """),
                params,
            ).mappings().one()

            return flag_model(updated)

    def dashboard(self, company):

        with self.sessions()() as session:

            row = session.execute(
                text("""
                    SELECT *
                    FROM v_dashboard_counts
                    WHERE company_id = :company
                """),
                {
                    "company": company,
                },
            ).mappings().first()

            if row is None:
                raise HTTPException(404, "Company not found.")

            return DashboardCounts(
                uploaded=row["total_uploaded_documents"],
                processed=row["total_processed_documents"],
                awaiting_review=row["awaiting_review_documents"],
                approved=row["approved_documents"],
                potential_duplicates=row["potential_duplicate_documents"],
                with_warnings=row["documents_with_validation_warnings"],
            )

    def export_documents(self, company, request):

        conditions = [
            "d.company_id = :company",
            "d.status = 'APPROVED'",
        ]

        params = {
            "company": company,
        }

        if request.document_type:

            conditions.append("d.doc_type = :kind")
            params["kind"] = request.document_type

        if request.supplier.strip():

            conditions.append("""
                strpos(
                    lower(coalesce(i.supplier_name, p.supplier_name, '')),
                    lower(:supplier)
                ) > 0
            """)

            params["supplier"] = request.supplier.strip()

        if request.date_from:

            conditions.append("""
                coalesce(i.invoice_date, p.order_date)
                    >= :date_from
            """)

            params["date_from"] = request.date_from

        if request.date_to:

            conditions.append("""
                coalesce(i.invoice_date, p.order_date)
                    <= :date_to
            """)

            params["date_to"] = request.date_to

        where = " AND ".join(conditions)

        bound = isinstance(
            self._sessions,
            BoundTenantSessionFactory,
        )

        with self.sessions()() as session:

            if not bound:
                # A fresh transaction: take a consistent read-only snapshot.
                # A bound tenant transaction has already run queries, so its
                # isolation level is chosen when it is opened (tenant_session).
                session.execute(
                    text("""
                        SET TRANSACTION ISOLATION LEVEL
                        REPEATABLE READ, READ ONLY
                    """)
                )

            rows = session.execute(
                text(f"""
                    SELECT {DOCUMENT_COLUMNS}
                    FROM documents d
                    {BUSINESS_JOINS}
                    WHERE {where}
                    ORDER BY d.created_at DESC, d.id DESC
                """),
                params,
            ).mappings().all()

            return [
                full_document(session, row)
                for row in rows
            ]