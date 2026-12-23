"""PostgreSQL-backed business reads and notifications."""

from contextlib import contextmanager
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from sqlalchemy import text

from app.api.workflow import CurrentUser
from app.core.permissions import check_permission
from app.core.release_support import overview_cache
from app.db.session import get_session_factory
from app.repositories.processing_jobs_repository import tenant


router = APIRouter(tags=["Live business"])


@contextmanager
def scoped(user):
    with get_session_factory().begin() as session:
        session.execute(text("SET LOCAL ROLE docflow_app"))
        tenant(session, user.company_id)
        yield session


def rows(session, sql, params):
    return [
        dict(row)
        for row in session.execute(
            text(sql), params
        ).mappings()
    ]


def payload(value):
    return jsonable_encoder(
        value,
        custom_encoder={
            Decimal: lambda x: format(x, "f")
        },
    )


def private(response):
    response.headers["Cache-Control"] = "private, no-store"


@router.get("/operations/live/dashboard")
def dashboard(user: CurrentUser, response: Response):
    check_permission(user.role, "analytics:view")
    private(response)

    p = {"company": user.company_id}

    with scoped(user) as session:
        row = session.execute(text("""
            SELECT
                total_uploaded_documents AS uploaded,
                total_processed_documents AS processed,
                awaiting_review_documents AS awaiting_review,
                approved_documents AS approved,
                potential_duplicate_documents AS potential_duplicates,
                unacknowledged_validation_errors,
                low_confidence_warnings,
                pending_approvals,
                documents_with_open_anomalies
            FROM v_dashboard_counts
            WHERE company_id=:company
        """), p).mappings().one_or_none()

        if row is None:
            raise HTTPException(404, "Company not found.")

        return payload(dict(row))


@router.get("/analytics/overview")
def analytics(user: CurrentUser, response: Response):
    check_permission(user.role, "analytics:view")
    private(response)

    cached = overview_cache.get(user.company_id)

    if cached is not None:
        return cached

    p = {"company": user.company_id}

    with scoped(user) as session:

        balances = rows(session, """
            SELECT
                currency,
                sum(ordered_gross) AS ordered,
                sum(invoiced_gross) AS invoiced,
                sum(remaining_gross) AS remaining
            FROM v_order_workspace
            WHERE company_id=:company
            GROUP BY currency
            ORDER BY currency
        """, p)

        payable = rows(session, """
            SELECT
                v.currency,
                sum(v.invoice_gross) AS invoice_gross,
                sum(v.credited_gross) AS credited,
                sum(v.paid_gross) AS paid,
                sum(v.outstanding_gross) AS outstanding
            FROM v_invoice_outstanding v
            JOIN invoices i
                ON i.company_id=v.company_id
                AND i.id=v.invoice_id
            JOIN documents d
                ON d.company_id=i.company_id
                AND d.id=i.document_id
            WHERE v.company_id=:company
                AND d.status='APPROVED'
                AND d.archived_at IS NULL
            GROUP BY v.currency
            ORDER BY v.currency
        """, p)

        exceptions = rows(session, """
            SELECT code, severity, case_count
            FROM v_business_exception_summary
            WHERE company_id=:company
                AND status='OPEN'
            ORDER BY severity, code
        """, p)

        missing = session.execute(text("""
            SELECT count(*)
            FROM purchase_orders p
            JOIN documents d
                ON d.company_id=p.company_id
                AND d.id=p.document_id
            WHERE p.company_id=:company
                AND d.archived_at IS NULL
                AND NOT EXISTS (
                    SELECT 1
                    FROM po_versions v
                    WHERE v.company_id=p.company_id
                        AND v.purchase_order_id=p.id
                )
        """), p).scalar_one()

    result = payload({
        "source": "POSTGRESQL",
        "orders": balances,
        "payables": payable,
        "exceptions": exceptions,
        "orders_without_versions": missing,
    })

    overview_cache.put(
        user.company_id,
        result,
    )

    return result


@router.get("/analytics/spend/monthly")
def monthly(
    user: CurrentUser,
    response: Response,
    currency: str | None = Query(
        None, pattern=r"^[A-Z]{3}$"
    ),
    supplier_id: UUID | None = None,
):
    check_permission(user.role, "analytics:view")
    private(response)

    p = {
        "company": user.company_id,
        "currency": currency,
        "supplier": supplier_id,
    }

    with scoped(user) as session:
        result = rows(session, """
            SELECT
                i.currency,
                date_trunc(
                    'month', i.invoice_date
                )::date AS spend_month,
                sum(i.total_amount) AS approved_total,
                count(*) AS document_count
            FROM invoices i
            JOIN documents d
                ON d.company_id=i.company_id
                AND d.id=i.document_id
            WHERE i.company_id=:company
                AND d.status='APPROVED'
                AND d.archived_at IS NULL
                AND i.invoice_date IS NOT NULL
                AND i.total_amount IS NOT NULL
                AND i.currency IS NOT NULL
                AND i.invoice_date >=
                    CURRENT_DATE - INTERVAL '12 months'
                AND (
                    CAST(:currency AS text) IS NULL
                    OR i.currency=:currency
                )
                AND (
                    CAST(:supplier AS uuid) IS NULL
                    OR i.supplier_id=:supplier
                )
            GROUP BY i.currency, spend_month
            ORDER BY spend_month, i.currency
        """, p)

    return payload({"items": result})


@router.get("/analytics/suppliers")
def suppliers(
    user: CurrentUser,
    response: Response,
    currency: str | None = Query(
        None, pattern=r"^[A-Z]{3}$"
    ),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=100),
):
    check_permission(user.role, "analytics:view")
    private(response)

    p = {
        "company": user.company_id,
        "currency": currency,
        "offset": (page - 1) * size,
        "size": size,
    }

    with scoped(user) as session:
        result = rows(session, """
            SELECT
                supplier_id,
                supplier_name,
                currency,
                spend_12m,
                invoice_count,
                average_invoice,
                last_invoice_date,
                po_match_rate,
                discrepancy_count,
                duplicate_count,
                open_anomaly_count
            FROM v_supplier_summary
            WHERE company_id=:company
                AND (
                    CAST(:currency AS text) IS NULL
                    OR currency=:currency
                )
            ORDER BY
                currency,
                spend_12m DESC NULLS LAST,
                supplier_id NULLS LAST
            LIMIT :size OFFSET :offset
        """, p)

    return payload({
        "items": result,
        "page": page,
        "size": size,
    })


@router.get("/purchase-orders")
def orders(
    user: CurrentUser,
    response: Response,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    check_permission(user.role, "analytics:view")
    private(response)

    p = {
        "company": user.company_id,
        "offset": (page - 1) * size,
        "size": size,
    }

    with scoped(user) as session:

        total = session.execute(text("""
            SELECT count(*)
            FROM v_order_workspace
            WHERE company_id=:company
        """), p).scalar_one()

        result = rows(session, """
            SELECT
                purchase_order_id,
                po_version_id,
                po_number,
                currency,
                ordered_gross,
                invoiced_gross,
                remaining_gross,
                invoicing_progress,
                open_exceptions,
                effective_at
            FROM v_order_workspace
            WHERE company_id=:company
            ORDER BY effective_at DESC, purchase_order_id
            LIMIT :size OFFSET :offset
        """, p)

    return payload({
        "items": result,
        "total": total,
        "page": page,
        "size": size,
    })


@router.get("/purchase-orders/{order_id}")
def order_detail(
    order_id: UUID,
    user: CurrentUser,
    response: Response,
):
    check_permission(user.role, "analytics:view")
    private(response)

    p = {
        "company": user.company_id,
        "order": order_id,
    }

    with scoped(user) as session:

        order = session.execute(text("""
            SELECT
                purchase_order_id,
                po_version_id,
                po_number,
                currency,
                ordered_gross,
                invoiced_gross,
                remaining_gross,
                invoicing_progress,
                open_exceptions,
                effective_at
            FROM v_order_workspace
            WHERE company_id=:company
                AND purchase_order_id=:order
        """), p).mappings().one_or_none()

        if order is None:
            raise HTTPException(
                404,
                "Effective purchase order not found.",
            )

        lines = rows(session, """
            SELECT
                l.line_no,
                l.description,
                l.uom,
                b.ordered_quantity,
                b.invoiced_quantity,
                b.remaining_quantity,
                b.ordered_gross,
                b.invoiced_gross,
                b.remaining_gross
            FROM v_po_line_balance b
            JOIN po_version_lines l
                ON l.company_id=b.company_id
                AND l.id=b.po_version_line_id
            WHERE b.company_id=:company
                AND b.purchase_order_id=:order
            ORDER BY l.line_no
        """, p)

        versions = rows(session, """
            SELECT
                id,
                version_no,
                status,
                currency,
                effective_at,
                created_at
            FROM po_versions
            WHERE company_id=:company
                AND purchase_order_id=:order
            ORDER BY version_no DESC
        """, p)

    return payload({
        "order": dict(order),
        "lines": lines,
        "versions": versions,
    })


@router.get("/notifications")
@router.get("/operations/notifications")
def notifications(
    user: CurrentUser,
    response: Response,
    unread_only: bool = False,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    private(response)

    p = {
        "company": user.company_id,
        "user": user.id,
        "unread_only": unread_only,
        "size": size,
        "offset": (page - 1) * size,
    }

    with scoped(user) as session:

        counts = session.execute(text("""
            SELECT
                count(*) FILTER (
                    WHERE NOT :unread_only
                    OR read_at IS NULL
                ) AS total,
                count(*) FILTER (
                    WHERE read_at IS NULL
                ) AS unread
            FROM notifications
            WHERE company_id=:company
                AND user_id=:user
        """), p).mappings().one()

        result = rows(session, """
            SELECT
                id,
                event_code AS code,
                title,
                body,
                CASE
                    WHEN entity_type='document'
                    THEN entity_id
                END AS document_id,
                read_at IS NOT NULL AS read,
                created_at AS at
            FROM notifications
            WHERE company_id=:company
                AND user_id=:user
                AND (
                    NOT :unread_only
                    OR read_at IS NULL
                )
            ORDER BY created_at DESC, id DESC
            LIMIT :size OFFSET :offset
        """, p)

    return payload({
        "items": result,
        **dict(counts),
        "page": page,
        "size": size,
    })


@router.get("/notifications/unread-count")
@router.get("/operations/notifications/unread-count")
def unread_count(
    user: CurrentUser,
    response: Response,
):
    private(response)

    with scoped(user) as session:
        count = session.execute(text("""
            SELECT count(*)
            FROM notifications
            WHERE company_id=:company
                AND user_id=:user
                AND read_at IS NULL
        """), {
            "company": user.company_id,
            "user": user.id,
        }).scalar_one()

    return {"unread": count}


@router.patch("/notifications/{notification_id}/read")
@router.post("/notifications/{notification_id}/read")
@router.post("/operations/notifications/{notification_id}/read")
def mark_read(
    notification_id: UUID,
    user: CurrentUser,
    response: Response,
):
    private(response)

    with scoped(user) as session:

        result = session.execute(text("""
            UPDATE notifications
            SET read_at=COALESCE(
                read_at, clock_timestamp()
            )
            WHERE company_id=:company
                AND user_id=:user
                AND id=:id
            RETURNING id
        """), {
            "company": user.company_id,
            "user": user.id,
            "id": notification_id,
        }).scalar_one_or_none()

        if result is None:
            raise HTTPException(
                404,
                "Notification not found.",
            )

    return {"ok": True}


@router.patch("/notifications/read-all")
@router.post("/notifications/read-all")
@router.post("/operations/notifications/read-all")
def mark_all(user: CurrentUser, response: Response):
    private(response)

    with scoped(user) as session:

        result = session.execute(text("""
            UPDATE notifications
            SET read_at=clock_timestamp()
            WHERE company_id=:company
                AND user_id=:user
                AND read_at IS NULL
        """), {
            "company": user.company_id,
            "user": user.id,
        })

        count = result.rowcount

    return {"updated": count}