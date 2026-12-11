
"""BE-02-E observable API acceptance scenarios."""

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


# ==========================================
# TEST ENVIRONMENT
# ==========================================

@pytest.fixture
def case(monkeypatch):

    repo = FakeAuthRepository()

    previous = app.dependency_overrides.copy()

    app.dependency_overrides[
        get_fake_auth_repository
    ] = lambda: repo

    monkeypatch.setattr(
        "app.core.security.get_jwt_secret",
        lambda: "safe-test-only-be02e-secret-2026-very-long-value",
    )

    try:

        with TestClient(app) as client:
            yield client, repo

    finally:

        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


# ==========================================
# TEST HELPERS
# ==========================================

def register(client, repo, *, role=UserRole.OWNER):

    email = f"owner-{uuid4().hex}@example.org"

    response = client.post(
        "/auth/register-company",
        json={
            "company_name": "Company X",
            "admin_full_name": "Demo Owner",
            "email": email,
            "password": "OwnerPassword123!",
        },
    )

    assert response.status_code == 201, response.text

    uid = next(
        key for key, user in repo._users.items()
        if user.email == email
    )

    repo._users[uid] = replace(
        repo._users[uid],
        role=role,
    )

    return (
        login(client, email, "OwnerPassword123!"),
        repo._users[uid],
    )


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
            f"Bearer {response.json()['access_token']}"
    }


def invite(client, owner_header, email=None):

    email = email or f"employee-{uuid4().hex}@example.org"

    response = client.post(
        "/users/invite",
        headers=owner_header,
        json={
            "full_name": "Employee Example",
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

    return (
        email,
        data["id"],
        data["temporary_password"],
    )


def complete_password(
    client,
    email,
    temporary_password,
    new_password,
):

    response = client.post(
        "/auth/complete-temporary-password",
        json={
            "email": email,
            "temporary_password": temporary_password,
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

    setup = client.post(
        "/auth/mfa/setup",
        headers=header,
    )

    assert setup.status_code == 200, setup.text

    secret = setup.json()["secret"]

    enabled = client.post(
        "/auth/mfa/enable",
        headers=header,
        json={
            "code": totp(
                secret,
                timestamp=clock.now,
            ),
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

    verified = client.post(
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

    assert verified.status_code == 200, verified.text

    new_header = {
        "Authorization":
            f"Bearer {verified.json()['access_token']}"
    }

    clock.now += 30

    return (
        new_header,
        totp(secret, timestamp=clock.now),
    )


# ==========================================
# TEMPORARY PASSWORD TEST
# ==========================================

def test_temporary_credential_requires_change_before_login(
    case,
    monkeypatch,
):

    client, repo = case

    owner_header, _ = register(client, repo)

    # Use a deterministic, policy-compliant credential
    # to test rejection of password reuse reliably.
    monkeypatch.setattr(
        "app.services.employee_management_service."
        "EmployeeManagementService._temporary_password",
        staticmethod(lambda: "Temporary123!"),
    )

    email, employee_id, temporary_password = invite(
        client,
        owner_header,
    )

    response = client.post(
        "/auth/login",
        json={
            "email": email,
            "password": temporary_password,
        },
    )

    assert response.status_code == 403

    assert "access_token" not in response.text

    response = client.post(
        "/auth/complete-temporary-password",
        json={
            "email": email,
            "temporary_password": "wrongPassword",
            "new_password": "Permanent456!",
        },
    )

    assert response.status_code == 401

    response = client.post(
        "/auth/complete-temporary-password",
        json={
            "email": email,
            "temporary_password": temporary_password,
            "new_password": temporary_password,
        },
    )

    assert response.status_code == 409

    complete_password(
        client,
        email,
        temporary_password,
        "Permanent456!",
    )

    assert repo.find_user_by_email(
        email
    ).must_change_password is False

    assert client.post(
        "/auth/login",
        json={
            "email": email,
            "password": temporary_password,
        },
    ).status_code == 401

    employee_header = login(
        client,
        email,
        "Permanent456!",
    )

    assert client.get(
        "/account/profile",
        headers=employee_header,
    ).json()["id"] == employee_id


# ==========================================
# PASSWORD CHANGE AND SESSION REVOCATION
# ==========================================

def test_password_change_revokes_old_access_and_refresh(case):

    from app.api.auth import _dev_sessions
    from app.core.exceptions import AuthenticationError

    client, repo = case

    header, owner = register(client, repo)

    old_refresh = client.cookies.get("docflow_refresh")

    assert old_refresh

    assert client.post(
        "/account/change-password",
        headers=header,
        json={
            "current_password": "bad",
            "new_password": "ChangedPassword123!",
        },
    ).status_code == 401

    assert client.post(
        "/account/change-password",
        headers=header,
        json={
            "current_password": "OwnerPassword123!",
            "new_password": "OwnerPassword123!",
        },
    ).status_code == 409

    assert client.post(
        "/account/change-password",
        headers=header,
        json={
            "current_password": "OwnerPassword123!",
            "new_password": "ChangedPassword123!",
        },
    ).status_code == 204

    assert client.get(
        "/account/profile",
        headers=header,
    ).status_code == 401

    with pytest.raises(AuthenticationError):

        _dev_sessions.rotate(old_refresh)

    assert client.post(
        "/auth/login",
        json={
            "email": owner.email,
            "password": "OwnerPassword123!",
        },
    ).status_code == 401

    new_header = login(
        client,
        owner.email,
        "ChangedPassword123!",
    )

    assert client.get(
        "/account/profile",
        headers=new_header,
    ).status_code == 200


# ==========================================
# OWNER AND ADMIN PERMISSION BOUNDARIES
# ==========================================

def test_admin_cannot_manage_owner_or_admin(case):

    client, repo = case

    header, owner = register(client, repo)

    admin_email, admin_id, temporary_password = invite(
        client,
        header,
    )

    assert client.patch(
        f"/users/{admin_id}/role",
        headers=header,
        json={"role": "ADMIN"},
    ).status_code == 200

    complete_password(
        client,
        admin_email,
        temporary_password,
        "NewAdminPassword123!",
    )

    admin_header = login(
        client,
        admin_email,
        "NewAdminPassword123!",
    )

    assert client.patch(
        f"/users/{owner.id}/status",
        headers=admin_header,
        json={"is_active": False},
    ).status_code == 403

    assert client.patch(
        f"/users/{admin_id}/role",
        headers=admin_header,
        json={"role": "EMPLOYEE"},
    ).status_code == 403

    # An ADMIN cannot manage another ADMIN.

    _, second_admin_id, _ = invite(
        client,
        header,
    )

    assert client.patch(
        f"/users/{second_admin_id}/role",
        headers=header,
        json={"role": "ADMIN"},
    ).status_code == 200

    assert client.patch(
        f"/users/{second_admin_id}/status",
        headers=admin_header,
        json={"is_active": False},
    ).status_code == 403

    assert client.post(
        f"/users/{second_admin_id}/reset-password",
        headers=admin_header,
    ).status_code == 403

    assert client.post(
        "/company/transfer-ownership",
        headers=admin_header,
        json={
            "new_owner_id": admin_id,
            "current_password": "NewAdminPassword123!",
            "mfa_code": "123456",
        },
    ).status_code == 403


# ==========================================
# ROLE CHANGE AND ACCOUNT DEACTIVATION
# ==========================================

def test_role_change_and_deactivation_revoke_sessions(case):

    from app.api.auth import _dev_sessions
    from app.core.exceptions import AuthenticationError

    client, repo = case

    owner_header, _ = register(client, repo)

    email, uid, temporary_password = invite(
        client,
        owner_header,
    )

    complete_password(
        client,
        email,
        temporary_password,
        "Permanent456!",
    )

    user_header = login(
        client,
        email,
        "Permanent456!",
    )

    refresh = client.cookies.get("docflow_refresh")

    assert refresh

    response = client.patch(
        f"/users/{uid}/role",
        headers=owner_header,
        json={
            "role": "MANAGER",
            "approval_limit": "1000",
        },
    )

    assert response.status_code == 200, response.text

    assert response.json()["role"] == "MANAGER"

    assert client.get(
        "/account/profile",
        headers=user_header,
    ).status_code == 401

    with pytest.raises(AuthenticationError):

        _dev_sessions.rotate(refresh)

    user_header = login(
        client,
        email,
        "Permanent456!",
    )

    new_refresh = client.cookies.get("docflow_refresh")

    assert new_refresh

    assert client.patch(
        f"/users/{uid}/status",
        headers=owner_header,
        json={"is_active": False},
    ).status_code == 200

    assert client.get(
        "/account/profile",
        headers=user_header,
    ).status_code == 401

    with pytest.raises(AuthenticationError):

        _dev_sessions.rotate(new_refresh)

    assert client.post(
        "/auth/login",
        json={
            "email": email,
            "password": "Permanent456!",
        },
    ).status_code == 401

    # Reactivating an account must not restore old tokens.

    assert client.patch(
        f"/users/{uid}/status",
        headers=owner_header,
        json={"is_active": True},
    ).status_code == 200

    assert client.get(
        "/account/profile",
        headers=user_header,
    ).status_code == 401


# ==========================================
# PROFILE AND NOTIFICATION VALIDATION
# ==========================================

def test_invalid_profile_and_security_preferences(case):

    client, repo = case

    header, _ = register(client, repo)

    assert client.patch(
        "/account/profile",
        headers=header,
        json={},
    ).status_code == 409

    assert client.patch(
        "/account/profile",
        headers=header,
        json={"full_name": None},
    ).status_code == 422

    assert client.patch(
        "/account/profile",
        headers=header,
        json={"theme_preference": None},
    ).status_code == 422

    assert client.patch(
        "/account/profile",
        headers=header,
        json={"phone": "0123456789"},
    ).status_code == 200

    assert client.put(
        "/account/notification-preferences",
        headers=header,
        json={
            "event_code": "SECURITY_PASSWORD_RESET",
            "in_app_enabled": False,
        },
    ).status_code == 403


# ==========================================
# CROSS-COMPANY ACCESS PROTECTION
# ==========================================

def test_cross_company_owner_is_not_visible(case):

    client, repo = case

    owner_header, _ = register(client, repo)

    _, member_id, _ = invite(
        client,
        owner_header,
    )

    other_header, _ = register(client, repo)

    scenarios = (
        (
            f"/users/{member_id}",
            "GET",
            None,
        ),
        (
            f"/users/{member_id}",
            "PATCH",
            {"full_name": "Unauthorized Update"},
        ),
        (
            f"/users/{member_id}/status",
            "PATCH",
            {"is_active": False},
        ),
        (
            f"/users/{member_id}/role",
            "PATCH",
            {
                "role": "MANAGER",
                "approval_limit": "400",
            },
        ),
        (
            f"/users/{member_id}/reset-password",
            "POST",
            None,
        ),
        (
            f"/users/{member_id}/revoke-sessions",
            "POST",
            None,
        ),
    )

    for route, method, body in scenarios:

        result = client.request(
            method,
            route,
            headers=other_header,
            json=body,
        )

        assert result.status_code == 404, (
            route,
            result.text,
        )


# ==========================================
# OWNERSHIP TRANSFER
# ==========================================

def test_owner_transfer_atomic_and_access_control(
    case,
    monkeypatch,
):

    client, repo = case

    header, old_owner = register(client, repo)

    email, target_id, temporary_password = invite(
        client,
        header,
    )

    # EMPLOYEE cannot become OWNER directly.

    assert client.post(
        "/company/transfer-ownership",
        headers=header,
        json={
            "new_owner_id": target_id,
            "current_password": "OwnerPassword123!",
            "mfa_code": "123456",
        },
    ).status_code == 409

    assert client.patch(
        f"/users/{target_id}/role",
        headers=header,
        json={"role": "ADMIN"},
    ).status_code == 200

    complete_password(
        client,
        email,
        temporary_password,
        "NewAdminPassword123!",
    )

    target_header = login(
        client,
        email,
        "NewAdminPassword123!",
    )

    # MFA is mandatory for ownership transfer.

    assert client.post(
        "/company/transfer-ownership",
        headers=header,
        json={
            "new_owner_id": target_id,
            "current_password": "OwnerPassword123!",
            "mfa_code": "123456",
        },
    ).status_code == 401

    header, code = enable_owner_mfa(
        client,
        old_owner,
        header,
        monkeypatch,
    )

    # Reject an incorrect MFA code.

    wrong_code = (
        f"{(int(code) + 1) % 1_000_000:06d}"
    )

    assert client.post(
        "/company/transfer-ownership",
        headers=header,
        json={
            "new_owner_id": target_id,
            "current_password": "OwnerPassword123!",
            "mfa_code": wrong_code,
        },
    ).status_code == 401

    # Confirm that a failed transfer does not modify ownership.

    assert repo.find_user_by_id(
        old_owner.id
    ).role == UserRole.OWNER

    result = client.post(
        "/company/transfer-ownership",
        headers=header,
        json={
            "new_owner_id": target_id,
            "current_password": "OwnerPassword123!",
            "mfa_code": code,
        },
    )

    assert result.status_code == 204, result.text

    assert client.get(
        "/account/profile",
        headers=header,
    ).status_code == 401

    assert client.get(
        "/account/profile",
        headers=target_header,
    ).status_code == 401

    owners = [
        user for user in repo._users.values()
        if user.company_id == old_owner.company_id
        and user.is_active
        and user.role == UserRole.OWNER
    ]

    assert len(owners) == 1

    assert str(owners[0].id) == target_id

    assert repo.find_user_by_id(
        old_owner.id
    ).role == UserRole.ADMIN
