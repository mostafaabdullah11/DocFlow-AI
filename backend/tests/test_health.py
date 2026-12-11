# ==========================================
# DOCFLOW AI - BACKEND HEALTH TESTS
# ==========================================

from collections.abc import Iterator

import pytest

from fastapi.testclient import TestClient

from app.main import app


# ==========================================
# TEST CLIENT FIXTURE
# ==========================================

@pytest.fixture
def client() -> Iterator[TestClient]:

    """
    Create a FastAPI test client.

    The context manager runs the
    application's lifespan events.

    No external web server is required.
    """

    with TestClient(app) as test_client:

        yield test_client


# ==========================================
# TEST 1 - HEALTH STATUS CODE
# ==========================================

def test_health_endpoint_returns_200(
    client: TestClient
):

    """
    Verify that GET /health
    returns HTTP 200 OK.
    """

    response = client.get(
        "/health"
    )

    assert response.status_code == 200


# ==========================================
# TEST 2 - HEALTH RESPONSE BODY
# ==========================================

def test_health_endpoint_response_body(
    client: TestClient
):

    """
    Verify that the health endpoint
    returns the agreed JSON response.
    """

    response = client.get(
        "/health"
    )

    expected_response = {
        "status": "ok"
    }

    assert response.json() == expected_response


# ==========================================
# TEST 3 - HEALTH DOES NOT REQUIRE AUTH
# ==========================================

def test_health_endpoint_is_public(
    client: TestClient
):

    """
    Verify that the health endpoint
    works without a JWT token.
    """

    response = client.get(
        "/health"
    )

    assert response.status_code == 200

    assert response.json()["status"] == "ok"


# ==========================================
# TEST 4 - ROOT ENDPOINT
# ==========================================

def test_root_endpoint(
    client: TestClient
):

    """
    Verify that the API root
    returns application information.
    """

    response = client.get(
        "/"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["application"] == app.title

    assert data["version"] == app.version

    assert data["status"] == "running"

    assert data["documentation"] == "/docs"

    assert data["health_check"] == "/health"


# ==========================================
# TEST 5 - SWAGGER DOCUMENTATION
# ==========================================

def test_swagger_documentation_available(
    client: TestClient
):

    """
    Verify that Swagger UI
    is available at /docs.
    """

    response = client.get(
        "/docs"
    )

    assert response.status_code == 200

    assert "text/html" in response.headers[
        "content-type"
    ]


# ==========================================
# TEST 6 - OPENAPI SCHEMA
# ==========================================

def test_openapi_schema_available(
    client: TestClient
):

    """
    Verify that FastAPI generates
    its OpenAPI schema successfully.
    """

    response = client.get(
        "/openapi.json"
    )

    assert response.status_code == 200

    data = response.json()

    assert "openapi" in data

    assert "info" in data

    assert "paths" in data


# ==========================================
# TEST 7 - AUTH ROUTERS REGISTERED
# ==========================================

def test_auth_routes_registered(
    client: TestClient
):

    """
    Verify that authentication
    endpoints exist in OpenAPI.
    """

    response = client.get(
        "/openapi.json"
    )

    paths = response.json()["paths"]

    assert "/auth/register-company" in paths

    assert "/auth/login" in paths

    assert "/auth/me" in paths

    assert "post" in paths[
        "/auth/register-company"
    ]

    assert "post" in paths[
        "/auth/login"
    ]

    assert "get" in paths[
        "/auth/me"
    ]


# ==========================================
# TEST 8 - USER ROUTERS REGISTERED
# ==========================================

def test_user_routes_registered(
    client: TestClient
):

    """
    Verify that user management
    endpoints are registered.
    """

    response = client.get(
        "/openapi.json"
    )

    paths = response.json()["paths"]

    assert "/users" in paths

    assert "get" in paths["/users"]

    assert "post" in paths["/users"]


# ==========================================
# TEST 9 - STANDARD 404 ERROR
# ==========================================

def test_unknown_route_returns_standard_error(
    client: TestClient
):

    """
    Verify that unknown routes
    use the standard error format.
    """

    response = client.get(
        "/route-that-does-not-exist"
    )

    assert response.status_code == 404

    expected_response = {
        "error": {
            "code": "NOT_FOUND",
            "message": "Not Found",
            "details": None,
        }
    }


    assert response.json() == expected_response


# ==========================================
# TEST 10 - CORS CONFIGURATION
# ==========================================

def test_cors_preflight_request(
    client: TestClient
):

    """
    Verify that the local React
    frontend is allowed to make
    requests to the Backend.
    """

    response = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET"
        }
    )

    assert response.status_code == 200

    assert (
        response.headers[
            "access-control-allow-origin"
        ]
        == "http://localhost:5173"
    )

def test_openapi_error_schema_contains_details(
    client: TestClient,
) -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200

    schema = response.json()

    error_schema = schema["components"]["schemas"][
        "APIErrorDetail"
    ]

    properties = error_schema["properties"]

    assert "code" in properties
    assert "message" in properties
    assert "details" in properties


def test_openapi_endpoints_use_standard_errors(
    client: TestClient,
) -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200

    schema = response.json()

    expected_ref = "#/components/schemas/APIError"

    endpoints = [
        ("/auth/login", "post"),
        ("/documents", "get"),
    ]

    for path, method in endpoints:
        responses = schema["paths"][path][method][
            "responses"
        ]

        for status in ("422", "default"):
            documented_schema = responses[status][
                "content"
            ]["application/json"]["schema"]

            assert documented_schema["$ref"] == expected_ref


def test_exported_openapi_is_synchronized():
    import json
    from pathlib import Path

    from app.main import app

    openapi_file = (
        Path(__file__).resolve().parents[2]
        / "docs"
        / "openapi.json"
    )

    assert openapi_file.is_file(), (
        "docs/openapi.json is missing."
    )

    saved_schema = json.loads(
        openapi_file.read_text(encoding="utf-8-sig")
    )

    current_schema = app.openapi()

    assert saved_schema == current_schema, (
        "docs/openapi.json is outdated. "
        "Regenerate it from the FastAPI application."
    )
