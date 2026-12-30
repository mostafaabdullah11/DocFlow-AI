"""Persistent approval policy and automatic intelligence integration."""

import hashlib
import json
import logging

from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import text

from app.repositories.processing_jobs_repository import tenant

from app.repositories.postgres_workspace_repository import (
    document_row,
    full_document,
    lock_company,
    refresh_document_checks,
)

from app.services.approval_policy import ApprovalPolicy, decide
from app.core.release_support import record_audit


logger = logging.getLogger("docflow.workflow.integration")


def one(session, sql, params, message):
    result = session.execute(
        text(sql), params
    ).mappings().one_or_none()

    if result is None:
        raise HTTPException(404, message)

    return dict(result)


def conflict(message):
    raise HTTPException(409, message)


# Approval blockers caused by the document rather than by the acting user.
DOCUMENT_STATE_REASONS = frozenset({
    "DOCUMENT_ARCHIVED",
    "DOCUMENT_NOT_REVIEWED",
    "ANALYSIS_REQUIRED",
    "APPROVAL_HISTORY_STALE",
    "APPROVAL_COMPLETE",
    "PRECONDITIONS_FAILED",
})


def document_state(session, company, document_id):
    return one(
        session,
        """
        SELECT d.id, d.company_id, d.doc_type,
               d.status, d.uploaded_by, d.reviewed_by,
               d.updated_at, d.revision, d.archived_at,
               d.analysis_status, d.risk_level, d.risk_score,
               d.counterparty_id, d.project_id,
               d.rejection_reason,
               COALESCE(i.currency,p.currency) AS currency,
               COALESCE(i.total_amount,p.total_amount) AS amount,
               i.subtotal, i.tax_amount, i.discount_amount,
               COALESCE(i.supplier_name,p.supplier_name) AS supplier_name
        FROM documents d
        LEFT JOIN invoices i
          ON i.company_id=d.company_id AND i.document_id=d.id
        LEFT JOIN purchase_orders p
          ON p.company_id=d.company_id AND p.document_id=d.id
        WHERE d.company_id=:company AND d.id=:document
        FOR UPDATE OF d
        """,
        {"company": company, "document": document_id},
        "Document not found.",
    )


def active_actor(session, company, actor):
    row = one(
        session,
        """
        SELECT id, role, approval_limit, is_active
        FROM users
        WHERE company_id=:company AND id=:actor
        """,
        {"company": company, "actor": actor},
        "Account not found.",
    )

    if not row["is_active"]:
        raise HTTPException(403, "Inactive account.")

    return SimpleNamespace(**row)


def company_policy(session, company):
    settings = one(
        session,
        """
        SELECT default_currency,
               dual_approval_threshold,
               enforce_separation_of_duties
        FROM company_settings
        WHERE company_id=:company
        """,
        {"company": company},
        "Company settings not found.",
    )

    policy = ApprovalPolicy(
        default_currency=settings["default_currency"],
        dual_threshold=settings["dual_approval_threshold"],
        separation_of_duties=settings["enforce_separation_of_duties"],
    )

    digest = hashlib.sha256(
        json.dumps(
            settings,
            sort_keys=True,
            default=str,
        ).encode("utf-8")
    ).hexdigest()

    return policy, digest


def approval_steps(session, doc):
    return [
        dict(row)
        for row in session.execute(
            text("""
                SELECT s.id, s.step_number, s.decision,
                       s.decided_by, s.decided_role,
                       s.comment, s.decided_at,
                       s.policy_digest,
                       u.full_name AS actor_name,
                       u.role AS current_role,
                       u.is_active,
                       u.approval_limit
                FROM approval_steps s
                JOIN users u
                  ON u.company_id=s.company_id
                 AND u.id=s.decided_by
                WHERE s.company_id=:company
                  AND s.document_id=:document
                  AND s.document_revision=:revision
                ORDER BY s.step_number
            """),
            {
                "company": doc["company_id"],
                "document": doc["id"],
                "revision": doc["revision"],
            },
        ).mappings()
    ]


def normalized_risk(doc):
    risk = doc["risk_level"]

    return "HIGH" if risk == "CRITICAL" else risk


def policy_decision(policy, actor, doc, approvals):
    return decide(
        policy,
        actor,
        doc["amount"],
        doc["currency"],
        normalized_risk(doc),
        doc["uploaded_by"],
        doc["reviewed_by"],
        approvals,
    )


def approval_state(session, company, actor_id, document_id):
    doc = document_state(session, company, document_id)
    actor = active_actor(session, company, actor_id)
    policy, digest = company_policy(session, company)
    history = approval_steps(session, doc)

    approvals = []
    history_invalid = False

    for step in history:
        if step["decision"] != "APPROVE":
            continue

        previous_actor = SimpleNamespace(
            id=step["decided_by"],
            role=step["current_role"],
            approval_limit=step["approval_limit"],
        )

        _, _, previous_reason = policy_decision(
            policy, previous_actor, doc, approvals
        )

        if (
            not step["is_active"]
            or step["current_role"] != step["decided_role"]
            or step["policy_digest"] != digest
            or previous_reason is not None
        ):
            history_invalid = True

        approvals.append(step["decided_by"])

    required, roles, reason = policy_decision(
        policy, actor, doc, approvals
    )

    if doc["archived_at"] is not None:
        reason = "DOCUMENT_ARCHIVED"
    elif doc["status"] == "APPROVED":
        reason = "APPROVAL_COMPLETE"
    elif doc["status"] != "REVIEWED":
        reason = "DOCUMENT_NOT_REVIEWED"
    elif doc["analysis_status"] != "READY":
        reason = "ANALYSIS_REQUIRED"
    elif doc["doc_type"] == "INVOICE" and not doc["risk_level"]:
        reason = "ANALYSIS_REQUIRED"
    elif history_invalid:
        reason = "APPROVAL_HISTORY_STALE"

    return {
        "document": doc,
        "actor": actor,
        "policy": policy,
        "policy_digest": digest,
        "steps": history,
        "approvals": approvals,
        "required_steps": required,
        "next_step_roles": roles,
        "reason": reason,
        "can_approve": reason is None,
    }


def audit_document(
    session,
    doc,
    actor,
    action,
    details,
):

    record_audit(
        session=session,
        company=doc["company_id"],
        actor=actor.id,
        actor_role=actor.role,
        action=action,
        entity="document",
        entity_id=doc["id"],
        details=details,
    )


def notify_approval(session, doc, code, title, message):
    company = doc["company_id"]

    recipients = session.execute(
        text("""
            SELECT id, role, approval_limit
            FROM users
            WHERE company_id=:company AND is_active
        """),
        {"company": company},
    ).mappings().all()

    policy, _ = company_policy(session, company)

    approvals = [
        item["decided_by"]
        for item in approval_steps(session, doc)
        if item["decision"] == "APPROVE"
    ]

    for recipient in recipients:
        if code in {"N5", "N6"}:
            eligible = recipient["id"] in {
                doc["uploaded_by"], doc["reviewed_by"]
            }
        else:
            _, _, reason = policy_decision(
                policy, SimpleNamespace(**recipient),
                doc, approvals,
            )

            eligible = reason is None

            if code == "N4":
                eligible = eligible and recipient["role"] in {
                    "ADMIN", "OWNER"
                }

        if not eligible:
            continue

        session.execute(
            text("""
                INSERT INTO notifications(
                    company_id,user_id,event_code,
                    title,body,entity_type,entity_id
                )
                SELECT :company,:user,:code,:title,:body,
                       'document',:document
                WHERE COALESCE((
                    SELECT in_app_enabled
                    FROM user_notification_preferences
                    WHERE company_id=:company
                      AND user_id=:user
                      AND event_code=:code
                ),TRUE)
            """),
            {
                "company": company,
                "user": recipient["id"],
                "code": code,
                "title": title,
                "body": message,
                "document": doc["id"],
            },
        )


def run_automatic_analysis(session, company, document_id, actor_id=None):
    from app.services.live_intelligence import analyze_document

    doc = document_state(session, company, document_id)

    if (
        doc["status"] not in {"PENDING_REVIEW", "REVIEWED"}
        or doc["archived_at"] is not None
        or doc["doc_type"] not in {"INVOICE", "PO"}
    ):
        return False

    try:
        with session.begin_nested():
            analyze_document(
                session,
                company,
                document_id,
                actor_id or doc["uploaded_by"],
            )

            session.execute(
                text("""
                    UPDATE documents SET analysis_status='READY'
                    WHERE company_id=:company AND id=:document
                """),
                {"company": company, "document": document_id},
            )

        return True

    except Exception as exc:
        logger.warning(
            "Automatic analysis failed: %s",
            type(exc).__name__,
        )

        session.execute(
            text("""
                UPDATE documents SET analysis_status='FAILED',
                    updated_at=clock_timestamp()
                WHERE company_id=:company AND id=:document
            """),
            {"company": company, "document": document_id},
        )

        return False


def require_approval_checks(session, doc):
    from app.repositories.postgres_workflow_repository import (
        current_raw,
        required_fields_missing,
        matching_rows,
        match_is_stale,
    )

    company = doc["company_id"]
    document_id = doc["id"]
    raw = current_raw(session, company, document_id)

    if raw.get("is_mock") and not raw.get("manual_edit"):
        conflict("Mock extraction must be verified manually.")

    document = full_document(
        session, document_row(session, company, document_id)
    )

    if required_fields_missing(document):
        conflict("Required document fields are missing.")

    issues, duplicates = refresh_document_checks(
        session, company, document_id
    )

    if any(
        issue.severity == "ERROR" and not issue.acknowledged
        for issue in issues
    ):
        conflict("Unacknowledged validation errors prevent approval.")

    if any(flag.resolution != "DISMISSED" for flag in duplicates):
        conflict("Resolve duplicate flags before approval.")

    if doc["doc_type"] == "INVOICE":
        for match in matching_rows(session, company, document_id):
            if match_is_stale(session, company, document, match):
                conflict("A saved PO comparison is outdated.")

    latest = document_state(session, company, document_id)

    if latest["revision"] != doc["revision"]:
        conflict("Validation findings changed. Review the document again.")


def record_step(session, state, decision, comment=None):
    doc = state["document"]
    actor = state["actor"]

    step_number = len(state["steps"]) + 1

    session.execute(
        text("""
            INSERT INTO approval_steps(
                company_id,document_id,step_number,
                decision,decided_by,decided_role,
                document_revision,comment,policy_digest
            )
            VALUES(
                :company,:document,:step,
                :decision,:actor,:role,
                :revision,:comment,:digest
            )
        """),
        {
            "company": doc["company_id"],
            "document": doc["id"],
            "step": step_number,
            "decision": decision,
            "actor": actor.id,
            "role": actor.role,
            "revision": doc["revision"],
            "comment": comment,
            "digest": state["policy_digest"],
        },
    )


def approve_in_transaction(
    session, company, actor_id, document_id,
    revision, expected_steps=None, comment=None,
):
    lock_company(session, company)

    state = approval_state(
        session, company, actor_id, document_id
    )

    doc = state["document"]

    if doc["updated_at"] != revision:
        conflict("Document changed. Refresh before continuing.")

    if (
        expected_steps is not None
        and expected_steps != len(state["approvals"])
    ):
        conflict("Approval progress changed. Refresh before continuing.")

    if not state["can_approve"]:
        # The document's state blocks approval (409, the client reloads);
        # otherwise the acting user is not allowed to approve it (403).
        raise HTTPException(
            409 if state["reason"] in DOCUMENT_STATE_REASONS else 403,
            state["reason"],
        )

    require_approval_checks(session, doc)

    record_step(session, state, "APPROVE", comment)

    completed = len(state["approvals"]) + 1
    final = completed >= state["required_steps"]

    if final:
        session.execute(
            text("""
                UPDATE documents
                SET status='APPROVED',
                    approved_by=:actor,
                    approved_at=clock_timestamp(),
                    updated_at=clock_timestamp()
                WHERE company_id=:company AND id=:document
            """),
            {
                "company": company,
                "actor": actor_id,
                "document": document_id,
            },
        )

    audit_document(
        session, doc, state["actor"], "document.approve",
        {
            "revision": doc["revision"],
            "step": completed,
            "required_steps": state["required_steps"],
            "final": final,
        },
    )

    notify_approval(
        session,
        doc,
        "N5" if final else "N4",
        "Document approved" if final else "Final approval required",
        "Document approval has completed."
        if final else "A different eligible approver is required.",
    )

    return full_document(
        session, document_row(session, company, document_id)
    )


def approve_document(factory, company, actor, document_id, revision):
    with factory.begin() as session:
        session.execute(text("SET LOCAL ROLE docflow_app"))
        tenant(session, company)

        return approve_in_transaction(
            session, company, actor, document_id, revision
        )


def reject_document(session, company, actor, document_id, revision, reason):
    lock_company(session, company)

    state = approval_state(session, company, actor, document_id)
    doc = state["document"]

    if doc["updated_at"] != revision:
        conflict("Document changed. Refresh before continuing.")

    if doc["status"] != "REVIEWED" or doc["archived_at"] is not None:
        conflict("Only active reviewed documents can be rejected.")

    _, _, policy_reason = policy_decision(
        state["policy"], state["actor"], doc, state["approvals"]
    )

    if policy_reason is not None:
        raise HTTPException(403, policy_reason)

    record_step(session, state, "REJECT", reason)

    session.execute(
        text("""
            UPDATE documents
            SET status='REJECTED',
                rejected_by=:actor,
                rejected_at=clock_timestamp(),
                rejection_reason=:reason,
                updated_at=clock_timestamp()
            WHERE company_id=:company AND id=:document
        """),
        {
            "company": company,
            "actor": actor,
            "document": document_id,
            "reason": reason,
        },
    )

    audit_document(
        session, doc, state["actor"], "document.reject",
        {"revision": doc["revision"]},
    )

    notify_approval(
        session, doc, "N6", "Document rejected",
        "Review the rejection reason and correct the document.",
    )


def reopen_document(session, company, actor_id, document_id, revision):
    lock_company(session, company)

    doc = document_state(session, company, document_id)
    actor = active_actor(session, company, actor_id)

    if (
        actor.role not in {"OWNER", "ADMIN", "MANAGER"}
        and actor.id != doc["uploaded_by"]
    ):
        raise HTTPException(403, "Reopen permission denied.")

    if doc["updated_at"] != revision:
        conflict("Document changed. Refresh before continuing.")

    if (
        doc["status"] not in {"REJECTED", "REVIEWED"}
        or doc["archived_at"] is not None
    ):
        conflict("This document cannot be reopened.")

    session.execute(
        text("""
            UPDATE documents
            SET status='PENDING_REVIEW',
                reviewed_by=NULL,
                reviewed_at=NULL,
                rejected_by=NULL,
                rejected_at=NULL,
                rejection_reason=NULL,
                analysis_status='NOT_RUN',
                updated_at=clock_timestamp()
            WHERE company_id=:company AND id=:document
        """),
        {"company": company, "document": document_id},
    )

    audit_document(
        session, doc, actor, "document.reopen",
        {"previous_revision": doc["revision"]},
    )

    run_automatic_analysis(session, company, document_id, actor_id)