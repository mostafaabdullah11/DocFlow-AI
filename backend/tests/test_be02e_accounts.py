
"""BE-02-E account lifecycle API security tests."""

from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories.auth_repository import (
    FakeAuthRepository,
    get_fake_auth_repository,
)
from app.schemas.auth import UserRole
from app.services.mfa_service import totp


SECRET = "docflow-be02e-test-secret-for-local-tests-2026"


# ==========================================
# TEST ENVIRONMENT
# ==========================================

@pytest.fixture
def setup(monkeypatch):

    repo = FakeAuthRepository()

    previous = app.dependency_overrides.copy()

    app.dependency_overrides[
        get_fake_auth_repository
    ] = lambda: repo

    monkeypatch.setattr(
        "app.core.security.get_jwt_secret",
        lambda: SECRET,
    )

    try:

        with TestClient(app) as client:
            yield client, repo

    finally:

        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


# ==========================================
# LOGIN HELPER
# ==========================================

def login(client, email, password):

    response = client.post(
        "/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    assert response.status_code == 200, response.text

    return {
        "Authorization":
            "Bearer " + response.json()["access_token"]
    }


# ==========================================
# CREATE TEST COMPANY AND OWNER
# ==========================================

def seed(client, repo, company="Example"):

    result = client.post(
        "/auth/register-company",
        json={
            "company_name": company,
            "admin_full_name": "Example Owner",
            "email": f"owner-{uuid4().hex[:10]}@example.com",
            "password": "OwnerPassword123!",
        },
    )

    assert result.status_code == 201, result.text

    user_id = result.json()["admin_user"]["id"]

    uid = next(
        k for k in repo._users
        if str(k) == user_id
    )

    repo._users[uid] = replace(
        repo._users[uid],
        role=UserRole.OWNER,
    )

    owner = repo._users[uid]

    header = login(
        client,
        owner.email,
        "OwnerPassword123!",
    )

    return owner, header


# ==========================================
# INVITE EMPLOYEE HELPER
# ==========================================

def invite(client, header, full_name, email):

    response = client.post(
        "/users/invite",
        headers=header,
        json={
            "full_name": full_name,
            "email": email,
            "role": "EMPLOYEE",
        },
    )

    assert response.status_code == 201, response.text

    assert response.headers.get(
        "Cache-Control"
    ) == "no-store"

    data = response.json()

    assert data["must_change_password"] is True

    assert len(data["temporary_password"]) >= 12

    assert "password_hash" not in data

    return data


# ==========================================
# COMPLETE TEMPORARY PASSWORD
# ==========================================

def complete_password(client, employee, new_password):

    response = client.post(
        "/auth/complete-temporary-password",
        json={
            "email": employee["email"],
            "temporary_password":
                employee["temporary_password"],
            "new_password": new_password,
        },
    )

    assert response.status_code == 204, response.text


# ==========================================
# ENABLE MFA AND AUTHENTICATE OWNER
# ==========================================

def enable_owner_mfa(
    client,
    owner,
    header,
    monkeypatch,
):

    clock = SimpleNamespace(
        now=1800000000.0
    )

    monkeypatch.setattr(
        "app.services.mfa_service.time",
        SimpleNamespace(
            time=lambda: clock.now
        ),
    )

    setup_response = client.post(
        "/auth/mfa/setup",
        headers=header,
    )

    assert setup_response.status_code == 200, setup_response.text

    secret = setup_response.json()["secret"]

    enabled = client.post(
        "/auth/mfa/enable",
        headers=header,
        json={
            "code": totp(
                secret,
                timestamp=clock.now,
            )
        },
    )

    assert enabled.status_code == 204, enabled.text

    clock.now += 30

    challenge = client.post(
        "/auth/login",
        json={
            "email": owner.email,
            "password": "OwnerPassword123!",
        },
    )

    assert challenge.status_code == 200, challenge.text

    assert "access_token" not in challenge.json()

    verification = client.post(
        "/auth/mfa/verify-login",
        json={
            "challenge_token":
                challenge.json()["challenge_token"],
            "code": totp(
                secret,
                timestamp=clock.now,
            ),
        },
    )

    assert verification.status_code == 200, verification.text

    new_header = {
        "Authorization":
            "Bearer " + verification.json()["access_token"]
    }

    clock.now += 30

    return (
        new_header,
        totp(secret, timestamp=clock.now),
    )


# ==========================================
# PROFILE, COMPANY SETTINGS AND PREFERENCES
# ==========================================

def test_profile_company_settings_preferences(setup):

    client, repo = setup

    owner, hdr = seed(client, repo)

    r = client.patch(
        "/account/profile",
        headers=hdr,
        json={
            "full_name": "New Owner",
            "phone": "+2010000000",
            "theme_preference": "DARK",
        },
    )

    assert r.status_code == 200, r.text

    assert r.json()["theme_preference"] == "DARK"

    assert client.get(
        "/account/profile",
        headers=hdr,
    ).json()["full_name"] == "New Owner"

    r = client.put(
        "/company/settings",
        headers=hdr,
        json={
            "default_currency": "EGP",
            "dual_approval_threshold": "35000.00",
            "enforce_separation_of_duties": True,
            "require_2fa_for_privileged": True,
            "duplicate_window_days": 60,
        },
    )

    assert r.status_code == 200, r.text

    assert r.json()["duplicate_window_days"] == 60

    r = client.put(
        "/account/notification-preferences",
        headers=hdr,
        json={
            "event_code": "DOC_APPROVED",
            "in_app_enabled": False,
        },
    )

    assert r.status_code == 200, r.text

    assert client.get(
        "/account/notification-preferences",
        headers=hdr,
    ).json()[0]["event_code"] == "DOC_APPROVED"

    denied = client.put(
        "/account/notification-preferences",
        headers=hdr,
        json={
            "event_code": "SECURITY_PASSWORD_CHANGED",
            "in_app_enabled": False,
        },
    )

    assert denied.status_code == 403


# ==========================================
# EMPLOYEE LIFECYCLE AND TENANT ISOLATION
# ==========================================

def test_invite_status_role_and_tenant_boundary(setup):

    client, repo = setup

    owner, hdr = seed(client, repo)

    invited = invite(
        client,
        hdr,
        "New Employee",
        "new-employee@example.com",
    )

    uid = invited["id"]

    wrong = client.patch(
        f"/users/{uid}/role",
        headers=hdr,
        json={
            "role": "MANAGER",
        },
    )

    assert wrong.status_code == 409, wrong.text

    correct = client.patch(
        f"/users/{uid}/role",
        headers=hdr,
        json={
            "role": "MANAGER",
            "approval_limit": "2000",
        },
    )

    assert correct.status_code == 200, correct.text

    assert correct.json()["role"] == "MANAGER"

    status = client.patch(
        f"/users/{uid}/status",
        headers=hdr,
        json={
            "is_active": False,
        },
    )

    assert status.status_code == 200, status.text

    assert status.json()["id"] == uid

    assert status.json()["is_active"] is False

    outsider, other_hdr = seed(
        client,
        repo,
        company="Other",
    )

    assert outsider.company_id != owner.company_id

    denied = client.patch(
        f"/users/{uid}/status",
        headers=other_hdr,
        json={
            "is_active": True,
        },
    )

    assert denied.status_code == 404

    denied_read = client.get(
        f"/users/{uid}",
        headers=other_hdr,
    )

    assert denied_read.status_code == 404


# ==========================================
# OWNERSHIP TRANSFER AND ADMIN RESTRICTIONS
# ==========================================

def test_owner_transfer_and_admin_restrictions(
    setup,
    monkeypatch,
):

    client, repo = setup

    owner, hdr = seed(client, repo)

    invited = invite(
        client,
        hdr,
        "Future Admin",
        "future-admin@example.com",
    )

    uid = invited["id"]

    promotion = client.patch(
        f"/users/{uid}/role",
        headers=hdr,
        json={
            "role": "ADMIN",
        },
    )

    assert promotion.status_code == 200, promotion.text

    # Ownership transfer must reject accounts
    # with an incomplete password setup.

    incomplete = client.post(
        "/company/transfer-ownership",
        headers=hdr,
        json={
            "new_owner_id": uid,
            "current_password": "OwnerPassword123!",
            "mfa_code": "123456",
        },
    )

    assert incomplete.status_code == 409, incomplete.text

    complete_password(
        client,
        invited,
        "NewAdminPassword123!",
    )

    target_header = login(
        client,
        invited["email"],
        "NewAdminPassword123!",
    )

    # Ownership transfer requires MFA enrollment.

    missing_mfa = client.post(
        "/company/transfer-ownership",
        headers=hdr,
        json={
            "new_owner_id": uid,
            "current_password": "OwnerPassword123!",
            "mfa_code": "123456",
        },
    )

    assert missing_mfa.status_code == 401, missing_mfa.text

    hdr, code = enable_owner_mfa(
        client,
        owner,
        hdr,
        monkeypatch,
    )

    # Reject incorrect current password.

    wrong_password = client.post(
        "/company/transfer-ownership",
        headers=hdr,
        json={
            "new_owner_id": uid,
            "current_password": "IncorrectPassword123!",
            "mfa_code": code,
        },
    )

    assert wrong_password.status_code == 401

    # Complete verified ownership transfer.

    transferred = client.post(
        "/company/transfer-ownership",
        headers=hdr,
        json={
            "new_owner_id": uid,
            "current_password": "OwnerPassword123!",
            "mfa_code": code,
        },
    )

    assert transferred.status_code == 204, transferred.text

    assert repo.find_user_by_id(
        owner.id
    ).role == UserRole.ADMIN

    new_owner_id = next(
        k for k in repo._users
        if str(k) == uid
    )

    assert repo.find_user_by_id(
        new_owner_id
    ).role == UserRole.OWNER

    owners = [
        user
        for user in repo._users.values()
        if user.company_id == owner.company_id
        and user.is_active
        and user.role == UserRole.OWNER
    ]

    assert len(owners) == 1

    # Previous access tokens must become invalid.

    assert client.get(
        "/account/profile",
        headers=hdr,
    ).status_code == 401

    assert client.get(
        "/account/profile",
        headers=target_header,
    ).status_code == 401
