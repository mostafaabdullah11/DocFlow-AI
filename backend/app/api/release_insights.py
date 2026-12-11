
"""Final tenant-scoped insights and operational alerts."""

from datetime import date
from uuid import UUID

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Response,
)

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


router = APIRouter(
    tags=["Release Analytics"]
)


@router.get(
    "/analytics/suppliers/{supplier_id}"
)
def supplier_detail(
    supplier_id: UUID,
    user: CurrentUser,
    response: Response,
):

    check_permission(
        user.role,
        "analytics:view",
    )

    private(response)

    params = {
        "company": user.company_id,
        "supplier": supplier_id,
    }

    with scoped(user) as session:

        supplier = session.execute(
            text("""
                SELECT
                    id,
                    display_name,
                    normalized_key,
                    created_at

                FROM suppliers

                WHERE company_id=:company
                  AND id=:supplier
            """),
            params,
        ).mappings().one_or_none()

        if supplier is None:

            raise HTTPException(
                404,
                "Supplier not found.",
            )

        summary = rows(
            session,
            """
            SELECT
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
              AND supplier_id=:supplier

            ORDER BY currency
            """,
            params,
        )

        monthly = rows(
            session,
            """
            SELECT
                i.currency,

                date_trunc(
                    'month',
                    i.invoice_date
                )::date AS month,

                sum(i.total_amount) AS approved_total,

                count(*) AS invoice_count

            FROM invoices i

            JOIN documents d

              ON d.company_id=i.company_id
             AND d.id=i.document_id

            WHERE i.company_id=:company
              AND i.supplier_id=:supplier
              AND d.status='APPROVED'
              AND d.archived_at IS NULL

              AND i.invoice_date>=(
                  CURRENT_DATE-INTERVAL '12 months'
              )

            GROUP BY i.currency,month

            ORDER BY month,i.currency
            """,
            params,
        )

        invoices = rows(
            session,
            """
            SELECT
                i.id,
                i.document_id,
                i.invoice_number,
                i.invoice_date,
                i.currency,
                i.total_amount,
                d.status,
                d.risk_level

            FROM invoices i

            JOIN documents d

              ON d.company_id=i.company_id
             AND d.id=i.document_id

            WHERE i.company_id=:company
              AND i.supplier_id=:supplier
              AND d.archived_at IS NULL

            ORDER BY i.invoice_date DESC NULLS LAST,i.id

            LIMIT 50
            """,
            params,
        )

    return payload({
        "supplier": dict(supplier),
        "summary": summary,
        "monthly_spend": monthly,
        "recent_invoices": invoices,
    })


@router.get(
    "/analytics/price-changes"
)
def price_changes(
    user: CurrentUser,
    response: Response,

    date_from: date | None = Query(
        None,
        alias="from",
    ),

    date_to: date | None = Query(
        None,
        alias="to",
    ),

    supplier_id: UUID | None = None,

    currency: str | None = Query(
        None,
        pattern=r"^[A-Z]{3}$",
    ),

    page: int = Query(1, ge=1),

    size: int = Query(
        50,
        ge=1,
        le=100,
    ),
):

    check_permission(
        user.role,
        "analytics:view",
    )

    private(response)

    if (
        date_from
        and date_to
        and date_from > date_to
    ):

        raise HTTPException(
            422,
            "Invalid date range.",
        )

    with scoped(user) as session:

        result = rows(
            session,
            """
            WITH history AS (

                SELECT

                    supplier_id,
                    normalized_description,
                    currency,
                    unit_price,
                    invoice_date,
                    document_id,
                    invoice_line_id,

                    lag(unit_price) OVER (
                        PARTITION BY
                            supplier_id,
                            currency,
                            normalized_description

                        ORDER BY
                            invoice_date,
                            invoice_line_id
                    ) AS previous_price

                FROM v_item_price_history

                WHERE company_id=:company
                  AND supplier_id IS NOT NULL
                  AND unit_price IS NOT NULL
                  AND invoice_date IS NOT NULL
                  AND currency IS NOT NULL

                  AND (
                      CAST(:supplier AS uuid) IS NULL
                      OR supplier_id=:supplier
                  )

                  AND (
                      CAST(:currency AS text) IS NULL
                      OR currency=:currency
                  )
            )

            SELECT
                supplier_id,
                normalized_description,
                currency,
                unit_price,
                previous_price,
                invoice_date,
                document_id,

                round(
                    (
                        unit_price-previous_price
                    )*100/NULLIF(
                        previous_price,0
                    ),
                    2
                ) AS change_percent

            FROM history

            WHERE previous_price IS NOT NULL
              AND previous_price>0
              AND unit_price<>previous_price

              AND (
                  CAST(:start AS date) IS NULL
                  OR invoice_date>=:start
              )

              AND (
                  CAST(:end AS date) IS NULL
                  OR invoice_date<=:end
              )

            ORDER BY invoice_date DESC,invoice_line_id

            LIMIT :size OFFSET :offset
            """,
            {
                "company": user.company_id,
                "supplier": supplier_id,
                "currency": currency,
                "start": date_from,
                "end": date_to,
                "offset": (page - 1) * size,
                "size": size,
            },
        )

    return payload({
        "items": result,
        "page": page,
        "size": size,
        "comparison_basis": "reported_unit_price",
    })


@router.get("/dashboard/v2")
def role_aware_dashboard(
    user: CurrentUser,
    response: Response,
):

    check_permission(
        user.role,
        "documents:view",
    )

    private(response)

    permissions = set(
        get_permissions(user.role)
    )

    params = {
        "company": user.company_id,
        "actor": user.id,
    }

    with scoped(user) as session:

        own = session.execute(
            text("""
                SELECT

                    count(*) FILTER(
                        WHERE status IN (
                            'UPLOADED',
                            'PROCESSING'
                        )
                    ) AS processing,

                    count(*) FILTER(
                        WHERE status='PENDING_REVIEW'
                    ) AS awaiting_review,

                    count(*) FILTER(
                        WHERE status='REJECTED'
                    ) AS rejected,

                    count(*) FILTER(
                        WHERE status='APPROVED'
                    ) AS approved

                FROM documents

                WHERE company_id=:company
                  AND uploaded_by=:actor
                  AND archived_at IS NULL
            """),
            params,
        ).mappings().one()

        unread = session.execute(
            text("""
                SELECT count(*)

                FROM notifications

                WHERE company_id=:company
                  AND user_id=:actor
                  AND read_at IS NULL
            """),
            params,
        ).scalar_one()

        result = {
            "my_work": dict(own),
            "unread_notifications": unread,
            "permissions": sorted(permissions),
        }

        if "analytics:view" in permissions:

            result["company_counts"] = dict(
                session.execute(
                    text("""
                        SELECT
                            total_uploaded_documents,
                            total_processed_documents,
                            approved_documents,
                            rejected_documents,
                            unacknowledged_validation_errors,
                            low_confidence_warnings,
                            documents_with_open_anomalies

                        FROM v_dashboard_counts

                        WHERE company_id=:company
                    """),
                    params,
                ).mappings().one()
            )

            result["financial_orders"] = rows(
                session,
                """
                SELECT
                    currency,
                    count(*) AS order_count,
                    sum(ordered_gross) AS ordered,
                    sum(invoiced_gross) AS invoiced,
                    sum(remaining_gross) AS remaining

                FROM v_order_workspace

                WHERE company_id=:company

                GROUP BY currency

                ORDER BY currency
                """,
                params,
            )

            result["financial_invoices"] = rows(
                session,
                """
                SELECT
                    v.currency,

                    sum(v.invoice_gross)
                        AS invoice_gross,

                    sum(v.paid_gross)
                        AS paid_gross,

                    sum(v.credited_gross)
                        AS credited_gross,

                    sum(v.outstanding_gross)
                        AS outstanding_gross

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
                """,
                params,
            )

    return payload(result)


@router.get(
    "/operations/jobs/metrics"
)
def queue_metrics(
    user: CurrentUser,
    response: Response,
):

    check_permission(
        user.role,
        "company:settings",
    )

    private(response)

    with scoped(user) as session:

        metrics = session.execute(
            text("""
                SELECT

                    count(*) FILTER(
                        WHERE status='QUEUED'
                    ) AS queued,

                    count(*) FILTER(
                        WHERE status='RUNNING'
                    ) AS running,

                    count(*) FILTER(
                        WHERE status='SUCCEEDED'
                    ) AS succeeded,

                    count(*) FILTER(
                        WHERE status='FAILED'
                    ) AS failed,

                    count(*) FILTER(
                        WHERE status='DEAD'
                    ) AS dead,

                    COALESCE(
                        extract(
                            epoch FROM (
                                now()-min(created_at)
                                FILTER(
                                    WHERE status='QUEUED'
                                )
                            )
                        ),
                        0
                    ) AS oldest_queued_seconds,

                    avg(
                        extract(
                            epoch FROM (
                                finished_at-created_at
                            )
                        )
                    ) FILTER(
                        WHERE finished_at IS NOT NULL
                    ) AS mean_completion_seconds

                FROM processing_jobs

                WHERE company_id=:company
            """),
            {
                "company": user.company_id,
            },
        ).mappings().one()

    return payload(dict(metrics))


@router.get("/analytics/order-alerts")
def financial_alerts(
    user: CurrentUser,
    response: Response,
):

    check_permission(
        user.role,
        "analytics:view",
    )

    private(response)

    params = {
        "company": user.company_id,
    }

    with scoped(user) as session:

        orders = rows(
            session,
            """
            SELECT
                purchase_order_id,
                po_number,
                currency,
                ordered_gross,
                invoiced_gross,
                remaining_gross,

                CASE

                    WHEN remaining_gross<0
                        THEN 'OVER_INVOICED'

                    WHEN invoiced_gross=0
                        THEN 'NOT_INVOICED'

                    WHEN remaining_gross=0
                        THEN 'FULLY_INVOICED'

                    ELSE 'PARTIALLY_INVOICED'

                END AS alert_type

            FROM v_order_workspace

            WHERE company_id=:company

            ORDER BY effective_at DESC

            LIMIT 100
            """,
            params,
        )

        exceptions = rows(
            session,
            """
            SELECT
                code,
                severity,
                case_count,
                oldest_created_at

            FROM v_business_exception_summary

            WHERE company_id=:company
              AND status='OPEN'

            ORDER BY oldest_created_at

            LIMIT 100
            """,
            params,
        )

        invoices = rows(
            session,
            """
                SELECT
                    i.id AS invoice_id,
                    i.invoice_number,
                    i.document_id,
                    v.currency,
                    v.outstanding_gross,
                    v.paid_gross,

                    CASE

                        WHEN EXISTS(
                            SELECT 1
                            FROM exception_cases x
                            WHERE x.company_id=i.company_id
                              AND x.document_id=i.document_id
                              AND x.code='OVERDUE_INVOICE'
                              AND x.status='OPEN'
                        )
                            THEN 'OVERDUE_INVOICE'

                        ELSE 'INVOICE_PARTIALLY_PAID'

                    END AS alert_type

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
                  AND v.outstanding_gross>0
                  AND (
                      v.paid_gross>0
                      OR EXISTS(
                          SELECT 1
                          FROM exception_cases x
                          WHERE x.company_id=i.company_id
                            AND x.document_id=i.document_id
                            AND x.code='OVERDUE_INVOICE'
                            AND x.status='OPEN'
                      )
                  )

                ORDER BY v.outstanding_gross DESC

                LIMIT 100
            """,
            params,
        )

    return payload({
        "orders": orders,
        "invoices": invoices,
        "exceptions": exceptions,
        "source": "POSTED_LEDGER",
    })
