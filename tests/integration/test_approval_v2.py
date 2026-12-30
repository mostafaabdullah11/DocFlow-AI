"""QA-02-C (approval v2) — approval policy v2: limits, dual approval, separation of duties,
foreign currency, rejection reason, reopen and revision invalidation.

The policy under test is ``app.services.approval_policy.decide`` as enforced by
``/documents/{id}/approval`` (read) and ``/documents/{id}/approval/confirm``.
"""
from __future__ import annotations

import pytest

from qa_support import invoice_data

TOTAL = "3420.00"  # invoice_data() total


def _reviewed(tenant, reviewer_headers=None, **changes):
    doc = tenant.upload_ok("invoice_with_items_01.pdf")["document_id"]
    tenant.save_ok(doc, invoice_data(**changes))
    reviewed = tenant.review(doc, headers=reviewer_headers)
    assert reviewed.status_code == 200, reviewed.text
    return doc


def _state(tenant, doc, headers):
    response = tenant.client.get(f"/documents/{doc}/approval", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _confirm(tenant, doc, headers, revision=None, expected=None, comment=None):
    state = _state(tenant, doc, headers)
    body = {"revision": revision or state["revision"],
            "expected_steps": state["completed_steps"] if expected is None else expected}
    if comment:
        body["comment"] = comment
    return tenant.client.post(f"/documents/{doc}/approval/confirm", headers=headers, json=body)


def _settings(tenant, **changes):
    current = tenant.client.get("/company/settings", headers=tenant.headers).json()
    keys = ("default_currency", "dual_approval_threshold", "enforce_separation_of_duties",
            "require_2fa_for_privileged", "duplicate_window_days")
    body = {k: current[k] for k in keys} | changes
    response = tenant.client.patch("/company/settings", headers=tenant.headers, json=body)
    assert response.status_code == 200, response.text


def test_manager_within_limit_approves_and_over_limit_is_refused(tenant):
    doc = _reviewed(tenant)
    small = tenant.create_user("MANAGER", approval_limit="1000.00")
    state = _state(tenant, doc, small["headers"])
    assert (state["can_approve"], state["reason"]) == (False, "LIMIT_EXCEEDED")
    refused = _confirm(tenant, doc, small["headers"])
    assert refused.status_code == 403 and "LIMIT_EXCEEDED" in refused.text

    enough = tenant.create_user("MANAGER", approval_limit="10000.00")
    assert _state(tenant, doc, enough["headers"])["can_approve"] is True
    approved = _confirm(tenant, doc, enough["headers"], comment="Within my limit")
    assert approved.status_code == 200, approved.text
    assert tenant.get(doc)["status"] == "APPROVED"


def test_company_can_approve_its_own_document_by_default(tenant):
    # Separation of duties is opt-in (migration 147): one person may upload,
    # review and approve a document of their own company.
    doc = _reviewed(tenant)
    state = _state(tenant, doc, tenant.headers)
    assert (state["can_approve"], state["reason"]) == (True, None)
    approved = _confirm(tenant, doc, tenant.headers)
    assert approved.status_code == 200, approved.text
    assert tenant.get(doc)["status"] == "APPROVED"
    duplicate = _confirm(tenant, doc, tenant.headers)
    assert duplicate.status_code == 409
    assert _state(tenant, doc, tenant.headers)["completed_steps"] == 1
    assert tenant.approve(doc, headers=tenant.headers).status_code == 409


def test_uploader_and_reviewer_cannot_approve_their_own_document(tenant):
    _settings(tenant, enforce_separation_of_duties=True)      # opt-in policy
    reviewer = tenant.create_user("ADMIN")
    doc = _reviewed(tenant, reviewer_headers=reviewer["headers"])
    uploader = _confirm(tenant, doc, tenant.headers)          # OWNER uploaded it
    assert uploader.status_code == 403 and "SOD_UPLOADER" in uploader.text
    own_review = _confirm(tenant, doc, reviewer["headers"])
    assert own_review.status_code == 403 and "SOD_REVIEWER" in own_review.text
    assert tenant.get(doc)["status"] == "REVIEWED"


def test_amount_at_dual_threshold_needs_two_distinct_privileged_approvers(tenant):
    _settings(tenant, dual_approval_threshold=TOTAL)          # boundary: amount >= threshold
    doc = _reviewed(tenant)
    first, second = tenant.create_user("ADMIN"), tenant.create_user("ADMIN")
    manager = tenant.create_user("MANAGER", approval_limit="100000.00")
    assert _state(tenant, doc, first["headers"])["required_steps"] == 2

    step1 = _confirm(tenant, doc, first["headers"])
    assert step1.status_code == 200, step1.text
    assert tenant.get(doc)["status"] == "REVIEWED", "one approval of two is not final"

    again = _confirm(tenant, doc, first["headers"])
    assert again.status_code == 403 and "SECOND_APPROVER_MUST_DIFFER" in again.text
    final_by_manager = _confirm(tenant, doc, manager["headers"])
    assert final_by_manager.status_code == 403 and "ADMIN_REQUIRED_FINAL_STEP" in final_by_manager.text

    step2 = _confirm(tenant, doc, second["headers"])
    assert step2.status_code == 200, step2.text
    final = _state(tenant, doc, second["headers"])
    assert final["status"] == "APPROVED" and final["completed_steps"] == 2


def test_amount_below_dual_threshold_needs_one_step(tenant):
    _settings(tenant, dual_approval_threshold="3420.01")
    doc = _reviewed(tenant)
    assert _state(tenant, doc, tenant.approver_headers)["required_steps"] == 1


def test_foreign_currency_requires_an_administrator(tenant):
    doc = _reviewed(tenant, currency="USD")
    manager = tenant.create_user("MANAGER", approval_limit="100000.00")
    refused = _confirm(tenant, doc, manager["headers"])
    assert refused.status_code == 403 and "ADMIN_REQUIRED_FOREIGN_CURRENCY" in refused.text
    assert _confirm(tenant, doc, tenant.approver_headers).status_code == 200


def test_stale_revision_and_stale_progress_are_conflicts(tenant):
    doc = _reviewed(tenant)
    stale = _state(tenant, doc, tenant.approver_headers)["revision"]
    tenant.client.post(f"/documents/{doc}/comments", headers=tenant.headers,
                       json={"body": "touch"})  # comments must not invalidate the revision
    _settings(tenant, dual_approval_threshold="1.00")
    progress = _confirm(tenant, doc, tenant.approver_headers, expected=1)
    assert progress.status_code == 409
    old = tenant.client.post(f"/documents/{doc}/approval/confirm", headers=tenant.approver_headers,
                             json={"revision": "2020-01-01T00:00:00+00:00", "expected_steps": 0})
    assert old.status_code == 409
    assert _state(tenant, doc, tenant.approver_headers)["revision"] == stale


@pytest.mark.parametrize("reason", ["", "too short", " " * 12])
def test_rejection_reason_must_have_ten_characters(tenant, reason):
    doc = _reviewed(tenant)
    revision = tenant.get(doc)["updated_at"]
    response = tenant.client.post(f"/documents/{doc}/reject", headers=tenant.approver_headers,
                                  json={"revision": revision, "reason": reason})
    assert response.status_code == 422
    assert tenant.get(doc)["status"] == "REVIEWED"


def test_reject_then_reopen_returns_document_to_review(tenant, db):
    doc = _reviewed(tenant)
    revision = tenant.get(doc)["updated_at"]
    rejected = tenant.client.post(f"/documents/{doc}/reject", headers=tenant.approver_headers,
                                  json={"revision": revision, "reason": "Supplier tax id is missing"})
    assert rejected.status_code == 200, rejected.text
    after = tenant.get(doc)
    assert after["status"] == "REJECTED"
    assert _state(tenant, doc, tenant.headers)["rejection_reason"] == "Supplier tax id is missing"
    reopened = tenant.client.post(f"/documents/{doc}/reopen", headers=tenant.headers,
                                  json={"revision": after["updated_at"]})
    assert reopened.status_code == 200, reopened.text
    assert tenant.get(doc)["status"] == "PENDING_REVIEW"
    actions = [r[0] for r in db.execute(
        "SELECT action FROM audit_logs WHERE company_id=%s AND entity_id=%s ORDER BY id",
        (tenant.company_id, doc)).fetchall()]
    assert "document.reject" in actions
