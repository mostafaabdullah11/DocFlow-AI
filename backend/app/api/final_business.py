
"""Verified due dates and required-document lifecycle."""

from datetime import date
from uuid import UUID

from fastapi import (
    APIRouter,
    HTTPException,
    Response,
)

from pydantic import BaseModel, ConfigDict

from sqlalchemy import text

from app.api.live_business import (
    payload,
    private,
    scoped,
)

from app.api.workflow import CurrentUser

from app.core.permissions import check_permission

from app.core.release_support import record_audit

from app.repositories.postgres_workspace_repository import (
    lock_company,
)

from app.services.workflow_integration import (
    active_actor,
)


router = APIRouter(
    tags=["Financial lifecycle evidence"]
)


# ==========================================
# REQUEST SCHEMAS
# ==========================================

class DueDateInput(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    due_date: date

    evidence_document_id: UUID


# ==========================================
# DATABASE CONTRACT
# ==========================================

def has_table(session, name):

    return session.execute(
        text("""
            SELECT to_regclass(:name) IS NOT NULL
        """),
        {
            "name": "public." + name,
        },
    ).scalar_one()


def require_table(session, name):

    if not has_table(session, name):

        raise HTTPException(
            503,
            "Required financial database migration is pending.",
        )


# ==========================================
# AUTHORIZATION
# ==========================================

def require_editor(session, user):

    actor = active_actor(
        session,
        user.company_id,
        user.id,
    )

    for permission in (
        "analytics:view",
        "documents:approve",
    ):

        check_permission(
            actor.role,
            permission,
        )

    return actor


# ==========================================
# VERIFIED INVOICE DUE DATES
# ==========================================

def load_due_dates(
    session,
    company,
    invoices,
):

    if (
        not invoices
        or not has_table(
            session,
            "invoice_due_dates",
        )
    ):

        return

    result = session.execute(
        text("""
            SELECT
                t.invoice_id,
                t.due_date,
                t.due_date < CURRENT_DATE AS overdue

            FROM invoice_due_dates t

            JOIN documents d

              ON d.company_id=t.company_id
             AND d.id=t.evidence_document_id

            WHERE t.company_id=:company

              AND t.invoice_id=ANY(
                  CAST(:ids AS uuid[])
              )

              AND d.status='APPROVED'

              AND d.archived_at IS NULL
        """),
        {
            "company": company,
            "ids": [
                i["invoice_id"]
                for i in invoices
            ],
        },
    ).mappings()

    dates = {
        row["invoice_id"]: row
        for row in result
    }

    for invoice in invoices:

        row = dates.get(
            invoice["invoice_id"]
        )

        invoice["due_date"] = (
            row["due_date"]
            if row
            else None
        )

        invoice["overdue"] = bool(
            row
            and row["overdue"]
            and invoice["outstanding_gross"] is not None
            and invoice["outstanding_gross"] > 0
            and invoice["approval_status"] == "APPROVED"
        )


@router.put(
    "/invoices/{invoice_id}/due-date"
)
def set_due_date(
    invoice_id: UUID,
    body: DueDateInput,
    user: CurrentUser,
    response: Response,
):

    private(response)

    with scoped(user) as session:

        actor = require_editor(
            session,
            user,
        )

        require_table(
            session,
            "invoice_due_dates",
        )

        lock_company(
            session,
            user.company_id,
        )

        p = {
            "company": user.company_id,
            "invoice": invoice_id,
            "due": body.due_date,
            "evidence": body.evidence_document_id,
            "actor": user.id,
        }

        invoice = session.execute(
            text("""
                SELECT
                    i.id,
                    i.document_id,
                    i.invoice_date

                FROM invoices i

                JOIN documents d

                  ON d.company_id=i.company_id
                 AND d.id=i.document_id

                WHERE i.company_id=:company

                  AND i.id=:invoice

                  AND d.status='APPROVED'

                  AND d.archived_at IS NULL

                FOR UPDATE OF i
            """),
            p,
        ).mappings().one_or_none()

        if invoice is None:

            raise HTTPException(
                404,
                "Approved invoice not found.",
            )

        if (
            invoice["invoice_date"]
            and body.due_date < invoice["invoice_date"]
        ):

            raise HTTPException(
                422,
                "Due date cannot precede invoice date.",
            )

        evidence = session.execute(
            text("""
                SELECT id

                FROM documents

                WHERE company_id=:company

                  AND id=:evidence

                  AND status='APPROVED'

                  AND archived_at IS NULL
            """),
            p,
        ).scalar_one_or_none()

        if evidence is None:

            raise HTTPException(
                404,
                "Approved evidence not found.",
            )

        before = session.execute(
            text("""
                SELECT due_date

                FROM invoice_due_dates

                WHERE company_id=:company

                  AND invoice_id=:invoice
            """),
            p,
        ).scalar_one_or_none()

        session.execute(
            text("""
                INSERT INTO invoice_due_dates(
                    company_id,
                    invoice_id,
                    due_date,
                    evidence_document_id,
                    verified_by
                )

                VALUES(
                    :company,
                    :invoice,
                    :due,
                    :evidence,
                    :actor
                )

                ON CONFLICT(
                    company_id,
                    invoice_id
                )

                DO UPDATE SET

                    due_date=EXCLUDED.due_date,

                    evidence_document_id=
                        EXCLUDED.evidence_document_id,

                    verified_by=EXCLUDED.verified_by,

                    verified_at=now()
            """),
            p,
        )

        record_audit(
            session,
            user.company_id,
            user.id,
            "invoice.due_date_verified",
            "document",
            invoice["document_id"],
            {
                "changed_fields": [
                    "due_date",
                ],

                "date_changes": {
                    "due_date": {
                        "old": (
                            str(before)
                            if before
                            else None
                        ),
                        "new": body.due_date.isoformat(),
                    },
                },
            },
            actor_role=actor.role,
        )

    return payload({
        "invoice_id": invoice_id,
        "due_date": body.due_date,
        "verification": "HUMAN_CONFIRMED",
    })


# ==========================================
# REQUIRED DOCUMENT ASSOCIATIONS
# ==========================================

@router.put(
    "/purchase-orders/{order_id}/required-document-links/{document_id}",
    status_code=204,
)
def link_document(
    order_id: UUID,
    document_id: UUID,
    user: CurrentUser,
):

    with scoped(user) as session:

        actor = require_editor(
            session,
            user,
        )

        require_table(
            session,
            "order_document_links",
        )

        lock_company(
            session,
            user.company_id,
        )

        p = {
            "company": user.company_id,
            "order": order_id,
            "document": document_id,
            "actor": user.id,
        }

        found = session.execute(
            text("""
                SELECT p.id

                FROM purchase_orders p

                JOIN documents po

                  ON po.company_id=p.company_id
                 AND po.id=p.document_id

                JOIN documents d

                  ON d.company_id=p.company_id
                 AND d.id=:document

                WHERE p.company_id=:company

                  AND p.id=:order

                  AND po.archived_at IS NULL

                  AND d.archived_at IS NULL

                  AND d.project_id
                      IS NOT DISTINCT FROM po.project_id
            """),
            p,
        ).scalar_one_or_none()

        if found is None:

            raise HTTPException(
                404,
                "Order or compatible document not found.",
            )

        result = session.execute(
            text("""
                INSERT INTO order_document_links(
                    company_id,
                    purchase_order_id,
                    document_id,
                    linked_by
                )

                VALUES(
                    :company,
                    :order,
                    :document,
                    :actor
                )

                ON CONFLICT DO NOTHING

                RETURNING document_id
            """),
            p,
        ).scalar_one_or_none()

        if result:

            record_audit(
                session,
                user.company_id,
                user.id,
                "order.document_linked",
                "purchase_order",
                order_id,
                {
                    "changed_fields": [
                        "required_document_links",
                    ],
                },
                actor_role=actor.role,
            )

    return Response(
        status_code=204
    )


# ==========================================
# DOCUMENT LIFECYCLE EVALUATION
# ==========================================

def requirement_states(
    session,
    company,
    order_ids=None,
):

    if not has_table(
        session,
        "order_document_links",
    ):

        return {}

    explicit = """
        UNION

        SELECT
            purchase_order_id,
            document_id

        FROM order_document_links

        WHERE company_id=:company
    """

    query = """
        WITH orders AS (

            SELECT
                p.id,
                d.project_id

            FROM purchase_orders p

            JOIN documents d

              ON d.company_id=p.company_id
             AND d.id=p.document_id

            WHERE p.company_id=:company

              AND d.archived_at IS NULL

              AND (

                  CAST(:ids AS uuid[]) IS NULL

                  OR p.id=ANY(
                      CAST(:ids AS uuid[])
                  )

              )

        ),

        linked AS (

            SELECT
                id AS purchase_order_id,
                document_id

            FROM purchase_orders

            WHERE company_id=:company

            UNION

            SELECT
                purchase_order_id,
                source_document_id

            FROM po_versions

            WHERE company_id=:company

              AND is_effective

            UNION

            SELECT DISTINCT
                pv.purchase_order_id,
                i.document_id

            FROM reconciliation_events e

            JOIN po_versions pv

              ON pv.company_id=e.company_id
             AND pv.id=e.po_version_id

            JOIN invoice_po_line_allocations a

              ON a.company_id=e.company_id
             AND a.id=e.allocation_id

            JOIN invoice_items il

              ON il.company_id=a.company_id
             AND il.id=a.invoice_item_id

            JOIN invoices i

              ON i.company_id=il.company_id
             AND i.id=il.invoice_id

            WHERE e.company_id=:company

              AND pv.is_effective

            GROUP BY
                pv.purchase_order_id,
                i.document_id

            HAVING sum(e.signed_gross)>0

    """ + explicit + """

        ),

        evaluated AS (

            SELECT
                o.id,

                r.id AS rule_id,

                r.document_type,

                r.required_for,

                count(d.id) FILTER (
                    WHERE d.status='APPROVED'
                ) AS approved,

                count(d.id) FILTER (
                    WHERE d.status IN (
                        'UPLOADED',
                        'PROCESSING',
                        'PENDING_REVIEW',
                        'REVIEWED'
                    )
                ) AS pending

            FROM orders o

            JOIN document_requirements r

              ON r.company_id=:company

             AND r.is_required

             AND (
                 r.project_id IS NULL

                 OR r.project_id=o.project_id
             )

            LEFT JOIN linked l

              ON l.purchase_order_id=o.id

            LEFT JOIN documents d

              ON d.company_id=:company

             AND d.id=l.document_id

             AND d.doc_type=r.document_type

             AND d.archived_at IS NULL

            GROUP BY
                o.id,
                r.id,
                r.document_type,
                r.required_for

        )

        SELECT

            o.id AS order_id,

            CASE

                WHEN count(e.rule_id)=0

                    THEN 'UNDER_REVIEW'

                WHEN bool_or(
                    e.approved=0
                    AND e.pending=0
                )

                    THEN 'MISSING_DOCUMENTS'

                WHEN bool_or(
                    e.approved=0
                )

                    THEN 'UNDER_REVIEW'

                ELSE 'COMPLETE'

            END AS status,

            count(e.rule_id) AS rule_count

        FROM orders o

        LEFT JOIN evaluated e

          ON e.id=o.id

        GROUP BY o.id
    """

    result = session.execute(
        text(query),
        {
            "company": company,
            "ids": order_ids,
        },
    ).mappings()

    return {
        row["order_id"]: dict(row)
        for row in result
    }


# ==========================================
# FINANCIAL ALERT RECONCILIATION
# ==========================================

def reconcile_alerts(
    session,
    company,
):

    if has_table(
        session,
        "order_document_links",
    ):

        states = requirement_states(
            session,
            company,
        )

        missing = [
            key
            for key, state in states.items()
            if state["status"] == "MISSING_DOCUMENTS"
        ]

        reconcile_cases(
            session,
            company,
            "purchase_order_id",
            "MISSING_DOCUMENTS",
            missing,
        )

    if not has_table(
        session,
        "invoice_due_dates",
    ):

        return

    overdue = session.execute(
        text("""
            SELECT i.document_id

            FROM invoice_due_dates t

            JOIN invoices i

              ON i.company_id=t.company_id
             AND i.id=t.invoice_id

            JOIN documents d

              ON d.company_id=i.company_id
             AND d.id=i.document_id

            JOIN v_invoice_outstanding v

              ON v.company_id=i.company_id
             AND v.invoice_id=i.id

            JOIN documents ev

              ON ev.company_id=t.company_id
             AND ev.id=t.evidence_document_id

            WHERE ev.status='APPROVED'

              AND ev.archived_at IS NULL

              AND t.company_id=:company

              AND t.due_date<CURRENT_DATE

              AND v.outstanding_gross>0

              AND d.status='APPROVED'

              AND d.archived_at IS NULL
        """),
        {
            "company": company,
        },
    ).scalars().all()

    reconcile_cases(
        session,
        company,
        "document_id",
        "OVERDUE_INVOICE",
        overdue,
    )


# ==========================================
# IDEMPOTENT EXCEPTION MANAGEMENT
# ==========================================

def reconcile_cases(
    session,
    company,
    column,
    code,
    ids,
):

    allowed = {

        (
            "purchase_order_id",
            "MISSING_DOCUMENTS",
        ),

        (
            "document_id",
            "OVERDUE_INVOICE",
        ),
    }

    if (column, code) not in allowed:

        raise ValueError(
            "Unknown alert type."
        )

    p = {
        "company": company,
        "code": code,
        "ids": list(ids),
    }

    session.execute(
        text(f"""
            UPDATE exception_cases

            SET
                status='RESOLVED',
                resolved_at=now()

            WHERE company_id=:company

              AND code=:code

              AND status='OPEN'

              AND evidence->>'origin'=
                  'backend_lifecycle_v1'

              AND NOT (
                  {column}=ANY(
                      CAST(:ids AS uuid[])
                  )
              )
        """),
        p,
    )

    session.execute(
        text(f"""
            INSERT INTO exception_cases(
                company_id,
                {column},
                code,
                severity,
                evidence
            )

            SELECT

                :company,

                s.id,

                :code,

                'MEDIUM',

                jsonb_build_object(
                    'origin',
                    'backend_lifecycle_v1'
                )

            FROM unnest(
                CAST(:ids AS uuid[])
            ) AS s(id)

            WHERE NOT EXISTS (

                SELECT 1

                FROM exception_cases e

                WHERE e.company_id=:company

                  AND e.code=:code

                  AND e.{column}=s.id

                  AND e.status IN (
                      'OPEN',
                      'DISMISSED'
                  )

            )
        """),
        p,
    )
