"""PostgreSQL implementation of the AuthRepository contract.

Uses the Database Engineer's companies and users tables.
Database migrations are owned by the Database Engineer.
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ResourceConflictError,
    ResourceNotFoundError,
)

from app.db.session import get_session_factory
from app.schemas.auth import UserRole

from app.services.auth_service import (
    CompanyRecord,
    UserRecord,
)


class PostgresAuthRepository:
    """Persistent authentication repository."""

    def __init__(
        self,
        session_factory: Callable[[], Session] | None = None,
    ):
        self._sessions = (
            session_factory or get_session_factory()
        )

    @staticmethod
    def _user(row) -> UserRecord:

        return UserRecord(
            id=UUID(str(row["id"])),
            company_id=UUID(str(row["company_id"])),
            full_name=row["full_name"],
            email=row["email"],
            password_hash=row["password_hash"],
            role=UserRole(row["role"]),
            is_active=row["is_active"],
            created_at=None,
        )

    @staticmethod
    def _email(email: str) -> str:

        return email.strip().lower()

    @staticmethod
    def _rethrow_constraint(
        error: IntegrityError
    ) -> None:

        sqlstate = getattr(
            error.orig,
            "sqlstate",
            None
        )

        if sqlstate == "23505":
            raise ResourceConflictError(
                message=(
                    "Email address is already registered."
                )
            ) from error

        raise error

    # --------------------------------------
    # FIND USER BY EMAIL
    # --------------------------------------

    def find_user_by_email(
        self,
        email: str
    ) -> UserRecord | None:

        with self._sessions() as session:

            row = session.execute(
                text(
                    """
                    SELECT
                        id,
                        company_id,
                        full_name,
                        email,
                        password_hash,
                        role,
                        is_active
                    FROM users
                    WHERE lower(trim(email)) = :email
                    """
                ),
                {
                    "email": self._email(email)
                },
            ).mappings().first()

            return self._user(row) if row else None

    # --------------------------------------
    # FIND USER BY ID
    # --------------------------------------

    def find_user_by_id(
        self,
        user_id: UUID
    ) -> UserRecord | None:

        with self._sessions() as session:

            row = session.execute(
                text(
                    """
                    SELECT
                        id,
                        company_id,
                        full_name,
                        email,
                        password_hash,
                        role,
                        is_active
                    FROM users
                    WHERE id = :id
                    """
                ),
                {
                    "id": user_id
                },
            ).mappings().first()

            return self._user(row) if row else None

    # --------------------------------------
    # CREATE COMPANY AND ADMIN
    # --------------------------------------

    def create_company_and_admin(
        self,
        company_name: str,
        admin_full_name: str,
        email: str,
        password_hash: str,
    ) -> tuple[CompanyRecord, UserRecord]:

        company_id = uuid4()
        user_id = uuid4()

        normalized_email = self._email(email)

        try:

            with self._sessions.begin() as session:

                session.execute(
                    text(
                        """
                        INSERT INTO companies (id, name)
                        VALUES (:id, :name)
                        """
                    ),
                    {
                        "id": company_id,
                        "name": company_name,
                    },
                )

                session.execute(
                    text(
                        """
                        INSERT INTO users (
                            id,
                            company_id,
                            full_name,
                            email,
                            password_hash,
                            role,
                            is_active
                        )
                        VALUES (
                            :id,
                            :company_id,
                            :full_name,
                            :email,
                            :password_hash,
                            'ADMIN',
                            TRUE
                        )
                        """
                    ),
                    {
                        "id": user_id,
                        "company_id": company_id,
                        "full_name": admin_full_name,
                        "email": normalized_email,
                        "password_hash": password_hash,
                    },
                )

        except IntegrityError as error:
            self._rethrow_constraint(error)

        company = CompanyRecord(
            id=company_id,
            name=company_name,
            created_at=None,
        )

        admin = UserRecord(
            id=user_id,
            company_id=company_id,
            full_name=admin_full_name,
            email=normalized_email,
            password_hash=password_hash,
            role=UserRole.ADMIN,
            is_active=True,
            created_at=None,
        )

        return company, admin

    # --------------------------------------
    # CREATE EMPLOYEE
    # --------------------------------------

    def create_employee(
        self,
        company_id: UUID,
        full_name: str,
        email: str,
        password_hash: str,
    ) -> UserRecord:

        user_id = uuid4()
        normalized_email = self._email(email)

        try:

            with self._sessions.begin() as session:

                company = session.execute(
                    text(
                        """
                        SELECT id
                        FROM companies
                        WHERE id = :id
                        """
                    ),
                    {
                        "id": company_id
                    },
                ).first()

                if company is None:
                    raise ResourceNotFoundError(
                        resource="Company"
                    )

                session.execute(
                    text(
                        """
                        INSERT INTO users (
                            id,
                            company_id,
                            full_name,
                            email,
                            password_hash,
                            role,
                            is_active
                        )
                        VALUES (
                            :id,
                            :company_id,
                            :full_name,
                            :email,
                            :password_hash,
                            'EMPLOYEE',
                            TRUE
                        )
                        """
                    ),
                    {
                        "id": user_id,
                        "company_id": company_id,
                        "full_name": full_name,
                        "email": normalized_email,
                        "password_hash": password_hash,
                    },
                )

        except IntegrityError as error:
            self._rethrow_constraint(error)

        return UserRecord(
            id=user_id,
            company_id=company_id,
            full_name=full_name,
            email=normalized_email,
            password_hash=password_hash,
            role=UserRole.EMPLOYEE,
            is_active=True,
            created_at=None,
        )

    # --------------------------------------
    # LIST COMPANY USERS
    # --------------------------------------

    def list_users_by_company(
        self,
        company_id: UUID,
        offset: int,
        limit: int,
    ) -> tuple[list[UserRecord], int]:

        if offset < 0 or limit < 1:
            raise ValueError(
                "Invalid pagination parameters"
            )

        params = {
            "company_id": company_id,
            "offset": offset,
            "limit": limit,
        }

        with self._sessions() as session:

            total = session.execute(
                text(
                    """
                    SELECT count(*)
                    FROM users
                    WHERE company_id = :company_id
                    """
                ),
                params,
            ).scalar_one()

            rows = session.execute(
                text(
                    """
                    SELECT
                        id,
                        company_id,
                        full_name,
                        email,
                        password_hash,
                        role,
                        is_active
                    FROM users
                    WHERE company_id = :company_id
                    ORDER BY lower(email), id
                    LIMIT :limit
                    OFFSET :offset
                    """
                ),
                params,
            ).mappings().all()

            users = [
                self._user(row)
                for row in rows
            ]

            return users, int(total)