
"""DOCFLOW AI - Authentication Service."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.core.permissions import check_permission
from app.core.dependencies import PaginationParams

from app.core.exceptions import (
    AuthenticationError,
    PermissionDeniedError,
    ResourceConflictError,
)

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

from app.schemas.auth import (
    CompanyRegisterRequest,
    CompanyRegistrationResponse,
    CompanyResponse,
    EmployeeCreateRequest,
    LoginRequest,
    TokenResponse,
    UserListResponse,
    UserResponse,
    UserRole,
)


# ==========================================
# COMPANY DATA RECORD
# ==========================================

@dataclass(frozen=True)
class CompanyRecord:

    id: UUID

    name: str

    created_at: datetime | None = None


# ==========================================
# USER DATA RECORD
# ==========================================

@dataclass(frozen=True)
class UserRecord:

    id: UUID

    company_id: UUID

    full_name: str

    email: str

    password_hash: str

    role: UserRole

    is_active: bool

    created_at: datetime | None = None

    must_change_password: bool = False

    password_changed_at: datetime | None = None


# ==========================================
# AUTH REPOSITORY CONTRACT
# ==========================================

class AuthRepository(Protocol):

    def find_user_by_email(
        self,
        email: str
    ) -> UserRecord | None:
        ...

    def find_user_by_id(
        self,
        user_id: UUID
    ) -> UserRecord | None:
        ...

    def create_company_and_admin(
        self,
        company_name: str,
        admin_full_name: str,
        email: str,
        password_hash: str
    ) -> tuple[CompanyRecord, UserRecord]:
        ...

    def create_employee(
        self,
        company_id: UUID,
        full_name: str,
        email: str,
        password_hash: str
    ) -> UserRecord:
        ...

    def list_users_by_company(
        self,
        company_id: UUID,
        offset: int,
        limit: int
    ) -> tuple[list[UserRecord], int]:
        ...


# ==========================================
# AUTHENTICATION SERVICE
# ==========================================

class AuthService:

    def __init__(
        self,
        repository: AuthRepository
    ):

        self.repository = repository

    # ======================================
    # PRIVATE RESPONSE HELPERS
    # ======================================

    @staticmethod
    def _to_user_response(
        user: UserRecord
    ) -> UserResponse:

        return UserResponse(
            id=user.id,
            company_id=user.company_id,
            full_name=user.full_name,
            email=user.email,
            role=user.role,
            is_active=user.is_active,
            created_at=user.created_at,
        )

    @staticmethod
    def _to_company_response(
        company: CompanyRecord
    ) -> CompanyResponse:

        return CompanyResponse(
            id=company.id,
            name=company.name,
            created_at=company.created_at,
        )

    # ======================================
    # REGISTER COMPANY
    # ======================================

    def register_company(
        self,
        request: CompanyRegisterRequest
    ) -> CompanyRegistrationResponse:

        email = str(request.email).lower()

        existing_user = self.repository.find_user_by_email(
            email=email
        )

        if existing_user is not None:

            raise ResourceConflictError(
                message="Email address is already registered."
            )

        password = request.password.get_secret_value()

        password_hash = hash_password(password)

        company, admin_user = (
            self.repository.create_company_and_admin(
                company_name=request.company_name,
                admin_full_name=request.admin_full_name,
                email=email,
                password_hash=password_hash,
            )
        )

        return CompanyRegistrationResponse(
            company=self._to_company_response(company),
            admin_user=self._to_user_response(admin_user),
        )

    # ======================================
    # AUTHENTICATE CREDENTIALS
    # ======================================

    def authenticate_credentials(
        self,
        request: LoginRequest
    ) -> UserRecord:

        """
        Verify credentials without issuing a token.

        The API may require MFA or a temporary password
        change before authentication is completed.
        """

        email = str(request.email).lower()

        password = request.password.get_secret_value()

        user = self.repository.find_user_by_email(
            email=email
        )

        if user is None:

            raise AuthenticationError(
                message="Invalid email or password."
            )

        password_is_valid = verify_password(
            plain_password=password,
            hashed_password=user.password_hash,
        )

        if not password_is_valid:

            raise AuthenticationError(
                message="Invalid email or password."
            )

        if not user.is_active:

            raise AuthenticationError(
                message="Invalid email or password."
            )

        from app.services.platform_auth import memory_platform_store

        company_meta = memory_platform_store.company_status.get(user.company_id)
        if company_meta and company_meta.get("status") == "SUSPENDED":
            raise PermissionDeniedError(
                "This company account is currently suspended."
            )

        return user

    # ======================================
    # ISSUE ACCESS TOKEN
    # ======================================

    def token_for_user(
        self,
        user: UserRecord
    ) -> TokenResponse:

        if user.must_change_password:

            raise AuthenticationError(
                message="Password change required before login."
            )

        if not user.is_active:

            raise AuthenticationError(
                message="Authentication credentials are no longer valid."
            )

        access_token = create_access_token(
            user_id=user.id,
            company_id=user.company_id,
            role=user.role.value,
        )

        return TokenResponse(
            access_token=access_token,
            token_type="bearer",
            user=self._to_user_response(user),
        )

    # ======================================
    # USER LOGIN
    # ======================================

    def login(
        self,
        request: LoginRequest
    ) -> TokenResponse:

        user = self.authenticate_credentials(request)

        return self.token_for_user(user)

    # ======================================
    # GET AUTHENTICATED USER RECORD
    # ======================================

    def get_current_user_record(
        self,
        token: str
    ) -> UserRecord:

        claims = decode_access_token(token)

        # Use a tenant-scoped lookup when supported
        # by the PostgreSQL repository.

        scoped_lookup = getattr(
            self.repository,
            "find_user_by_id_scoped",
            None,
        )

        if scoped_lookup is not None:

            user = scoped_lookup(
                claims.company_id,
                claims.user_id,
            )

        else:

            user = self.repository.find_user_by_id(
                user_id=claims.user_id
            )

        # Verify that the account still exists.

        if user is None:

            raise AuthenticationError(
                message="Authentication credentials are no longer valid."
            )

        # Reject disabled accounts.

        if not user.is_active:

            raise AuthenticationError(
                message="Authentication credentials are no longer valid."
            )

        from app.services.platform_auth import memory_platform_store

        company_meta = memory_platform_store.company_status.get(user.company_id)
        if company_meta and company_meta.get("status") == "SUSPENDED":
            raise PermissionDeniedError(
                "This company account is currently suspended."
            )

        # Prevent cross-company access.

        if user.company_id != claims.company_id:

            raise AuthenticationError(
                message="Authentication credentials are no longer valid."
            )

        # Reject tokens containing outdated roles.

        if user.role.value != claims.role:

            raise AuthenticationError(
                message="Authentication credentials are no longer valid."
            )

        # Enforce temporary-password changes.

        if user.must_change_password:

            raise AuthenticationError(
                message="Password change required before access."
            )

        # Reject tokens issued before the last password change.

        if (
            user.password_changed_at is not None
            and claims.issued_at <= user.password_changed_at
        ):

            raise AuthenticationError(
                message="Authentication credentials have been revoked."
            )

        return user

    # ======================================
    # GET CURRENT USER
    # ======================================

    def get_current_user(
        self,
        token: str
    ) -> UserResponse:

        user = self.get_current_user_record(
            token=token
        )

        return self._to_user_response(user)

    # ======================================
    # ADMIN AUTHORIZATION
    # ======================================

    @staticmethod
    def require_admin(
        current_user: UserRecord
    ) -> None:

        if not current_user.is_active:

            raise AuthenticationError(
                message="Authentication credentials are no longer valid."
            )

        check_permission(
            current_user.role,
            "users:manage",
        )

    # ======================================
    # CREATE EMPLOYEE
    # ======================================

    def create_employee(
        self,
        current_user: UserRecord,
        request: EmployeeCreateRequest
    ) -> UserResponse:

        self.require_admin(current_user)

        email = str(request.email).lower()

        existing_user = self.repository.find_user_by_email(
            email=email
        )

        if existing_user is not None:

            raise ResourceConflictError(
                message="Email address is already registered."
            )

        password = request.password.get_secret_value()

        password_hash = hash_password(password)

        employee = self.repository.create_employee(
            company_id=current_user.company_id,
            full_name=request.full_name,
            email=email,
            password_hash=password_hash,
        )

        return self._to_user_response(employee)

    # ======================================
    # LIST COMPANY USERS
    # ======================================

    def list_company_users(
        self,
        current_user: UserRecord,
        pagination: PaginationParams
    ) -> UserListResponse:

        self.require_admin(current_user)

        users, total = self.repository.list_users_by_company(
            company_id=current_user.company_id,
            offset=pagination.offset,
            limit=pagination.limit,
        )

        user_responses = [
            self._to_user_response(user)
            for user in users
        ]

        return UserListResponse(
            items=user_responses,
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        )
