# ==========================================
# DOCFLOW AI - AUTH REPOSITORY
# ==========================================

from datetime import datetime, timezone
from functools import lru_cache
from threading import RLock
from uuid import UUID, uuid4

from app.core.exceptions import (
    ResourceConflictError,
    ResourceNotFoundError
)

from app.schemas.auth import UserRole

from app.services.auth_service import (
    CompanyRecord,
    UserRecord
)


# ==========================================
# FAKE AUTHENTICATION REPOSITORY
# ==========================================

class FakeAuthRepository:

    """
    In-memory implementation of
    the AuthRepository contract.

    Used during Sprint 1.

    Data is stored in Python dictionaries
    instead of PostgreSQL.

    WARNING:
    This repository is for development
    and testing only.

    Data is not persistent and will
    disappear when the process restarts.
    """

    # ======================================
    # INITIALIZATION
    # ======================================

    def __init__(self):

        # ----------------------------------
        # COMPANY STORAGE
        # ----------------------------------

        self._companies: dict[
            UUID,
            CompanyRecord
        ] = {}

        # ----------------------------------
        # USER STORAGE
        # ----------------------------------

        self._users: dict[
            UUID,
            UserRecord
        ] = {}

        # ----------------------------------
        # EMAIL INDEX
        # ----------------------------------

        self._email_index: dict[
            str,
            UUID
        ] = {}

        # ----------------------------------
        # THREAD LOCK
        # ----------------------------------

        self._lock = RLock()


    # ======================================
    # EMAIL NORMALIZATION
    # ======================================

    @staticmethod
    def _normalize_email(
        email: str
    ) -> str:

        """
        Normalize email addresses
        for consistent lookup.
        """

        return email.strip().lower()


    # ======================================
    # FIND USER BY EMAIL
    # ======================================

    def find_user_by_email(
        self,
        email: str
    ) -> UserRecord | None:

        """
        Retrieve a user by email.

        Returns None if the email
        is not registered.
        """

        normalized_email = (
            self._normalize_email(email)
        )

        with self._lock:

            user_id = self._email_index.get(
                normalized_email
            )

            if user_id is None:
                return None

            return self._users.get(
                user_id
            )


    # ======================================
    # FIND USER BY ID
    # ======================================

    def find_user_by_id(
        self,
        user_id: UUID
    ) -> UserRecord | None:

        """
        Retrieve a user by UUID.
        """

        with self._lock:

            return self._users.get(
                user_id
            )


    # ======================================
    # CREATE COMPANY AND ADMIN
    # ======================================

    def create_company_and_admin(
        self,
        company_name: str,
        admin_full_name: str,
        email: str,
        password_hash: str
    ) -> tuple[CompanyRecord, UserRecord]:

        """
        Create a company and its
        first administrator.

        The operation is protected
        by a shared lock.

        The real PostgreSQL version
        must use a database transaction.
        """

        normalized_email = (
            self._normalize_email(email)
        )

        with self._lock:

            # --------------------------------
            # CHECK EMAIL UNIQUENESS
            # --------------------------------

            if normalized_email in self._email_index:

                raise ResourceConflictError(
                    message="Email address is already registered."
                )

            # --------------------------------
            # GENERATE IDENTIFIERS
            # --------------------------------

            company_id = uuid4()

            admin_id = uuid4()

            created_at = datetime.now(
                timezone.utc
            )

            # --------------------------------
            # CREATE COMPANY RECORD
            # --------------------------------

            company = CompanyRecord(
                id=company_id,
                name=company_name,
                created_at=created_at
            )

            # --------------------------------
            # CREATE ADMIN RECORD
            # --------------------------------

            admin_user = UserRecord(
                id=admin_id,
                company_id=company_id,
                full_name=admin_full_name,
                email=normalized_email,
                password_hash=password_hash,
                role=UserRole.ADMIN,
                is_active=True,
                created_at=created_at
            )

            # --------------------------------
            # SAVE RECORDS
            # --------------------------------

            self._companies[company_id] = (
                company
            )

            self._users[admin_id] = (
                admin_user
            )

            self._email_index[normalized_email] = (
                admin_id
            )

            # --------------------------------
            # RETURN CREATED RECORDS
            # --------------------------------

            return company, admin_user


    # ======================================
    # CREATE EMPLOYEE
    # ======================================

    def create_employee(
        self,
        company_id: UUID,
        full_name: str,
        email: str,
        password_hash: str
    ) -> UserRecord:

        """
        Create an employee inside
        an existing company.

        Employees are always assigned
        the EMPLOYEE role.
        """

        normalized_email = (
            self._normalize_email(email)
        )

        with self._lock:

            # --------------------------------
            # VERIFY COMPANY EXISTS
            # --------------------------------

            if company_id not in self._companies:

                raise ResourceNotFoundError(
                    resource="Company"
                )

            # --------------------------------
            # CHECK EMAIL UNIQUENESS
            # --------------------------------

            if normalized_email in self._email_index:

                raise ResourceConflictError(
                    message="Email address is already registered."
                )

            # --------------------------------
            # CREATE EMPLOYEE RECORD
            # --------------------------------

            employee_id = uuid4()

            created_at = datetime.now(
                timezone.utc
            )

            employee = UserRecord(
                id=employee_id,
                company_id=company_id,
                full_name=full_name,
                email=normalized_email,
                password_hash=password_hash,
                role=UserRole.EMPLOYEE,
                is_active=True,
                created_at=created_at
            )

            # --------------------------------
            # SAVE EMPLOYEE
            # --------------------------------

            self._users[employee_id] = (
                employee
            )

            self._email_index[normalized_email] = (
                employee_id
            )

            return employee


    # ======================================
    # LIST COMPANY USERS
    # ======================================

    def list_users_by_company(
        self,
        company_id: UUID,
        offset: int,
        limit: int
    ) -> tuple[list[UserRecord], int]:

        """
        Retrieve users belonging
        only to the specified company.

        Supports pagination.
        """

        if offset < 0:

            raise ValueError(
                "Offset cannot be negative."
            )

        if limit < 1:

            raise ValueError(
                "Limit must be greater than zero."
            )

        with self._lock:

            # --------------------------------
            # FILTER BY COMPANY
            # --------------------------------

            company_users = [
                user
                for user in self._users.values()
                if user.company_id == company_id
            ]

            # --------------------------------
            # COUNT USERS
            # --------------------------------

            total = len(company_users)

            # --------------------------------
            # SORT USERS
            # --------------------------------

            company_users.sort(
                key=lambda user: (
                    user.created_at,
                    str(user.id)
                )
            )

            # --------------------------------
            # APPLY PAGINATION
            # --------------------------------

            paginated_users = company_users[
                offset:offset + limit
            ]

            # --------------------------------
            # RETURN RESULTS
            # --------------------------------

            return paginated_users, total


# ==========================================
# SHARED FAKE REPOSITORY INSTANCE
# ==========================================

@lru_cache(maxsize=1)
def get_fake_auth_repository() -> FakeAuthRepository:

    """
    Return a shared in-memory repository.

    This allows multiple API requests
    to access the same development data
    within a single application process.

    This function must not be used
    as a production database backend.
    """

    return FakeAuthRepository()