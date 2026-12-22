"""QA-02-D — behavioural RBAC checks with valid request bodies.

The generated matrix (``test_rbac_matrix.py``) sends empty bodies, so where
an endpoint validates its input before it checks the permission the matrix
records ``422``. Each such §6.2-sensitive endpoint is exercised here with a
valid body and a real object of the caller's own company, and the denied
roles must receive ``403 PERMISSION_DENIED`` while nothing changes.
"""
from __future__ import annotations

from uuid import uuid4

import pytest

from qa_support import PASSWORD, Tenant


@pytest.fixture(scope="module")
def org(client):
    tenant = Tenant(client, "RbacBehaviour")
    users = {
        "ADMIN": tenant.create_user("ADMIN"),
        "MANAGER": tenant.create_user("MANAGER", approval_limit="10000.00"),
        "EMPLOYEE": tenant.create_user("EMPLOYEE"),
    }
    document = tenant.upload_ok("invoice_with_items_01.pdf")
    return tenant, users, document


def _denied(response):
    assert response.status_code == 403, response.text
    assert response.json().get("error", {}).get("code", response.json().get("code")) in (
        "PERMISSION_DENIED", None), response.text


@pytest.mark.parametrize("role", ["EMPLOYEE"])
def test_employee_cannot_read_forecast_reports_or_export(client, org, role):
    tenant, users, _ = org
    headers = users[role]["headers"]
    _denied(client.get("/analytics/forecast", params={"currency": "EGP"}, headers=headers))
    _denied(client.get("/reports/monthly-spend",
                       params={"from": "2026-01-01", "to": "2026-12-31"}, headers=headers))
    _denied(client.post("/exports", json={"format": "csv"}, headers=headers))
    _denied(client.get("/operations/live/dashboard", headers=headers))
    own = client.get("/dashboard/v2", headers=headers)
    assert own.status_code == 200, own.text
    assert "my_work" in own.json()
    assert "company_counts" not in own.json()


@pytest.mark.parametrize("role", ["MANAGER", "EMPLOYEE"])
def test_only_owner_and_admin_create_users(client, org, role):
    tenant, users, _ = org
    body = {"email": f"qa-denied-{uuid4().hex[:8]}@example.com", "full_name": "Denied", "role": "EMPLOYEE"}
    _denied(client.post("/users", json=body, headers=users[role]["headers"]))
    _denied(client.post("/users/invite", json=body, headers=users[role]["headers"]))
    listed = client.get("/users", headers=tenant.headers).json()
    items = listed.get("items", listed) if isinstance(listed, dict) else listed
    assert body["email"] not in {u["email"] for u in items}


@pytest.mark.parametrize("role", ["MANAGER", "EMPLOYEE"])
def test_only_owner_and_admin_change_company_settings(client, org, role):
    tenant, users, _ = org
    before = client.get("/company/settings", headers=tenant.headers).json()
    body = {"default_currency": "USD", "dual_approval_threshold": "1.00",
            "enforce_separation_of_duties": False, "require_2fa_for_privileged": False,
            "duplicate_window_days": 30}
    _denied(client.get("/company/settings", headers=users[role]["headers"]))
    _denied(client.patch("/company/settings", json=body, headers=users[role]["headers"]))
    _denied(client.put("/company/settings", json=body, headers=users[role]["headers"]))
    assert client.get("/company/settings", headers=tenant.headers).json() == before


@pytest.mark.parametrize("role", ["ADMIN", "MANAGER", "EMPLOYEE"])
def test_only_owner_transfers_ownership(client, org, role):
    _, users, _ = org
    body = {"new_owner_id": users["EMPLOYEE"]["id"], "current_password": PASSWORD,
            "mfa_code": "000000"}
    _denied(client.post("/company/transfer-ownership", json=body,
                        headers=users[role]["headers"]))


def test_employee_cannot_approve_reject_archive_or_restore(client, org):
    tenant, users, document = org
    headers = users["EMPLOYEE"]["headers"]
    doc_id = document["document_id"]
    revision = tenant.get(doc_id)["updated_at"]
    _denied(client.post(f"/documents/{doc_id}/approve", json={"revision": revision}, headers=headers))
    _denied(client.post(f"/documents/{doc_id}/reject",
                        json={"revision": revision, "reason": "Rejected by an employee test"},
                        headers=headers))
    _denied(client.post(f"/documents/{doc_id}/archive",
                        json={"revision": revision, "note": "employee archive attempt"},
                        headers=headers))
    _denied(client.post(f"/documents/{doc_id}/restore",
                        json={"revision": revision, "note": "employee restore attempt"},
                        headers=headers))
    after = tenant.get(doc_id)
    assert after["status"] == document["status"]
    assert after["updated_at"] == revision


def test_employee_cannot_resolve_flags(client, org):
    _, users, _ = org
    headers = users["EMPLOYEE"]["headers"]
    _denied(client.post(f"/anomalies/{uuid4()}/resolve",
                        json={"revision": "1", "status": "DISMISSED",
                              "note": "employee dismiss attempt"}, headers=headers))
    _denied(client.post(f"/duplicate-flags/{uuid4()}/resolve",
                        json={"resolution": "DISMISSED", "note": "employee attempt"},
                        headers=headers))


@pytest.mark.parametrize("role", ["MANAGER", "EMPLOYEE"])
def test_only_user_managers_revoke_other_users_sessions(client, org, role):
    tenant, users, _ = org
    target = users["ADMIN"]["id"] if role == "EMPLOYEE" else users["EMPLOYEE"]["id"]
    _denied(client.post(f"/users/{target}/revoke-sessions", headers=users[role]["headers"]))
    victim = users["ADMIN"] if role == "EMPLOYEE" else users["EMPLOYEE"]
    assert client.get("/auth/me", headers=victim["headers"]).status_code == 200


def test_denied_request_is_written_to_the_audit_log(client, org, db):
    tenant, users, _ = org
    client.get("/audit-logs", headers=users["EMPLOYEE"]["headers"])
    row = db.execute(
        "SELECT outcome FROM audit_logs WHERE company_id = %s AND actor_user_id = %s "
        "AND outcome = 'DENIED' ORDER BY id DESC LIMIT 1",
        (tenant.company_id, users["EMPLOYEE"]["id"]),
    ).fetchone()
    assert row is not None, "§6.2: every denied request must be audited"
