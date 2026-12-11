# ==========================================
# DOCFLOW AI - AUTH SCHEMA TESTS
# ==========================================

from datetime import datetime, timezone
from uuid import UUID

import pytest

from pydantic import ValidationError

from app.schemas.auth import (
    APIError,
    CompanyRegisterRequest,
    CompanyRegistrationResponse,
    EmployeeCreateRequest,
    LoginRequest,
    TokenResponse,
    UserListResponse,
    UserResponse,
    UserRole
)


# ==========================================
# TEST DATA FIXTURES
# ==========================================

@pytest.fixture
def valid_registration_data() -> dict[str, str]:

    """
    Return valid company
    registration test data.
    """

    return {
        "company_name": "ABC Trading",
        "admin_full_name": "Ahmed Ali",
        "email": "admin@abc.com",
        "password": "ExamplePassword123!"
    }


def make_user_data() -> dict:

    """
    Return a valid public
    user response payload.
    """

    return {
        "id": "550e8400-e29b-41d4-a716-446655440002",
        "company_id": "550e8400-e29b-41d4-a716-446655440001",
        "full_name": "Ahmed Ali",
        "email": "admin@abc.com",
        "role": "ADMIN",
        "is_active": True,
        "created_at": datetime(
            2026,
            10,
            27,
            10,
            0,
            tzinfo=timezone.utc
        )
    }


# ==========================================
# TEST 1 - VALID COMPANY REGISTRATION
# ==========================================

def test_valid_company_registration(
    valid_registration_data
):

    """
    Verify that valid registration
    data passes schema validation.
    """

    request = CompanyRegisterRequest(
        **valid_registration_data
    )

    assert request.company_name == "ABC Trading"

    assert request.admin_full_name == "Ahmed Ali"

    assert str(request.email) == "admin@abc.com"

    assert (
        request.password.get_secret_value()
        == "ExamplePassword123!"
    )


# ==========================================
# TEST 2 - EMAIL NORMALIZATION
# ==========================================

def test_registration_email_normalization(
    valid_registration_data
):

    """
    Verify that email addresses
    are normalized to lowercase.
    """

    valid_registration_data["email"] = (
        "ADMIN@ABC.COM"
    )

    request = CompanyRegisterRequest(
        **valid_registration_data
    )

    assert str(request.email) == "admin@abc.com"


# ==========================================
# TEST 3 - INVALID REGISTRATION FIELDS
# ==========================================

@pytest.mark.parametrize(
    "field,invalid_value",
    [
        ("company_name", "A"),
        ("admin_full_name", "A"),
        ("email", "invalid-email"),
        ("password", "short")
    ]
)
def test_invalid_company_registration_fields(
    valid_registration_data,
    field,
    invalid_value
):

    """
    Verify that invalid registration
    fields are rejected.
    """

    valid_registration_data[field] = invalid_value

    with pytest.raises(ValidationError):

        CompanyRegisterRequest(
            **valid_registration_data
        )


# ==========================================
# TEST 4 - PASSWORD MAXIMUM LENGTH
# ==========================================

def test_registration_rejects_long_password(
    valid_registration_data
):

    """
    Reject passwords longer
    than 128 characters.
    """

    valid_registration_data["password"] = (
        "A" * 129
    )

    with pytest.raises(ValidationError):

        CompanyRegisterRequest(
            **valid_registration_data
        )


# ==========================================
# TEST 5 - UNKNOWN REGISTRATION FIELDS
# ==========================================

def test_registration_rejects_extra_fields(
    valid_registration_data
):

    """
    Verify that clients cannot
    inject unexpected fields
    into the registration request.
    """

    valid_registration_data["role"] = "ADMIN"

    with pytest.raises(ValidationError):

        CompanyRegisterRequest(
            **valid_registration_data
        )


# ==========================================
# TEST 6 - VALID LOGIN REQUEST
# ==========================================

def test_valid_login_request():

    """
    Verify that valid login data
    passes schema validation.
    """

    request = LoginRequest(
        email="admin@abc.com",
        password="ExamplePassword123!"
    )

    assert str(request.email) == "admin@abc.com"

    assert (
        request.password.get_secret_value()
        == "ExamplePassword123!"
    )


# ==========================================
# TEST 7 - LOGIN EMAIL NORMALIZATION
# ==========================================

def test_login_email_normalization():

    """
    Verify that login email addresses
    are normalized to lowercase.
    """

    request = LoginRequest(
        email="ADMIN@ABC.COM",
        password="ExamplePassword123!"
    )

    assert str(request.email) == "admin@abc.com"


# ==========================================
# TEST 8 - INVALID LOGIN EMAIL
# ==========================================

def test_login_rejects_invalid_email():

    """
    Verify that the login request
    rejects an invalid email address.
    """

    with pytest.raises(ValidationError):

        LoginRequest(
            email="not-an-email",
            password="ExamplePassword123!"
        )


# ==========================================
# TEST 9 - VALID EMPLOYEE REQUEST
# ==========================================

def test_valid_employee_creation_request():

    """
    Verify that valid employee
    creation data is accepted.
    """

    request = EmployeeCreateRequest(
        full_name="Sara Hassan",
        email="sara@abc.com",
        password="ExamplePassword123!"
    )

    assert request.full_name == "Sara Hassan"

    assert str(request.email) == "sara@abc.com"


# ==========================================
# TEST 10 - REJECT EMPLOYEE ROLE INJECTION
# ==========================================

def test_employee_request_rejects_role():

    """
    Verify that a client cannot
    select its own role.
    """

    with pytest.raises(ValidationError):

        EmployeeCreateRequest(
            full_name="Sara Hassan",
            email="sara@abc.com",
            password="ExamplePassword123!",
            role="ADMIN"
        )


# ==========================================
# TEST 11 - REJECT COMPANY ID INJECTION
# ==========================================

def test_employee_request_rejects_company_id():

    """
    Verify that a client cannot
    assign an employee to
    an arbitrary company.
    """

    with pytest.raises(ValidationError):

        EmployeeCreateRequest(
            full_name="Sara Hassan",
            email="sara@abc.com",
            password="ExamplePassword123!",
            company_id=(
                "550e8400-e29b-41d4-a716-446655440999"
            )
        )


# ==========================================
# TEST 12 - USER ROLES
# ==========================================

def test_valid_user_roles():

    """
    Verify supported user roles.
    """

    assert UserRole.ADMIN.value == "ADMIN"

    assert UserRole.EMPLOYEE.value == "EMPLOYEE"


def test_invalid_user_role():

    """
    Reject unsupported user roles.
    """

    with pytest.raises(ValueError):

        UserRole("SUPER_ADMIN")


# ==========================================
# TEST 13 - VALID USER RESPONSE
# ==========================================

def test_valid_user_response():

    """
    Verify that a valid public
    user response is accepted.
    """

    user = UserResponse.model_validate(
        make_user_data()
    )

    assert isinstance(user.id, UUID)

    assert isinstance(user.company_id, UUID)

    assert user.role == UserRole.ADMIN

    assert user.is_active is True


# ==========================================
# TEST 14 - PASSWORD HASH NOT EXPOSED
# ==========================================

def test_user_response_does_not_expose_password():

    """
    Verify that the public user
    response does not contain
    password information.
    """

    user = UserResponse.model_validate(
        make_user_data()
    )

    response_data = user.model_dump(
        mode="json"
    )

    assert "password" not in response_data

    assert "password_hash" not in response_data


# ==========================================
# TEST 15 - REJECT PASSWORD HASH FIELD
# ==========================================

def test_user_response_rejects_password_hash():

    """
    Verify that password hashes
    cannot be added to the
    public response model.
    """

    user_data = make_user_data()

    user_data["password_hash"] = (
        "example-hash"
    )

    with pytest.raises(ValidationError):

        UserResponse.model_validate(
            user_data
        )


# ==========================================
# TEST 16 - VALID TOKEN RESPONSE
# ==========================================

def test_valid_token_response():

    """
    Verify JWT response structure.
    """

    user = UserResponse.model_validate(
        make_user_data()
    )

    response = TokenResponse(
        access_token="example.jwt.token",
        user=user
    )

    assert response.access_token == (
        "example.jwt.token"
    )

    assert response.token_type == "bearer"

    assert response.user.role == UserRole.ADMIN


# ==========================================
# TEST 17 - INVALID TOKEN TYPE
# ==========================================

def test_invalid_token_type():

    """
    Verify that unsupported token
    types are rejected.
    """

    user = UserResponse.model_validate(
        make_user_data()
    )

    with pytest.raises(ValidationError):

        TokenResponse(
            access_token="example.jwt.token",
            token_type="custom",
            user=user
        )


# ==========================================
# TEST 18 - COMPANY REGISTRATION RESPONSE
# ==========================================

def test_company_registration_response():

    """
    Verify the nested response
    structure used after
    company registration.
    """

    response = CompanyRegistrationResponse(
        company={
            "id": (
                "550e8400-e29b-41d4-a716-446655440001"
            ),
            "name": "ABC Trading",
            "created_at": datetime(
                2026,
                10,
                27,
                10,
                0,
                tzinfo=timezone.utc
            )
        },
        admin_user=make_user_data()
    )

    assert response.company.name == "ABC Trading"

    assert response.admin_user.role == UserRole.ADMIN

    assert (
        response.admin_user.company_id
        == response.company.id
    )


# ==========================================
# TEST 19 - VALID USER LIST RESPONSE
# ==========================================

def test_valid_user_list_response():

    """
    Verify the paginated
    user list structure.
    """

    response = UserListResponse(
        items=[
            make_user_data()
        ],
        total=1,
        page=1,
        page_size=20
    )

    assert len(response.items) == 1

    assert response.total == 1

    assert response.page == 1

    assert response.page_size == 20


# ==========================================
# TEST 20 - INVALID PAGINATION RESPONSE
# ==========================================

def test_user_list_rejects_invalid_pagination():

    """
    Verify that invalid pagination
    values are rejected.
    """

    with pytest.raises(ValidationError):

        UserListResponse(
            items=[],
            total=0,
            page=0,
            page_size=20
        )


# ==========================================
# TEST 21 - STANDARD API ERROR
# ==========================================


def test_standard_api_error_schema():
    """
    Verify the standard error
    response structure.
    """

    error = APIError(
        error={
            "code": "AUTHENTICATION_FAILED",
            "message": "Invalid email or password.",
        }
    )

    expected = {
        "error": {
            "code": "AUTHENTICATION_FAILED",
            "message": "Invalid email or password.",
            "details": None,
        }
    }

    assert error.model_dump() == expected



# ==========================================
# TEST 22 - TIMEZONE VALIDATION
# ==========================================

def test_user_response_requires_aware_datetime():

    """
    Verify that user timestamps
    include timezone information.
    """

    user_data = make_user_data()

    user_data["created_at"] = datetime(
        2026,
        10,
        27,
        10,
        0
    )

    with pytest.raises(ValidationError):

        UserResponse.model_validate(
            user_data
        )