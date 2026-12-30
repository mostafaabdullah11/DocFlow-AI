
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
    PermissionDeniedError,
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

    # ======================================
    # INTERNAL HELPERS
    # ======================================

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
            must_change_password=row.get(
                "must_change_password", False
            ),
            password_changed_at=row.get(
                "password_changed_at"
            ),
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
                message="Email address is already registered."
            ) from error

        raise error

    def _is_postgres(self) -> bool:

        # SQLite remains supported for existing unit tests.

        bind = self._sessions.kw.get("bind")

        return (
            bind is not None
            and bind.dialect.name == "postgresql"
        )

    # ======================================
    # TENANT CONTEXT
    # ======================================

    @staticmethod
    def _tenant(session, company_id: UUID) -> None:

        session.execute(
            text(
                "SELECT set_config('app.company_id', :cid, true)"
            ),
            {"cid": str(company_id)},
        )

    # ======================================
    # TENANT-SCOPED USER LOOKUP
    # ======================================

    def find_user_by_id_scoped(
        self,
        company_id: UUID,
        user_id: UUID
    ) -> UserRecord | None:

        if not self._is_postgres():

            user = self.find_user_by_id(user_id)

            return (
                user
                if user and user.company_id == company_id
                else None
            )

        with self._sessions.begin() as session:

            self._tenant(session, company_id)

            row = session.execute(
                text("""
                    SELECT
                        u.id,
                        u.company_id,
                        u.full_name,
                        u.email,
                        u.password_hash,
                        u.role,
                        u.is_active,
                        u.must_change_password,
                        u.password_changed_at,
                        coalesce(to_jsonb(co)->>'status', 'ACTIVE') AS company_status
                    FROM users u
                    JOIN companies co ON co.id = u.company_id
                    WHERE u.company_id=:cid
                      AND u.id=:uid
                """),
                {
                    "cid": company_id,
                    "uid": user_id,
                },
            ).mappings().first()

            if row and row.get("company_status") == "SUSPENDED":
                raise PermissionDeniedError(
                    "This company account is currently suspended."
                )

            return self._user(row) if row else None

    # ======================================
    # FIND USER BY EMAIL
    # ======================================

    def find_user_by_email(
        self,
        email: str
    ) -> UserRecord | None:

        if self._is_postgres():

            # Login must locate the tenant through
            # the existing DB-02 SECURITY DEFINER function.

            with self._sessions.begin() as session:

                lookup = session.execute(
                    text("""
                        SELECT id, company_id
                        FROM auth_find_user_by_email(:email)
                    """),
                    {"email": self._email(email)},
                ).mappings().first()

                if lookup is None:
                    return None

                self._tenant(
                    session,
                    UUID(str(lookup["company_id"]))
                )

                row = session.execute(
                    text("""
                        SELECT
                            id,
                            company_id,
                            full_name,
                            email,
                            password_hash,
                            role,
                            is_active,
                            must_change_password,
                            password_changed_at
                        FROM users
                        WHERE company_id=:cid
                          AND id=:uid
                    """),
                    {
                        "cid": lookup["company_id"],
                        "uid": lookup["id"],
                    },
                ).mappings().first()

                return self._user(row) if row else None

        with self._sessions() as session:

            row = session.execute(
                text("""
                    SELECT
                        id,
                        company_id,
                        full_name,
                        email,
                        password_hash,
                        role,
                        is_active
                    FROM users
                    WHERE lower(trim(email))=:email
                """),
                {"email": self._email(email)},
            ).mappings().first()

            return self._user(row) if row else None

    # ======================================
    # FIND USER BY ID
    # ======================================

    def find_user_by_id(
        self,
        user_id: UUID
    ) -> UserRecord | None:

        if self._is_postgres():

            raise RuntimeError(
                "PostgreSQL user lookups require a company ID."
            )

        with self._sessions() as session:

            row = session.execute(
                text("""
                    SELECT
                        id,
                        company_id,
                        full_name,
                        email,
                        password_hash,
                        role,
                        is_active
                    FROM users
                    WHERE id=:id
                """),
                {"id": user_id},
            ).mappings().first()

            return self._user(row) if row else None

    # ======================================
    # CREATE COMPANY AND ADMIN
    # ======================================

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

        if self._is_postgres():

            try:

                with self._sessions.begin() as session:

                    ids = session.execute(
                        text("""
                            SELECT company_id, owner_id
                            FROM auth_register_company(
                                :company_name,
                                :email,
                                :full_name,
                                :password_hash
                            )
                        """),
                        {
                            "company_name": company_name,
                            "email": normalized_email,
                            "full_name": admin_full_name,
                            "password_hash": password_hash,
                        },
                    ).mappings().one()

                    cid = UUID(str(ids["company_id"]))
                    uid = UUID(str(ids["owner_id"]))

                    self._tenant(session, cid)

                    name = session.execute(
                        text("""
                            SELECT name
                            FROM companies
                            WHERE id=:id
                        """),
                        {"id": cid},
                    ).scalar_one()

                    row = session.execute(
                        text("""
                            SELECT
                                id,
                                company_id,
                                full_name,
                                email,
                                password_hash,
                                role,
                                is_active,
                                must_change_password,
                                password_changed_at
                            FROM users
                            WHERE company_id=:cid
                              AND id=:uid
                        """),
                        {
                            "cid": cid,
                            "uid": uid,
                        },
                    ).mappings().one()

                    user = self._user(row)

                return CompanyRecord(
                    id=cid,
                    name=name
                ), user

            except IntegrityError as error:

                self._rethrow_constraint(error)

        # Compatibility path for existing SQLite tests.

        try:

            with self._sessions.begin() as session:

                session.execute(
                    text("""
                        INSERT INTO companies (id, name)
                        VALUES (:id, :name)
                    """),
                    {
                        "id": company_id,
                        "name": company_name,
                    },
                )

                session.execute(
                    text("""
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
                    """),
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

    # ======================================
    # CREATE EMPLOYEE
    # ======================================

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

                if self._is_postgres():

                    self._tenant(session, company_id)

                company = session.execute(
                    text("""
                        SELECT id
                        FROM companies
                        WHERE id=:id
                    """),
                    {"id": company_id},
                ).first()

                if company is None:

                    raise ResourceNotFoundError(
                        resource="Company"
                    )

                session.execute(
                    text("""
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
                    """),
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

    # ======================================
    # LIST COMPANY USERS
    # ======================================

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
        visible_users = "company_id=:company_id"

        with self._sessions() as session:

            if self._is_postgres():

                self._tenant(session, company_id)
                visible_users += " AND removed_at IS NULL"

            total = session.execute(
                text(f"""
                    SELECT count(*)
                    FROM users
                    WHERE {visible_users}
                """),
                params,
            ).scalar_one()

            rows = session.execute(
                text(f"""
                    SELECT
                        id,
                        company_id,
                        full_name,
                        email,
                        password_hash,
                        role,
                        is_active
                    FROM users
                    WHERE {visible_users}
                    ORDER BY lower(email), id
                    LIMIT :limit
                    OFFSET :offset
                """),
                params,
            ).mappings().all()

            users = [
                self._user(row)
                for row in rows
            ]

            return users, int(total)
