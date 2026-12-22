
"""Company dashboard reuses existing role and tenant restrictions."""

from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.permissions import get_permissions
from app.core.security import (
    create_access_token,
    hash_password,
)
from app.main import app

from app.repositories.auth_repository import (
    FakeAuthRepository,
    get_fake_auth_repository,
)

from app.schemas.auth import UserRole


@pytest.fixture
def setup(monkeypatch):

    repo = FakeAuthRepository()

    monkeypatch.setitem(
        app.dependency_overrides,
        get_fake_auth_repository,
        lambda: repo,
    )

    monkeypatch.setattr(
        "app.core.security.get_jwt_secret",
        lambda: "test-dashboard-only-secret-at-least-32-bytes",
    )

    with TestClient(app) as client:
        yield client, repo


def seed(repo, role):

    company, user = repo.create_company_and_admin(
        company_name="Test Company",
        admin_full_name="Test User",
        email=f"{uuid4().hex}@example.com",
        password_hash=hash_password(
            "ExamplePassword123!"
        ),
    )

    user = replace(
        user,
        role=role,
    )

    repo._users[user.id] = user

    return company, user


def headers(user):

    return {
        "Authorization": "Bearer " + create_access_token(
            user_id=user.id,
            company_id=user.company_id,
            role=user.role.value,
        )
    }


@pytest.mark.parametrize(
    "role",
    [UserRole.OWNER, UserRole.ADMIN],
)
def test_dashboard_authorized_and_scoped(
    setup,
    role,
):

    client, repo = setup

    company, user = seed(repo, role)

    _, other = seed(
        repo,
        UserRole.OWNER,
    )

    login = client.post(
        "/auth/login",
        json={
            "email": user.email,
            "password": "ExamplePassword123!",
        },
    )

    assert login.status_code == 200

    token = login.json()["access_token"]

    result = client.get(
        "/admin/dashboard",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert result.status_code == 200

    body = result.json()

    assert body["scope"] == "COMPANY"

    assert body["page_path"] == "/admin/users"

    assert body["company"]["id"] == str(company.id)

    assert body["role"] == role.value

    assert body["permissions"] == get_permissions(role)

    assert body["users"]["total"] == 1

    assert body["users"]["items"][0]["id"] == str(user.id)

    assert str(other.id) not in result.text

    assert "password_hash" not in result.text

    assert "temporary_password" not in result.text

    assert "no-store" in result.headers["Cache-Control"]


@pytest.mark.parametrize(
    "role",
    [UserRole.MANAGER, UserRole.EMPLOYEE],
)
def test_dashboard_forbidden(setup, role):

    client, repo = setup

    _, user = seed(repo, role)

    result = client.get(
        "/admin/dashboard",
        headers=headers(user),
    )

    assert result.status_code == 403


def test_dashboard_requires_authentication(setup):

    client, _ = setup

    result = client.get("/admin/dashboard")

    assert result.status_code == 401


@pytest.mark.parametrize(
    "change",
    [
        {"is_active": False},
        {"role": UserRole.EMPLOYEE},
        {"must_change_password": True},
    ],
)
def test_dashboard_rejects_stale_credentials(
    setup,
    change,
):

    client, repo = setup

    _, user = seed(
        repo,
        UserRole.ADMIN,
    )

    token_headers = headers(user)

    repo._users[user.id] = replace(
        user,
        **change,
    )

    result = client.get(
        "/admin/dashboard",
        headers=token_headers,
    )

    assert result.status_code == 401
