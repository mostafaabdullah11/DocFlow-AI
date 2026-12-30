"""Platform and email lifecycle checks against a migrated disposable PostgreSQL database."""
from __future__ import annotations

from io import BytesIO
from uuid import uuid4

import pytest


def unique_email(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:12]}@example.com"


def authenticated(client, email, password, *, recovery_allowed=True):
    from app.services.mfa_service import totp

    credentials = {"email": email, "password": password}
    response = client.post("/auth/login", json=credentials)
    assert response.status_code == 200
    challenge = response.json()
    assert challenge["account_scope"] == "platform"
    assert "access_token" not in challenge
    verification = {
        "challenge_token": challenge["challenge_token"],
        "code": totp(challenge["secret"]),
        "email": email,
    }
    missing = client.post("/auth/mfa/verify-login", json={
        key: value for key, value in verification.items() if key != "email"
    })
    assert missing.status_code == 422
    wrong = client.post("/auth/mfa/verify-login", json={**verification, "email": unique_email("wrong")})
    assert wrong.status_code == 401
    assert "email does not match" in wrong.json()["error"]["message"]
    assert "set-cookie" not in wrong.headers
    result = client.post("/auth/mfa/verify-login", json=verification)
    assert result.status_code == 200
    assert result.json()["user"]["account_scope"] == "platform"
    assert challenge["recovery_allowed"] is recovery_allowed
    if recovery_allowed:
        assert result.json()["recovery_codes"]
    else:
        assert "recovery_codes" not in result.json()
    assert client.post("/auth/mfa/verify-login", json=verification).status_code == 401
    return {"Authorization": "Bearer " + result.json()["access_token"]}


def test_platform_lifecycle(client, db, tenant, other_tenant):
    from app.cli import bootstrap_super_admin
    from app.core.exceptions import ResourceConflictError
    from app.services.platform_auth import bootstrap_super_admin_account
    from PIL import Image

    email = unique_email("platform")
    corrected = unique_email("owner")
    password = "Qa-Platform-Owner-01!"
    created = bootstrap_super_admin_account(email=email, full_name="QA Platform Owner", plain_password=password)
    with pytest.raises(ResourceConflictError):
        bootstrap_super_admin_account(email=unique_email("second"), full_name="Second Owner", plain_password=password)

    with pytest.MonkeyPatch.context() as patch:
        inputs = iter((corrected, corrected))
        patch.setattr(bootstrap_super_admin, "_prompt_nonempty", lambda *_args: next(inputs))
        assert bootstrap_super_admin.main(["--correct-email"]) == 0

    assert client.post("/auth/login", json={"email": email, "password": password}).status_code == 401
    owner = authenticated(client, corrected, password)
    assert client.get("/platform/overview", headers=tenant.headers).status_code == 403
    assert client.get("/documents", headers=owner).status_code in {401, 403}
    assert client.get("/platform/overview", headers=owner).status_code == 200
    companies = client.get("/platform/companies", headers=owner)
    assert companies.status_code == 200
    assert companies.json()["summary"]["total"] >= 2

    bill = client.post("/platform/finance/records", headers=owner, json={
        "company_id": tenant.company_id, "billing_month": "2026-10",
        "plan_name": "QA Enterprise", "currency": "EGP",
        "billed_amount": "1200.00", "collected_amount": "900.00", "allocated_cost": "90.00",
    })
    assert bill.status_code == 201
    finance = client.get("/platform/finance", headers=owner, params={"company_id": tenant.company_id, "year": 2026, "currency": "EGP"})
    assert finance.status_code == 200
    assert finance.json()["summary"]["total_billed"] == "1200.00"

    picture = BytesIO()
    Image.new("RGB", (64, 64), color="#315c91").save(picture, format="PNG")
    avatar = "/platform/profile/avatar"
    for _ in range(2):
        uploaded = client.post(avatar, headers=owner, files={"file": ("avatar.png", picture.getvalue(), "image/png")})
        assert uploaded.status_code == 204
        assert client.get(avatar, headers=owner).headers["content-type"].startswith("image/")
    assert client.delete(avatar, headers=owner).status_code == 204
    assert client.get(avatar, headers=owner).status_code == 404

    staff_email = unique_email("staff")
    incorrect_staff_email = unique_email("staff-typo")
    temporary = "Qa-Platform-Staff-01!"
    staff_pw = "Qa-Platform-New-23!"
    response = client.post("/platform/staff", headers=owner, json={
        "full_name": "QA Staff", "email": incorrect_staff_email, "temporary_password": temporary,
        "permissions": ["platform:companies:view"],
    })
    assert response.status_code == 201
    staff_id = response.json()["id"]
    staff_url = f"/platform/staff/{staff_id}"
    correction = client.patch(staff_url, headers=owner, json={"email": staff_email})
    assert correction.status_code == 200 and correction.json()["email"] == staff_email
    assert client.post("/auth/login", json={"email": staff_email, "password": temporary}).status_code == 403
    assert client.post("/auth/complete-temporary-password", json={
        "email": staff_email, "temporary_password": temporary, "new_password": staff_pw,
    }).status_code == 204
    staff = authenticated(client, staff_email, staff_pw, recovery_allowed=False)
    assert client.patch(staff_url, headers=owner, json={"email": incorrect_staff_email}).status_code == 409
    company_url = f"/platform/companies/{tenant.company_id}"
    company = client.get(company_url, headers=staff)
    assert company.status_code == 200
    assert company.json()["billing_history"] == []
    assert company.json()["administrative_activity"] == []
    for path in ("/platform/overview", "/platform/finance", "/platform/staff", "/platform/settings"):
        assert client.get(path, headers=staff).status_code == 403
    assert client.get("/documents", headers=staff).status_code in {401, 403}
    _verify_company_user_management(client, db, tenant, other_tenant, owner, staff, staff_url, created.id)
    suspension = {"status": "SUSPENDED", "confirm": True, "reason": "Isolated QA suspension"}
    assert client.post(company_url + "/status", headers=staff, json=suspension).status_code == 403
    assert client.post(company_url + "/status", headers=owner, json=suspension).status_code == 200
    assert client.get("/documents", headers=tenant.headers).status_code in {401, 403}
    assert client.get("/documents", headers=other_tenant.headers).status_code == 200
    assert client.post(company_url + "/status", headers=owner, json={**suspension, "status": "ACTIVE"}).status_code == 200
    assert client.get("/documents", headers=tenant.headers).status_code in {401, 403}
    grants = client.patch(staff_url, headers=owner, json={"permissions": ["platform:overview:view"]})
    assert grants.status_code == 200
    overview = client.get("/platform/overview", headers=staff)
    assert overview.status_code == 200
    assert overview.json()["top_companies"] == []
    assert overview.json()["recent_activity"] == []
    assert client.post(f"/platform/staff/{staff_id}/status", headers=owner, json={"is_active": False}).status_code == 200
    assert client.get(company_url, headers=staff).status_code in {401, 403}

    chain = client.get("/platform/audit-logs/verify", headers=owner)
    assert chain.status_code == 200 and chain.json()["is_valid"]
    assert db.execute("SELECT mfa_enabled FROM platform_users WHERE id = %s", (created.id,)).fetchone() == (True,)


def _verify_company_user_management(client, db, tenant, other_tenant, owner, staff, staff_url, owner_id):
    from qa_support import PASSWORD

    employee = other_tenant.create_user("EMPLOYEE")
    document = other_tenant.upload_ok("invoice_with_items_01.pdf", headers=employee["headers"])
    directory = "/platform/users"
    user_url = f"{directory}/{employee['id']}"
    action_url = user_url + "/actions"
    matching = client.get(directory, headers=owner, params={"search": employee["email"], "company_id": other_tenant.company_id})
    assert matching.status_code == 200 and len(matching.json()["items"]) == 1
    detail = client.get(user_url, headers=owner).json()
    assert detail["mfa_enabled"] and detail["last_login_at"] and detail["created_at"]
    assert client.get(user_url + "/activity", headers=owner).json()["items"][0]["occurred_at"]
    assert client.get(user_url, headers=tenant.headers).status_code == 403

    def change(action, headers=owner, path=action_url):
        return client.post(path, headers=headers, json={"action": action, "confirm": True})

    assert change("deactivate", staff).status_code == 403
    assert change("remove", path=f"{directory}/{owner_id}/actions").status_code == 404
    assert change("remove", path=f"{directory}/{other_tenant.admin_id}/actions").status_code == 409
    assert client.patch(staff_url, headers=owner, json={"permissions": ["platform:users:view"]}).status_code == 200
    assert client.get(user_url, headers=staff).status_code == 200
    assert client.get(user_url + "/activity", headers=staff).status_code == 403
    assert change("deactivate", staff).status_code == 403
    assert client.patch(staff_url, headers=owner, json={"permissions": [
        "platform:users:view", "platform:users:manage", "platform:users:activity", "platform:audit:view",
    ]}).status_code == 200
    assert client.get(user_url + "/activity", headers=staff).status_code == 200
    assert change("deactivate", staff).status_code == 200
    assert client.post("/auth/login", json={"email": employee["email"], "password": PASSWORD}).status_code == 401
    assert client.get("/documents", headers=employee["headers"]).status_code == 401
    assert change("activate").status_code == 200
    assert change("revoke-sessions").status_code == 200
    assert change("remove").status_code == 200
    assert change("activate").status_code == 404
    assert client.post("/auth/login", json={"email": employee["email"], "password": PASSWORD}).status_code == 401
    assert client.get(directory, headers=owner, params={"search": employee["email"]}).json()["items"] == []
    assert client.get("/users", headers=other_tenant.headers).status_code == 200
    assert employee["email"] not in client.get("/users", headers=other_tenant.headers).text
    assert client.get(f"/documents/{document['document_id']}", headers=other_tenant.headers).status_code == 200
    assert db.execute("SELECT removed_at IS NOT NULL, is_active FROM users WHERE id = %s", (employee["id"],)).fetchone() == (True, False)
    assert db.execute("SELECT count(*) FROM platform_audit_logs WHERE target_id = %s AND action = 'platform.company_user.remove'", (employee["id"],)).fetchone() == (1,)

    notifications = "/platform/notifications"
    assert client.get(notifications, headers=tenant.headers).status_code == 403
    before = client.get(notifications, headers=owner).json()
    event = next(item for item in before["items"] if item["title"] == "platform.company_user.remove")
    assert event["read"] is False
    assert client.post(f"{notifications}/{event['id']}/read", headers=owner).status_code == 204
    assert client.get(notifications, headers=owner).json()["unread"] == before["unread"] - 1
    assert client.get(notifications, headers=staff).json()["unread"] == before["unread"]
    assert client.post(notifications + "/read-all", headers=owner).status_code == 204
    assert client.get(notifications, headers=owner).json()["unread"] == 0


@pytest.mark.parametrize("role", ["OWNER", "ADMIN", "MANAGER", "EMPLOYEE"])
def test_tenant_mfa_email_binds_the_pending_identity(client, db, tenant, role):
    from app.services.mfa_service import totp
    from qa_support import PASSWORD, client_from_new_address

    peer = client_from_new_address(client)
    email = unique_email(role.lower())
    if role == "OWNER":
        response = peer.post("/auth/register-company", json={
            "company_name": "MFA Identity QA", "admin_full_name": "QA Owner", "email": email, "password": PASSWORD,
        })
        assert response.status_code == 201
        user_id = response.json()["admin_user"]["id"]
    else:
        response = peer.post("/users", headers=tenant.headers, json={
            "full_name": "MFA Identity QA", "email": email, "role": role,
            **({"approval_limit": "500"} if role == "MANAGER" else {}),
        })
        assert response.status_code == 201
        info = response.json()
        user_id = info["id"]
        assert peer.post("/auth/login", json={"email": email, "password": info["temporary_password"]}).status_code == 403
        assert peer.post("/auth/complete-temporary-password", json={
            "email": email, "temporary_password": info["temporary_password"], "new_password": PASSWORD,
        }).status_code == 204

    login = peer.post("/auth/login", json={"email": email, "password": PASSWORD}).json()
    assert login["enrollment_required"] and "access_token" not in login
    request = {"challenge_token": login["challenge_token"], "code": totp(login["secret"]), "email": email}
    failed = peer.post("/auth/mfa/verify-login", json={**request, "email": tenant.email})
    assert failed.status_code == 401 and "email does not match" in failed.json()["error"]["message"]
    assert "set-cookie" not in failed.headers
    assert db.execute("SELECT count(*) FROM user_sessions WHERE user_id = %s", (user_id,)).fetchone() == (0,)
    assert db.execute("SELECT mfa_enabled FROM users WHERE id = %s", (user_id,)).fetchone() == (False,)
    verified = peer.post("/auth/mfa/verify-login", json=request)
    assert verified.status_code == 200
    headers = {"Authorization": "Bearer " + verified.json()["access_token"]}
    assert peer.get("/auth/me", headers=headers).status_code == 200
    challenge = peer.post("/auth/login", json={"email": email, "password": PASSWORD}).json()
    failure = {**request, "challenge_token": challenge["challenge_token"], "email": tenant.email}
    for _ in range(5):
        assert peer.post("/auth/mfa/verify-login", json=failure).status_code == 401
    active, locked_until = db.execute("SELECT is_active, locked_until FROM users WHERE id = %s", (user_id,)).fetchone()
    assert active and locked_until is not None


def test_mailbox_lifecycle_is_persisted_and_tenant_scoped(client, db, tenant, other_tenant, monkeypatch):
    from app.integrations import mail_oauth
    from cryptography.fernet import Fernet
    from urllib.parse import parse_qs, urlparse

    monkeypatch.setenv("DOCFLOW_CONNECTOR_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(mail_oauth, "config", lambda _provider: ("qa-client", "qa-only", "https://localhost/email"))
    monkeypatch.setattr(mail_oauth, "request_tokens", lambda *_args: {
        "kind": "tokens", "access_token": "qa-only", "refresh_token": "qa-only",
        "scopes": list(mail_oauth.PROVIDERS["GMAIL"][2]), "expires_at": 9999999999,
    })
    monkeypatch.setattr(mail_oauth, "verify_mailbox", lambda _provider, _token, mailbox: mailbox)

    mailbox = unique_email("mailbox")
    response = client.post("/email/connections", headers=tenant.headers, json={
        "provider": "GMAIL", "account_label": mailbox, "consent": True,
    })
    assert response.status_code == 201
    connection = response.json()
    assert connection["connection_status"] == "AWAITING_AUTHORIZATION"
    assert "credential_envelope_ref" not in connection
    path = "/email/connections/" + connection["id"]

    def authorize(reconnect=False):
        start = client.post(path + "/oauth/start", headers=tenant.headers, params={"reconnect": str(reconnect).lower()})
        assert start.status_code == 200
        state = parse_qs(urlparse(start.json()["authorization_url"]).query)["state"][0]
        payload = {"state": state, "code": "test-provider-code"}
        done = client.post(path + "/oauth/callback", headers=tenant.headers, json=payload)
        assert done.status_code == 200
        assert done.json()["connection_status"] == "CONNECTED"
        assert client.post(path + "/oauth/callback", headers=tenant.headers, json=payload).status_code >= 400

    authorize()
    duplicate_case = client.post("/email/connections", headers=tenant.headers, json={
        "provider": "GMAIL", "account_label": mailbox.upper(), "consent": True,
    })
    assert duplicate_case.status_code == 409

    # Imported financial documents remain intact even after mailbox deletion.
    imported_doc = tenant.upload_ok("invoice_with_items_01.pdf")["document_id"]

    # Transient provider error must not falsely mark a CONNECTED mailbox as disconnected.
    from app.schemas.email_contracts import EmailProviderError
    mail_oauth.reconcile_provider_error(
        tenant.company_id,
        connection["id"],
        EmailProviderError("TOKEN_PROVIDER_UNAVAILABLE", retryable=True),
    )
    still_connected = client.get("/email/connections", headers=tenant.headers).json()
    assert still_connected[0]["connection_status"] == "CONNECTED"

    # Authorization revocation transitions status to RECONNECT_REQUIRED.
    mail_oauth.reconcile_provider_error(
        tenant.company_id,
        connection["id"],
        EmailProviderError("PROVIDER_AUTHORIZATION_REQUIRED", retryable=False),
    )
    needs_reconnect = client.get("/email/connections", headers=tenant.headers).json()
    assert needs_reconnect[0]["connection_status"] == "RECONNECT_REQUIRED"

    assert client.post(path + "/disconnect", headers=other_tenant.headers).status_code in {403, 404}
    assert client.delete(path, headers=other_tenant.headers).status_code in {403, 404}
    assert client.post(path + "/disconnect", headers=tenant.headers).status_code == 204
    after = client.get("/email/connections", headers=tenant.headers).json()
    assert after[0]["connection_status"] == "DISCONNECTED"

    # Wrong mailbox identity during OAuth callback is rejected and never shows CONNECTED.
    def reject_wrong_mailbox(_provider, _token, _expected):
        raise EmailProviderError("MAILBOX_IDENTITY_MISMATCH", retryable=False)

    monkeypatch.setattr(mail_oauth, "verify_mailbox", reject_wrong_mailbox)
    mismatch_start = client.post(path + "/oauth/start", headers=tenant.headers, params={"reconnect": "true"})
    assert mismatch_start.status_code == 200
    mismatch_state = parse_qs(urlparse(mismatch_start.json()["authorization_url"]).query)["state"][0]
    mismatch_cb = client.post(path + "/oauth/callback", headers=tenant.headers, json={
        "state": mismatch_state, "code": "wrong-account-code",
    })
    assert mismatch_cb.status_code == 409
    assert client.get("/email/connections", headers=tenant.headers).json()[0]["connection_status"] != "CONNECTED"

    monkeypatch.setattr(mail_oauth, "verify_mailbox", lambda _provider, _token, expected: expected)
    authorize(reconnect=True)
    assert client.delete(path, headers=tenant.headers).status_code == 204
    assert client.get("/email/connections", headers=tenant.headers).json() == []
    assert tenant.get(imported_doc)["document_id"] == imported_doc
    row = db.execute(
        "SELECT deleted_at IS NOT NULL, credential_envelope_ref IS NULL FROM external_connections WHERE id = %s",
        (connection["id"],),
    ).fetchone()
    assert row == (True, True)

