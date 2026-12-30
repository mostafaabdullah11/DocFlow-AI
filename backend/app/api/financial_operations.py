"""Authenticated development-memory operations. No live financial posting."""

from dataclasses import asdict, dataclass, field, replace
from decimal import Decimal
from hashlib import sha256
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Response
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field

from app.api.auth import AuthServiceDep
from app.api.workspace import CurrentUser
from app.core.config import get_settings
from app.schemas.auth import UserRole
from app.services.duplicate_service import document_number
from app.services.financial_ledger import (
    Ledger,
    fail,
    sample_ledger,
    positive,
)
from app.services.validation_service import get_extracted_data
from app.services.workspace_service import workspace, now
from app.services.approval_policy import ApprovalPolicy, decide, role_of
from app.services.notification_service import emit


def encode(value):
    return jsonable_encoder(
        value,
        custom_encoder={Decimal: str},
    )


def memory_only():
    settings = get_settings()

    if (
        not (settings.is_development or settings.is_testing)
        or settings.AUTH_STORAGE != "memory"
    ):
        fail(
            "NOT_AVAILABLE",
            "Financial operations require the new persistent "
            "schema; local development only.",
            503,
        )


router = APIRouter(
    prefix="/operations",
    tags=["Financial operations"],
    dependencies=[Depends(memory_only)],
)


@dataclass
class DocumentActivity:
    version: int = 0
    archived: bool = False
    rejected: bool = False
    reviewer: UUID | None = None
    review_hash: str = ""

    approvals: list[UUID] = field(default_factory=list)
    approval_context: str = ""
    comments: list[dict] = field(default_factory=list)
    timeline: list[dict] = field(default_factory=list)


@dataclass
class CompanyOperations:
    documents: dict[UUID, DocumentActivity] = field(
        default_factory=dict
    )
    notifications: list[dict] = field(default_factory=list)
    ledger: Ledger | None = None
    policy: ApprovalPolicy = field(default_factory=ApprovalPolicy)
    notification_preferences: dict[UUID, set[str]] = field(default_factory=dict)
    notification_keys: set[tuple] = field(default_factory=set)


companies: dict[UUID, CompanyOperations] = {}


def company(user):
    return companies.setdefault(
        user.company_id,
        CompanyOperations(),
    )


def admin(user):
    if user.role not in (UserRole.OWNER, UserRole.ADMIN):
        fail(
            "PERMISSION_DENIED",
            "Administrator access is required.",
            403,
        )


def activity(user, document_id):
    # Caller holds the existing workspace lock,
    # shared with uploads and validation checks.

    entry = workspace._entry(
        user.company_id,
        document_id,
    )

    meta = company(user).documents.setdefault(
        document_id,
        DocumentActivity(),
    )

    return entry, meta


def document_hash(document):
    value = (
        document.extraction.model_dump_json()
        if document.extraction
        else ""
    )

    return sha256(value.encode()).hexdigest()


def review_fingerprint(document, issues, duplicates):
    """Bind approval to extraction and the exact review evidence."""

    evidence = (
        document_hash(document),
        sorted((str(i.id), i.acknowledged) for i in issues),
        sorted((str(d.id), d.resolution) for d in duplicates),
    )

    return sha256(repr(evidence).encode()).hexdigest()


def describe(user, document, meta):
    issues, duplicates = workspace.checks(
        user.company_id,
        document.document_id,
    )

    data = get_extracted_data(document)

    amount = getattr(data, "total_amount", None)
    currency = getattr(data, "currency", None)

    fingerprint = review_fingerprint(
        document,
        issues,
        duplicates,
    )

    errors = [
        issue
        for issue in issues
        if issue.severity == "ERROR"
        and not issue.acknowledged
    ]

    unresolved = [
        item
        for item in duplicates
        if item.resolution != "DISMISSED"
    ]

    blocked = (
        data is None
        or amount is None
        or not amount.is_finite()
        or amount < 0
        or not currency
        or not getattr(data, "supplier_name", None)
        or not document_number(document)
        or not getattr(data, "line_items", [])
        or not (
            getattr(data, "invoice_date", None)
            or getattr(data, "order_date", None)
        )
        or getattr(
            getattr(document.extraction, "outcome", None),
            "value",
            None,
        ) not in ("SUCCESS", "PARTIAL")
        or bool(errors or unresolved)
    )

    policy = company(user).policy
    risk_level = "NOT_EVALUATED"
    risk_blocked = False
    risk_evidence = ""

    if document.document_type == "INVOICE" and document.status == "REVIEWED" and not blocked:
        from app.api.order_intelligence import report
        from app.core.exceptions import AppException

        try:
            risk = report(user, document.document_id)
        except AppException as exc:
            if exc.code not in {"INVALID_EVIDENCE", "INVALID_DOCUMENT", "ANALYSIS_LIMIT", "AI_UNAVAILABLE"}:
                raise
            risk_blocked = True
            risk_evidence = exc.code
        else:
            risk_level = risk["risk_level"]
            risk_evidence = risk["revision"]
            risk_blocked = any(signal["severity"] == "HIGH" and not signal["resolved"] for signal in risk["signals"])

    context = sha256(repr((policy, fingerprint, risk_evidence)).encode()).hexdigest()

    context_changed = bool(
        meta.approvals
        and meta.approval_context
        and meta.approval_context != context
    )

    approvals = (
        meta.approvals if meta.review_hash == fingerprint and not blocked
        and document.status in ("REVIEWED", "APPROVED")
        and (document.status == "APPROVED" or not context_changed) else []
    )

    revision = sha256(
        repr((document.updated_at.isoformat(), context, meta.version)).encode()
    ).hexdigest()

    steps, roles, reason = decide(
        policy, user, amount, currency, risk_level,
        document.uploaded_by, meta.reviewer, approvals
    )

    can_reject = (
        document.status == "REVIEWED"
        and not meta.archived
        and not meta.rejected
        and reason is None
    )

    can_review = (
        document.status in ("PENDING_REVIEW", "REVIEW_REQUIRED", "PROCESSED", "REVIEWED")
        and not (meta.archived or meta.rejected or blocked)
        and not (
            document.status == "REVIEWED"
            and meta.review_hash == fingerprint
            and not context_changed
        )
    )

    if meta.archived or meta.rejected or document.status != "REVIEWED":
        reason = "NOT_REVIEWED"
    elif blocked or meta.review_hash != fingerprint or meta.reviewer is None or context_changed:
        reason = "PRECONDITIONS_FAILED"
    elif risk_blocked:
        reason = "RISK_REVIEW_REQUIRED"

    return {
        "id": document.document_id,
        "name": document.file_name,
        "number": document_number(document),
        "supplier": getattr(data, "supplier_name", None),
        "amount": amount,
        "currency": currency,
        "status": (
            "REJECTED"
            if meta.rejected
            and document.status == "PENDING_REVIEW"
            else document.status
        ),
        "archived": meta.archived,
        "revision": revision,
        "can_review": can_review,
        "can_approve": reason is None,
        "can_reject": can_reject,
        "denial": reason,
        "required_steps": steps,
        "next_step_roles": roles,
        "risk_level": risk_level,
        "approval_context": context,
        "completed_steps": len(approvals),
        "validation_errors": len(errors),
        "low_confidence": sum(
            issue.rule_code == "R6"
            and not issue.acknowledged
            for issue in issues
        ),
        "duplicates": [
            item.model_dump(mode="json")
            for item in duplicates
        ],
        "comments": [c for c in meta.comments if not c.get("deleted_at")],
        "timeline": list(meta.timeline),
    }


def record(meta, user, action, reason):
    meta.version += 1

    meta.timeline.append({
        "id": str(uuid4()),
        "actor": user.full_name,
        "actor_id": str(user.id),
        "action": action,
        "reason": reason,
        "at": now(),
    })


def notify(state, recipients, document_id, code, title):
    version = state.documents[document_id].version
    emit(state, recipients, document_id, code, title, f"workflow:{version}")


def eligible_admins(service, user, document, meta):
    offset = 0
    recipients = []

    while True:
        rows, total = service.repository.list_users_by_company(
            user.company_id,
            offset,
            100,
        )

        for member in rows:
            if (
                member.is_active
                and role_of(member) in ("ADMIN", "OWNER", "MANAGER")
                and describe(
                    member,
                    document,
                    meta,
                )["can_approve"]
            ):
                recipients.append(member.id)

        offset += len(rows)

        if not rows or offset >= total:
            return recipients


class Action(BaseModel):
    action: Literal[
        "review",
        "approve",
        "reject",
        "reopen",
        "archive",
        "restore",
        "comment",
    ]

    revision: str = Field(
        min_length=64,
        max_length=64,
    )

    reason: str = Field(
        default="",
        max_length=1000,
    )


class Allocation(BaseModel):
    key: UUID
    decision_id: UUID | None = None
    invoice: str = Field(max_length=80)
    order: str = Field(max_length=80)
    quantity: Decimal
    gross: Decimal

    reason: str = Field(
        min_length=3,
        max_length=500,
    )

    target: str | None = Field(
        default=None,
        max_length=80,
    )


class Reversal(BaseModel):
    key: UUID
    target: str = Field(max_length=80)
    reason: str = Field(
        min_length=3,
        max_length=500,
    )


class Question(BaseModel):
    question: str = Field(
        min_length=1,
        max_length=500,
    )


@router.get("")
def overview(
    user: CurrentUser,
    response: Response,
):
    response.headers["Cache-Control"] = "private, no-store"

    with workspace.lock:
        state = company(user)

        documents = [
            describe(
                user,
                entry.document,
                state.documents.setdefault(
                    entry.document.document_id,
                    DocumentActivity(),
                ),
            )
            for entry in workspace._company(user.company_id)
        ]

        notes = [
            {
                key: value
                for key, value in note.items()
                if key != "recipient"
            }
            for note in state.notifications
            if note["recipient"] == user.id
        ]

        return encode({
            "mode": "MEMORY",
            "documents": documents,
            "notifications": notes,
            "financial": (
                state.ledger.snapshot()
                if state.ledger is not None
                and user.role in (UserRole.OWNER, UserRole.ADMIN)
                else None
            ),
        })


@router.post("/documents/{document_id}/actions")
def document_action(
    document_id: UUID,
    body: Action,
    user: CurrentUser,
    service: AuthServiceDep,
):
    with workspace.lock:
        entry, meta = activity(user, document_id)

        document = entry.document
        view = describe(user, document, meta)

        if view["revision"] != body.revision:
            fail(
                "CONFLICT",
                "Document changed. Refresh before retrying.",
            )

        state = company(user)
        reason = body.reason.strip()
        action = body.action
        new_status = None

        if action == "comment":
            if not reason:
                fail(
                    "COMMENT_REQUIRED",
                    "Enter a comment.",
                    422,
                )

            if meta.archived:
                fail(
                    "ARCHIVED",
                    "Restore the document before adding comments.",
                )

            if len(meta.comments) >= 100:
                fail(
                    "COMMENT_LIMIT",
                    "Local comment limit reached.",
                )

            meta.comments.append({
                "id": str(uuid4()),
                "author": user.full_name,
                "author_id": str(user.id),
                "body": reason,
                "at": now(),
            })

        elif action == "review":
            if not view["can_review"]:
                fail(
                    "REVIEW_BLOCKED",
                    "Resolve document issues before marking it reviewed.",
                )

            issues, duplicates = workspace.checks(
                user.company_id,
                document_id,
            )

            candidate = replace(
                meta,
                reviewer=user.id,
                review_hash=review_fingerprint(
                    document,
                    issues,
                    duplicates,
                ),
                approvals=[],
                approval_context="",
            )

            reviewed = document.model_copy(
                update={"status": "REVIEWED"}
            )

            recipients = eligible_admins(
                service,
                user,
                reviewed,
                candidate,
            )

            meta.reviewer = candidate.reviewer
            meta.review_hash = candidate.review_hash
            meta.approvals.clear()
            meta.approval_context = ""

            new_status = "REVIEWED"

        elif action in ("approve", "reject"):

            if action == "approve" and document.status == "APPROVED":
                fail(
                    "APPROVAL_COMPLETE",
                    "Document has already been approved.",
                    409,
                )

            if not view["can_approve" if action == "approve" else "can_reject"]:
                fail(
                    view["denial"] or "PERMISSION_DENIED",
                    "Approval policy does not permit this action.",
                    403,
                )

            if action == "reject":
                if len(reason) < 10:
                    fail(
                        "REASON_REQUIRED",
                        "Enter a rejection reason of at least 10 characters.",
                        422,
                    )

                meta.rejected = True
                meta.approvals.clear()
                new_status = "PENDING_REVIEW"

                notify(
                    state,
                    [
                        document.uploaded_by,
                        meta.reviewer,
                    ],
                    document_id,
                    "N6",
                    "Document rejected: " + reason,
                )

            else:
                candidate = replace(
                    meta,
                    approvals=[*meta.approvals, user.id],
                )

                final_step = (
                    len(candidate.approvals)
                    == view["required_steps"]
                )

                recipients = (
                    []
                    if final_step
                    else eligible_admins(
                        service,
                        user,
                        document,
                        candidate,
                    )
                )

                meta.approvals = candidate.approvals
                meta.approval_context = view["approval_context"]

                if final_step:
                    new_status = "APPROVED"

                    notify(
                        state,
                        [
                            document.uploaded_by,
                            meta.reviewer,
                        ],
                        document_id,
                        "N5",
                        "Document approved",
                    )

                else:
                    notify(
                        state,
                        recipients,
                        document_id,
                        "N4",
                        "Final approval required",
                    )

        elif action == "reopen":
            admin(user)

            if (
                not meta.rejected
                or meta.archived
                or document.status != "PENDING_REVIEW"
            ):
                fail(
                    "REOPEN_BLOCKED",
                    "Only a rejected, non-archived document "
                    "may be reopened.",
                )

            meta.rejected = False
            meta.reviewer = None
            meta.review_hash = ""
            meta.approvals.clear()

        else:
            admin(user)

            if document.status in (
                "APPROVED",
                "UPLOADED",
                "PROCESSING",
            ):
                fail(
                    "ARCHIVE_BLOCKED",
                    "This document cannot be archived or restored.",
                )

            if meta.archived == (action == "archive"):
                fail(
                    "CONFLICT",
                    "Document already has this archive state.",
                )

            meta.archived = action == "archive"

        if new_status:
            entry.document = document.model_copy(
                update={
                    "status": new_status,
                    "updated_at": now(),
                }
            )

        record(meta, user, action, reason)

        if action == "review":
            notify(
                state,
                recipients,
                document_id,
                "N3",
                "Document ready for approval",
            )

        return encode(
            describe(
                user,
                entry.document,
                meta,
            )
        )


@router.post("/notifications/{notification_id}/read")
def mark_read(
    notification_id: UUID,
    user: CurrentUser,
):
    with workspace.lock:
        for note in company(user).notifications:
            if (
                note["id"] == notification_id
                and note["recipient"] == user.id
            ):
                note["read"] = True
                return {"updated": 1}

        fail(
            "NOT_FOUND",
            "Notification not found.",
            404,
        )


@router.post("/notifications/read-all")
def mark_all(user: CurrentUser):
    with workspace.lock:
        count = 0

        for note in company(user).notifications:
            if (
                note["recipient"] == user.id
                and not note["read"]
            ):
                note["read"] = True
                count += 1

        return {"updated": count}


@router.post("/financial/fixtures")
def seed(user: CurrentUser):
    admin(user)

    with workspace.lock:
        state = company(user)

        if state.ledger is None:
            state.ledger = sample_ledger()

        return encode({
            "mode": "SYNTHETIC",
            **state.ledger.snapshot(),
        })


def ledger_for(user):
    admin(user)

    ledger = company(user).ledger

    if ledger is None:
        fail(
            "FIXTURES_REQUIRED",
            "Load the synthetic financial scenario first.",
        )

    return ledger


@router.post("/financial/allocations")
def allocate(
    body: Allocation,
    user: CurrentUser,
):
    with workspace.lock:
        reason = body.reason.strip()

        if len(reason) < 3:
            fail(
                "REASON_REQUIRED",
                "Enter a reason.",
                422,
            )

        return encode(
            asdict(
                ledger_for(user).post(
                    str(user.id),
                    str(body.key),
                    body.invoice,
                    body.order,
                    body.quantity,
                    body.gross,
                    reason,
                    body.target,
                    str(body.decision_id) if body.decision_id else None,
                )
            )
        )


@router.post("/financial/reversals")
def reverse(
    body: Reversal,
    user: CurrentUser,
):
    with workspace.lock:
        reason = body.reason.strip()

        if len(reason) < 3:
            fail(
                "REASON_REQUIRED",
                "Enter a reason.",
                422,
            )

        return encode(
            asdict(
                ledger_for(user).reverse(
                    str(user.id),
                    str(body.key),
                    body.target,
                    reason,
                )
            )
        )


@router.get("/financial/orders/{order_id}/impact")
def impact(
    order_id: str,
    total: Decimal,
    user: CurrentUser,
):
    positive(total)

    with workspace.lock:
        order = ledger_for(user).balance(order_id)
        remaining = total - order["invoiced"]

        return encode({
            "proposed_total": total,
            "remaining": remaining,
            "requires_review": remaining < 0,
            "provenance": order["provenance"],
            "applied": False,
        })


@router.post("/financial/copilot")
def copilot(
    body: Question,
    user: CurrentUser,
):
    with workspace.lock:
        ledger = ledger_for(user)

        question = (
            body.question
            .strip()
            .lower()
            .rstrip("?؟")
        )

        intents = {
            "remaining to invoice": "remaining",
            "المتبقي للفوترة": "remaining",
            "total invoiced": "invoiced",
            "إجمالي الفواتير": "invoiced",
            "total purchase orders": "total",
            "إجمالي أوامر الشراء": "total",
        }

        intent = intents.get(question)

        if intent is None:
            return {
                "intent": "UNSUPPORTED",
                "answer": "Try one of the supported questions.",
                "data": [],
                "citations": [],
            }

        snapshot = ledger.snapshot()

        return encode({
            "intent": intent,
            "answer": (
                "Synthetic ledger balances, "
                "grouped by currency."
            ),
            "data": [
                {
                    "currency": currency,
                    "amount": row[intent],
                }
                for currency, row
                in snapshot["analytics"].items()
            ],
            "citations": [
                event.key
                for event in ledger.events.values()
            ],
        })