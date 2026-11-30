# ==========================================
# DOCFLOW AI - AUTH SERVICE TESTS
# ==========================================

from dataclasses import replace
from uuid import uuid4

import pytest

from app.core.dependencies import PaginationParams

from app.core.exceptions import (
    AuthenticationError,
    PermissionDeniedError,
    ResourceConflictError
)

from app.core.security import (
    decode_access_token,
    verify_password
)

from app.repositories.auth_repository import (
    FakeAuthRepository
)

from app.schemas.auth import (
    CompanyRegisterRequest,
    EmployeeCreateRequest,
    LoginRequest,
    UserRole
)

from app.services.auth_service import AuthService


# ==========================================
# TEST CONFIGURATION
# ==========================================

@pytest.fixture(autouse=True)
def override_jwt_secret(monkeypatch):

    """
    Use a dedicated secret
    during authentication tests.

    This avoids depending on
    developer credentials or
    a real .env file.

    The override is automatically
    restored after each test.
    """

    test_secret = (
        "docflow-unit-test-secret-"
        "only-not-for-production-2026"
    )

    monkeypatch.setattr(
        "app.core.security.get_jwt_secret",
        lambda: test_secret
    )


# ==========================================
# TEST FIXTURES
# ==========================================

@pytest.fixture
def repository() -> FakeAuthRepository:

    """
    Return a fresh fake repository
    for every test.
    """

    return FakeAuthRepository()


@pytest.fixture
def service(
    repository: FakeAuthRepository
) -> AuthService:

    """
    Create an AuthService using
    the fake repository.
    """

    return AuthService(
        repository=repository
    )


@pytest.fixture
def registration_request() -> CompanyRegisterRequest:

    """
    Valid company registration data.
    """

    return CompanyRegisterRequest(
        company_name="ABC Trading",
        admin_full_name="Ahmed Ali",
        email="admin@abc.com",
        password="ExamplePassword123!"
    )


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def register_test_company(
    service: AuthService
):

    """
    Register the default
    company and administrator.
    """

    return service.register_company(
        CompanyRegisterRequest(
            company_name="ABC Trading",
            admin_full_name="Ahmed Ali",
            email="admin@abc.com",
            password="ExamplePassword123!"
        )
    )


def login_test_admin(
    service: AuthService
):

    """
    Authenticate the default Admin.
    """

    return service.login(
        LoginRequest(
            email="admin@abc.com",
            password="ExamplePassword123!"
        )
    )


# ==========================================
# TEST 1 - COMPANY REGISTRATION
# ==========================================

def test_register_company_success(
    service: AuthService,
    registration_request: CompanyRegisterRequest
):

    """
    Verify successful company
    registration.
    """

    response = service.register_company(
        registration_request
    )

    assert response.company.name == "ABC Trading"

    assert response.admin_user.email == (
        "admin@abc.com"
    )

    assert response.admin_user.role == (
        UserRole.ADMIN
    )

    assert response.admin_user.is_active is True


# ==========================================
# TEST 2 - PASSWORD IS HASHED
# ==========================================

def test_registration_hashes_password(
    service: AuthService,
    repository: FakeAuthRepository
):

    """
    Verify that the stored password
    is hashed rather than saved
    as plain text.
    """

    register_test_company(service)

    user = repository.find_user_by_email(
        "admin@abc.com"
    )

    assert user is not None

    assert user.password_hash != (
        "ExamplePassword123!"
    )

    assert verify_password(
        plain_password="ExamplePassword123!",
        hashed_password=user.password_hash
    ) is True


# ==========================================
# TEST 3 - DUPLICATE REGISTRATION
# ==========================================

def test_duplicate_registration_rejected(
    service: AuthService
):

    """
    Verify that duplicate emails
    cannot be registered.
    """

    register_test_company(service)

    with pytest.raises(ResourceConflictError):

        register_test_company(service)


# ==========================================
# TEST 4 - SUCCESSFUL LOGIN
# ==========================================

def test_login_success(
    service: AuthService
):

    """
    Verify login with correct
    email and password.
    """

    register_test_company(service)

    response = login_test_admin(service)

    assert response.access_token

    assert response.token_type == "bearer"

    assert response.user.email == "admin@abc.com"

    assert response.user.role == UserRole.ADMIN


# ==========================================
# TEST 5 - JWT CLAIMS
# ==========================================

def test_login_generates_valid_jwt(
    service: AuthService
):

    """
    Verify that the generated JWT
    contains the correct user,
    company and role claims.
    """

    registration = register_test_company(
        service
    )

    login_response = login_test_admin(
        service
    )

    claims = decode_access_token(
        login_response.access_token
    )

    assert claims.user_id == (
        registration.admin_user.id
    )

    assert claims.company_id == (
        registration.company.id
    )

    assert claims.role == "ADMIN"


# ==========================================
# TEST 6 - WRONG PASSWORD
# ==========================================

def test_login_rejects_wrong_password(
    service: AuthService
):

    """
    Reject login when the
    password is incorrect.
    """

    register_test_company(service)

    with pytest.raises(AuthenticationError):

        service.login(
            LoginRequest(
                email="admin@abc.com",
                password="WrongPassword123!"
            )
        )


# ==========================================
# TEST 7 - UNKNOWN USER
# ==========================================

def test_login_rejects_unknown_user(
    service: AuthService
):

    """
    Reject login when the
    email is not registered.
    """

    with pytest.raises(AuthenticationError):

        service.login(
            LoginRequest(
                email="unknown@example.com",
                password="ExamplePassword123!"
            )
        )


# ==========================================
# TEST 8 - INACTIVE USER
# ==========================================

def test_login_rejects_inactive_user(
    service: AuthService,
    repository: FakeAuthRepository
):

    """
    Verify that inactive users
    cannot log in.
    """

    register_test_company(service)

    user = repository.find_user_by_email(
        "admin@abc.com"
    )

    assert user is not None

    # Simulate an account being deactivated.
    # This directly updates test-only storage.

    repository._users[user.id] = replace(
        user,
        is_active=False
    )

    with pytest.raises(AuthenticationError):

        login_test_admin(service)


# ==========================================
# TEST 9 - GET CURRENT USER
# ==========================================

def test_get_current_user_success(
    service: AuthService
):

    """
    Verify that a valid JWT
    returns the correct user.
    """

    register_test_company(service)

    login_response = login_test_admin(
        service
    )

    current_user = service.get_current_user(
        token=login_response.access_token
    )

    assert current_user.email == "admin@abc.com"

    assert current_user.role == UserRole.ADMIN

    assert current_user.is_active is True


# ==========================================
# TEST 10 - INVALID JWT
# ==========================================

def test_get_current_user_rejects_invalid_token(
    service: AuthService
):

    """
    Reject an invalid
    authentication token.
    """

    with pytest.raises(AuthenticationError):

        service.get_current_user(
            token="invalid.jwt.token"
        )


# ==========================================
# TEST 11 - ROLE CHANGE INVALIDATES TOKEN
# ==========================================

def test_role_change_invalidates_old_token(
    service: AuthService,
    repository: FakeAuthRepository
):

    """
    Verify that changing a user's
    role invalidates JWT claims
    containing the old role.
    """

    register_test_company(service)

    login_response = login_test_admin(
        service
    )

    user = repository.find_user_by_email(
        "admin@abc.com"
    )

    assert user is not None

    repository._users[user.id] = replace(
        user,
        role=UserRole.EMPLOYEE
    )

    with pytest.raises(AuthenticationError):

        service.get_current_user(
            token=login_response.access_token
        )


# ==========================================
# TEST 12 - COMPANY CHANGE INVALIDATES TOKEN
# ==========================================

def test_company_change_invalidates_old_token(
    service: AuthService,
    repository: FakeAuthRepository
):

    """
    Verify that an outdated
    company_id claim is rejected.
    """

    register_test_company(service)

    login_response = login_test_admin(
        service
    )

    user = repository.find_user_by_email(
        "admin@abc.com"
    )

    assert user is not None

    repository._users[user.id] = replace(
        user,
        company_id=uuid4()
    )

    with pytest.raises(AuthenticationError):

        service.get_current_user(
            token=login_response.access_token
        )


# ==========================================
# TEST 13 - ADMIN CREATES EMPLOYEE
# ==========================================

def test_admin_can_create_employee(
    service: AuthService
):

    """
    Verify that an Admin can
    create an employee in
    their own company.
    """

    registration = register_test_company(
        service
    )

    login_response = login_test_admin(
        service
    )

    admin = service.get_current_user_record(
        token=login_response.access_token
    )

    employee = service.create_employee(
        current_user=admin,
        request=EmployeeCreateRequest(
            full_name="Sara Hassan",
            email="sara@abc.com",
            password="ExamplePassword123!"
        )
    )

    assert employee.email == "sara@abc.com"

    assert employee.role == UserRole.EMPLOYEE

    assert employee.company_id == (
        registration.company.id
    )


# ==========================================
# TEST 14 - EMPLOYEE CANNOT CREATE USERS
# ==========================================

def test_employee_cannot_create_employee(
    service: AuthService,
    repository: FakeAuthRepository
):

    """
    Verify that regular employees
    cannot create user accounts.
    """

    registration = register_test_company(
        service
    )

    employee = repository.create_employee(
        company_id=registration.company.id,
        full_name="Sara Hassan",
        email="sara@abc.com",
        password_hash="example-hash"
    )

    with pytest.raises(PermissionDeniedError):

        service.create_employee(
            current_user=employee,
            request=EmployeeCreateRequest(
                full_name="Another Employee",
                email="another@abc.com",
                password="ExamplePassword123!"
            )
        )


# ==========================================
# TEST 15 - EMPLOYEE CANNOT LIST USERS
# ==========================================

def test_employee_cannot_list_company_users(
    service: AuthService,
    repository: FakeAuthRepository
):

    """
    Verify that user listing
    requires ADMIN privileges.
    """

    registration = register_test_company(
        service
    )

    employee = repository.create_employee(
        company_id=registration.company.id,
        full_name="Sara Hassan",
        email="sara@abc.com",
        password_hash="example-hash"
    )

    with pytest.raises(PermissionDeniedError):

        service.list_company_users(
            current_user=employee,
            pagination=PaginationParams(
                page=1,
                page_size=20
            )
        )


# ==========================================
# TEST 16 - LIST COMPANY USERS
# ==========================================

def test_admin_can_list_company_users(
    service: AuthService
):

    """
    Verify that an Admin can
    retrieve company users.
    """

    register_test_company(service)

    login_response = login_test_admin(
        service
    )

    admin = service.get_current_user_record(
        token=login_response.access_token
    )

    service.create_employee(
        current_user=admin,
        request=EmployeeCreateRequest(
            full_name="Sara Hassan",
            email="sara@abc.com",
            password="ExamplePassword123!"
        )
    )

    result = service.list_company_users(
        current_user=admin,
        pagination=PaginationParams(
            page=1,
            page_size=20
        )
    )

    assert result.total == 2

    assert len(result.items) == 2

    assert result.page == 1

    assert result.page_size == 20


# ==========================================
# TEST 17 - COMPANY USER ISOLATION
# ==========================================

def test_service_enforces_company_isolation(
    service: AuthService
):

    """
    Verify that an Admin cannot
    list users from another company.
    """

    registration_a = register_test_company(
        service
    )

    service.register_company(
        CompanyRegisterRequest(
            company_name="Second Company",
            admin_full_name="Second Admin",
            email="admin2@example.com",
            password="ExamplePassword123!"
        )
    )

    login_response = login_test_admin(
        service
    )

    admin_a = service.get_current_user_record(
        token=login_response.access_token
    )

    result = service.list_company_users(
        current_user=admin_a,
        pagination=PaginationParams(
            page=1,
            page_size=20
        )
    )

    assert result.total == 1

    assert all(
        user.company_id == registration_a.company.id
        for user in result.items
    )


# ==========================================
# TEST 18 - PUBLIC RESPONSE SECURITY
# ==========================================

def test_service_does_not_expose_password_hash(
    service: AuthService
):

    """
    Verify that public user
    responses exclude password hashes.
    """

    registration = register_test_company(
        service
    )

    response_data = (
        registration.admin_user.model_dump(
            mode="json"
        )
    )

    assert "password" not in response_data

    assert "password_hash" not in response_data