"""Isolated PostgreSQL repository contract tests.

SQLite is used here to test repository behavior
without requiring a running PostgreSQL service.

Real PostgreSQL integration must be tested
separately after applying database migrations.
"""

import sqlite3

from uuid import UUID, uuid4

import pytest

from sqlalchemy import (
    create_engine,
    text,
)

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.repositories.postgres_auth_repository import (
    PostgresAuthRepository
)

from app.schemas.auth import UserRole


# ==========================================
# TEST REPOSITORY FIXTURE
# ==========================================

@pytest.fixture
def repository():

    sqlite3.register_adapter(
        UUID,
        str
    )

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={
            "check_same_thread": False
        },
        poolclass=StaticPool,
    )

    with engine.begin() as connection:

        connection.execute(
            text(
                """
                CREATE TABLE companies (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL
                )
                """
            )
        )

        connection.execute(
            text(
                """
                CREATE TABLE users (
                    id TEXT PRIMARY KEY,
                    company_id TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL
                        UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL,
                    is_active BOOLEAN NOT NULL,

                    FOREIGN KEY(company_id)
                        REFERENCES companies(id)
                )
                """
            )
        )

    factory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    yield PostgresAuthRepository(
        factory
    )

    engine.dispose()


# ==========================================
# COMPANY REGISTRATION & LOOKUP
# ==========================================

def test_company_admin_persist_and_login_lookup(
    repository
):

    company, admin = (
        repository.create_company_and_admin(
            "Alpha",
            "Alice",
            " Alice@Example.org ",
            "argon2-test-hash",
        )
    )

    assert admin.company_id == company.id

    assert admin.email == "alice@example.org"

    loaded = repository.find_user_by_email(
        "ALICE@EXAMPLE.ORG"
    )

    assert loaded is not None

    assert loaded.id == admin.id

    assert loaded.role == UserRole.ADMIN

    assert (
        loaded.password_hash
        == "argon2-test-hash"
    )

    loaded_by_id = repository.find_user_by_id(
        admin.id
    )

    assert loaded_by_id is not None

    assert loaded_by_id.id == admin.id


# ==========================================
# EMPLOYEE ISOLATION & PAGINATION
# ==========================================

def test_employee_isolation_and_pagination(
    repository
):

    company_a, admin_a = (
        repository.create_company_and_admin(
            "Company A",
            "Admin A",
            "a@example.org",
            "hash",
        )
    )

    company_b, admin_b = (
        repository.create_company_and_admin(
            "Company B",
            "Admin B",
            "b@example.org",
            "hash",
        )
    )

    employee = repository.create_employee(
        company_a.id,
        "Employee",
        "e@example.org",
        "hash2",
    )

    assert employee.role == UserRole.EMPLOYEE

    users_a, total_a = (
        repository.list_users_by_company(
            company_a.id,
            0,
            10,
        )
    )

    users_b, total_b = (
        repository.list_users_by_company(
            company_b.id,
            0,
            10,
        )
    )

    assert total_a == 2

    assert {
        user.id for user in users_a
    } == {
        admin_a.id,
        employee.id,
    }

    assert total_b == 1

    assert [
        user.id for user in users_b
    ] == [
        admin_b.id
    ]

    page, total = (
        repository.list_users_by_company(
            company_a.id,
            1,
            1,
        )
    )

    assert total == 2

    assert len(page) == 1


# ==========================================
# DUPLICATE EMAIL TRANSACTION
# ==========================================

def test_duplicate_email_rolls_back_company_creation(
    repository
):

    repository.create_company_and_admin(
        "Alpha",
        "Admin A",
        "a@example.org",
        "hash",
    )

    with pytest.raises(IntegrityError):

        repository.create_company_and_admin(
            "Beta",
            "Admin B",
            "A@example.org",
            "hash",
        )

    assert repository.find_user_by_email(
        "a@example.org"
    ) is not None

    with repository._sessions() as session:

        total_companies = session.execute(
            text(
                """
                SELECT count(*)
                FROM companies
                """
            )
        ).scalar_one()

    assert total_companies == 1


# ==========================================
# MISSING COMPANY
# ==========================================

def test_missing_company_is_rejected(
    repository
):

    from app.core.exceptions import (
        ResourceNotFoundError
    )

    with pytest.raises(
        ResourceNotFoundError
    ):

        repository.create_employee(
            uuid4(),
            "Nobody",
            "nobody@example.org",
            "hash",
        )