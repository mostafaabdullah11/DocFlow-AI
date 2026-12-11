"""Human-confirmed financial and lifecycle operations."""

import hashlib
import json

from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Request,
    Response,
)

from pydantic import (
    AwareDatetime,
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

from app.api.live_ledger import (
    audit_event,
    one,
    require_financial,
    require_posting,
)

from app.api.workflow import CurrentUser
from app.core.permissions import check_permission

from app.repositories.postgres_workspace_repository import (
    lock_company,
)


router = APIRouter(
    tags=["Verified ledger actions"]
)

ZERO = Decimal("0")


class ActionInput(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    kind: Literal[
        "PAYMENT",
        "FULFILMENT",
        "REVERSAL",
        "CREDIT",
        "AMENDMENT",
        "CANCELLATION",
    ]

    target_id: UUID

    evidence_document_id: UUID | None = None

    proposed_version_id: UUID | None = None

    credit_note_line_id: UUID | None = None

    amount: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=14,
        decimal_places=2,
    )

    quantity: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=18,
        decimal_places=3,
    )

    occurred_at: AwareDatetime | None = None

    note: str = Field(
        min_length=10,
        max_length=500,
    )

    verified: bool

    idempotency_key: UUID


class ConfirmInput(ActionInput):

    preview_digest: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )


def conflict(message):

    raise HTTPException(
        status_code=409,
        detail=message,
    )


def require_verified(body):

    if not body.verified:

        raise HTTPException(
            422,
            "Human verification is required.",
        )

    if (
        body.occurred_at
        and body.occurred_at > datetime.now(timezone.utc)
    ):

        raise HTTPException(
            422,
            "An actual event cannot occur in the future.",
        )


def params(user, body):

    return {
        "company": user.company_id,
        "actor": user.id,
        "target": body.target_id,
        "evidence": body.evidence_document_id,
        "proposed": body.proposed_version_id,
        "credit_line": body.credit_note_line_id,
        "amount": body.amount,
        "quantity": body.quantity,
        "occurred_at": body.occurred_at,
        "key": str(body.idempotency_key),
        "note": body.note,
    }


def canonical_json(value):

    return json.dumps(
        payload(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def request_data(body):

    return body.model_dump(
        mode="json",
        exclude={"preview_digest"},
    )


def digest(body, plan):

    return hashlib.sha256(
        canonical_json({
            "request": request_data(body),
            "plan": plan,
        }).encode("utf-8")
    ).hexdigest()


def evidence_document(
    session,
    p,
    allowed_types,
    counterparty,
    manual_required=False,
):

    if p["evidence"] is None:

        raise HTTPException(
            422,
            "Select a supporting document.",
        )

    document = one(
        session,
        """
        SELECT
            id,
            original_filename,
            doc_type,
            status,
            archived_at,
            counterparty_id,
            project_id,
            revision,
            sha256,

            EXISTS (
                SELECT 1
                FROM source_links sl
                WHERE sl.company_id=d.company_id
                  AND sl.document_id=d.id
                  AND sl.source_kind='MANUAL'
            ) AS has_manual_source

        FROM documents d

        WHERE company_id=:company
          AND id=:evidence

        FOR UPDATE OF d
        """,
        p,
        "Evidence document not found.",
    )

    if (
        document["status"] != "APPROVED"
        or document["archived_at"] is not None
        or document["doc_type"] not in allowed_types
    ):

        conflict(
            "Approved evidence of the correct type is required."
        )

    if (
        not counterparty
        or document["counterparty_id"] != counterparty
    ):

        conflict(
            "Evidence counterparty is missing or does not match."
        )

    if manual_required and not document["has_manual_source"]:

        conflict(
            "Independently verified evidence with manual provenance "
            "is required. An email alone is not sufficient."
        )

    return document


def invoice_record(session, p, invoice_id):

    return one(
        session,
        """
        SELECT
            i.id,
            i.document_id,
            i.invoice_number,
            i.currency,
            i.total_amount,

            d.status,
            d.archived_at,
            d.counterparty_id,
            d.revision,

            cp.tax_id

        FROM invoices i

        JOIN documents d
            ON d.company_id=i.company_id
           AND d.id=i.document_id

        LEFT JOIN counterparties cp
            ON cp.company_id=d.company_id
           AND cp.id=d.counterparty_id

        WHERE i.company_id=:company
          AND i.id=:invoice

        FOR UPDATE OF i,d
        """,
        {
            **p,
            "invoice": invoice_id,
        },
        "Invoice not found.",
    )


def invoice_balance(session, p, invoice_id):

    return one(
        session,
        """
        SELECT
            invoice_gross,
            allocated_gross,
            credited_gross,
            paid_gross,
            outstanding_gross

        FROM v_invoice_outstanding

        WHERE company_id=:company
          AND invoice_id=:invoice
        """,
        {
            **p,
            "invoice": invoice_id,
        },
        "Invoice balance not found.",
    )


def require_approved_invoice(invoice):

    if (
        invoice["status"] != "APPROVED"
        or invoice["archived_at"] is not None
        or invoice["total_amount"] is None
        or not invoice["currency"]
        or not invoice["counterparty_id"]
        or not invoice["tax_id"]
    ):

        conflict(
            "Approved invoice with verified identity and "
            "complete financial values is required."
        )


def allocation_record(session, p):

    allocation = one(
        session,
        """
        SELECT
            a.id,
            a.state,
            a.invoice_item_id,
            a.credit_note_line_id,
            a.po_version_line_id,
            a.quantity,
            a.uom,
            a.net_amount,
            a.discount_amount,
            a.tax_amount,
            a.gross_amount,
            a.currency,

            md.invoice_id,

            v.id AS po_version_id,
            v.is_effective,

            p.id AS purchase_order_id,

            pd.counterparty_id

        FROM invoice_po_line_allocations a

        JOIN matching_decisions md
            ON md.company_id=a.company_id
           AND md.id=a.matching_decision_id

        JOIN po_version_lines l
            ON l.company_id=a.company_id
           AND l.id=a.po_version_line_id

        JOIN po_versions v
            ON v.company_id=l.company_id
           AND v.id=l.po_version_id

        JOIN purchase_orders p
            ON p.company_id=v.company_id
           AND p.id=v.purchase_order_id

        JOIN documents pd
            ON pd.company_id=p.company_id
           AND pd.id=p.document_id

        WHERE a.company_id=:company
          AND a.id=:target

        FOR UPDATE OF a,v,l
        """,
        p,
        "Allocation not found.",
    )

    if (
        allocation["state"] != "POSTED"
        or not allocation["is_effective"]
    ):

        conflict(
            "Only posted allocations on effective versions "
            "can use this workflow."
        )

    return allocation


def original_event(session, p, allocation_id):

    result = rows(
        session,
        """
        SELECT
            id,
            event_kind,
            signed_quantity,
            signed_net,
            signed_discount,
            signed_tax,
            signed_gross,
            currency,
            po_version_id

        FROM reconciliation_events

        WHERE company_id=:company
          AND allocation_id=:allocation

        ORDER BY posted_at,id
        """,
        {
            **p,
            "allocation": allocation_id,
        },
    )

    if (
        len(result) != 1
        or result[0]["event_kind"] not in {
            "INVOICE",
            "CREDIT",
        }
    ):

        conflict(
            "The allocation is already adjusted or has "
            "non-standard ledger history."
        )

    return result[0]


def payment_plan(session, user, body, p):

    if body.amount is None or body.occurred_at is None:

        raise HTTPException(
            422,
            "Amount and payment date are required.",
        )

    invoice = invoice_record(
        session,
        p,
        body.target_id,
    )

    require_approved_invoice(invoice)

    evidence = evidence_document(
        session,
        p,
        {"PAYMENT_CONFIRMATION", "OTHER"},
        invoice["counterparty_id"],
        manual_required=True,
    )

    # One verified payment evidence file represents one
    # payment in this implementation.

    used = session.execute(
        text("""
            SELECT EXISTS (
                SELECT 1
                FROM payment_events pe
                WHERE pe.company_id=:company
                  AND pe.verified_evidence_ref=:ref
            )
        """),
        {
            **p,
            "ref": f"document:{evidence['id']}",
        },
    ).scalar_one()

    if used:

        conflict(
            "This evidence is already used by a payment event."
        )

    balance = invoice_balance(
        session,
        p,
        invoice["id"],
    )

    if body.amount > balance["outstanding_gross"]:

        conflict(
            "Payment exceeds the current outstanding balance."
        )

    return {
        "invoice": invoice,
        "evidence": evidence,
        "balance_before": balance,
        "amount": body.amount,
        "currency": invoice["currency"],
        "outstanding_after": (
            balance["outstanding_gross"] - body.amount
        ),
    }


def fulfilment_plan(session, user, body, p):

    if body.quantity is None or body.occurred_at is None:

        raise HTTPException(
            422,
            "Quantity and delivery date are required.",
        )

    line = one(
        session,
        """
        SELECT
            l.id,
            l.line_no,
            l.quantity,
            l.uom,
            l.description,

            v.id AS po_version_id,
            v.is_effective,
            v.status AS version_status,

            p.id AS purchase_order_id,

            d.status AS document_status,
            d.archived_at,
            d.counterparty_id,
            d.project_id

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
          AND l.id=:target

        FOR UPDATE OF l,v,d
        """,
        p,
        "Purchase order line not found.",
    )

    if (
        not line["is_effective"]
        or line["version_status"] != "EFFECTIVE"
        or line["document_status"] != "APPROVED"
        or line["archived_at"] is not None
    ):

        conflict(
            "An approved effective purchase order is required."
        )

    evidence = evidence_document(
        session,
        p,
        {"DELIVERY_NOTE"},
        line["counterparty_id"],
    )

    if (
        line["project_id"]
        and evidence["project_id"] != line["project_id"]
    ):

        conflict(
            "Delivery evidence project does not match."
        )

    existing = session.execute(
        text("""
            SELECT
                COALESCE(sum(quantity),0) AS fulfilled,

                count(*) FILTER (
                    WHERE verified_evidence_ref=:ref
                ) AS reused

            FROM fulfilment_events

            WHERE company_id=:company
              AND po_version_line_id=:target
        """),
        {
            **p,
            "ref": f"document:{evidence['id']}",
        },
    ).mappings().one()

    if existing["reused"]:

        conflict(
            "This delivery evidence was already recorded "
            "for this PO line."
        )

    remaining = (
        line["quantity"] - existing["fulfilled"]
    )

    if body.quantity > remaining:

        conflict(
            "Delivery quantity exceeds the remaining quantity."
        )

    return {
        "line": line,
        "evidence": evidence,
        "quantity": body.quantity,
        "uom": line["uom"],
        "fulfilled_before": existing["fulfilled"],
        "fulfilled_after": (
            existing["fulfilled"] + body.quantity
        ),
        "remaining_after": (
            remaining - body.quantity
        ),
    }


def reversal_plan(session, user, body, p):

    allocation = allocation_record(session, p)

    original = original_event(
        session,
        p,
        allocation["id"],
    )

    invoice = invoice_record(
        session,
        p,
        allocation["invoice_id"],
    )

    require_approved_invoice(invoice)

    balance = invoice_balance(
        session,
        p,
        invoice["id"],
    )

    if (
        original["event_kind"] == "INVOICE"
        and balance["credited_gross"] != ZERO
    ):

        conflict(
            "Invoice has active credit adjustments. "
            "Reconcile the credits before reversing."
        )

    if original["event_kind"] == "INVOICE":

        allocated_after = (
            balance["allocated_gross"]
            - original["signed_gross"]
        )

        credited_after = balance["credited_gross"]

    else:

        allocated_after = balance["allocated_gross"]

        credited_after = (
            balance["credited_gross"]
            + original["signed_gross"]
        )

    if allocated_after < ZERO or credited_after < ZERO:

        conflict(
            "Reversal would create an inconsistent invoice balance."
        )

    return {
        "allocation": allocation,
        "original": original,
        "invoice": invoice,
        "balance_before": balance,
        "allocated_after": allocated_after,
        "credited_after": credited_after,
        "outstanding_after": (
            balance["invoice_gross"]
            - credited_after
            - balance["paid_gross"]
        ),
        "gross_adjustment": -original["signed_gross"],
        "quantity_adjustment": -original["signed_quantity"],
        "currency": original["currency"],
    }


def credit_plan(session, user, body, p):

    # Conservative first implementation:
    # one approved full credit line reverses the financial
    # value of one original invoice allocation.

    if body.credit_note_line_id is None:

        raise HTTPException(
            422,
            "Select an approved credit note line.",
        )

    allocation = allocation_record(session, p)

    original = original_event(
        session,
        p,
        allocation["id"],
    )

    if original["event_kind"] != "INVOICE":

        conflict(
            "A credit note requires an original invoice allocation."
        )

    invoice = invoice_record(
        session,
        p,
        allocation["invoice_id"],
    )

    require_approved_invoice(invoice)

    credit = one(
        session,
        """
        SELECT
            cl.id,
            cl.quantity,
            cl.net_amount,
            cl.tax_amount,

            cn.id AS credit_note_id,
            cn.source_invoice_id,
            cn.credit_number,
            cn.currency,
            cn.total_amount,
            cn.document_id,

            d.status,
            d.archived_at,
            d.counterparty_id,
            d.revision,
            d.sha256

        FROM credit_note_lines cl

        JOIN credit_notes cn
            ON cn.company_id=cl.company_id
           AND cn.id=cl.credit_note_id

        JOIN documents d
            ON d.company_id=cn.company_id
           AND d.id=cn.document_id

        WHERE cl.company_id=:company
          AND cl.id=:credit_line

        FOR UPDATE OF cl,cn,d
        """,
        p,
        "Credit note line not found.",
    )

    if (
        credit["status"] != "APPROVED"
        or credit["archived_at"] is not None
        or credit["source_invoice_id"] != invoice["id"]
        or credit["counterparty_id"] != invoice["counterparty_id"]
        or allocation["counterparty_id"] != invoice["counterparty_id"]
        or credit["currency"] != invoice["currency"]
        or credit["currency"] != allocation["currency"]
        or not credit["credit_number"]
    ):

        conflict(
            "Approved credit note must match the original "
            "invoice, counterparty and currency."
        )

    if (
        credit["quantity"] != allocation["quantity"]
        or credit["net_amount"] != allocation["net_amount"]
        or credit["tax_amount"] != allocation["tax_amount"]
        or allocation["discount_amount"] != ZERO
        or (
            credit["net_amount"] + credit["tax_amount"]
        ) != allocation["gross_amount"]
    ):

        conflict(
            "This workflow supports full credits matching the "
            "original allocation exactly. Partial or discounted "
            "credits require detailed reconciliation."
        )

    if (
        body.evidence_document_id is not None
        and body.evidence_document_id != credit["document_id"]
    ):

        conflict(
            "Selected evidence does not belong to the credit note."
        )

    checks = session.execute(
        text("""
            SELECT

                EXISTS (
                    SELECT 1
                    FROM invoice_po_line_allocations a
                    WHERE a.company_id=:company
                      AND a.credit_note_line_id=:credit_line
                ) AS already_allocated,

                EXISTS (
                    SELECT 1
                    FROM reconciliation_events e
                    WHERE e.company_id=:company
                      AND e.source_event_id=:source_key
                      AND e.event_kind='CREDIT'
                ) AS original_credited,

                EXISTS (
                    SELECT 1
                    FROM credit_notes cn
                    JOIN documents d
                        ON d.company_id=cn.company_id
                       AND d.id=cn.document_id
                    WHERE cn.company_id=:company
                      AND cn.id<>:credit_note
                      AND d.status='APPROVED'
                      AND (
                          d.sha256=:sha256
                          OR (
                              d.counterparty_id=:counterparty
                              AND lower(btrim(cn.credit_number))
                                  =lower(btrim(:credit_number))
                          )
                      )
                ) AS duplicate_credit,

                (
                    SELECT COALESCE(
                        sum(net_amount+tax_amount),0
                    )
                    FROM credit_note_lines
                    WHERE company_id=:company
                      AND credit_note_id=:credit_note
                ) AS note_total
        """),
        {
            **p,
            "source_key": f"credit-of:{allocation['id']}",
            "credit_note": credit["credit_note_id"],
            "sha256": credit["sha256"],
            "counterparty": credit["counterparty_id"],
            "credit_number": credit["credit_number"],
        },
    ).mappings().one()

    if (
        checks["already_allocated"]
        or checks["original_credited"]
        or checks["duplicate_credit"]
        or checks["note_total"] != credit["total_amount"]
    ):

        conflict(
            "Duplicate, previously used or inconsistent credit note."
        )

    balance = invoice_balance(
        session,
        p,
        invoice["id"],
    )

    if allocation["gross_amount"] > balance["outstanding_gross"]:

        conflict(
            "Credit would create an overpaid invoice. "
            "A separate reconciliation workflow is required."
        )

    line_balance = one(
        session,
        """
        SELECT invoiced_quantity,invoiced_gross
        FROM v_po_line_balance
        WHERE company_id=:company
          AND po_version_line_id=:line
        """,
        {
            **p,
            "line": allocation["po_version_line_id"],
        },
        "PO line balance not found.",
    )

    if (
        allocation["quantity"] > line_balance["invoiced_quantity"]
        or allocation["gross_amount"] > line_balance["invoiced_gross"]
    ):

        conflict(
            "Credit exceeds the currently invoiced line balance."
        )

    return {
        "allocation": allocation,
        "original": original,
        "invoice": invoice,
        "credit": credit,
        "balance_before": balance,
        "credited_after": (
            balance["credited_gross"]
            + allocation["gross_amount"]
        ),
        "outstanding_after": (
            balance["outstanding_gross"]
            - allocation["gross_amount"]
        ),
        "gross_adjustment": -allocation["gross_amount"],
        "quantity_adjustment": -allocation["quantity"],
        "currency": allocation["currency"],
    }


def version_plan(session, user, body, p):

    check_permission(
        user.role,
        "company:settings",
    )

    order = one(
        session,
        """
        SELECT
            po.id,
            po.po_number,

            d.status,
            d.archived_at,
            d.counterparty_id,
            d.project_id,

            v.id AS version_id,
            v.version_no,
            v.currency

        FROM purchase_orders po

        JOIN documents d
            ON d.company_id=po.company_id
           AND d.id=po.document_id

        JOIN po_versions v
            ON v.company_id=po.company_id
           AND v.purchase_order_id=po.id
           AND v.is_effective

        WHERE po.company_id=:company
          AND po.id=:target

        FOR UPDATE OF po,d,v
        """,
        p,
        "Effective purchase order not found.",
    )

    if (
        order["status"] != "APPROVED"
        or order["archived_at"] is not None
    ):

        conflict(
            "The purchase order must be approved and active."
        )

    history = session.execute(
        text("""
            SELECT

                (
                    SELECT count(*)
                    FROM reconciliation_events e
                    WHERE e.company_id=:company
                      AND e.po_version_id=:version
                ) AS ledger_events,

                (
                    SELECT count(*)
                    FROM fulfilment_events f

                    JOIN po_version_lines l
                        ON l.company_id=f.company_id
                       AND l.id=f.po_version_line_id

                    WHERE l.company_id=:company
                      AND l.po_version_id=:version
                ) AS delivery_events,

                (
                    SELECT count(*)
                    FROM matching_decisions md
                    WHERE md.company_id=:company
                      AND md.po_version_id=:version
                      AND md.decision IN ('CONFIRM','MANUAL')
                ) AS decisions
        """),
        {
            **p,
            "version": order["version_id"],
        },
    ).mappings().one()

    if any(history.values()):

        conflict(
            "Existing financial, matching or delivery history "
            "requires an explicit allocation migration and "
            "reconciliation review. Confirmation is blocked."
        )

    if body.kind == "CANCELLATION":

        evidence = evidence_document(
            session,
            p,
            {"PO_CANCELLATION"},
            order["counterparty_id"],
        )

        if (
            order["project_id"]
            and evidence["project_id"] != order["project_id"]
        ):

            conflict(
                "Cancellation evidence project does not match."
            )

        return {
            "order": order,
            "evidence": evidence,
            "old_status": "EFFECTIVE",
            "new_status": "CANCELLED",
            "financial_history": dict(history),
        }

    if body.proposed_version_id is None:

        raise HTTPException(
            422,
            "Select a proposed PO version.",
        )

    proposed = one(
        session,
        """
        SELECT
            id,
            version_no,
            status,
            is_effective,
            parent_version_id,
            currency,
            effective_at,
            source_document_id

        FROM po_versions

        WHERE company_id=:company
          AND purchase_order_id=:target
          AND id=:proposed

        FOR UPDATE
        """,
        p,
        "Proposed version not found.",
    )

    if (
        proposed["status"] != "DRAFT"
        or proposed["is_effective"]
        or proposed["parent_version_id"] != order["version_id"]
        or proposed["version_no"] <= order["version_no"]
        or proposed["currency"] != order["currency"]
        or proposed["effective_at"] is None
        or proposed["effective_at"] > datetime.now(timezone.utc)
    ):

        conflict(
            "Draft version must have valid lineage, currency "
            "and a previously recorded effective timestamp."
        )

    evidence = evidence_document(
        session,
        {
            **p,
            "evidence": proposed["source_document_id"],
        },
        {"PO_AMENDMENT"},
        order["counterparty_id"],
    )

    if (
        body.evidence_document_id is not None
        and body.evidence_document_id != evidence["id"]
    ):

        conflict(
            "The selected evidence does not belong to this version."
        )

    if (
        order["project_id"]
        and evidence["project_id"] != order["project_id"]
    ):

        conflict(
            "Amendment evidence project does not match."
        )

    lines = rows(
        session,
        """
        SELECT
            id,
            line_no,
            description,
            quantity,
            uom,
            unit_price,
            discount_amount,
            tax_amount,

            (
                quantity*unit_price
                -discount_amount
                +tax_amount
            )::numeric(18,2) AS gross

        FROM po_version_lines

        WHERE company_id=:company
          AND po_version_id=:proposed

        ORDER BY line_no
        """,
        p,
    )

    if not lines or any(
        line["gross"] < ZERO for line in lines
    ):

        conflict(
            "Proposed version contains invalid financial lines."
        )

    return {
        "order": order,
        "proposed": proposed,
        "evidence": evidence,
        "old_status": "EFFECTIVE",
        "new_status": "EFFECTIVE",
        "new_lines": lines,
        "proposed_gross": sum(
            (line["gross"] for line in lines),
            ZERO,
        ),
        "financial_history": dict(history),
    }


def build_plan(session, user, body, p):

    require_verified(body)

    handlers = {
        "PAYMENT": payment_plan,
        "FULFILMENT": fulfilment_plan,
        "REVERSAL": reversal_plan,
        "CREDIT": credit_plan,
        "AMENDMENT": version_plan,
        "CANCELLATION": version_plan,
    }

    return handlers[body.kind](
        session,
        user,
        body,
        p,
    )


def public_plan(kind, plan):

    # Do not return internal document hashes or all
    # financial identifiers unnecessarily.

    excluded = {
        "sha256",
        "has_manual_source",
    }

    def clean(value):

        if isinstance(value, dict):

            return {
                key: clean(item)
                for key, item in value.items()
                if key not in excluded
            }

        if isinstance(value, list):

            return [clean(item) for item in value]

        return value

    return {
        "kind": kind,
        "impact": clean(plan),
    }


@router.post("/ledger/actions/preview")
def preview_action(
    body: ActionInput,
    user: CurrentUser,
    response: Response,
):

    require_posting(user)
    private(response)

    with scoped(user) as session:

        lock_company(session, user.company_id)

        plan = build_plan(
            session,
            user,
            body,
            params(user, body),
        )

        return payload({
            **public_plan(body.kind, plan),
            "preview_digest": digest(body, plan),
            "posted": False,
        })


def audit_request_digest(body):

    return hashlib.sha256(
        canonical_json(
            request_data(body)
        ).encode("utf-8")
    ).hexdigest()


def audit_request_matches(detail, body):

    if "request_digest" in detail:

        return (
            detail["request_digest"]
            == audit_request_digest(body)
        )

    # Preserve historical idempotency behavior.

    return (
        detail.get("request")
        == request_data(body)
    )


def existing_action(session, user, body, p):

    result = session.execute(
        text("""
            SELECT
                actor_user_id,
                details

            FROM audit_logs

            WHERE company_id=:company
              AND action='ledger.action'
              AND details->>'idempotency_key'=:key

            ORDER BY id DESC

            LIMIT 1
        """),
        p,
    ).mappings().one_or_none()

    if result is None:

        return None

    detail = result["details"]

    if (
        result["actor_user_id"] != user.id
        or not audit_request_matches(detail, body)
    ):

        conflict(
            "Idempotency key has already been used."
        )

    return {
        **detail["result"],
        "replayed": True,
    }


def insert_payment(session, p, body, plan, event_id):

    session.execute(
        text("""
            INSERT INTO payment_events(
                id,
                company_id,
                invoice_id,
                amount,
                currency,
                paid_at,
                authorised_by,
                verified_evidence_ref,
                idempotency_key
            )

            VALUES(
                :id,
                :company,
                :target,
                :amount,
                :currency,
                :occurred_at,
                :actor,
                :ref,
                :key
            )
        """),
        {
            **p,
            "id": event_id,
            "currency": plan["currency"],
            "ref": f"document:{plan['evidence']['id']}",
        },
    )


def insert_fulfilment(session, p, body, plan, event_id):

    session.execute(
        text("""
            INSERT INTO fulfilment_events(
                id,
                company_id,
                po_version_line_id,
                project_id,
                quantity,
                uom,
                occurred_at,
                verified_evidence_ref,
                authorized_by,
                idempotency_key
            )

            VALUES(
                :id,
                :company,
                :target,
                :project,
                :quantity,
                :uom,
                :occurred_at,
                :ref,
                :actor,
                :key
            )
        """),
        {
            **p,
            "id": event_id,
            "project": plan["line"]["project_id"],
            "uom": plan["uom"],
            "ref": f"document:{plan['evidence']['id']}",
        },
    )


def insert_reversal(
    session,
    p,
    body,
    plan,
    event_id,
    audit_id,
):

    original = plan["original"]

    session.execute(
        text("""
            INSERT INTO reconciliation_events(
                id,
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
                :id,
                :company,
                :source_event,
                :version,
                :target,
                'REVERSAL',
                :signed_quantity,
                :signed_net,
                :signed_discount,
                :signed_tax,
                :signed_gross,
                :currency,
                :actor,
                :audit,
                :correlation
            )
        """),
        {
            **p,
            "id": event_id,
            "source_event": f"reverse:{original['id']}",
            "version": original["po_version_id"],
            "signed_quantity": -original["signed_quantity"],
            "signed_net": -original["signed_net"],
            "signed_discount": -original["signed_discount"],
            "signed_tax": -original["signed_tax"],
            "signed_gross": -original["signed_gross"],
            "currency": original["currency"],
            "audit": audit_id,
            "correlation": body.idempotency_key,
        },
    )

    actual = invoice_balance(
        session,
        p,
        plan["invoice"]["id"],
    )

    # If the balance view still ignores reversals,
    # roll back the entire operation.

    if (
        actual["allocated_gross"] != plan["allocated_after"]
        or actual["credited_gross"] != plan["credited_after"]
        or actual["outstanding_gross"] != plan["outstanding_after"]
    ):

        conflict(
            "Invoice balance view is incompatible with reversals. "
            "Apply the reviewed database migration first."
        )


def insert_credit(
    session,
    p,
    body,
    plan,
    event_id,
    audit_id,
):

    original = plan["allocation"]
    credit = plan["credit"]

    values = {
        **p,
        "invoice": plan["invoice"]["id"],
        "revision": plan["invoice"]["revision"],
        "version": original["po_version_id"],
        "line": original["po_version_line_id"],
        "quantity": credit["quantity"],
        "uom": original["uom"],
        "net": credit["net_amount"],
        "tax": credit["tax_amount"],
        "gross": original["gross_amount"],
        "currency": original["currency"],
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
        values,
    ).scalar_one()

    allocation_id = session.execute(
        text("""
            INSERT INTO invoice_po_line_allocations(
                company_id,
                credit_note_line_id,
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
                :credit_line,
                :line,
                :decision,
                'POSTED',
                :quantity,
                :uom,
                :net,
                0,
                :tax,
                :gross,
                :currency,
                :actor,
                clock_timestamp(),
                :key
            )
            RETURNING id
        """),
        {
            **values,
            "decision": decision_id,
        },
    ).scalar_one()

    session.execute(
        text("""
            INSERT INTO reconciliation_events(
                id,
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
                :id,
                :company,
                :source_event,
                :version,
                :allocation,
                'CREDIT',
                :signed_quantity,
                :signed_net,
                0,
                :signed_tax,
                :signed_gross,
                :currency,
                :actor,
                :audit,
                :correlation
            )
        """),
        {
            **values,
            "id": event_id,
            "source_event": f"credit-of:{original['id']}",
            "allocation": allocation_id,
            "signed_quantity": -credit["quantity"],
            "signed_net": -credit["net_amount"],
            "signed_tax": -credit["tax_amount"],
            "signed_gross": -original["gross_amount"],
            "audit": audit_id,
            "correlation": body.idempotency_key,
        },
    )

    actual = invoice_balance(
        session,
        p,
        plan["invoice"]["id"],
    )

    if (
        actual["credited_gross"] != plan["credited_after"]
        or actual["outstanding_gross"] != plan["outstanding_after"]
    ):

        conflict(
            "Credit posting did not reconcile to invoice balance."
        )


def apply_version(
    session,
    p,
    body,
    plan,
    event_id,
):

    old_version = plan["order"]["version_id"]

    cancelling = body.kind == "CANCELLATION"

    session.execute(
        text("""
            UPDATE po_versions

            SET
                is_effective=FALSE,
                status=:status

            WHERE company_id=:company
              AND id=:version
              AND is_effective
        """),
        {
            **p,
            "version": old_version,
            "status": (
                "CANCELLED"
                if cancelling
                else "SUPERSEDED"
            ),
        },
    )

    if not cancelling:

        session.execute(
            text("""
                UPDATE po_versions

                SET
                    is_effective=TRUE,
                    status='EFFECTIVE'

                WHERE company_id=:company
                  AND id=:proposed
                  AND status='DRAFT'
                  AND NOT is_effective
            """),
            p,
        )

    session.execute(
        text("""
            INSERT INTO po_status_events(
                id,
                company_id,
                purchase_order_id,
                po_version_id,
                lifecycle,
                status,
                change_reason,
                actor_user_id,
                idempotency_key
            )

            VALUES(
                :id,
                :company,
                :target,
                :version,
                'EXECUTION',
                :status,
                :note,
                :actor,
                :key
            )
        """),
        {
            **p,
            "id": event_id,
            "version": (
                old_version
                if cancelling
                else body.proposed_version_id
            ),
            "status": (
                "CANCELLED"
                if cancelling
                else "VERSION_CHANGED"
            ),
        },
    )


@router.post("/ledger/actions/confirm")
def confirm_action(
    body: ConfirmInput,
    user: CurrentUser,
    request: Request,
    response: Response,
):

    require_posting(user)
    private(response)
    require_verified(body)

    with scoped(user) as session:

        lock_company(session, user.company_id)

        p = params(user, body)

        if body.kind in {"AMENDMENT", "CANCELLATION"}:

            check_permission(
                user.role,
                "company:settings",
            )

        replay = existing_action(
            session,
            user,
            body,
            p,
        )

        if replay is not None:

            return payload(replay)

        plan = build_plan(
            session,
            user,
            body,
            p,
        )

        if digest(body, plan) != body.preview_digest:

            conflict(
                "Financial state changed after preview. "
                "Review a new preview before confirming."
            )

        event_id = uuid4()

        result = {
            "kind": body.kind,
            "event_id": str(event_id),
            "posted": True,
            "replayed": False,
        }

        audit_id = audit_event(
            session,
            user,
            request,
            "ledger.action",
            "financial_event",
            event_id,
            {
                "idempotency_key": str(body.idempotency_key),
                "request_digest": audit_request_digest(body),
                "result": result,
                "preview_digest": body.preview_digest,
                "kind": body.kind,
                "target_id": str(body.target_id),

                "amount": (
                    str(body.amount)
                    if body.amount is not None
                    else None
                ),

                "quantity": (
                    str(body.quantity)
                    if body.quantity is not None
                    else None
                ),

                "evidence_document_id": (
                    str(body.evidence_document_id)
                    if body.evidence_document_id
                    else None
                ),
            },
        )

        if body.kind == "PAYMENT":

            insert_payment(
                session,p,body,plan,event_id
            )

        elif body.kind == "FULFILMENT":

            insert_fulfilment(
                session,p,body,plan,event_id
            )

        elif body.kind == "REVERSAL":

            insert_reversal(
                session,p,body,plan,event_id,audit_id
            )

        elif body.kind == "CREDIT":

            insert_credit(
                session,p,body,plan,event_id,audit_id
            )

        else:

            apply_version(
                session,p,body,plan,event_id
            )

    return payload(result)


@router.get("/ledger/actions/evidence")
def evidence_options(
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
                d.id,
                d.original_filename,
                d.doc_type,
                d.counterparty_id,
                d.project_id,
                d.updated_at

            FROM documents d

            WHERE d.company_id=:company
              AND d.archived_at IS NULL
              AND d.status='APPROVED'

              AND d.doc_type IN (
                  'PAYMENT_CONFIRMATION',
                  'DELIVERY_NOTE',
                  'PO_AMENDMENT',
                  'PO_CANCELLATION',
                  'CREDIT_NOTE',
                  'OTHER'
              )

              AND (
                  :q=''
                  OR strpos(
                      lower(d.original_filename),
                      lower(:q)
                  )>0
              )

            ORDER BY d.updated_at DESC,d.id

            LIMIT 101
            """,
            {
                "company": user.company_id,
                "q": q.strip(),
            },
        )

    return payload({
        "items": result[:100],
        "truncated": len(result)>100,
    })


@router.get("/ledger/actions/credit-lines")
def credit_options(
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
                cl.id,
                cl.line_no,
                cl.description,
                cl.quantity,
                cl.net_amount,
                cl.tax_amount,

                cn.document_id,
                cn.credit_number,
                cn.currency,
                cn.source_invoice_id

            FROM credit_note_lines cl

            JOIN credit_notes cn
                ON cn.company_id=cl.company_id
               AND cn.id=cl.credit_note_id

            JOIN documents d
                ON d.company_id=cn.company_id
               AND d.id=cn.document_id

            WHERE cl.company_id=:company
              AND d.status='APPROVED'
              AND d.archived_at IS NULL

              AND NOT EXISTS (
                  SELECT 1
                  FROM invoice_po_line_allocations a
                  WHERE a.company_id=cl.company_id
                    AND a.credit_note_line_id=cl.id
              )

              AND (
                  :q=''
                  OR strpos(
                      lower(coalesce(cn.credit_number,'')),
                      lower(:q)
                  )>0
              )

            ORDER BY cn.created_at DESC,cn.id,cl.line_no

            LIMIT 101
            """,
            {
                "company": user.company_id,
                "q": q.strip(),
            },
        )

    return payload({
        "items": result[:100],
        "truncated": len(result)>100,
    })


@router.get("/ledger/actions/alerts")
def business_alerts(
    user: CurrentUser,
    response: Response,
):

    require_financial(user)
    private(response)

    with scoped(user) as session:

        over_invoiced = rows(
            session,
            """
            SELECT
                purchase_order_id,
                po_number,
                currency,
                ordered_gross,
                invoiced_gross,
                remaining_gross

            FROM v_order_workspace

            WHERE company_id=:company
              AND remaining_gross<0

            ORDER BY remaining_gross

            LIMIT 100
            """,
            {"company": user.company_id},
        )

        pending = rows(
            session,
            """
            SELECT
                i.id AS invoice_id,
                i.document_id,
                i.invoice_number,
                v.currency,
                v.invoice_gross,
                v.allocated_gross,
                v.credited_gross,
                v.paid_gross,
                v.outstanding_gross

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

              AND (
                  v.outstanding_gross<0
                  OR v.allocated_gross<v.invoice_gross
              )

            ORDER BY i.invoice_date DESC NULLS LAST,i.id

            LIMIT 100
            """,
            {"company": user.company_id},
        )

        exceptions = rows(
            session,
            """
            SELECT
                id,
                code,
                severity,
                document_id,
                purchase_order_id,
                created_at

            FROM exception_cases

            WHERE company_id=:company
              AND status='OPEN'

            ORDER BY created_at DESC,id

            LIMIT 100
            """,
            {"company": user.company_id},
        )

    return payload({
        "over_invoiced": over_invoiced,
        "invoice_review": pending,
        "open_exceptions": exceptions,
        "source": "POSTGRESQL_LEDGER",
        "maximum_per_category": 100,
    })