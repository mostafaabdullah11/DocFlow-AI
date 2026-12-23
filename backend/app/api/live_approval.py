from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.api.workflow import CurrentUser
from app.api.live_business import scoped, private, payload
from app.core.permissions import check_permission

from app.repositories.postgres_workspace_repository import lock_company

from app.services.workflow_integration import (
    active_actor,
    approval_state,
    approve_in_transaction,
    audit_document,
    conflict,
    document_state,
    one,
    reject_document,
    reopen_document,
)


router = APIRouter(tags=["Approval v2 and canonical records"])


class RevisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: AwareDatetime


class ApproveInput(RevisionInput):
    expected_steps: int = Field(ge=0, le=10)
    comment: str | None = Field(default=None, max_length=500)


class RejectInput(RevisionInput):
    reason: str = Field(min_length=10, max_length=500)


class IdentityInput(RevisionInput):
    tax_id: str = Field(
        min_length=3, max_length=50,
        pattern=r"^[A-Za-z0-9-]+$",
    )
    verified: bool
    # Optional verification note.
    note: str = Field(default="", max_length=500)


class CanonicalLine(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    line_no: int = Field(gt=0)
    uom: str = Field(min_length=1, max_length=32)
    item_code: str | None = Field(default=None, max_length=100)
    discount_amount: Decimal = Field(
        ge=0, max_digits=14, decimal_places=2
    )
    tax_amount: Decimal = Field(
        ge=0, max_digits=14, decimal_places=2
    )
    deadline: date | None = None


class CanonicalInput(RevisionInput):
    lines: list[CanonicalLine] = Field(min_length=1, max_length=100)
    verified: bool
    # Optional verification note.
    note: str = Field(default="", max_length=500)


def public_approval(state):
    doc = state["document"]

    return {
        "document_id": doc["id"],
        "status": doc["status"],
        "revision": doc["updated_at"],
        "document_revision": doc["revision"],
        "required_steps": state["required_steps"],
        "completed_steps": len(state["approvals"]),
        "next_step_roles": state["next_step_roles"],
        "can_approve": state["can_approve"],
        "reason": state["reason"],
        "analysis_status": doc["analysis_status"],
        "risk_level": doc["risk_level"],
        "rejection_reason": doc["rejection_reason"],
        "counterparty_id": doc["counterparty_id"],
        "document_type": doc["doc_type"],
        "steps": [
            {
                key: step[key]
                for key in (
                    "step_number", "decision", "decided_role",
                    "actor_name", "comment", "decided_at",
                )
            }
            for step in state["steps"]
        ],
    }


@router.get("/documents/{document_id}/approval")
def approval(document_id: UUID, user: CurrentUser, response: Response):
    check_permission(user.role, "documents:view")
    private(response)

    with scoped(user) as session:
        state = approval_state(
            session, user.company_id, user.id, document_id
        )
        return payload(public_approval(state))


@router.post("/documents/{document_id}/approval/confirm")
def approve(
    document_id: UUID,
    body: ApproveInput,
    user: CurrentUser,
    response: Response,
):
    check_permission(user.role, "documents:approve")
    private(response)

    with scoped(user) as session:
        result = approve_in_transaction(
            session,
            user.company_id,
            user.id,
            document_id,
            body.revision,
            expected_steps=body.expected_steps,
            comment=body.comment,
        )

        return result


@router.post("/documents/{document_id}/reject")
def reject(
    document_id: UUID,
    body: RejectInput,
    user: CurrentUser,
    response: Response,
):
    check_permission(user.role, "documents:reject")
    private(response)

    with scoped(user) as session:
        reject_document(
            session, user.company_id, user.id,
            document_id, body.revision, body.reason,
        )

    return {"status": "REJECTED"}


@router.post("/documents/{document_id}/reopen")
def reopen(
    document_id: UUID,
    body: RevisionInput,
    user: CurrentUser,
    response: Response,
):
    check_permission(user.role, "documents:edit")
    private(response)

    with scoped(user) as session:
        reopen_document(
            session, user.company_id, user.id,
            document_id, body.revision,
        )

    return {"status": "PENDING_REVIEW"}


@router.get("/approvals/queue")
def approval_queue(
    user: CurrentUser,
    response: Response,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=50),
):
    check_permission(user.role, "documents:approve")
    private(response)

    with scoped(user) as session:
        records = session.execute(
            text("""
                SELECT id, original_filename
                FROM documents
                WHERE company_id=:company
                  AND status='REVIEWED'
                  AND archived_at IS NULL
                ORDER BY updated_at DESC,id
                LIMIT :limit OFFSET :offset
            """),
            {
                "company": user.company_id,
                "limit": size + 1,
                "offset": (page - 1) * size,
            },
        ).mappings().all()

        items = []

        for row in records[:size]:
            state = approval_state(
                session, user.company_id, user.id, row["id"]
            )

            if state["can_approve"]:
                items.append({
                    **public_approval(state),
                    "file_name": row["original_filename"],
                })

        return payload({
            "items": items,
            "page": page,
            "size": size,
            "has_more_candidates": len(records) > size,
        })


@router.post("/documents/{document_id}/identity")
def verify_identity(
    document_id: UUID,
    body: IdentityInput,
    user: CurrentUser,
    response: Response,
):
    check_permission(user.role, "flags:resolve")
    private(response)

    if not body.verified:
        raise HTTPException(422, "Human identity verification is required.")

    with scoped(user) as session:
        lock_company(session, user.company_id)

        doc = document_state(session, user.company_id, document_id)
        actor = active_actor(session, user.company_id, user.id)

        if doc["updated_at"] != body.revision:
            conflict("Document changed. Refresh before continuing.")

        if (
            doc["status"] not in {"PENDING_REVIEW", "REVIEWED"}
            or doc["archived_at"] is not None
        ):
            conflict("An editable document is required.")

        name = (doc["supplier_name"] or "").strip()

        if not name:
            conflict("Save the supplier name before identity verification.")

        tax_id = body.tax_id.upper()

        p = {
            "company": user.company_id,
            "document": document_id,
            "tax_id": tax_id,
            "name": name,
            "key": f"tax:{tax_id}",
        }

        existing = session.execute(
            text("""
                SELECT id, display_name, kind
                FROM counterparties
                WHERE company_id=:company
                  AND upper(btrim(tax_id))=:tax_id
                FOR UPDATE
            """),
            p,
        ).mappings().all()

        if len(existing) > 1:
            conflict("Multiple counterparties share this tax identity.")

        if existing:
            record = existing[0]

            if (
                record["display_name"].strip().casefold() != name.casefold()
                or record["kind"] not in {"SUPPLIER", "BOTH"}
            ):
                conflict("Counterparty name or type requires separate review.")

            counterparty = record["id"]

        else:
            counterparty = session.execute(
                text("""
                    INSERT INTO counterparties(
                        company_id,kind,display_name,tax_id,normalized_key
                    )
                    VALUES(:company,'SUPPLIER',:name,:tax_id,:key)
                    RETURNING id
                """),
                p,
            ).scalar_one()

        session.execute(
            text("""
                UPDATE documents
                SET counterparty_id=:counterparty,
                    status='PENDING_REVIEW',
                    reviewed_by=NULL,
                    reviewed_at=NULL,
                    analysis_status='NOT_RUN',
                    updated_at=clock_timestamp()
                WHERE company_id=:company AND id=:document
            """),
            {**p, "counterparty": counterparty},
        )

        audit_document(
            session, doc, actor, "document.identity_verified",
            {"counterparty_id": counterparty, "note": body.note},
        )

        return payload({"counterparty_id": counterparty})


def get_po(session, company, document_id):
    return one(
        session,
        """
        SELECT id,po_number,currency,total_amount
        FROM purchase_orders
        WHERE company_id=:company AND document_id=:document
        FOR UPDATE
        """,
        {"company": company, "document": document_id},
        "Purchase order not found.",
    )


def get_po_lines(session, company, po_id):
    return [
        dict(row)
        for row in session.execute(
            text("""
                SELECT line_no,description,quantity,unit_price,line_total
                FROM po_items
                WHERE company_id=:company AND purchase_order_id=:po
                ORDER BY line_no
            """),
            {"company": company, "po": po_id},
        ).mappings()
    ]


@router.get("/documents/{document_id}/canonical-po")
def canonical_po_status(
    document_id: UUID,
    user: CurrentUser,
    response: Response,
):
    check_permission(user.role, "documents:approve")
    private(response)

    with scoped(user) as session:
        doc = document_state(session, user.company_id, document_id)

        if doc["doc_type"] != "PO":
            raise HTTPException(422, "Purchase order document required.")

        po = get_po(session, user.company_id, document_id)

        version = session.execute(
            text("""
                SELECT id,version_no,status
                FROM po_versions
                WHERE company_id=:company AND purchase_order_id=:po
                ORDER BY version_no DESC LIMIT 1
            """),
            {"company": user.company_id, "po": po["id"]},
        ).mappings().one_or_none()

        return payload({
            "purchase_order_id": po["id"],
            "currency": po["currency"],
            "total_amount": po["total_amount"],
            "lines": get_po_lines(session, user.company_id, po["id"]),
            "version": dict(version) if version else None,
            "can_create": (
                doc["status"] == "APPROVED"
                and doc["archived_at"] is None
                and doc["counterparty_id"] is not None
                and version is None
            ),
        })


@router.post("/documents/{document_id}/canonical-po")
def create_canonical_po(
    document_id: UUID,
    body: CanonicalInput,
    user: CurrentUser,
    response: Response,
):
    check_permission(user.role, "documents:approve")
    private(response)

    if not body.verified:
        raise HTTPException(422, "Source verification is required.")

    with scoped(user) as session:
        company = user.company_id
        lock_company(session, company)

        doc = document_state(session, company, document_id)
        actor = active_actor(session, company, user.id)

        if doc["updated_at"] != body.revision:
            conflict("Document changed. Refresh before continuing.")

        if (
            doc["doc_type"] != "PO"
            or doc["status"] != "APPROVED"
            or doc["archived_at"] is not None
            or doc["counterparty_id"] is None
        ):
            conflict("Approved PO with verified identity required.")

        po = get_po(session, company, document_id)

        p = {"company": company, "po": po["id"]}

        exists = session.execute(
            text("""
                SELECT EXISTS(
                    SELECT 1 FROM po_versions
                    WHERE company_id=:company AND purchase_order_id=:po
                )
            """),
            p,
        ).scalar_one()

        if exists:
            conflict("A canonical version already exists.")

        if not po["currency"] or po["total_amount"] is None:
            conflict("Purchase order financial data is incomplete.")

        saved = get_po_lines(session, company, po["id"])
        verified = {line.line_no: line for line in body.lines}

        if (
            len(verified) != len(body.lines)
            or set(verified) != {line["line_no"] for line in saved}
        ):
            conflict("Every saved PO line must be verified exactly once.")

        gross_total = Decimal("0")

        for line in saved:
            details = verified[line["line_no"]]

            if (
                not line["description"]
                or line["quantity"] is None
                or line["unit_price"] is None
                or line["line_total"] is None
            ):
                conflict("Stored line data is incomplete.")

            net = line["quantity"] * line["unit_price"]

            if details.discount_amount > net:
                conflict("Line discount exceeds its net amount.")

            gross = (
                net - details.discount_amount + details.tax_amount
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            if gross != line["line_total"]:
                conflict(
                    f"Line {line['line_no']} does not reconcile."
                )

            gross_total += gross

        if gross_total != po["total_amount"]:
            conflict("Line gross amounts do not match the PO total.")

        version = session.execute(
            text("""
                INSERT INTO po_versions(
                    company_id,purchase_order_id,version_no,
                    source_document_id,status,is_effective,
                    effective_at,currency,change_reason,created_by
                )
                VALUES(
                    :company,:po,1,:document,'EFFECTIVE',TRUE,
                    clock_timestamp(),:currency,:note,:actor
                )
                RETURNING id
            """),
            {
                **p,
                "document": document_id,
                "currency": po["currency"],
                "note": body.note or None,
                "actor": user.id,
            },
        ).scalar_one()

        for line in saved:
            details = verified[line["line_no"]]

            session.execute(
                text("""
                    INSERT INTO po_version_lines(
                        company_id,po_version_id,line_no,item_code,
                        description,uom,quantity,unit_price,
                        discount_amount,tax_amount,deadline
                    )
                    VALUES(
                        :company,:version,:line_no,:item_code,
                        :description,:uom,:quantity,:unit_price,
                        :discount,:tax,:deadline
                    )
                """),
                {
                    **p,
                    "version": version,
                    "line_no": line["line_no"],
                    "item_code": details.item_code,
                    "description": line["description"],
                    "uom": details.uom,
                    "quantity": line["quantity"],
                    "unit_price": line["unit_price"],
                    "discount": details.discount_amount,
                    "tax": details.tax_amount,
                    "deadline": details.deadline,
                },
            )

        audit_document(
            session, doc, actor, "purchase_order.version_created",
            {
                "version_id": version,
                "purchase_order_id": po["id"],
                "gross_total": gross_total,
                "note": body.note or None,
            },
        )

    return payload({
        "po_version_id": version,
        "version_no": 1,
        "status": "EFFECTIVE",
    })