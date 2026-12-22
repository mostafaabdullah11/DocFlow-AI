"""
DocFlow AI - Authentication API Tests

Sprint 1 - Backend

This module tests the authentication and user management
API endpoints using FastAPI's TestClient.

Endpoints covered:
    POST /auth/register-company
    POST /auth/login
    GET  /auth/me
    POST /users
    GET  /users

Important:
    - Each test uses a fresh fake repository.
    - No real database is required.
    - No external API calls are made.
    - No real user accounts are created.
    - JWT tokens use a test-only secret.

Run later with:
    pytest tests/test_auth_api.py -v

Do not run until the project setup is complete.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app.main import app
from app.repositories.auth_repository import (
    FakeAuthRepository,
    get_fake_auth_repository,
)


# ============================================================
# 1. TEST CONFIGURATION
# ============================================================

TEST_JWT_SECRET = (
    "docflow-ai-test-secret-"
    "for-auth-api-tests-only-2026"
)

DEFAULT_ADMIN_PASSWORD = "AdminPass123!"
DEFAULT_EMPLOYEE_PASSWORD = "EmployeePass123!"


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    """
    Create an isolated FastAPI TestClient for each test.

    Every test receives:
        1. A fresh FakeAuthRepository.
        2. A test-only JWT secret.
        3. The actual FastAPI routes.
        4. Automatic cleanup of dependency overrides.

    This prevents test data from leaking between tests.
    """

    repository = FakeAuthRepository()

    previous_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[
        get_fake_auth_repository
    ] = lambda: repository

    monkeypatch.setattr(
        "app.core.security.get_jwt_secret",
        lambda: TEST_JWT_SECRET,
    )

    try:
        with TestClient(app) as test_client:
            yield test_client

    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(
            previous_overrides
        )


# ============================================================
# 2. HELPER FUNCTIONS
# ============================================================

def register_company(
    client: TestClient,
    company_name: str = "ABC Trading",
    admin_full_name: str = "Ahmed Admin",
    email: str = "admin@abc.com",
    password: str = DEFAULT_ADMIN_PASSWORD,
) -> Response:
    """
    Send a company registration request.

    Returns the complete HTTP response.
    """

    return client.post(
        "/auth/register-company",
        json={
            "company_name": company_name,
            "admin_full_name": admin_full_name,
            "email": email,
            "password": password,
        },
    )


def login_user(
    client: TestClient,
    email: str,
    password: str,
) -> Response:
    """
    Send a login request.

    Returns the complete HTTP response.
    """

    return client.post(
        "/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )


def get_access_token(
    client: TestClient,
    email: str,
    password: str,
) -> str:
    """
    Log in and extract the access token.

    The helper asserts that login succeeds.
    """

    response = login_user(
        client=client,
        email=email,
        password=password,
    )

    assert response.status_code == 200

    data = response.json()

    assert "access_token" in data
    assert data["token_type"] == "bearer"

    return data["access_token"]


def authorization_header(
    token: str,
) -> dict[str, str]:
    """
    Create a Bearer authorization header.
    """

    return {
        "Authorization": f"Bearer {token}"
    }


def create_employee(
    client: TestClient,
    admin_token: str,
    full_name: str = "Sara Employee",
    email: str = "sara@abc.com",
) -> Response:
    """
    Send an authenticated employee creation request.
    """

    return client.post(
        "/users",
        headers=authorization_header(
            admin_token
        ),
        json={
            "full_name": full_name,
            "email": email,
        },
    )


def complete_employee_password(client: TestClient, creation: Response) -> None:
    """Activate a newly created employee using its one-time credential."""
    assert creation.status_code == 201, creation.text
    data = creation.json()
    assert data["must_change_password"] is True
    temporary = data["temporary_password"]
    assert len(temporary) >= 12
    blocked = login_user(client, data["email"], temporary)
    assert blocked.status_code == 403, blocked.text
    completed = client.post(
        "/auth/complete-temporary-password",
        json={
            "email": data["email"],
            "temporary_password": temporary,
            "new_password": DEFAULT_EMPLOYEE_PASSWORD,
        },
    )
    assert completed.status_code == 204, completed.text


@pytest.fixture
def registered_admin(
    client: TestClient,
) -> dict[str, str]:
    """
    Register a company and log in as its admin.

    Returns:
        company_id
        admin_id
        admin_email
        admin_token
    """

    registration = register_company(client)

    assert registration.status_code == 201

    registration_data = registration.json()

    token = get_access_token(
        client=client,
        email="admin@abc.com",
        password=DEFAULT_ADMIN_PASSWORD,
    )

    return {
        "company_id": registration_data[
            "company"
        ]["id"],
        "admin_id": registration_data[
            "admin_user"
        ]["id"],
        "admin_email": "admin@abc.com",
        "admin_token": token,
    }


# ============================================================
# 3. COMPANY REGISTRATION TESTS
# ============================================================

def test_register_company_success(
    client: TestClient,
) -> None:
    """
    A valid request should register a company
    and create its first OWNER user.
    """

    response = register_company(client)

    assert response.status_code == 201

    data = response.json()

    assert "company" in data
    assert "admin_user" in data

    company = data["company"]
    admin = data["admin_user"]

    assert company["name"] == "ABC Trading"

    assert admin["full_name"] == "Ahmed Admin"
    assert admin["email"] == "admin@abc.com"
    assert admin["role"] == "OWNER"
    assert admin["is_active"] is True

    assert admin["company_id"] == company["id"]

    assert "id" in company
    assert "id" in admin

    assert "created_at" in company
    assert "created_at" in admin


def test_register_company_never_exposes_password(
    client: TestClient,
) -> None:
    """
    Passwords and password hashes must never
    appear in registration responses.
    """

    response = register_company(client)

    assert response.status_code == 201

    response_text = response.text.lower()

    assert "password_hash" not in response_text
    assert '"password"' not in response_text

    assert DEFAULT_ADMIN_PASSWORD not in response.text


def test_register_company_duplicate_email(
    client: TestClient,
) -> None:
    """
    Two registrations cannot use the same email.
    """

    first_response = register_company(client)

    assert first_response.status_code == 201

    second_response = register_company(
        client=client,
        company_name="Second Company",
        admin_full_name="Another Admin",
        email="admin@abc.com",
    )

    assert second_response.status_code == 409

    data = second_response.json()

    assert "error" in data
    assert data["error"]["code"] == "RESOURCE_CONFLICT"


def test_register_company_invalid_email(
    client: TestClient,
) -> None:
    """
    Registration must reject invalid email formats.
    """

    response = register_company(
        client=client,
        email="invalid-email",
    )

    assert response.status_code == 422

    data = response.json()

    assert "error" in data


def test_register_company_short_password(
    client: TestClient,
) -> None:
    """
    Registration must reject passwords
    shorter than the required minimum.
    """

    response = register_company(
        client=client,
        password="123",
    )

    assert response.status_code == 422


def test_register_company_missing_required_field(
    client: TestClient,
) -> None:
    """
    Registration must reject requests
    missing required fields.
    """

    response = client.post(
        "/auth/register-company",
        json={
            "company_name": "ABC Trading",
            "email": "admin@abc.com",
            "password": DEFAULT_ADMIN_PASSWORD,
        },
    )

    assert response.status_code == 422


# ============================================================
# 4. LOGIN TESTS
# ============================================================

def test_admin_login_success(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    Admin login should return a valid token
    and the admin's public information.
    """

    response = login_user(
        client=client,
        email=registered_admin["admin_email"],
        password=DEFAULT_ADMIN_PASSWORD,
    )

    assert response.status_code == 200

    data = response.json()

    assert "access_token" in data
    assert data["token_type"] == "bearer"

    assert isinstance(
        data["access_token"],
        str,
    )

    assert len(data["access_token"]) > 20

    assert data["user"]["role"] == "OWNER"

    assert data["user"]["company_id"] == (
        registered_admin["company_id"]
    )


def test_login_wrong_password(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    Login should reject an incorrect password.
    """

    response = login_user(
        client=client,
        email=registered_admin["admin_email"],
        password="WrongPassword123!",
    )

    assert response.status_code == 401

    assert "error" in response.json()


def test_login_unknown_email(
    client: TestClient,
) -> None:
    """
    Login should reject emails that are not registered.
    """

    response = login_user(
        client=client,
        email="unknown@example.com",
        password="SomePassword123!",
    )

    assert response.status_code == 401


def test_login_missing_password(
    client: TestClient,
) -> None:
    """
    Login must reject missing required fields.
    """

    response = client.post(
        "/auth/login",
        json={
            "email": "admin@abc.com",
        },
    )

    assert response.status_code == 422


def test_login_response_does_not_expose_password(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    Login must not expose password hashes
    or plaintext passwords.
    """

    response = login_user(
        client=client,
        email=registered_admin["admin_email"],
        password=DEFAULT_ADMIN_PASSWORD,
    )

    assert response.status_code == 200

    user_data = response.json()["user"]

    assert "password" not in user_data
    assert "password_hash" not in user_data


# ============================================================
# 5. CURRENT USER TESTS
# ============================================================

def test_get_current_user_success(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    A valid access token should return
    the authenticated user's information.
    """

    response = client.get(
        "/auth/me",
        headers=authorization_header(
            registered_admin["admin_token"]
        ),
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == (
        registered_admin["admin_id"]
    )

    assert data["email"] == (
        registered_admin["admin_email"]
    )

    assert data["company_id"] == (
        registered_admin["company_id"]
    )

    assert data["role"] == "OWNER"

    assert isinstance(data["permissions"], list)
    assert "profile:self" in data["permissions"]
    assert "users:manage" in data["permissions"]
    assert "users:manage_admins" in data["permissions"]

    assert "password_hash" not in data
    assert "password" not in data


def test_get_current_user_without_token(
    client: TestClient,
) -> None:
    """
    The current-user endpoint requires authentication.
    """

    response = client.get("/auth/me")

    assert response.status_code == 401

    assert "error" in response.json()


def test_get_current_user_invalid_token(
    client: TestClient,
) -> None:
    """
    Invalid JWT tokens must be rejected.
    """

    response = client.get(
        "/auth/me",
        headers=authorization_header(
            "this-is-not-a-valid-jwt"
        ),
    )

    assert response.status_code == 401


# ============================================================
# 6. EMPLOYEE CREATION TESTS
# ============================================================

def test_admin_can_create_employee(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    An ADMIN should be able to create
    a new employee in their company.
    """

    response = create_employee(
        client=client,
        admin_token=registered_admin[
            "admin_token"
        ],
    )

    assert response.status_code == 201

    data = response.json()

    assert data["full_name"] == "Sara Employee"
    assert data["email"] == "sara@abc.com"

    assert data["role"] == "EMPLOYEE"
    assert data["is_active"] is True

    assert data["company_id"] == (
        registered_admin["company_id"]
    )

    assert "id" in data
    assert "created_at" in data

    assert "password" not in data
    assert "password_hash" not in data
    assert data["must_change_password"] is True
    assert len(data["temporary_password"]) >= 12
    assert response.headers.get("Cache-Control") == "no-store"


def test_create_employee_without_token(
    client: TestClient,
) -> None:
    """
    Employee creation requires authentication.
    """

    response = client.post(
        "/users",
        json={
            "full_name": "Sara Employee",
            "email": "sara@abc.com",
        },
    )

    assert response.status_code == 401


def test_admin_cannot_create_duplicate_employee(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    An email address cannot be registered twice.
    """

    first_response = create_employee(
        client=client,
        admin_token=registered_admin[
            "admin_token"
        ],
    )

    assert first_response.status_code == 201

    second_response = create_employee(
        client=client,
        admin_token=registered_admin[
            "admin_token"
        ],
    )

    assert second_response.status_code == 409


def test_create_employee_invalid_email(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    Employee creation must validate email formats.
    """

    response = create_employee(
        client=client,
        admin_token=registered_admin[
            "admin_token"
        ],
        email="not-an-email",
    )

    assert response.status_code == 422


def test_admin_cannot_assign_role_from_request(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    An OWNER can create an ADMIN; an ADMIN cannot create another ADMIN.
    """

    created = client.post(
        "/users",
        headers=authorization_header(registered_admin["admin_token"]),
        json={
            "full_name": "Company Administrator",
            "email": "second-admin@abc.com",
            "role": "ADMIN",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["role"] == "ADMIN"

    complete_employee_password(client, created)

    admin_token = get_access_token(
        client, "second-admin@abc.com", DEFAULT_EMPLOYEE_PASSWORD,
    )

    response = client.post(
        "/users",
        headers=authorization_header(admin_token),
        json={
            "full_name": "Hacker User",
            "email": "hacker@abc.com",
            "role": "ADMIN",
        },
    )

    assert response.status_code == 403


def test_admin_cannot_assign_company_id_from_request(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    The company must be determined by
    the authenticated admin's identity.

    The request cannot choose another company.
    """

    response = client.post(
        "/users",
        headers=authorization_header(
            registered_admin["admin_token"]
        ),
        json={
            "full_name": "Another Employee",
            "email": "another@abc.com",
            "company_id": (
                "00000000-0000-0000-0000-000000000001"
            ),
        },
    )

    assert response.status_code == 422


# ============================================================
# 7. EMPLOYEE LOGIN AND PERMISSIONS
# ============================================================

def test_employee_can_login(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    A newly created employee should
    be able to log in.
    """

    creation = create_employee(
        client=client,
        admin_token=registered_admin[
            "admin_token"
        ],
    )

    assert creation.status_code == 201
    complete_employee_password(client, creation)

    response = login_user(
        client=client,
        email="sara@abc.com",
        password=DEFAULT_EMPLOYEE_PASSWORD,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["user"]["role"] == "EMPLOYEE"

    assert data["user"]["company_id"] == (
        registered_admin["company_id"]
    )

    assert "access_token" in data


def test_employee_cannot_create_another_employee(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    Only admins can create employees.

    An EMPLOYEE must receive HTTP 403.
    """

    creation = create_employee(
        client=client,
        admin_token=registered_admin[
            "admin_token"
        ],
    )

    assert creation.status_code == 201
    complete_employee_password(client, creation)

    employee_token = get_access_token(
        client=client,
        email="sara@abc.com",
        password=DEFAULT_EMPLOYEE_PASSWORD,
    )

    response = client.post(
        "/users",
        headers=authorization_header(
            employee_token
        ),
        json={
            "full_name": "New Employee",
            "email": "newemployee@abc.com",
        },
    )

    assert response.status_code == 403

    assert "error" in response.json()


def test_employee_cannot_list_company_users(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    An EMPLOYEE must not be allowed
    to list all company users.
    """

    creation = create_employee(
        client=client,
        admin_token=registered_admin[
            "admin_token"
        ],
    )

    assert creation.status_code == 201
    complete_employee_password(client, creation)

    employee_token = get_access_token(
        client=client,
        email="sara@abc.com",
        password=DEFAULT_EMPLOYEE_PASSWORD,
    )

    response = client.get(
        "/users",
        headers=authorization_header(
            employee_token
        ),
    )

    assert response.status_code == 403


def test_employee_can_access_own_profile(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    Employees may access their own
    profile through /auth/me.
    """

    creation = create_employee(
        client=client,
        admin_token=registered_admin[
            "admin_token"
        ],
    )

    assert creation.status_code == 201
    complete_employee_password(client, creation)

    employee_id = creation.json()["id"]

    employee_token = get_access_token(
        client=client,
        email="sara@abc.com",
        password=DEFAULT_EMPLOYEE_PASSWORD,
    )

    response = client.get(
        "/auth/me",
        headers=authorization_header(
            employee_token
        ),
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == employee_id
    assert data["email"] == "sara@abc.com"
    assert data["role"] == "EMPLOYEE"
    assert isinstance(data["permissions"], list)
    assert "profile:self" in data["permissions"]
    assert "users:manage" not in data["permissions"]


# ============================================================
# 8. COMPANY USER LIST TESTS
# ============================================================

def test_admin_can_list_company_users(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    An ADMIN should see the users
    belonging to their company.
    """

    admin_token = registered_admin[
        "admin_token"
    ]

    creation = create_employee(
        client=client,
        admin_token=admin_token,
    )

    assert creation.status_code == 201

    response = client.get(
        "/users",
        headers=authorization_header(
            admin_token
        ),
    )

    assert response.status_code == 200

    data = response.json()

    assert "items" in data
    assert "total" in data
    assert "page" in data
    assert "page_size" in data

    assert data["total"] == 2

    emails = {
        user["email"]
        for user in data["items"]
    }

    assert emails == {
        "admin@abc.com",
        "sara@abc.com",
    }


def test_list_company_users_requires_token(
    client: TestClient,
) -> None:
    """
    User listing requires an access token.
    """

    response = client.get("/users")

    assert response.status_code == 401


def test_admin_can_paginate_company_users(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    The user list supports page and page_size.
    """

    admin_token = registered_admin[
        "admin_token"
    ]

    first_employee = create_employee(
        client=client,
        admin_token=admin_token,
        full_name="First Employee",
        email="first@abc.com",
    )

    second_employee = create_employee(
        client=client,
        admin_token=admin_token,
        full_name="Second Employee",
        email="second@abc.com",
    )

    assert first_employee.status_code == 201
    assert second_employee.status_code == 201

    page_one = client.get(
        "/users",
        headers=authorization_header(
            admin_token
        ),
        params={
            "page": 1,
            "page_size": 2,
        },
    )

    page_two = client.get(
        "/users",
        headers=authorization_header(
            admin_token
        ),
        params={
            "page": 2,
            "page_size": 2,
        },
    )

    assert page_one.status_code == 200
    assert page_two.status_code == 200

    first_data = page_one.json()
    second_data = page_two.json()

    assert first_data["total"] == 3
    assert second_data["total"] == 3

    assert first_data["page"] == 1
    assert second_data["page"] == 2

    assert len(first_data["items"]) == 2
    assert len(second_data["items"]) == 1

    first_ids = {
        user["id"]
        for user in first_data["items"]
    }

    second_ids = {
        user["id"]
        for user in second_data["items"]
    }

    assert first_ids.isdisjoint(second_ids)

    assert len(
        first_ids | second_ids
    ) == 3


def test_invalid_pagination_is_rejected(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    Pagination parameters must be valid.
    """

    response = client.get(
        "/users",
        headers=authorization_header(
            registered_admin["admin_token"]
        ),
        params={
            "page": 0,
            "page_size": 10,
        },
    )

    assert response.status_code == 422


def test_user_list_does_not_expose_passwords(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    """
    List responses must never contain
    password hashes or plaintext passwords.
    """

    creation = create_employee(
        client=client,
        admin_token=registered_admin[
            "admin_token"
        ],
    )

    assert creation.status_code == 201

    response = client.get(
        "/users",
        headers=authorization_header(
            registered_admin["admin_token"]
        ),
    )

    assert response.status_code == 200

    for user in response.json()["items"]:
        assert "password" not in user
        assert "password_hash" not in user
        assert "temporary_password" not in user


# ============================================================
# 9. MULTI-TENANT ISOLATION TESTS
# ============================================================

def test_company_admin_only_sees_own_users(
    client: TestClient,
) -> None:
    """
    Verify company-level data isolation.

    Company A's admin must not see
    Company B's users, and vice versa.
    """

    # --------------------------------------------------------
    # Register Company A
    # --------------------------------------------------------

    company_a_response = register_company(
        client=client,
        company_name="Company A",
        admin_full_name="Admin A",
        email="admin@company-a.com",
    )

    assert company_a_response.status_code == 201

    company_a_id = company_a_response.json()[
        "company"
    ]["id"]

    token_a = get_access_token(
        client=client,
        email="admin@company-a.com",
        password=DEFAULT_ADMIN_PASSWORD,
    )

    # --------------------------------------------------------
    # Register Company B
    # --------------------------------------------------------

    company_b_response = register_company(
        client=client,
        company_name="Company B",
        admin_full_name="Admin B",
        email="admin@company-b.com",
    )

    assert company_b_response.status_code == 201

    company_b_id = company_b_response.json()[
        "company"
    ]["id"]

    token_b = get_access_token(
        client=client,
        email="admin@company-b.com",
        password=DEFAULT_ADMIN_PASSWORD,
    )

    assert company_a_id != company_b_id

    # --------------------------------------------------------
    # Create an employee in Company A
    # --------------------------------------------------------

    employee_a = create_employee(
        client=client,
        admin_token=token_a,
        full_name="Employee A",
        email="employee@company-a.com",
    )

    assert employee_a.status_code == 201

    # --------------------------------------------------------
    # Create an employee in Company B
    # --------------------------------------------------------

    employee_b = create_employee(
        client=client,
        admin_token=token_b,
        full_name="Employee B",
        email="employee@company-b.com",
    )

    assert employee_b.status_code == 201

    # --------------------------------------------------------
    # Get Company A users
    # --------------------------------------------------------

    users_a_response = client.get(
        "/users",
        headers=authorization_header(
            token_a
        ),
    )

    assert users_a_response.status_code == 200

    users_a = users_a_response.json()["items"]

    emails_a = {
        user["email"]
        for user in users_a
    }

    assert emails_a == {
        "admin@company-a.com",
        "employee@company-a.com",
    }

    assert all(
        user["company_id"] == company_a_id
        for user in users_a
    )

    # --------------------------------------------------------
    # Get Company B users
    # --------------------------------------------------------

    users_b_response = client.get(
        "/users",
        headers=authorization_header(
            token_b
        ),
    )

    assert users_b_response.status_code == 200

    users_b = users_b_response.json()["items"]

    emails_b = {
        user["email"]
        for user in users_b
    }

    assert emails_b == {
        "admin@company-b.com",
        "employee@company-b.com",
    }

    assert all(
        user["company_id"] == company_b_id
        for user in users_b
    )

    # --------------------------------------------------------
    # Final security checks
    # --------------------------------------------------------

    assert "employee@company-b.com" not in emails_a
    assert "employee@company-a.com" not in emails_b

    assert "admin@company-b.com" not in emails_a
    assert "admin@company-a.com" not in emails_b


# ============================================================
# 10. RESPONSE FORMAT TESTS
# ============================================================

def test_validation_error_has_standard_structure(
    client: TestClient,
) -> None:
    """
    Invalid input should return the project's
    standard error response structure.
    """

    response = client.post(
        "/auth/login",
        json={
            "email": "invalid-email",
            "password": "123",
        },
    )

    assert response.status_code == 422

    data: dict[str, Any] = response.json()

    assert "error" in data

    error = data["error"]

    assert "code" in error
    assert "message" in error

    assert isinstance(error["code"], str)
    assert isinstance(error["message"], str)


def test_unknown_endpoint_returns_standard_error(
    client: TestClient,
) -> None:
    """
    Unknown endpoints should return
    the standardized 404 error format.
    """

    response = client.get(
        "/endpoint-that-does-not-exist"
    )

    assert response.status_code == 404

    data = response.json()

    assert "error" in data
    assert "code" in data["error"]
    assert "message" in data["error"]




def test_employee_creation_rejects_client_supplied_password(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    for field in ("password", "temporary_password"):
        response = client.post(
            "/users",
            headers=authorization_header(registered_admin["admin_token"]),
            json={
                "full_name": "Injected Credential",
                "email": "injected@abc.com",
                field: DEFAULT_EMPLOYEE_PASSWORD,
            },
        )
        assert response.status_code == 422, response.text


def test_manager_creation_requires_approval_limit(
    client: TestClient,
    registered_admin: dict[str, str],
) -> None:
    headers = authorization_header(registered_admin["admin_token"])
    body = {
        "full_name": "Manager Example",
        "email": "manager@abc.com",
        "role": "MANAGER",
    }
    rejected = client.post("/users", headers=headers, json=body)
    assert rejected.status_code == 422, rejected.text
    created = client.post(
        "/users", headers=headers, json={**body, "approval_limit": "5000.00"}
    )
    assert created.status_code == 201, created.text
    assert created.json()["role"] == "MANAGER"
    assert float(created.json()["approval_limit"]) == 5000


# ============================================================
# END OF AUTHENTICATION API TESTS
# ============================================================