"""Tenant-scoped order tracking and financial ledger operations."""

import json
from app.core.final_contract import request_fields

from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Request,
    Response,
)

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

from sqlalchemy import text

from app.api.live_business import (
    payload,
    private,
    rows,
    scoped,
)

from app.api.workflow import CurrentUser
from app.api.final_business import load_due_dates, requirement_states

from app.core.permissions import check_permission

from app.repositories.postgres_workspace_repository import (
    lock_company,
)


router = APIRouter(tags=["Financial Ledger"])

ZERO = Decimal("0")
CENT = Decimal("0.01")


def require_financial(user):
    check_permission(user.role, "analytics:view")


def require_posting(user):
    require_financial(user)
    check_permission(user.role, "documents:approve")
    check_permission(user.role, "matches:manage")


def one(session, sql, params, message):
    row = session.execute(
        text(sql),
        params,
    ).mappings().one_or_none()

    if row is None:
        raise HTTPException(404, message)

    return dict(row)


def money(value):
    return Decimal(str(value)).quantize(
        CENT,
        rounding=ROUND_HALF_UP,
    )


def audit_event(
    session,
    user,
    request,
    action,
    entity_type,
    entity_id,
    details,
):
    return session.execute(
        text("""
            INSERT INTO audit_logs(
                company_id,
                actor_user_id,
                actor_role,
                action,
                entity_type,
                entity_id,
                outcome,
                request_id,
                ip_address,
                user_agent,
                details
            )
            VALUES(
                :company,
                :actor,
                :role,
                :action,
                :entity,
                :entity_id,
                'SUCCESS',
                :request_id,
                CAST(:ip AS inet),
                :agent,
                CAST(:details AS jsonb)
            )
            RETURNING id
        """),
        {
            "company": user.company_id,
            "actor": user.id,
            "role": user.role.value,
            "action": action,
            "entity": entity_type,
            "entity_id": entity_id,
            "request_id": getattr(
                request.state,
                "request_id",
                None,
            ),
            **request_fields(request),
            "details": json.dumps(
                details,
                default=str,
                ensure_ascii=False,
            ),
        },
    ).scalar_one()


# =====================================================
# ORDER SEARCH AND TRACKING
# =====================================================

ORDER_BASE = """
SELECT
    p.id AS purchase_order_id,
    p.document_id,
    p.po_number,
    p.supplier_name,
    p.order_date,
    coalesce(b.currency, p.currency) AS currency,
    d.status AS approval_status,
    d.counterparty_id,
    cp.tax_id,
    pr.name AS project_name,
    pr.project_code,
    v.id AS po_version_id,
    v.version_no,
    v.status AS version_status,
    b.ordered_gross,
    b.invoiced_gross,
    b.remaining_gross,
    b.invoicing_progress
FROM purchase_orders p
JOIN documents d
    ON d.company_id=p.company_id
   AND d.id=p.document_id
LEFT JOIN counterparties cp
    ON cp.company_id=d.company_id
   AND cp.id=d.counterparty_id
LEFT JOIN projects pr
    ON pr.company_id=d.company_id
   AND pr.id=d.project_id
LEFT JOIN po_versions v
    ON v.company_id=p.company_id
   AND v.purchase_order_id=p.id
   AND v.is_effective
LEFT JOIN v_po_balance b
    ON b.company_id=p.company_id
   AND b.po_version_id=v.id
WHERE p.company_id=:company
  AND d.archived_at IS NULL
"""


def invoicing_status(order):
    if (
        order["ordered_gross"] is None
        or order["invoiced_gross"] is None
    ):
        return "NOT_EVALUATED"

    ordered = order["ordered_gross"]
    invoiced = order["invoiced_gross"]

    if invoiced < ZERO:
        return "REVIEW_REQUIRED"

    if invoiced > ordered:
        return "OVER_INVOICED"

    if invoiced == ZERO:
        return "NOT_INVOICED"

    if invoiced == ordered:
        return "FULLY_INVOICED"

    return "PARTIALLY_INVOICED"


@router.get("/orders/ledger")
def list_orders(
    user: CurrentUser,
    response: Response,
    q: str = Query("", max_length=150),
    currency: str | None = Query(
        None,
        pattern=r"^[A-Z]{3}$",
    ),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    require_financial(user)
    private(response)

    filters = """
        AND (
            CAST(:currency AS text) IS NULL
            OR coalesce(b.currency,p.currency)=:currency
        )
        AND (
            :q=''

            OR strpos(
                lower(coalesce(p.po_number,'')),
                lower(:q)
            )>0

            OR strpos(
                lower(coalesce(p.supplier_name,'')),
                lower(:q)
            )>0

            OR strpos(
                lower(coalesce(pr.name,'')),
                lower(:q)
            )>0

            OR strpos(
                lower(coalesce(pr.project_code,'')),
                lower(:q)
            )>0

            OR EXISTS (
                SELECT 1
                FROM po_versions pv
                JOIN po_version_lines pl
                    ON pl.company_id=pv.company_id
                   AND pl.po_version_id=pv.id
                WHERE pv.company_id=p.company_id
                  AND pv.purchase_order_id=p.id
                  AND (
                      strpos(
                          lower(pl.description),
                          lower(:q)
                      )>0
                      OR strpos(
                          lower(coalesce(pl.item_code,'')),
                          lower(:q)
                      )>0
                  )
            )
        )
    """

    params = {
        "company": user.company_id,
        "q": q.strip(),
        "currency": currency,
        "size": size,
        "offset": (page - 1) * size,
    }

    with scoped(user) as session:
        total = session.execute(
            text(
                "SELECT count(*) FROM ("
                + ORDER_BASE
                + filters
                + ") orders"
            ),
            params,
        ).scalar_one()

        result = rows(
            session,
            ORDER_BASE + filters + """
                ORDER BY p.order_date DESC NULLS LAST,p.id
                LIMIT :size OFFSET :offset
            """,
            params,
        )

        document_states = requirement_states(
            session,
            user.company_id,
            [
                o["purchase_order_id"]
                for o in result
            ],
        )

        for order in result:

            order["document_status"] = (
                document_states.get(
                    order["purchase_order_id"],
                    {},
                ).get(
                    "status",
                    "UNDER_REVIEW",
                )
            )

            order["invoicing_status"] = invoicing_status(
                order
            )

    return payload({
        "items": result,
        "total": total,
        "page": page,
        "size": size,
        "source": "POSTGRESQL",
    })


def order_header(session, user, order_id):
    return one(
        session,
        ORDER_BASE + """
            AND p.id=:order
        """,
        {
            "company": user.company_id,
            "order": order_id,
        },
        "Purchase order not found.",
    )


def version_rows(session, params):
    return rows(
        session,
        """
        SELECT
            id,
            version_no,
            status,
            is_effective,
            parent_version_id,
            source_document_id,
            currency,
            change_reason,
            created_at,
            effective_at
        FROM po_versions
        WHERE company_id=:company
          AND purchase_order_id=:order
        ORDER BY version_no DESC
        """,
        params,
    )


def effective_lines(session, params):
    return rows(
        session,
        """
        SELECT
            l.id AS po_version_line_id,
            l.line_no,
            l.item_code,
            l.description,
            l.uom,
            l.unit_price,
            l.discount_amount,
            l.tax_amount,
            l.deadline,
            b.ordered_quantity,
            b.invoiced_quantity,
            b.remaining_quantity,
            b.ordered_gross,
            b.invoiced_gross,
            b.remaining_gross,
            coalesce((
                SELECT sum(f.quantity)
                FROM fulfilment_events f
                WHERE f.company_id=l.company_id
                  AND f.po_version_line_id=l.id
            ),0) AS fulfilled_quantity
        FROM v_po_line_balance b
        JOIN po_version_lines l
            ON l.company_id=b.company_id
           AND l.id=b.po_version_line_id
        WHERE b.company_id=:company
          AND b.purchase_order_id=:order
        ORDER BY l.line_no
        """,
        params,
    )


def ledger_events(session, params):
    return rows(
        session,
        """
        SELECT
            e.id,
            e.event_kind,
            e.source_event_id,
            e.allocation_id,
            e.po_version_id,
            v.version_no,
            a.invoice_item_id,
            a.credit_note_line_id,
            a.po_version_line_id,
            coalesce(i.document_id,cn.document_id)
                AS source_document_id,
            e.signed_quantity,
            e.signed_net,
            e.signed_discount,
            e.signed_tax,
            e.signed_gross,
            e.currency,
            e.actor_user_id,
            e.audit_log_id,
            e.posted_at,
            md.note AS reviewer_note
        FROM reconciliation_events e
        JOIN po_versions v
            ON v.company_id=e.company_id
           AND v.id=e.po_version_id
        JOIN invoice_po_line_allocations a
            ON a.company_id=e.company_id
           AND a.id=e.allocation_id
        LEFT JOIN invoice_items il
            ON il.company_id=a.company_id
           AND il.id=a.invoice_item_id
        LEFT JOIN invoices i
            ON i.company_id=il.company_id
           AND i.id=il.invoice_id
        LEFT JOIN credit_note_lines cl
            ON cl.company_id=a.company_id
           AND cl.id=a.credit_note_line_id
        LEFT JOIN credit_notes cn
            ON cn.company_id=cl.company_id
           AND cn.id=cl.credit_note_id
        LEFT JOIN matching_decisions md
            ON md.company_id=a.company_id
           AND md.id=a.matching_decision_id
        WHERE e.company_id=:company
          AND v.purchase_order_id=:order
        ORDER BY e.posted_at DESC,e.id
        LIMIT 201
        """,
        params,
    )


def linked_invoices(session, params):
    # Include signed reversals in this detail calculation.
    # Credit entries and invoice entries have different sources.

    return rows(
        session,
        """
        WITH linked AS (
            SELECT DISTINCT md.invoice_id
            FROM reconciliation_events e
            JOIN po_versions v
                ON v.company_id=e.company_id
               AND v.id=e.po_version_id
            JOIN invoice_po_line_allocations a
                ON a.company_id=e.company_id
               AND a.id=e.allocation_id
            JOIN matching_decisions md
                ON md.company_id=a.company_id
               AND md.id=a.matching_decision_id
            WHERE e.company_id=:company
              AND v.purchase_order_id=:order
        ),
        financial AS (
            SELECT
                md.invoice_id,
                sum(
                    CASE
                        WHEN a.invoice_item_id IS NOT NULL
                        THEN e.signed_gross
                        ELSE 0
                    END
                ) AS allocated,
                sum(
                    CASE
                        WHEN a.credit_note_line_id IS NOT NULL
                        THEN -e.signed_gross
                        ELSE 0
                    END
                ) AS credited
            FROM reconciliation_events e
            JOIN invoice_po_line_allocations a
                ON a.company_id=e.company_id
               AND a.id=e.allocation_id
            JOIN matching_decisions md
                ON md.company_id=a.company_id
               AND md.id=a.matching_decision_id
            WHERE e.company_id=:company
            GROUP BY md.invoice_id
        ),
        paid AS (
            SELECT
                invoice_id,
                sum(amount) AS amount
            FROM payment_events
            WHERE company_id=:company
            GROUP BY invoice_id
        )
        SELECT
            i.id AS invoice_id,
            i.document_id,
            i.invoice_number,
            i.supplier_name,
            i.invoice_date,
            i.currency,
            d.status AS approval_status,
            i.total_amount AS invoice_gross,
            coalesce(f.allocated,0) AS allocated_gross,
            coalesce(f.credited,0) AS credited_gross,
            coalesce(p.amount,0) AS paid_gross,
            i.total_amount
                - coalesce(f.credited,0)
                - coalesce(p.amount,0)
                AS outstanding_gross
        FROM linked l
        JOIN invoices i
            ON i.company_id=:company
           AND i.id=l.invoice_id
        JOIN documents d
            ON d.company_id=i.company_id
           AND d.id=i.document_id
        LEFT JOIN financial f ON f.invoice_id=i.id
        LEFT JOIN paid p ON p.invoice_id=i.id
        ORDER BY i.invoice_date DESC NULLS LAST,i.id
        """,
        params,
    )


def execution_status(lines):
    if not lines:
        return "NOT_EVALUATED"

    if any(
        l["fulfilled_quantity"] > l["ordered_quantity"]
        for l in lines
    ):
        return "REVIEW_REQUIRED"

    if all(
        l["fulfilled_quantity"] >= l["ordered_quantity"]
        for l in lines
    ):
        return "COMPLETED"

    if all(
        l["fulfilled_quantity"] == ZERO
        for l in lines
    ):
        return "PENDING"

    return "PARTIALLY_COMPLETED"


def payment_status(invoices):
    if not invoices:
        return "NOT_EVALUATED"

    if any(
        i["outstanding_gross"] is None
        or i["outstanding_gross"] < ZERO
        or i["approval_status"] != "APPROVED"
        for i in invoices
    ):
        return "REVIEW_REQUIRED"

    if any(
        i.get("overdue", False)
        for i in invoices
    ):

        return "OVERDUE"

    if all(
        i["outstanding_gross"] == ZERO
        for i in invoices
    ):
        return "PAID"

    if all(
        i["paid_gross"] == ZERO
        for i in invoices
    ):
        return "UNPAID"

    return "PARTIALLY_PAID"


@router.get("/orders/ledger/{order_id}")
def order_detail(
    order_id: UUID,
    user: CurrentUser,
    response: Response,
):
    require_financial(user)
    private(response)

    params = {
        "company": user.company_id,
        "order": order_id,
    }

    with scoped(user) as session:
        order = order_header(session,user,order_id)

        versions = version_rows(session,params)

        lines = effective_lines(session,params)

        events = ledger_events(session,params)

        invoices = linked_invoices(session,params)

        load_due_dates(
            session,
            user.company_id,
            invoices,
        )

        document_state = requirement_states(
            session,
            user.company_id,
            [order_id],
        ).get(order_id, {})

        sources = rows(
            session,
            """
            SELECT
                sl.id,
                sl.document_id,
                sl.source_kind,
                sl.source_id,
                sl.source_version,
                sl.linked_at
            FROM source_links sl
            WHERE sl.company_id=:company
              AND (
                  sl.document_id=:document
                  OR sl.document_id IN (
                      SELECT source_document_id
                      FROM po_versions
                      WHERE company_id=:company
                        AND purchase_order_id=:order
                  )
              )
            ORDER BY sl.linked_at DESC,sl.id
            LIMIT 200
            """,
            {
                **params,
                "document": order["document_id"],
            },
        )

        exceptions = rows(
            session,
            """
            SELECT
                id,
                code,
                severity,
                status,
                evidence,
                created_at
            FROM exception_cases
            WHERE company_id=:company
              AND purchase_order_id=:order
            ORDER BY created_at DESC,id
            LIMIT 200
            """,
            params,
        )

        latest = versions[0] if versions else None

        execution = execution_status(lines)

        if (
            order["po_version_id"] is None
            and latest
            and latest["status"] == "CANCELLED"
        ):
            execution = "CANCELLED"

        return payload({
            "order": order,
            "lines": lines,
            "versions": versions,
            "invoices": invoices,
            "events": events[:200],
            "events_truncated": len(events)>200,
            "sources": sources,
            "exceptions": exceptions,
            "lifecycles": {
                "execution": execution,
                "invoicing": invoicing_status(order),
                "payment": payment_status(invoices),
                "documents": document_state.get("status", "UNDER_REVIEW"),
            },
            "payment_scope": (
                "All obligations of linked invoices, "
                "not a PO-specific allocation of payments."
            ),
            "document_status_reason": (
                "Evaluated using required rules and explicitly associated documents."
                if document_state.get("rule_count") else "No required-document rules configured."
            ),
            "source": "POSTGRESQL",
        })


@router.get("/purchase-orders/{order_id}/versions")
def versions(
    order_id: UUID,
    user: CurrentUser,
    response: Response,
):
    require_financial(user)
    private(response)

    with scoped(user) as session:
        order_header(session,user,order_id)

        result = version_rows(
            session,
            {
                "company": user.company_id,
                "order": order_id,
            },
        )

    return payload({"items":result})


@router.get("/purchase-orders/{order_id}/timeline")
def timeline(
    order_id: UUID,
    user: CurrentUser,
    response: Response,
):
    require_financial(user)
    private(response)

    p = {
        "company": user.company_id,
        "order": order_id,
    }

    with scoped(user) as session:
        order_header(session,user,order_id)

        events = ledger_events(session,p)

        status_events = rows(
            session,
            """
            SELECT
                id,
                lifecycle,
                status,
                change_reason,
                actor_user_id,
                occurred_at
            FROM po_status_events
            WHERE company_id=:company
              AND purchase_order_id=:order
            ORDER BY occurred_at DESC,id
            LIMIT 200
            """,
            p,
        )

        fulfilment = rows(
            session,
            """
            SELECT
                f.id,
                l.line_no,
                v.version_no,
                f.quantity,
                f.uom,
                f.authorized_by,
                f.verified_evidence_ref,
                f.occurred_at
            FROM fulfilment_events f
            JOIN po_version_lines l
                ON l.company_id=f.company_id
               AND l.id=f.po_version_line_id
            JOIN po_versions v
                ON v.company_id=l.company_id
               AND v.id=l.po_version_id
            WHERE f.company_id=:company
              AND v.purchase_order_id=:order
            ORDER BY f.occurred_at DESC,f.id
            LIMIT 200
            """,
            p,
        )

    return payload({
        "ledger_events":events[:200],
        "ledger_events_truncated":len(events)>200,
        "status_events":status_events,
        "fulfilment_events":fulfilment,
    })


# =====================================================
# AMENDMENT AND CANCELLATION IMPACT PREVIEW
# =====================================================

@router.get("/purchase-orders/{order_id}/impact-preview")
def impact_preview(
    order_id: UUID,
    user: CurrentUser,
    response: Response,
    proposed_version_id: UUID | None = None,
    cancellation: bool = False,
):
    require_financial(user)
    private(response)

    if cancellation == (proposed_version_id is not None):
        raise HTTPException(
            422,
            "Select a proposed version or cancellation.",
        )

    p = {
        "company": user.company_id,
        "order": order_id,
        "version": proposed_version_id,
    }

    with scoped(user) as session:
        order = order_header(session,user,order_id)

        if order["po_version_id"] is None:
            raise HTTPException(
                409,
                "No effective version to compare.",
            )

        current = effective_lines(session,p)

        if cancellation:
            proposed = []
            proposed_total = ZERO
        else:
            candidate = one(
                session,
                """
                SELECT id,currency,status,is_effective
                FROM po_versions
                WHERE company_id=:company
                  AND purchase_order_id=:order
                  AND id=:version
                """,
                p,
                "Proposed PO version not found.",
            )

            if (
                candidate["status"] != "DRAFT"
                or candidate["is_effective"]
            ):
                raise HTTPException(
                    409,
                    "A draft version is required.",
                )

            if candidate["currency"] != order["currency"]:
                raise HTTPException(
                    409,
                    "Currency change requires separate review.",
                )

            proposed = rows(
                session,
                """
                SELECT
                    line_no,
                    item_code,
                    description,
                    uom,
                    quantity AS ordered_quantity,
                    (
                        quantity*unit_price
                        -discount_amount
                        +tax_amount
                    )::numeric(18,2) AS ordered_gross
                FROM po_version_lines
                WHERE company_id=:company
                  AND po_version_id=:version
                ORDER BY line_no
                """,
                p,
            )

            proposed_total = sum(
                (l["ordered_gross"] for l in proposed),
                ZERO,
            )

        old_by_line = {
            l["line_no"]:l for l in current
        }

        new_by_line = {
            l["line_no"]:l for l in proposed
        }

        changes = []

        for number in sorted(
            set(old_by_line) | set(new_by_line)
        ):
            old = old_by_line.get(number)
            new = new_by_line.get(number)

            changes.append({
                "line_no":number,
                "before":old,
                "after":new,
                "requires_review":(
                    old is None
                    or new is None
                    or old["uom"] != new["uom"]
                    or old["description"] != new["description"]
                    or old["ordered_quantity"]
                       != new["ordered_quantity"]
                    or old["ordered_gross"]
                       != new["ordered_gross"]
                ),
            })

        invoices = linked_invoices(session,p)

        history = session.execute(
            text("""
                SELECT count(*)
                FROM reconciliation_events
                WHERE company_id=:company
                  AND po_version_id=:effective
            """),
            {
                **p,
                "effective":order["po_version_id"],
            },
        ).scalar_one()

        return payload({
            "purchase_order_id":order_id,
            "currency":order["currency"],
            "change_type":(
                "CANCELLATION" if cancellation
                else "AMENDMENT"
            ),
            "before_ordered_gross":order["ordered_gross"],
            "proposed_ordered_gross":proposed_total,
            "existing_posted_gross":order["invoiced_gross"],
            "line_changes":changes,
            "affected_invoices":invoices,
            "existing_ledger_events":history,
            "requires_reconciliation_review":history>0,
            "projected_remaining_if_all_postings_remain":(
                proposed_total-order["invoiced_gross"]
            ),
            "confirmation_available":False,
            "applied":False,
            "warning":(
                "Preview only. Line numbering is not proof "
                "of identity across versions. No balances "
                "or historical versions have been changed."
            ),
        })


# =====================================================
# ALLOCATION REQUESTS
# =====================================================

class AllocationInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    invoice_item_id: UUID
    po_version_line_id: UUID

    invoice_revision: int = Field(ge=1)

    quantity: Decimal = Field(
        gt=0,
        max_digits=18,
        decimal_places=3,
    )

    uom: str = Field(
        min_length=1,
        max_length=32,
    )

    note: str = Field(
        min_length=10,
        max_length=500,
    )

    verified_source_values: bool = False

    idempotency_key: UUID


@router.get("/ledger/invoice-lines")
def invoice_lines(
    user: CurrentUser,
    response: Response,
    q: str = Query("", max_length=150),
):
    require_financial(user)
    private(response)

    with scoped(user) as session:
        result = rows(
            session,
            """
            SELECT
                l.id AS invoice_item_id,
                i.id AS invoice_id,
                d.id AS document_id,
                d.revision AS invoice_revision,
                i.invoice_number,
                i.supplier_name,
                i.currency,
                i.tax_amount,
                i.discount_amount,
                l.line_no,
                l.description,
                l.quantity,
                l.unit_price,
                l.line_total
            FROM invoice_items l
            JOIN invoices i
                ON i.company_id=l.company_id
               AND i.id=l.invoice_id
            JOIN documents d
                ON d.company_id=i.company_id
               AND d.id=i.document_id
            WHERE l.company_id=:company
              AND d.status='APPROVED'
              AND d.archived_at IS NULL
              AND (
                  :q=''
                  OR strpos(
                      lower(coalesce(i.invoice_number,'')),
                      lower(:q)
                  )>0
                  OR strpos(
                      lower(coalesce(i.supplier_name,'')),
                      lower(:q)
                  )>0
              )
            ORDER BY i.invoice_date DESC NULLS LAST,
                     i.id,l.line_no
            LIMIT 101
            """,
            {
                "company":user.company_id,
                "q":q.strip(),
            },
        )

    return payload({
        "items":result[:100],
        "truncated":len(result)>100,
    })


def validate_allocation(session,user,body):

    p = {
        "company":user.company_id,
        "invoice_line":body.invoice_item_id,
        "po_line":body.po_version_line_id,
    }

    source = one(
        session,
        """
        SELECT
            il.id,
            il.invoice_id,
            il.quantity,
            il.unit_price,
            il.line_total,
            i.invoice_number,
            i.normalized_number,
            i.currency,
            i.total_amount,
            i.tax_amount,
            i.discount_amount,
            d.id AS document_id,
            d.status,
            d.revision,
            d.archived_at,
            d.counterparty_id,
            d.risk_level,
            d.sha256,
            cp.tax_id
        FROM invoice_items il
        JOIN invoices i
            ON i.company_id=il.company_id
           AND i.id=il.invoice_id
        JOIN documents d
            ON d.company_id=i.company_id
           AND d.id=i.document_id
        LEFT JOIN counterparties cp
            ON cp.company_id=d.company_id
           AND cp.id=d.counterparty_id
        WHERE il.company_id=:company
          AND il.id=:invoice_line
        FOR UPDATE OF il,i,d
        """,
        p,
        "Invoice line not found.",
    )

    target = one(
        session,
        """
        SELECT
            l.id,
            l.uom,
            l.quantity,
            l.unit_price,
            l.discount_amount,
            l.tax_amount,
            v.id AS version_id,
            v.currency,
            v.is_effective,
            v.status AS version_status,
            p.id AS purchase_order_id,
            d.counterparty_id,
            d.status AS document_status,
            d.archived_at,
            v.source_document_id
        FROM po_version_lines l
        JOIN po_versions v
            ON v.company_id=l.company_id
           AND v.id=l.po_version_id
        JOIN purchase_orders p
            ON p.company_id=v.company_id
           AND p.id=v.purchase_order_id
        JOIN documents d
            ON d.company_id=p.company_id
           AND d.id=p.document_id
        WHERE l.company_id=:company
          AND l.id=:po_line
        FOR UPDATE OF l,v,p,d
        """,
        p,
        "PO version line not found.",
    )

    if (
        source["status"] != "APPROVED"
        or source["archived_at"] is not None
        or target["document_status"] != "APPROVED"
        or target["archived_at"] is not None
        or not target["is_effective"]
        or target["version_status"] != "EFFECTIVE"
    ):
        raise HTTPException(
            409,
            "Approved invoice and effective approved PO required.",
        )

    if target["source_document_id"]:
        version_source = one(
            session,
            """
            SELECT status,archived_at
            FROM documents
            WHERE company_id=:company
              AND id=:source
            FOR UPDATE
            """,
            {
                **p,
                "source":target["source_document_id"],
            },
            "PO version source not found.",
        )

        if (
            version_source["status"]!="APPROVED"
            or version_source["archived_at"] is not None
        ):
            raise HTTPException(
                409,
                "PO version source is not approved.",
            )

    if source["revision"] != body.invoice_revision:
        raise HTTPException(
            409,
            "Invoice revision changed.",
        )

    if (
        not source["currency"]
        or source["currency"] != target["currency"]
    ):
        raise HTTPException(
            409,
            "Invoice and PO currencies must match.",
        )

    if (
        not source["counterparty_id"]
        or not source["tax_id"]
        or source["counterparty_id"]
           !=target["counterparty_id"]
    ):
        raise HTTPException(
            409,
            "Verified counterparty and tax identity required.",
        )

    if (
        not body.verified_source_values
        or body.uom != target["uom"]
    ):
        raise HTTPException(
            422,
            "Confirm source quantity and unit against the original invoice.",
        )

    if source["risk_level"] in {"HIGH","CRITICAL"}:
        check_permission(
            user.role,
            "company:settings",
        )

    # Until structured invoice-line taxes, discounts and
    # UOM are available, do not guess their values.

    if (
        source["tax_amount"] != ZERO
        or source["discount_amount"] != ZERO
        or target["tax_amount"] != ZERO
        or target["discount_amount"] != ZERO
    ):
        raise HTTPException(
            422,
            "Tax/discount allocation requires verified line-level financial data.",
        )

    if any(
        source[key] is None
        for key in (
            "quantity",
            "unit_price",
            "line_total",
            "total_amount",
        )
    ):
        raise HTTPException(
            422,
            "Invoice financial fields are incomplete.",
        )

    if (
        source["quantity"] <= ZERO
        or source["unit_price"] <= ZERO
        or source["line_total"] <= ZERO
    ):
        raise HTTPException(
            422,
            "Positive quantity and amount required.",
        )

    if (
        money(
            source["quantity"] * source["unit_price"]
        ) != source["line_total"]
    ):
        raise HTTPException(
            409,
            "Source line quantity, unit price and total disagree.",
        )

    identity = {
        **p,
        "document":source["document_id"],
        "invoice":source["invoice_id"],
        "counterparty":source["counterparty_id"],
        "number":source["normalized_number"],
        "sha256":source["sha256"],
    }

    if not source["normalized_number"]:
        raise HTTPException(
            409,
            "Canonical invoice number required.",
        )

    duplicate = session.execute(
        text("""
            SELECT EXISTS (
                SELECT 1
                FROM duplicate_flags f
                WHERE f.company_id=:company
                  AND (
                      f.document_id=:document
                      OR f.matched_document_id=:document
                  )
                  AND f.resolution IN(
                      'UNRESOLVED','CONFIRMED'
                  )
            )
            OR EXISTS (
                SELECT 1
                FROM invoices i
                JOIN documents d
                    ON d.company_id=i.company_id
                   AND d.id=i.document_id
                WHERE i.company_id=:company
                  AND i.id<>:invoice
                  AND d.status='APPROVED'
                  AND (
                      d.sha256=:sha256
                      OR (
                          d.counterparty_id=:counterparty
                          AND i.normalized_number=:number
                      )
                  )
            )
        """),
        identity,
    ).scalar_one()

    if duplicate:
        raise HTTPException(
            409,
            "Duplicate identity or unresolved duplicate flag.",
        )

    totals = session.execute(
        text("""
            SELECT
                count(*) AS line_count,
                count(line_total) AS known_count,
                coalesce(sum(line_total),0) AS line_sum
            FROM invoice_items
            WHERE company_id=:company
              AND invoice_id=:invoice
        """),
        identity,
    ).mappings().one()

    if (
        totals["line_count"] != totals["known_count"]
        or totals["line_sum"] != source["total_amount"]
    ):
        raise HTTPException(
            409,
            "Invoice line totals must reconcile to header.",
        )

    prior = session.execute(
        text("""
            SELECT
                coalesce(sum(e.signed_quantity),0) AS quantity,
                coalesce(sum(e.signed_gross),0) AS gross,
                count(*) FILTER(
                    WHERE e.event_kind<>'INVOICE'
                ) AS adjustment_count
            FROM invoice_po_line_allocations a
            JOIN reconciliation_events e
                ON e.company_id=a.company_id
               AND e.allocation_id=a.id
            WHERE a.company_id=:company
              AND a.invoice_item_id=:invoice_line
        """),
        p,
    ).mappings().one()

    if prior["adjustment_count"]:
        raise HTTPException(
            409,
            "Adjusted invoice lines require reconciliation review.",
        )

    balance = one(
        session,
        """
        SELECT
            remaining_quantity,
            remaining_gross
        FROM v_po_line_balance
        WHERE company_id=:company
          AND po_version_line_id=:po_line
        """,
        p,
        "Effective PO balance not found.",
    )

    allocated_quantity = prior["quantity"]

    next_quantity = allocated_quantity + body.quantity

    if next_quantity > source["quantity"]:
        raise HTTPException(
            409,
            "Allocation exceeds available invoice quantity.",
        )

    # Cumulative rounding avoids losing or inventing
    # cents when a line is allocated in several parts.

    gross = (
        money(next_quantity * source["unit_price"])
        - prior["gross"]
    )

    if (
        gross <= ZERO
        or gross + prior["gross"] > source["line_total"]
        or body.quantity > balance["remaining_quantity"]
        or gross > balance["remaining_gross"]
    ):
        raise HTTPException(
            409,
            "Allocation exceeds available quantity or financial balance.",
        )

    return {
        "source":source,
        "target":target,
        "quantity":body.quantity,
        "gross":gross,
        "po_quantity_before":balance["remaining_quantity"],
        "po_gross_before":balance["remaining_gross"],
        "po_quantity_after":(
            balance["remaining_quantity"]-body.quantity
        ),
        "po_gross_after":(
            balance["remaining_gross"]-gross
        ),
    }


@router.post("/allocations/preview")
def allocation_preview(
    body: AllocationInput,
    user: CurrentUser,
    response: Response,
):
    require_posting(user)
    private(response)

    with scoped(user) as session:
        lock_company(session,user.company_id)

        result = validate_allocation(
            session,user,body
        )

    return payload({
        "quantity":result["quantity"],
        "gross":result["gross"],
        "currency":result["source"]["currency"],
        "po_version_id":result["target"]["version_id"],
        "po_quantity_before":result["po_quantity_before"],
        "po_quantity_after":result["po_quantity_after"],
        "po_gross_before":result["po_gross_before"],
        "po_gross_after":result["po_gross_after"],
        "posted":False,
    })


def replay_allocation(session,user,body):
    result = session.execute(
        text("""
            SELECT
                a.id,
                a.invoice_item_id,
                a.po_version_line_id,
                a.quantity,
                a.uom,
                a.gross_amount,
                a.authorized_by,
                a.currency,
                md.document_revision,
                md.note
            FROM invoice_po_line_allocations a
            JOIN matching_decisions md
                ON md.company_id=a.company_id
               AND md.id=a.matching_decision_id
            WHERE a.company_id=:company
              AND a.idempotency_key=:key
        """),
        {
            "company":user.company_id,
            "key":str(body.idempotency_key),
        },
    ).mappings().one_or_none()

    if result is None:
        return None

    if (
        result["invoice_item_id"]!=body.invoice_item_id
        or result["po_version_line_id"]!=body.po_version_line_id
        or result["quantity"]!=body.quantity
        or result["uom"]!=body.uom
        or result["document_revision"]!=body.invoice_revision
        or result["authorized_by"]!=user.id
        or result["note"]!=body.note
    ):
        raise HTTPException(
            409,
            "Idempotency key already used for another request.",
        )

    return payload({
        "allocation_id":result["id"],
        "gross":result["gross_amount"],
        "currency":result["currency"],
        "replayed":True,
        "posted":True,
    })


@router.post("/allocations")
def post_allocation(
    body: AllocationInput,
    user: CurrentUser,
    request: Request,
    response: Response,
):
    require_posting(user)
    private(response)

    with scoped(user) as session:
        lock_company(session,user.company_id)

        existing = replay_allocation(
            session,user,body
        )

        if existing is not None:
            return existing

        data = validate_allocation(
            session,user,body
        )

        source = data["source"]
        target = data["target"]

        p = {
            "company":user.company_id,
            "actor":user.id,
            "invoice":source["invoice_id"],
            "version":target["version_id"],
            "revision":body.invoice_revision,
            "note":body.note,
            "key":str(body.idempotency_key),
            "invoice_line":body.invoice_item_id,
            "po_line":body.po_version_line_id,
            "quantity":body.quantity,
            "uom":body.uom,
            "gross":data["gross"],
            "currency":source["currency"],
        }

        decision_id = session.execute(
            text("""
                INSERT INTO matching_decisions(
                    company_id,
                    invoice_id,
                    po_version_id,
                    decision,
                    actor_user_id,
                    document_revision,
                    note,
                    idempotency_key
                )
                VALUES(
                    :company,
                    :invoice,
                    :version,
                    'MANUAL',
                    :actor,
                    :revision,
                    :note,
                    :key
                )
                RETURNING id
            """),
            p,
        ).scalar_one()

        allocation_id = session.execute(
            text("""
                INSERT INTO invoice_po_line_allocations(
                    company_id,
                    invoice_item_id,
                    po_version_line_id,
                    matching_decision_id,
                    state,
                    quantity,
                    uom,
                    net_amount,
                    discount_amount,
                    tax_amount,
                    gross_amount,
                    currency,
                    authorized_by,
                    authorized_at,
                    idempotency_key
                )
                VALUES(
                    :company,
                    :invoice_line,
                    :po_line,
                    :decision,
                    'POSTED',
                    :quantity,
                    :uom,
                    :gross,
                    0,
                    0,
                    :gross,
                    :currency,
                    :actor,
                    now(),
                    :key
                )
                RETURNING id
            """),
            {
                **p,
                "decision":decision_id,
            },
        ).scalar_one()

        audit_id = audit_event(
            session,
            user,
            request,
            "allocation.post",
            "invoice_po_line_allocation",
            allocation_id,
            {
                "decision_id":decision_id,
                "invoice_item_id":body.invoice_item_id,
                "po_version_line_id":body.po_version_line_id,
                "quantity":body.quantity,
                "gross":data["gross"],
                "currency":source["currency"],
                "note":body.note,
                "source_values_verified":True,
            },
        )

        session.execute(
            text("""
                INSERT INTO reconciliation_events(
                    company_id,
                    source_event_id,
                    po_version_id,
                    allocation_id,
                    event_kind,
                    signed_quantity,
                    signed_net,
                    signed_discount,
                    signed_tax,
                    signed_gross,
                    currency,
                    actor_user_id,
                    audit_log_id,
                    correlation_id
                )
                VALUES(
                    :company,
                    :event,
                    :version,
                    :allocation,
                    'INVOICE',
                    :quantity,
                    :gross,
                    0,
                    0,
                    :gross,
                    :currency,
                    :actor,
                    :audit,
                    :correlation
                )
            """),
            {
                **p,
                "event":f"allocation:{allocation_id}",
                "allocation":allocation_id,
                "audit":audit_id,
                "correlation":uuid4(),
            },
        )

    return payload({
        "allocation_id":allocation_id,
        "decision_id":decision_id,
        "gross":data["gross"],
        "currency":source["currency"],
        "replayed":False,
        "posted":True,
    })