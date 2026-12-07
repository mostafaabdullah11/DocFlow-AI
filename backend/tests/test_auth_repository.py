# ==========================================
# DOCFLOW AI - AUTH REPOSITORY TESTS
# ==========================================

from uuid import UUID, uuid4

import pytest

from app.core.exceptions import (
    ResourceConflictError,
    ResourceNotFoundError
)

from app.repositories.auth_repository import (
    FakeAuthRepository
)

from app.schemas.auth import UserRole

from app.services.auth_service import (
    CompanyRecord,
    UserRecord
)


# ==========================================
# TEST FIXTURES
# ==========================================

@pytest.fixture
def repository() -> FakeAuthRepository:

    """
    Create a fresh fake repository
    for each test.

    This prevents test data
    from leaking between tests.
    """

    return FakeAuthRepository()


@pytest.fixture
def company_and_admin(
    repository: FakeAuthRepository
) -> tuple[CompanyRecord, UserRecord]:

    """
    Create a sample company
    and its first administrator.
    """

    return repository.create_company_and_admin(
        company_name="ABC Trading",
        admin_full_name="Ahmed Ali",
        email="admin@abc.com",
        password_hash="example-stored-hash"
    )


# ==========================================
# HELPER FUNCTION
# ==========================================

def create_test_company(
    repository: FakeAuthRepository,
    company_name: str,
    email: str
) -> tuple[CompanyRecord, UserRecord]:

    """
    Create a company for test scenarios.
    """

    return repository.create_company_and_admin(
        company_name=company_name,
        admin_full_name="Test Administrator",
        email=email,
        password_hash="example-stored-hash"
    )


# ==========================================
# TEST 1 - EMPTY REPOSITORY
# ==========================================

def test_repository_starts_empty(
    repository: FakeAuthRepository
):

    """
    A fresh repository must not
    contain registered users.
    """

    user = repository.find_user_by_email(
        "unknown@example.com"
    )

    assert user is None


# ==========================================
# TEST 2 - CREATE COMPANY AND ADMIN
# ==========================================

def test_create_company_and_admin(
    repository: FakeAuthRepository
):

    """
    Verify that creating a company
    also creates its initial Admin.
    """

    company, admin = (
        repository.create_company_and_admin(
            company_name="ABC Trading",
            admin_full_name="Ahmed Ali",
            email="admin@abc.com",
            password_hash="example-stored-hash"
        )
    )

    assert isinstance(company.id, UUID)

    assert isinstance(admin.id, UUID)

    assert company.name == "ABC Trading"

    assert admin.company_id == company.id

    assert admin.full_name == "Ahmed Ali"

    assert admin.email == "admin@abc.com"

    assert admin.role == UserRole.ADMIN

    assert admin.is_active is True


# ==========================================
# TEST 3 - ADMIN PASSWORD HASH STORAGE
# ==========================================

def test_admin_password_hash_is_preserved(
    company_and_admin
):

    """
    Verify that the repository stores
    the password hash supplied by
    the Authentication Service.

    Password hashing itself is tested
    separately in the security tests.
    """

    company, admin = company_and_admin

    assert admin.password_hash == (
        "example-stored-hash"
    )


# ==========================================
# TEST 4 - FIND USER BY EMAIL
# ==========================================

def test_find_user_by_email(
    repository: FakeAuthRepository,
    company_and_admin
):

    """
    Verify user lookup by email.
    """

    company, admin = company_and_admin

    found_user = (
        repository.find_user_by_email(
            "admin@abc.com"
        )
    )

    assert found_user is not None

    assert found_user.id == admin.id

    assert found_user.email == admin.email


# ==========================================
# TEST 5 - CASE INSENSITIVE EMAIL LOOKUP
# ==========================================

def test_email_lookup_is_case_insensitive(
    repository: FakeAuthRepository,
    company_and_admin
):

    """
    Verify that email lookup
    ignores letter case.
    """

    company, admin = company_and_admin

    found_user = (
        repository.find_user_by_email(
            "ADMIN@ABC.COM"
        )
    )

    assert found_user is not None

    assert found_user.id == admin.id


# ==========================================
# TEST 6 - FIND USER BY ID
# ==========================================

def test_find_user_by_id(
    repository: FakeAuthRepository,
    company_and_admin
):

    """
    Verify user lookup by UUID.
    """

    company, admin = company_and_admin

    found_user = (
        repository.find_user_by_id(
            admin.id
        )
    )

    assert found_user is not None

    assert found_user.id == admin.id


# ==========================================
# TEST 7 - UNKNOWN USER ID
# ==========================================

def test_unknown_user_id_returns_none(
    repository: FakeAuthRepository
):

    """
    An unknown UUID must not
    return an unrelated user.
    """

    found_user = (
        repository.find_user_by_id(
            uuid4()
        )
    )

    assert found_user is None


# ==========================================
# TEST 8 - DUPLICATE ADMIN EMAIL
# ==========================================

def test_duplicate_company_admin_email(
    repository: FakeAuthRepository,
    company_and_admin
):

    """
    Reject registering another
    company with an existing email.
    """

    with pytest.raises(ResourceConflictError):

        repository.create_company_and_admin(
            company_name="Second Company",
            admin_full_name="Another Admin",
            email="admin@abc.com",
            password_hash="another-example-hash"
        )


# ==========================================
# TEST 9 - DUPLICATE EMAIL WITH DIFFERENT CASE
# ==========================================

def test_duplicate_email_case_insensitive(
    repository: FakeAuthRepository,
    company_and_admin
):

    """
    Email uniqueness must be
    case-insensitive.
    """

    with pytest.raises(ResourceConflictError):

        repository.create_company_and_admin(
            company_name="Second Company",
            admin_full_name="Another Admin",
            email="ADMIN@ABC.COM",
            password_hash="another-example-hash"
        )


# ==========================================
# TEST 10 - CREATE EMPLOYEE
# ==========================================

def test_create_employee(
    repository: FakeAuthRepository,
    company_and_admin
):

    """
    Verify that an employee
    is created in the correct company.
    """

    company, admin = company_and_admin

    employee = repository.create_employee(
        company_id=company.id,
        full_name="Sara Hassan",
        email="sara@abc.com",
        password_hash="employee-example-hash"
    )

    assert isinstance(employee.id, UUID)

    assert employee.company_id == company.id

    assert employee.full_name == "Sara Hassan"

    assert employee.email == "sara@abc.com"

    assert employee.role == UserRole.EMPLOYEE

    assert employee.is_active is True


# ==========================================
# TEST 11 - EMPLOYEE CAN BE RETRIEVED
# ==========================================

def test_created_employee_can_be_retrieved(
    repository: FakeAuthRepository,
    company_and_admin
):

    """
    Verify that a newly created
    employee is stored correctly.
    """

    company, admin = company_and_admin

    employee = repository.create_employee(
        company_id=company.id,
        full_name="Sara Hassan",
        email="sara@abc.com",
        password_hash="employee-example-hash"
    )

    found_employee = (
        repository.find_user_by_email(
            "sara@abc.com"
        )
    )

    assert found_employee is not None

    assert found_employee.id == employee.id


# ==========================================
# TEST 12 - UNKNOWN COMPANY
# ==========================================

def test_cannot_create_employee_for_unknown_company(
    repository: FakeAuthRepository
):

    """
    Reject employee creation when
    the company does not exist.
    """

    with pytest.raises(ResourceNotFoundError):

        repository.create_employee(
            company_id=uuid4(),
            full_name="Sara Hassan",
            email="sara@abc.com",
            password_hash="employee-example-hash"
        )


# ==========================================
# TEST 13 - DUPLICATE EMPLOYEE EMAIL
# ==========================================

def test_duplicate_employee_email(
    repository: FakeAuthRepository,
    company_and_admin
):

    """
    Reject creating two employees
    with the same email.
    """

    company, admin = company_and_admin

    repository.create_employee(
        company_id=company.id,
        full_name="Sara Hassan",
        email="sara@abc.com",
        password_hash="first-hash"
    )

    with pytest.raises(ResourceConflictError):

        repository.create_employee(
            company_id=company.id,
            full_name="Another Employee",
            email="SARA@ABC.COM",
            password_hash="second-hash"
        )


# ==========================================
# TEST 14 - GLOBAL EMAIL UNIQUENESS
# ==========================================

def test_email_uniqueness_across_companies(
    repository: FakeAuthRepository
):

    """
    Verify that the same email
    cannot be registered in
    different companies.
    """

    first_company, first_admin = (
        create_test_company(
            repository,
            company_name="Company A",
            email="admin-a@example.com"
        )
    )

    second_company, second_admin = (
        create_test_company(
            repository,
            company_name="Company B",
            email="admin-b@example.com"
        )
    )

    with pytest.raises(ResourceConflictError):

        repository.create_employee(
            company_id=second_company.id,
            full_name="Duplicate User",
            email="admin-a@example.com",
            password_hash="example-hash"
        )


# ==========================================
# TEST 15 - COMPANY DATA ISOLATION
# ==========================================

def test_company_user_isolation(
    repository: FakeAuthRepository
):

    """
    Verify that listing users
    for one company never returns
    users from another company.
    """

    company_a, admin_a = (
        create_test_company(
            repository,
            company_name="Company A",
            email="admin-a@example.com"
        )
    )

    company_b, admin_b = (
        create_test_company(
            repository,
            company_name="Company B",
            email="admin-b@example.com"
        )
    )

    employee_a = repository.create_employee(
        company_id=company_a.id,
        full_name="Employee A",
        email="employee-a@example.com",
        password_hash="hash-a"
    )

    employee_b = repository.create_employee(
        company_id=company_b.id,
        full_name="Employee B",
        email="employee-b@example.com",
        password_hash="hash-b"
    )

    users_a, total_a = (
        repository.list_users_by_company(
            company_id=company_a.id,
            offset=0,
            limit=20
        )
    )

    users_b, total_b = (
        repository.list_users_by_company(
            company_id=company_b.id,
            offset=0,
            limit=20
        )
    )

    assert total_a == 2

    assert total_b == 2

    assert all(
        user.company_id == company_a.id
        for user in users_a
    )

    assert all(
        user.company_id == company_b.id
        for user in users_b
    )

    assert employee_b.id not in {
        user.id for user in users_a
    }

    assert employee_a.id not in {
        user.id for user in users_b
    }


# ==========================================
# TEST 16 - PAGINATION
# ==========================================

def test_company_users_pagination(
    repository: FakeAuthRepository,
    company_and_admin
):

    """
    Verify that pagination returns
    the correct number of users
    without duplicating records.
    """

    company, admin = company_and_admin

    for index in range(5):

        repository.create_employee(
            company_id=company.id,
            full_name=f"Employee {index}",
            email=f"employee{index}@example.com",
            password_hash=f"hash-{index}"
        )

    first_page, first_total = (
        repository.list_users_by_company(
            company_id=company.id,
            offset=0,
            limit=2
        )
    )

    second_page, second_total = (
        repository.list_users_by_company(
            company_id=company.id,
            offset=2,
            limit=2
        )
    )

    third_page, third_total = (
        repository.list_users_by_company(
            company_id=company.id,
            offset=4,
            limit=2
        )
    )

    assert first_total == 6

    assert second_total == 6

    assert third_total == 6

    assert len(first_page) == 2

    assert len(second_page) == 2

    assert len(third_page) == 2

    all_user_ids = {
        user.id
        for user in (
            first_page
            + second_page
            + third_page
        )
    }

    assert len(all_user_ids) == 6


# ==========================================
# TEST 17 - EMPTY PAGE
# ==========================================

def test_pagination_returns_empty_page(
    repository: FakeAuthRepository,
    company_and_admin
):

    """
    Verify that requesting a page
    beyond the available records
    returns an empty list.
    """

    company, admin = company_and_admin

    users, total = (
        repository.list_users_by_company(
            company_id=company.id,
            offset=100,
            limit=20
        )
    )

    assert users == []

    assert total == 1


# ==========================================
# TEST 18 - INVALID PAGINATION
# ==========================================

@pytest.mark.parametrize(
    "offset,limit",
    [
        (-1, 10),
        (0, 0),
        (0, -5)
    ]
)
def test_invalid_pagination_values(
    repository: FakeAuthRepository,
    company_and_admin,
    offset,
    limit
):

    """
    Reject invalid pagination
    arguments.
    """

    company, admin = company_and_admin

    with pytest.raises(ValueError):

        repository.list_users_by_company(
            company_id=company.id,
            offset=offset,
            limit=limit
        )


# ==========================================
# TEST 19 - TIMEZONE AWARE TIMESTAMPS
# ==========================================

def test_created_records_have_timezone(
    company_and_admin
):

    """
    Verify that created records
    contain timezone-aware timestamps.
    """

    company, admin = company_and_admin

    assert company.created_at is not None

    assert admin.created_at is not None

    assert company.created_at.tzinfo is not None

    assert admin.created_at.tzinfo is not None


# ==========================================
# TEST 20 - REPOSITORY INSTANCE ISOLATION
# ==========================================

def test_separate_repositories_have_separate_data():

    """
    Verify that independent fake
    repository instances do not
    share in-memory records.
    """

    first_repository = FakeAuthRepository()

    second_repository = FakeAuthRepository()

    first_repository.create_company_and_admin(
        company_name="ABC Trading",
        admin_full_name="Ahmed Ali",
        email="admin@abc.com",
        password_hash="example-hash"
    )

    user_in_first = (
        first_repository.find_user_by_email(
            "admin@abc.com"
        )
    )

    user_in_second = (
        second_repository.find_user_by_email(
            "admin@abc.com"
        )
    )

    assert user_in_first is not None

    assert user_in_second is None