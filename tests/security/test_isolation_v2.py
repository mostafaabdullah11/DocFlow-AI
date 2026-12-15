"""QA-02-D (isolation/IDOR) and QA-02-T (tenant isolation) — company isolation for the objects added after QA-01.

Company A (``tenant``) owns an approved invoice of a distinctive supplier, a
comment, an EMPLOYEE and its notifications. Company B (``other_tenant``, an
OWNER with every permission inside its own company) must not be able to read,
change or even confirm the existence of any of them.
"""
from __future__ import annotations

from uuid import uuid4

import pytest

from qa_support import invoice_data

NOT_VISIBLE = (403, 404)


@pytest.fixture
def victim(tenant):
    supplier = f"QA Victim Supplier {uuid4().hex[:8]}"
    doc = tenant.upload_ok("invoice_with_items_01.pdf")["document_id"]
    tenant.save_ok(doc, invoice_data(supplier_name=supplier))
    assert tenant.review(doc).status_code == 200
    approved = tenant.approve(doc)
    assert approved.status_code == 200, approved.text
    comment = tenant.client.post(f"/documents/{doc}/comments", headers=tenant.headers,
                                 json={"body": f"Private note for {supplier}"})
    assert comment.status_code in (200, 201), comment.text
    employee = tenant.create_user("EMPLOYEE")
    notifications = tenant.client.get("/notifications", headers=tenant.approver_headers).json()
    items = notifications.get("items", notifications) if isinstance(notifications, dict) else notifications
    return {"doc": doc, "supplier": supplier, "comment": comment.json()["id"],
            "employee": employee, "notification": items[0]["id"] if items else None}


def test_document_sub_resources_of_another_company_are_not_found(other_tenant, victim):
    client, headers, doc = other_tenant.client, other_tenant.headers, victim["doc"]
    for path in ("comments", "timeline", "approval", "evidence", "extraction/history",
                 "extraction/evidence", "extraction/corrections", "anomalies", "intelligence",
                 "source-evidence", "po-suggestions", "canonical-po"):
        response = client.get(f"/documents/{doc}/{path}", headers=headers)
        assert response.status_code == 404, (path, response.status_code, response.text[:200])
        assert victim["supplier"] not in response.text


def test_comments_of_another_company_cannot_be_written(tenant, other_tenant, victim):
    client, headers = other_tenant.client, other_tenant.headers
    attempts = {
        "create": client.post(f"/documents/{victim['doc']}/comments", headers=headers,
                              json={"body": "injected"}),
        "edit": client.patch(f"/comments/{victim['comment']}", headers=headers,
                             json={"body": "tampered"}),
        "delete": client.delete(f"/comments/{victim['comment']}", headers=headers),
    }
    assert {k: r.status_code for k, r in attempts.items() if r.status_code not in NOT_VISIBLE} == {}
    listed = tenant.client.get(f"/documents/{victim['doc']}/comments", headers=tenant.headers)
    bodies = [c["body"] for c in listed.json().get("items", listed.json())] \
        if isinstance(listed.json(), dict) else [c["body"] for c in listed.json()]
    assert any(victim["supplier"] in b for b in bodies)
    assert not any(b in ("injected", "tampered") for b in bodies)


def test_users_of_another_company_cannot_be_read_or_managed(tenant, other_tenant, victim, client):
    target = victim["employee"]["id"]
    c, h = other_tenant.client, other_tenant.headers
    attempts = {
        "read": c.get(f"/users/{target}", headers=h),
        "security-status": c.get(f"/users/{target}/security-status", headers=h),
        "patch": c.patch(f"/users/{target}", headers=h, json={"full_name": "Taken over"}),
        "role": c.patch(f"/users/{target}/role", headers=h, json={"role": "ADMIN"}),
        "deactivate": c.post(f"/users/{target}/deactivate", headers=h),
        "reset-password": c.post(f"/users/{target}/reset-password", headers=h),
        "revoke-sessions": c.post(f"/users/{target}/revoke-sessions", headers=h),
        "reset-mfa": c.post(f"/users/{target}/reset-mfa", headers=h, json={}),
    }
    leaked = {k: r.status_code for k, r in attempts.items() if r.status_code < 400}
    assert leaked == {}, leaked
    assert client.get("/auth/me", headers=victim["employee"]["headers"]).status_code == 200
    mine = tenant.client.get(f"/users/{target}", headers=tenant.headers).json()
    assert mine["role"] == "EMPLOYEE" and mine["is_active"] and mine["full_name"] != "Taken over"


def test_notifications_of_another_company_cannot_be_marked(other_tenant, victim):
    if victim["notification"] is None:
        pytest.skip("approval produced no notification for the approver in this build")
    response = other_tenant.client.post(f"/notifications/{victim['notification']}/read",
                                        headers=other_tenant.headers)
    assert response.status_code in NOT_VISIBLE


def test_audit_log_analytics_and_copilot_are_company_scoped(tenant, other_tenant, victim):
    c, h = other_tenant.client, other_tenant.headers
    audit = c.get("/audit-logs", headers=h, params={"size": 100})
    assert audit.status_code == 200, audit.text
    for marker in (victim["doc"], victim["comment"], victim["employee"]["id"], tenant.company_id):
        assert marker not in audit.text
    for path in ("/analytics/suppliers", "/analytics/overview", "/dashboard/v2", "/orders/ledger"):
        response = c.get(path, headers=h)
        assert response.status_code == 200, (path, response.text[:200])
        assert victim["supplier"] not in response.text, path
    for question in ("Who are my top suppliers?", f"How much did we spend with {victim['supplier']}?"):
        answer = c.post("/copilot/query", headers=h, json={"question": question})
        assert answer.status_code == 200, answer.text
        assert victim["supplier"] not in answer.text.replace(question, ""), question
    # Positive control: the owning company does see its own supplier.
    own = tenant.client.get("/analytics/suppliers", headers=tenant.headers)
    assert victim["supplier"] in own.text
