"""
DocFlow AI - Exception Handling Tests
Sprint 1 - Backend

Tests:
    - AppException
    - AuthenticationError
    - PermissionDeniedError
    - ResourceNotFoundError
    - ResourceConflictError
    - HTTPException
    - RequestValidationError
    - Unexpected server exceptions
    - Standard JSON error structure

Uses an isolated FastAPI application.
No database or external service is required.
"""

from collections.abc import Iterator
from typing import Annotated

import pytest

from fastapi import (
    FastAPI,
    HTTPException,
    Query,
)

from fastapi.testclient import TestClient

from pydantic import (
    BaseModel,
    Field,
)

from app.core.exceptions import (
    AIServiceError,
    AppException,
    AuthenticationError,
    DocumentProcessingError,
    FileTooLargeError,
    InvalidDocumentTypeError,
    InvalidFileTypeError,
    PermissionDeniedError,
    ResourceConflictError,
    ResourceNotFoundError,
    TooManyPagesError,
    register_exception_handlers,
)


# ============================================================
# 1. TEST CONSTANTS
# ============================================================

TEST_ERROR_CODE = "TEST_ERROR"

TEST_ERROR_MESSAGE = (
    "This is a test application error."
)

PRIVATE_SERVER_ERROR = (
    "PRIVATE_DATABASE_PASSWORD_SHOULD_NOT_LEAK"
)


# ============================================================
# 2. TEST REQUEST MODEL
# ============================================================

class ExampleRequest(BaseModel):
    name: str = Field(
        min_length=3,
    )

    quantity: int = Field(
        gt=0,
    )


# ============================================================
# 3. TEST APPLICATION
# ============================================================

@pytest.fixture
def test_app() -> FastAPI:
    application = FastAPI(
        title="DocFlow AI Exception Tests",
    )

    register_exception_handlers(application)

    # --------------------------------------------------------
    # Custom AppException
    # --------------------------------------------------------

    @application.get("/app-error")
    def raise_app_error():
        raise AppException(
            code=TEST_ERROR_CODE,
            message=TEST_ERROR_MESSAGE,
            status_code=418,
        )

    # --------------------------------------------------------
    # Authentication
    # --------------------------------------------------------

    @application.get("/auth-error")
    def raise_authentication_error():
        raise AuthenticationError(
            message="Authentication required"
        )

    # --------------------------------------------------------
    # Permission denied
    # --------------------------------------------------------

    @application.get("/permission-error")
    def raise_permission_error():
        raise PermissionDeniedError(
            message="Admin access required"
        )

    # --------------------------------------------------------
    # Resource not found
    # --------------------------------------------------------

    @application.get("/resource-not-found")
    def raise_not_found_error():
        raise ResourceNotFoundError(
            resource="Requested resource"
        )

    # --------------------------------------------------------
    # Resource conflict
    # --------------------------------------------------------

    @application.get("/resource-conflict")
    def raise_conflict_error():
        raise ResourceConflictError(
            message="Email already registered"
        )

    # --------------------------------------------------------
    # Standard HTTPException
    # --------------------------------------------------------

    @application.get("/http-error/{status_code}")
    def raise_http_error(
        status_code: int,
    ):
        raise HTTPException(
            status_code=status_code,
            detail="Example HTTP error",
        )

    # --------------------------------------------------------
    # Request body validation
    # --------------------------------------------------------

    @application.post("/validate-body")
    def validate_request_body(
        payload: ExampleRequest,
    ):
        return {
            "name": payload.name,
            "quantity": payload.quantity,
        }

    # --------------------------------------------------------
    # Query parameter validation
    # --------------------------------------------------------

    @application.get("/validate-query")
    def validate_query_parameter(
        count: Annotated[
            int,
            Query(ge=1),
        ],
    ):
        return {
            "count": count,
        }

    # --------------------------------------------------------
    # Unexpected server error
    # --------------------------------------------------------

    @application.get("/unexpected-error")
    def raise_unexpected_error():
        raise RuntimeError(
            PRIVATE_SERVER_ERROR
        )

    # --------------------------------------------------------
    # Successful endpoint
    # --------------------------------------------------------

    @application.get("/success")
    def success_endpoint():
        return {
            "status": "ok",
        }

    return application


# ============================================================
# 4. TEST CLIENT
# ============================================================

@pytest.fixture
def client(
    test_app: FastAPI,
) -> Iterator[TestClient]:
    """
    Disable exception propagation to pytest
    so HTTP 500 responses can be inspected.
    """

    with TestClient(
        test_app,
        raise_server_exceptions=False,
    ) as test_client:
        yield test_client


# ============================================================
# 5. ERROR RESPONSE HELPER
# ============================================================

def assert_standard_error_response(
    response,
    expected_status_code: int,
) -> dict:
    """
    Expected structure:

    {
        "error": {
            "code": "...",
            "message": "...",
            "details": null
        }
    }
    """

    assert response.status_code == (
        expected_status_code
    )

    assert response.headers[
        "content-type"
    ].startswith("application/json")

    data = response.json()

    assert isinstance(data, dict)
    assert "error" in data

    error = data["error"]

    assert isinstance(error, dict)

    assert set(error.keys()) == {
        "code",
        "message",
        "details",
    }

    assert isinstance(error["code"], str)
    assert isinstance(error["message"], str)

    assert error["code"].strip()
    assert error["message"].strip()

    return error


# ============================================================
# 6. APP EXCEPTION TESTS
# ============================================================

def test_app_exception_is_exception() -> None:
    error = AppException(
        code=TEST_ERROR_CODE,
        message=TEST_ERROR_MESSAGE,
        status_code=418,
    )

    assert isinstance(error, Exception)


def test_app_exception_stores_code() -> None:
    error = AppException(
        code=TEST_ERROR_CODE,
        message=TEST_ERROR_MESSAGE,
        status_code=418,
    )

    assert error.code == TEST_ERROR_CODE


def test_app_exception_stores_message() -> None:
    error = AppException(
        code=TEST_ERROR_CODE,
        message=TEST_ERROR_MESSAGE,
        status_code=418,
    )

    assert error.message == TEST_ERROR_MESSAGE


def test_app_exception_stores_status() -> None:
    error = AppException(
        code=TEST_ERROR_CODE,
        message=TEST_ERROR_MESSAGE,
        status_code=418,
    )

    assert error.status_code == 418


def test_custom_app_exception_response(
    client: TestClient,
) -> None:
    response = client.get("/app-error")

    error = assert_standard_error_response(
        response,
        expected_status_code=418,
    )

    assert error["code"] == TEST_ERROR_CODE
    assert error["message"] == TEST_ERROR_MESSAGE


# ============================================================
# 7. AUTHENTICATION AND AUTHORIZATION
# ============================================================

def test_authentication_error_returns_401(
    client: TestClient,
) -> None:
    response = client.get("/auth-error")

    error = assert_standard_error_response(
        response,
        expected_status_code=401,
    )

    assert error["code"] == (
        "AUTHENTICATION_FAILED"
    )


def test_permission_error_returns_403(
    client: TestClient,
) -> None:
    response = client.get("/permission-error")

    error = assert_standard_error_response(
        response,
        expected_status_code=403,
    )

    assert error["code"] == "PERMISSION_DENIED"


# ============================================================
# 8. RESOURCE ERRORS
# ============================================================

def test_resource_not_found_returns_404(
    client: TestClient,
) -> None:
    response = client.get("/resource-not-found")

    error = assert_standard_error_response(
        response,
        expected_status_code=404,
    )

    assert error["code"] == "RESOURCE_NOT_FOUND"

    assert error["message"] == (
        "Requested resource was not found."
    )


def test_unknown_route_returns_404(
    client: TestClient,
) -> None:
    response = client.get(
        "/endpoint-that-does-not-exist"
    )

    assert_standard_error_response(
        response,
        expected_status_code=404,
    )


def test_resource_conflict_returns_409(
    client: TestClient,
) -> None:
    response = client.get("/resource-conflict")

    error = assert_standard_error_response(
        response,
        expected_status_code=409,
    )

    assert error["code"] == "RESOURCE_CONFLICT"


# ============================================================
# 9. STANDARD HTTP EXCEPTIONS
# ============================================================

@pytest.mark.parametrize(
    "status_code",
    [
        400,
        401,
        403,
        404,
        405,
        409,
        422,
        429,
    ],
)
def test_http_exceptions_preserve_status(
    client: TestClient,
    status_code: int,
) -> None:
    response = client.get(
        f"/http-error/{status_code}"
    )

    assert_standard_error_response(
        response,
        expected_status_code=status_code,
    )


def test_http_exception_preserves_message(
    client: TestClient,
) -> None:
    response = client.get("/http-error/400")

    error = assert_standard_error_response(
        response,
        expected_status_code=400,
    )

    assert error["message"] == "Example HTTP error"


def test_wrong_http_method_returns_405(
    client: TestClient,
) -> None:
    response = client.post("/success")

    assert_standard_error_response(
        response,
        expected_status_code=405,
    )


# ============================================================
# 10. VALID REQUEST BODY
# ============================================================

def test_valid_request_body_succeeds(
    client: TestClient,
) -> None:
    response = client.post(
        "/validate-body",
        json={
            "name": "Test Document",
            "quantity": 3,
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "name": "Test Document",
        "quantity": 3,
    }


# ============================================================
# 11. INVALID REQUEST BODY
# ============================================================

@pytest.mark.parametrize(
    "request_body",
    [
        {
            "name": "Test Document",
        },
        {
            "name": "A",
            "quantity": 3,
        },
        {
            "name": "Test Document",
            "quantity": "not-a-number",
        },
        {
            "name": "Test Document",
            "quantity": -5,
        },
        {},
    ],
)
def test_invalid_body_returns_422(
    client: TestClient,
    request_body: dict,
) -> None:
    response = client.post(
        "/validate-body",
        json=request_body,
    )

    error = assert_standard_error_response(
        response,
        expected_status_code=422,
    )

    assert error["code"] == "VALIDATION_ERROR"


# ============================================================
# 12. QUERY PARAMETER VALIDATION
# ============================================================

def test_valid_query_parameter_succeeds(
    client: TestClient,
) -> None:
    response = client.get(
        "/validate-query",
        params={
            "count": 5,
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "count": 5,
    }


@pytest.mark.parametrize(
    "query_params",
    [
        {"count": 0},
        {"count": -5},
        {"count": "invalid"},
        {},
    ],
)
def test_invalid_query_returns_422(
    client: TestClient,
    query_params: dict,
) -> None:
    response = client.get(
        "/validate-query",
        params=query_params,
    )

    assert_standard_error_response(
        response,
        expected_status_code=422,
    )


# ============================================================
# 13. UNEXPECTED SERVER ERRORS
# ============================================================

def test_unexpected_error_returns_500(
    client: TestClient,
) -> None:
    response = client.get("/unexpected-error")

    error = assert_standard_error_response(
        response,
        expected_status_code=500,
    )

    assert error["code"] == (
        "INTERNAL_SERVER_ERROR"
    )


def test_server_error_does_not_leak_secrets(
    client: TestClient,
) -> None:
    response = client.get("/unexpected-error")

    assert response.status_code == 500

    assert (
        PRIVATE_SERVER_ERROR
        not in response.text
    )


# ============================================================
# 14. EXCEPTION INHERITANCE
# ============================================================

@pytest.mark.parametrize(
    "exception_class",
    [
        AuthenticationError,
        PermissionDeniedError,
        ResourceNotFoundError,
        ResourceConflictError,
        InvalidDocumentTypeError,
        InvalidFileTypeError,
        FileTooLargeError,
        TooManyPagesError,
        DocumentProcessingError,
        AIServiceError,
    ],
)
def test_custom_errors_inherit_from_app_exception(
    exception_class: type,
) -> None:
    assert issubclass(
        exception_class,
        AppException,
    )


# ============================================================
# 15. RESPONSE CONSISTENCY
# ============================================================

@pytest.mark.parametrize(
    ("endpoint", "expected_status"),
    [
        ("/auth-error", 401),
        ("/permission-error", 403),
        ("/resource-not-found", 404),
        ("/resource-conflict", 409),
        ("/http-error/400", 400),
        ("/http-error/422", 422),
    ],
)
def test_errors_use_same_json_structure(
    client: TestClient,
    endpoint: str,
    expected_status: int,
) -> None:
    response = client.get(endpoint)

    error = assert_standard_error_response(
        response,
        expected_status_code=expected_status,
    )

    assert set(error.keys()) == {
        "code",
        "message",
        "details",
    }


def test_success_is_not_wrapped_as_error(
    client: TestClient,
) -> None:
    response = client.get("/success")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "ok"
    assert "error" not in data


# ============================================================
# 16. OPTIONAL DETAILS AND SAFE VALIDATION DIAGNOSTICS
# ============================================================


def test_standard_error_has_null_details(
    client: TestClient,
) -> None:
    response = client.get("/resource-not-found")

    error = assert_standard_error_response(
        response,
        expected_status_code=404,
    )

    assert error["details"] is None


def test_app_exception_accepts_structured_details() -> None:
    error = AppException(
        code="TEST_WITH_DETAILS",
        message="A test issue occurred.",
        status_code=409,
        details={"reason": "REVISION_MISMATCH"},
    )

    assert error.details == {"reason": "REVISION_MISMATCH"}


def test_validation_details_do_not_leak_input(
    client: TestClient,
) -> None:
    secret = "PRIVATE_INPUT_DO_NOT_EXPOSE"

    response = client.post(
        "/validate-body",
        json={
            "name": "Test Document",
            "quantity": secret,
        },
    )

    error = assert_standard_error_response(
        response,
        expected_status_code=422,
    )

    assert error["code"] == "VALIDATION_ERROR"
    assert secret not in response.text

    issues = error["details"]["issues"]

    assert any(
        issue["field"] == "body.quantity"
        and issue["type"] == "int_parsing"
        for issue in issues
    )


def test_query_validation_reports_field_without_input(
    client: TestClient,
) -> None:
    secret = "PRIVATE_QUERY_INPUT"

    response = client.get(
        "/validate-query",
        params={"count": secret},
    )

    error = assert_standard_error_response(
        response,
        expected_status_code=422,
    )

    assert secret not in response.text
    assert any(
        issue["field"] == "query.count"
        for issue in error["details"]["issues"]
    )


# ============================================================
# END OF EXCEPTION HANDLING TESTS
# ============================================================