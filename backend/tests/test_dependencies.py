"""
DocFlow AI - Dependencies Tests
Sprint 1 - Backend

Tests:
    - Required Bearer tokens
    - Optional Bearer tokens
    - Authorization headers
    - Pagination
    - Invalid query parameters
    - Settings dependency injection

No real JWT validation or database connection is required.
"""

from collections.abc import Iterator

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings

from app.core.dependencies import (
    BearerTokenDep,
    OptionalBearerTokenDep,
    PaginationDep,
    PaginationParams,
    SettingsDep,
    get_app_settings,
)

from app.core.exceptions import (
    register_exception_handlers,
)


# ============================================================
# 1. CONSTANTS
# ============================================================

TEST_BEARER_TOKEN = "test-access-token-123456789"

TEST_APP_NAME = "DocFlow AI Dependency Tests"


# ============================================================
# 2. TEST APPLICATION
# ============================================================

@pytest.fixture
def test_app() -> FastAPI:
    application = FastAPI(
        title=TEST_APP_NAME,
    )

    register_exception_handlers(application)

    # --------------------------------------------------------
    # Required token
    # --------------------------------------------------------

    @application.get("/required-token")
    def required_token_endpoint(
        token: BearerTokenDep,
    ):
        return {
            "token": token,
            "authenticated_header": True,
        }

    # --------------------------------------------------------
    # Optional token
    # --------------------------------------------------------

    @application.get("/optional-token")
    def optional_token_endpoint(
        token: OptionalBearerTokenDep,
    ):
        return {
            "token": token,
            "has_token": token is not None,
        }

    # --------------------------------------------------------
    # Pagination
    # --------------------------------------------------------

    @application.get("/pagination")
    def pagination_endpoint(
        pagination: PaginationDep,
    ):
        return {
            "page": pagination.page,
            "page_size": pagination.page_size,
            "offset": pagination.offset,
            "limit": pagination.limit,
        }

    # --------------------------------------------------------
    # Application settings
    # --------------------------------------------------------

    @application.get("/settings")
    def settings_endpoint(
        settings: SettingsDep,
    ):
        return {
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "app_env": settings.APP_ENV,
            "is_production": settings.is_production,
        }

    # --------------------------------------------------------
    # Override the actual settings dependency
    # --------------------------------------------------------

    def override_settings() -> Settings:
        return Settings(
            _env_file=None,
            APP_NAME=TEST_APP_NAME,
            APP_ENV="development",
            DATABASE_URL=None,
            JWT_SECRET=None,
        )

    application.dependency_overrides[
        get_app_settings
    ] = override_settings

    return application


# ============================================================
# 3. TEST CLIENT
# ============================================================

@pytest.fixture
def client(
    test_app: FastAPI,
) -> Iterator[TestClient]:
    with TestClient(test_app) as test_client:
        yield test_client


# ============================================================
# 4. HELPERS
# ============================================================

def bearer_header(
    token: str = TEST_BEARER_TOKEN,
) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}"
    }


def assert_standard_error(
    response,
    expected_status_code: int,
) -> None:
    assert response.status_code == expected_status_code

    data = response.json()

    assert "error" in data
    assert "code" in data["error"]
    assert "message" in data["error"]


# ============================================================
# 5. REQUIRED TOKEN TESTS
# ============================================================

def test_required_token_accepts_bearer(
    client: TestClient,
) -> None:
    response = client.get(
        "/required-token",
        headers=bearer_header(),
    )

    assert response.status_code == 200

    assert response.json() == {
        "token": TEST_BEARER_TOKEN,
        "authenticated_header": True,
    }


def test_required_token_rejects_missing_header(
    client: TestClient,
) -> None:
    response = client.get("/required-token")

    assert_standard_error(response, 401)


@pytest.mark.parametrize(
    "authorization",
    [
        "Basic abc123",
        "Custom abc123",
        "Bearer ",
    ],
)
def test_required_token_rejects_invalid_headers(
    client: TestClient,
    authorization: str,
) -> None:
    response = client.get(
        "/required-token",
        headers={
            "Authorization": authorization,
        },
    )

    assert_standard_error(response, 401)


def test_required_token_preserves_value(
    client: TestClient,
) -> None:
    custom_token = "custom.token.value"

    response = client.get(
        "/required-token",
        headers=bearer_header(custom_token),
    )

    assert response.status_code == 200
    assert response.json()["token"] == custom_token


def test_bearer_dependency_only_extracts_token(
    client: TestClient,
) -> None:
    """
    Token signature verification happens
    in the Authentication Service.
    """

    invalid_jwt = "not.a.valid.jwt"

    response = client.get(
        "/required-token",
        headers=bearer_header(invalid_jwt),
    )

    assert response.status_code == 200
    assert response.json()["token"] == invalid_jwt


def test_required_token_ignores_query_parameter(
    client: TestClient,
) -> None:
    response = client.get(
        "/required-token",
        params={
            "token": TEST_BEARER_TOKEN,
        },
    )

    assert_standard_error(response, 401)


# ============================================================
# 6. OPTIONAL TOKEN TESTS
# ============================================================

def test_optional_token_allows_missing_header(
    client: TestClient,
) -> None:
    response = client.get("/optional-token")

    assert response.status_code == 200

    assert response.json() == {
        "token": None,
        "has_token": False,
    }


def test_optional_token_accepts_bearer(
    client: TestClient,
) -> None:
    response = client.get(
        "/optional-token",
        headers=bearer_header(),
    )

    assert response.status_code == 200

    assert response.json() == {
        "token": TEST_BEARER_TOKEN,
        "has_token": True,
    }


def test_optional_token_ignores_basic_auth(
    client: TestClient,
) -> None:
    response = client.get(
        "/optional-token",
        headers={
            "Authorization": "Basic abc123",
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "token": None,
        "has_token": False,
    }


def test_optional_token_preserves_custom_value(
    client: TestClient,
) -> None:
    custom_token = "optional-test-token"

    response = client.get(
        "/optional-token",
        headers=bearer_header(custom_token),
    )

    assert response.status_code == 200
    assert response.json()["token"] == custom_token


# ============================================================
# 7. PAGINATION DEFAULTS
# ============================================================

def test_pagination_defaults(
    client: TestClient,
) -> None:
    response = client.get("/pagination")

    assert response.status_code == 200

    assert response.json() == {
        "page": 1,
        "page_size": 20,
        "offset": 0,
        "limit": 20,
    }


# ============================================================
# 8. CUSTOM PAGINATION
# ============================================================

@pytest.mark.parametrize(
    ("page", "page_size", "expected_offset"),
    [
        (1, 10, 0),
        (2, 10, 10),
        (3, 15, 30),
        (4, 25, 75),
        (5, 20, 80),
        (100, 10, 990),
    ],
)
def test_pagination_calculates_offset(
    client: TestClient,
    page: int,
    page_size: int,
    expected_offset: int,
) -> None:
    response = client.get(
        "/pagination",
        params={
            "page": page,
            "page_size": page_size,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["page"] == page
    assert data["page_size"] == page_size
    assert data["offset"] == expected_offset
    assert data["limit"] == page_size


# ============================================================
# 9. INVALID PAGINATION
# ============================================================

@pytest.mark.parametrize(
    ("page", "page_size"),
    [
        (0, 10),
        (-5, 10),
        (1, 0),
        (1, -10),
        ("hello", 10),
        (1, "large"),
        (1, 101),
    ],
)
def test_pagination_rejects_invalid_values(
    client: TestClient,
    page,
    page_size,
) -> None:
    response = client.get(
        "/pagination",
        params={
            "page": page,
            "page_size": page_size,
        },
    )

    assert_standard_error(response, 422)


# ============================================================
# 10. DIRECT PAGINATION OBJECT TESTS
# ============================================================

@pytest.mark.parametrize(
    ("page", "page_size", "expected_offset"),
    [
        (1, 20, 0),
        (5, 10, 40),
        (25, 20, 480),
    ],
)
def test_pagination_params_object(
    page: int,
    page_size: int,
    expected_offset: int,
) -> None:
    pagination = PaginationParams(
        page=page,
        page_size=page_size,
    )

    assert pagination.page == page
    assert pagination.page_size == page_size
    assert pagination.offset == expected_offset
    assert pagination.limit == page_size


# ============================================================
# 11. SETTINGS DEPENDENCY TESTS
# ============================================================

def test_settings_dependency_returns_app_name(
    client: TestClient,
) -> None:
    response = client.get("/settings")

    assert response.status_code == 200

    assert response.json()["app_name"] == (
        TEST_APP_NAME
    )


def test_settings_dependency_returns_version(
    client: TestClient,
) -> None:
    response = client.get("/settings")

    assert response.status_code == 200

    assert isinstance(
        response.json()["app_version"],
        str,
    )


def test_settings_dependency_uses_development(
    client: TestClient,
) -> None:
    response = client.get("/settings")

    assert response.status_code == 200

    data = response.json()

    assert data["app_env"] == "development"
    assert data["is_production"] is False


def test_settings_dependency_does_not_expose_secrets(
    client: TestClient,
) -> None:
    response = client.get("/settings")

    assert response.status_code == 200

    data = response.json()

    assert "JWT_SECRET" not in data
    assert "DATABASE_URL" not in data
    assert "jwt_secret" not in data
    assert "database_url" not in data


# ============================================================
# END OF DEPENDENCIES TESTS
# ============================================================