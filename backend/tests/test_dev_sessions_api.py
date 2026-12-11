"""API contract tests for in-memory development session endpoints."""

import pytest
from fastapi.testclient import TestClient

from app.api.auth import _dev_sessions
from app.main import app
from app.repositories.auth_repository import FakeAuthRepository, get_fake_auth_repository
from app.core import security
from app.core.exceptions import AuthenticationError


def test_refresh_rotation_and_logout(monkeypatch):
    repository = FakeAuthRepository()
    monkeypatch.setattr(
        security, "get_jwt_secret",
        lambda: "dev-only-super-long-test-secret-1234567890",
    )
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_fake_auth_repository] = lambda: repository
    try:
        with TestClient(app) as client:
            registered = client.post("/auth/register-company", json={
                "company_name": "Dev Company",
                "admin_full_name": "Dev Admin",
                "email": "dev@example.com",
                "password": "DevStrongPassword123!",
            })
            assert registered.status_code == 201
            login = client.post("/auth/login", json={
                "email": "dev@example.com", "password": "DevStrongPassword123!"
            })
            assert login.status_code == 200
            original = client.cookies["docflow_refresh"]
            csrf = client.cookies["docflow_csrf"]
            assert client.post("/auth/refresh").status_code == 403
            refreshed = client.post(
                "/auth/refresh", headers={"X-CSRF-Token": csrf}
            )
            assert refreshed.status_code == 200
            assert refreshed.json()["token_type"] == "bearer"
            assert client.cookies["docflow_refresh"] != original
            # Previous refresh value must never be reusable.
            with pytest.raises(AuthenticationError):
                _dev_sessions.rotate(original)
            csrf = client.cookies["docflow_csrf"]
            assert client.post(
                "/auth/logout", headers={"X-CSRF-Token": csrf}
            ).status_code == 204
            assert "docflow_refresh" not in client.cookies
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
