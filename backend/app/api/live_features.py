"""Persistent document collaboration and report exports."""

import csv

from datetime import date
from decimal import Decimal
from io import BytesIO, StringIO
from ipaddress import ip_address
from typing import Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Request,
    Response,
)

from openpyxl import Workbook
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.api.live_business import (
    payload,
    private,
    rows,
    scoped,
)

from app.api.workflow import CurrentUser

from app.core.permissions import (
    check_permission,
    get_permissions,
)

from app.services.export_service import safe_cell


router = APIRouter(
    tags=["Live collaboration and reports"]
)


# ==========================================
# COMMENT CONTRACT
# ==========================================

class CommentInput(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    body: str = Field(
        min_length=1,
        max_length=2000,
    )


COMMENT_COLUMNS = """
    id,
    document_id,
    author_id,
    body,
    created_at,
    edited_at
"""


# ==========================================
# DOCUMENT ACCESS
# ==========================================

def document_params(
    session,
    user,
    document_id,
):

    p = {
        "company": user.company_id,
        "document": document_id,
    }

    exists = session.execute(
        text("""
            SELECT 1
            FROM documents
            WHERE company_id=:company
              AND id=:document
        """),
        p,
    ).scalar_one_or_none()

    if exists is None:
        raise HTTPException(
            404,
            "Document not found.",
        )

    return p


# ==========================================
# PERSISTENT AUDIT
# ==========================================

def audit(
    session,
    user,
    request,
    action,
    entity,
    entity_id,
    report=None,
):

    try:

        ip = (
            str(ip_address(request.client.host))
            if request.client
            else None
        )

    except ValueError:

        ip = None

    session.execute(
        text("""
            INSERT INTO audit_logs(
                company_id,
                actor_user_id,
                actor_role,
                action,
                entity_type,
                entity_id,
                outcome,
                ip_address,
                user_agent,
                request_id,
                details
            )

            VALUES (
                :company,
                :actor,
                :role,
                :action,
                :entity,
                :id,
                'SUCCESS',
                CAST(:ip AS inet),
                :agent,
                :request_id,

                CASE
                    WHEN CAST(:report AS text) IS NULL
                    THEN '{}'::jsonb

                    ELSE jsonb_build_object(
                        'report_type',
                        CAST(:report AS text)
                    )
                END
            )
        """),
        {
            "company": user.company_id,
            "actor": user.id,
            "role": user.role.value,
            "action": action,
            "entity": entity,
            "id": entity_id,
            "ip": ip,
            "agent": request.headers.get(
                "user-agent", ""
            )[:256],
            "request_id": getattr(
                request.state,
                "request_id",
                None,
            ),
            "report": report,
        },
    )


# ==========================================
# LIST DOCUMENT COMMENTS
# ==========================================

@router.get("/documents/{document_id}/comments")
def list_comments(
    document_id: UUID,
    user: CurrentUser,
    response: Response,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=100),
):

    check_permission(
        user.role,
        "documents:view",
    )

    private(response)

    with scoped(user) as session:

        p = document_params(
            session,
            user,
            document_id,
        )

        p.update(
            size=size,
            offset=(page - 1) * size,
        )

        result = rows(
            session,
            f"""
                SELECT {COMMENT_COLUMNS}
                FROM document_comments

                WHERE company_id=:company
                  AND document_id=:document
                  AND deleted_at IS NULL

                ORDER BY created_at DESC, id DESC

                LIMIT :size OFFSET :offset
            """,
            p,
        )

        total = session.execute(
            text("""
                SELECT count(*)
                FROM document_comments

                WHERE company_id=:company
                  AND document_id=:document
                  AND deleted_at IS NULL
            """),
            p,
        ).scalar_one()

    return payload({
        "items": result,
        "total": total,
        "page": page,
        "size": size,
    })


# ==========================================
# CREATE COMMENT
# ==========================================

@router.post(
    "/documents/{document_id}/comments",
    status_code=201,
)
def create_comment(
    document_id: UUID,
    body: CommentInput,
    user: CurrentUser,
    request: Request,
    response: Response,
):

    check_permission(
        user.role,
        "documents:comment",
    )

    private(response)

    with scoped(user) as session:

        p = document_params(
            session,
            user,
            document_id,
        )

        p.update(
            actor=user.id,
            body=body.body,
        )

        row = session.execute(
            text(f"""
                INSERT INTO document_comments(
                    company_id,
                    document_id,
                    author_id,
                    body
                )

                VALUES (
                    :company,
                    :document,
                    :actor,
                    :body
                )

                RETURNING {COMMENT_COLUMNS}
            """),
            p,
        ).mappings().one()

        audit(
            session,
            user,
            request,
            "comment.create",
            "document",
            document_id,
        )

        return payload(dict(row))


# ==========================================
# AUTHOR-ONLY COMMENT MUTATION
# ==========================================

def mutate_comment(
    session,
    user,
    comment_id,
    body=None,
):

    p = {
        "company": user.company_id,
        "id": comment_id,
        "actor": user.id,
        "body": body,
    }

    target = session.execute(
        text("""
            SELECT author_id
            FROM document_comments

            WHERE company_id=:company
              AND id=:id
              AND deleted_at IS NULL

            FOR UPDATE
        """),
        p,
    ).scalar_one_or_none()

    if target is None:

        raise HTTPException(
            404,
            "Comment not found.",
        )

    if target != user.id:

        raise HTTPException(
            403,
            "Only the author may change this comment.",
        )

    change = (
        "deleted_at=clock_timestamp()"
        if body is None
        else "body=:body, edited_at=clock_timestamp()"
    )

    return dict(
        session.execute(
            text(f"""
                UPDATE document_comments

                SET {change}

                WHERE company_id=:company
                  AND id=:id
                  AND author_id=:actor
                  AND deleted_at IS NULL

                RETURNING {COMMENT_COLUMNS}
            """),
            p,
        ).mappings().one()
    )


# ==========================================
# EDIT COMMENT
# ==========================================

@router.patch("/comments/{comment_id}")
def edit_comment(
    comment_id: UUID,
    body: CommentInput,
    user: CurrentUser,
    request: Request,
    response: Response,
):

    check_permission(
        user.role,
        "documents:comment",
    )

    private(response)

    with scoped(user) as session:

        row = mutate_comment(
            session,
            user,
            comment_id,
            body.body,
        )

        audit(
            session,
            user,
            request,
            "comment.edit",
            "document",
            row["document_id"],
        )

        return payload(row)


# ==========================================
# SOFT DELETE COMMENT
# ==========================================

@router.delete(
    "/comments/{comment_id}",
    status_code=204,
)
def delete_comment(
    comment_id: UUID,
    user: CurrentUser,
    request: Request,
):

    check_permission(
        user.role,
        "documents:comment",
    )

    with scoped(user) as session:

        row = mutate_comment(
            session,
            user,
            comment_id,
        )

        audit(
            session,
            user,
            request,
            "comment.delete",
            "document",
            row["document_id"],
        )

    return Response(
        status_code=204,
        headers={
            "Cache-Control": "private, no-store",
        },
    )


# ==========================================
# DOCUMENT TIMELINE
# ==========================================

@router.get("/documents/{document_id}/timeline")
def timeline(
    document_id: UUID,
    user: CurrentUser,
    response: Response,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=100),
):

    check_permission(
        user.role,
        "documents:view",
    )

    private(response)

    with scoped(user) as session:

        p = document_params(
            session,
            user,
            document_id,
        )

        p.update(
            size=size,
            offset=(page - 1) * size,
        )

        queries = [

            """
            SELECT
                'comment' AS kind,
                id::text AS id,
                author_id AS actor_id,
                'Comment added' AS action,
                created_at AS at

            FROM document_comments

            WHERE company_id=:company
              AND document_id=:document
              AND deleted_at IS NULL
            """,

            """
            SELECT
                'approval' AS kind,
                id::text AS id,
                decided_by AS actor_id,
                decision AS action,
                decided_at AS at

            FROM approval_steps

            WHERE company_id=:company
              AND document_id=:document
            """,

        ]

        # Audit metadata is visible only to authorized
        # users. Raw details, IP and user-agent are excluded.

        if "audit:view" in get_permissions(user.role):

            queries.append("""
                SELECT
                    'audit' AS kind,
                    id::text AS id,
                    actor_user_id AS actor_id,
                    action,
                    created_at AS at

                FROM audit_logs

                WHERE company_id=:company
                  AND entity_type='document'
                  AND entity_id=:document
            """)

        query = " UNION ALL ".join(queries)

        result = rows(
            session,
            f"""
                SELECT *
                FROM ({query}) AS timeline

                ORDER BY at DESC, kind, id DESC

                LIMIT :size OFFSET :offset
            """,
            p,
        )

        total = session.execute(
            text(f"""
                SELECT count(*)
                FROM ({query}) AS timeline
            """),
            p,
        ).scalar_one()

    return payload({
        "items": result,
        "total": total,
        "page": page,
        "size": size,
    })


# ==========================================
# REPORT TYPES
# ==========================================

Report = Literal[
    "spend-by-supplier",
    "monthly-spend",
    "approval-turnaround",
    "extraction-quality",
    "anomalies",
    "po-matching",
]


INVOICE_BASE = """
    FROM invoices i

    JOIN documents d
        ON d.company_id=i.company_id
        AND d.id=i.document_id

    WHERE i.company_id=:company
      AND d.status='APPROVED'
      AND d.archived_at IS NULL
      AND i.invoice_date BETWEEN :start AND :end
      AND i.currency IS NOT NULL
      AND i.total_amount IS NOT NULL
"""


# SQL statements are selected from a fixed whitelist.
# No user-generated SQL is accepted.

REPORTS = {

    "spend-by-supplier": (

        "supplier_id supplier_name currency approved_total invoice_count",

        """
            SELECT
                i.supplier_id,
                i.supplier_name,
                i.currency,
                sum(i.total_amount) AS approved_total,
                count(*) AS invoice_count
        """

        + INVOICE_BASE

        + """
            GROUP BY
                i.supplier_id,
                i.supplier_name,
                i.currency

            ORDER BY
                currency,
                approved_total DESC,
                supplier_name,
                supplier_id
        """,

    ),

    "monthly-spend": (

        "month currency approved_total invoice_count",

        """
            SELECT
                date_trunc(
                    'month',
                    i.invoice_date
                )::date AS month,

                i.currency,
                sum(i.total_amount) AS approved_total,
                count(*) AS invoice_count
        """

        + INVOICE_BASE

        + """
            GROUP BY month, i.currency

            ORDER BY month, currency
        """,

    ),

    "approval-turnaround": (

        "decided_role decision step_count mean_seconds",

        """
            SELECT
                s.decided_role,
                s.decision,
                count(*) AS step_count,

                round(
                    avg(s.seconds_from_review),
                    2
                ) AS mean_seconds

            FROM v_approval_turnaround s

            WHERE s.company_id=:company
              AND s.decided_at >= :start

              AND s.decided_at <
                  CAST(:end AS date)
                  + INTERVAL '1 day'

              AND s.seconds_from_review >= 0

            GROUP BY
                s.decided_role,
                s.decision

            ORDER BY
                s.decided_role,
                s.decision
        """,

    ),

    "extraction-quality": (

        "field_name language method extracted_count corrected_count mean_confidence",

        """
            SELECT
                e.field_name,
                d.language,
                e.method,

                count(*) AS extracted_count,

                count(*) FILTER (
                    WHERE EXISTS (
                        SELECT 1
                        FROM field_corrections f

                        WHERE f.company_id=e.company_id
                          AND f.document_id=e.document_id
                          AND f.field_name=e.field_name
                          AND f.corrected_at >= e.created_at
                    )
                ) AS corrected_count,

                round(
                    avg(e.confidence),
                    3
                ) AS mean_confidence

            FROM extraction_evidence e

            JOIN documents d
                ON d.company_id=e.company_id
                AND d.id=e.document_id

            WHERE e.company_id=:company
              AND e.created_at >= :start

              AND e.created_at <
                  CAST(:end AS date)
                  + INTERVAL '1 day'

            GROUP BY
                e.field_name,
                d.language,
                e.method

            ORDER BY
                e.field_name,
                d.language,
                e.method
        """,

    ),

    "anomalies": (

        "code severity status flag_count",

        """
            SELECT
                code,
                severity,
                status,
                count(*) AS flag_count

            FROM anomaly_flags

            WHERE company_id=:company
              AND detected_at >= :start

              AND detected_at <
                  CAST(:end AS date)
                  + INTERVAL '1 day'

            GROUP BY
                code,
                severity,
                status

            ORDER BY
                code,
                severity,
                status
        """,

    ),

    "po-matching": (

        "currency invoice_count matched_count match_rate",

        """
            SELECT
                i.currency,

                count(*) AS invoice_count,

                count(*) FILTER (
                    WHERE EXISTS (
                        SELECT 1
                        FROM po_matches m

                        WHERE m.company_id=i.company_id
                          AND m.invoice_id=i.id
                    )
                ) AS matched_count,

                round(

                    count(*) FILTER (
                        WHERE EXISTS (
                            SELECT 1
                            FROM po_matches m

                            WHERE m.company_id=i.company_id
                              AND m.invoice_id=i.id
                        )
                    )::numeric

                    / NULLIF(count(*), 0),

                    4

                ) AS match_rate
        """

        + INVOICE_BASE

        + """
            GROUP BY i.currency

            ORDER BY i.currency
        """,

    ),

}


# ==========================================
# SAFE CSV / XLSX EXPORT
# ==========================================

def report_file(
    columns,
    items,
    format,
):

    def cell(value):

        if isinstance(
            value,
            (int, Decimal),
        ):
            return value

        return safe_cell(value)

    data = [

        [
            cell(row.get(key))
            for key in columns
        ]

        for row in items

    ]

    if format == "csv":

        buffer = StringIO(newline="")

        writer = csv.writer(buffer)

        writer.writerow(columns)

        writer.writerows(data)

        return (
            buffer.getvalue().encode("utf-8-sig"),
            "text/csv",
        )

    book = Workbook(write_only=True)

    sheet = book.create_sheet("Report")

    sheet.append(columns)

    for row in data:

        sheet.append(row)

    buffer = BytesIO()

    book.save(buffer)

    return (
        buffer.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


# ==========================================
# REPORT ENDPOINT
# ==========================================

@router.get("/reports/{report_type}")
def report(
    report_type: Report,
    user: CurrentUser,
    request: Request,
    response: Response,
    start: date = Query(alias="from"),
    end: date = Query(alias="to"),
    format: Literal[
        "json",
        "csv",
        "xlsx",
    ] = "json",
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=100),
):

    check_permission(
        user.role,

        "reports:view"
        if format == "json"
        else "reports:export",
    )

    private(response)

    if (
        start > end
        or (end - start).days > 3660
    ):

        raise HTTPException(
            422,
            "Invalid report date range (maximum ten years).",
        )

    header, sql = REPORTS[report_type]

    columns = header.split()

    with scoped(user) as session:

        p = {
            "company": user.company_id,
            "start": start,
            "end": end,
        }

        if format == "json":

            total = session.execute(
                text(f"""
                    SELECT count(*)
                    FROM ({sql}) AS report
                """),
                p,
            ).scalar_one()

            items = rows(
                session,
                sql + " LIMIT :size OFFSET :offset",
                {
                    **p,
                    "size": size,
                    "offset": (page - 1) * size,
                },
            )

            return payload({
                "columns": columns,
                "items": items,
                "total": total,
                "page": page,
                "size": size,
                "from": start,
                "to": end,
            })

        items = rows(
            session,
            sql + " LIMIT 10001",
            p,
        )

        if len(items) > 10000:

            raise HTTPException(
                422,
                "Narrow the date range to export at most 10000 rows.",
            )

        content, media_type = report_file(
            columns,
            items,
            format,
        )

        audit(
            session,
            user,
            request,
            "report.export",
            "report",
            None,
            report_type,
        )

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Cache-Control": "private, no-store",

            "Content-Disposition": (
                f'attachment; filename="{report_type}.{format}"'
            ),
        },
    )