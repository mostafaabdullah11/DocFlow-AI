# ==========================================
# DOCFLOW AI - AUTHENTICATION SERVICE
# ==========================================

from app.core.permissions import check_permission
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.core.dependencies import PaginationParams

from app.core.exceptions import (
    AuthenticationError,
    ResourceConflictError
)

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password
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
    UserRole
)


# ==========================================
# COMPANY DATA RECORD
# ==========================================

@dataclass(frozen=True)
class CompanyRecord:

    """
    Internal representation of a company.

    The repository is responsible
    for providing these values.
    """

    id: UUID

    name: str

    created_at: datetime | None = None


# ==========================================
# USER DATA RECORD
# ==========================================

@dataclass(frozen=True)
class UserRecord:

    """
    Internal representation of a user.

    This object contains the password hash
    and must never be returned directly
    to the Frontend.
    """

    id: UUID

    company_id: UUID

    full_name: str

    email: str

    password_hash: str

    role: UserRole

    is_active: bool

    created_at: datetime | None = None


# ==========================================
# AUTH REPOSITORY CONTRACT
# ==========================================

class AuthRepository(Protocol):

    """
    Interface between AuthService
    and the data storage layer.

    Sprint 1:
        Fake in-memory repository.

    Sprint 2:
        PostgreSQL repository.

    Both implementations must follow
    the same methods and return types.
    """

    # --------------------------------------
    # FIND USER BY EMAIL
    # --------------------------------------

    def find_user_by_email(
        self,
        email: str
    ) -> UserRecord | None:
        ...


    # --------------------------------------
    # FIND USER BY ID
    # --------------------------------------

    def find_user_by_id(
        self,
        user_id: UUID
    ) -> UserRecord | None:
        ...


    # --------------------------------------
    # CREATE COMPANY AND ADMIN
    # --------------------------------------

    def create_company_and_admin(
        self,
        company_name: str,
        admin_full_name: str,
        email: str,
        password_hash: str
    ) -> tuple[CompanyRecord, UserRecord]:

        """
        Create a company and its first Admin.

        The real repository must perform
        both operations in one database
        transaction.

        Either both records are created,
        or neither is created.
        """
        ...


    # --------------------------------------
    # CREATE EMPLOYEE
    # --------------------------------------

    def create_employee(
        self,
        company_id: UUID,
        full_name: str,
        email: str,
        password_hash: str
    ) -> UserRecord:
        ...


    # --------------------------------------
    # LIST COMPANY USERS
    # --------------------------------------

    def list_users_by_company(
        self,
        company_id: UUID,
        offset: int,
        limit: int
    ) -> tuple[list[UserRecord], int]:

        """
        Return:

        1. Users belonging to the company.
        2. Total number of company users.
        """
        ...


# ==========================================
# AUTHENTICATION SERVICE
# ==========================================

class AuthService:

    """
    Business logic for:

    - Company registration.
    - Administrator creation.
    - User login.
    - JWT authentication.
    - Current user retrieval.
    - Employee creation.
    - Company user listing.

    Database access is handled
    exclusively through AuthRepository.
    """

    # --------------------------------------
    # INITIALIZATION
    # --------------------------------------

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

        """
        Convert an internal user record
        into a safe public API response.

        Password hashes are excluded.
        """

        return UserResponse(
            id=user.id,
            company_id=user.company_id,
            full_name=user.full_name,
            email=user.email,
            role=user.role,
            is_active=user.is_active,
            created_at=user.created_at
        )


    @staticmethod
    def _to_company_response(
        company: CompanyRecord
    ) -> CompanyResponse:

        return CompanyResponse(
            id=company.id,
            name=company.name,
            created_at=company.created_at
        )


    # ======================================
    # REGISTER COMPANY
    # ======================================

    def register_company(
        self,
        request: CompanyRegisterRequest
    ) -> CompanyRegistrationResponse:

        """
        Register a new company and
        create its first administrator.
        """

        email = str(request.email).lower()

        # ----------------------------------
        # CHECK EMAIL UNIQUENESS
        # ----------------------------------

        existing_user = (
            self.repository.find_user_by_email(
                email=email
            )
        )

        if existing_user is not None:

            raise ResourceConflictError(
                message="Email address is already registered."
            )

        # ----------------------------------
        # HASH ADMIN PASSWORD
        # ----------------------------------

        password = (
            request.password.get_secret_value()
        )

        password_hash = hash_password(
            password
        )

        # ----------------------------------
        # CREATE COMPANY AND ADMIN
        # ----------------------------------

        company, admin_user = (
            self.repository.create_company_and_admin(
                company_name=request.company_name,
                admin_full_name=request.admin_full_name,
                email=email,
                password_hash=password_hash
            )
        )

        # ----------------------------------
        # RETURN SAFE RESPONSE
        # ----------------------------------

        return CompanyRegistrationResponse(
            company=self._to_company_response(
                company
            ),
            admin_user=self._to_user_response(
                admin_user
            )
        )


    # ======================================
    # USER LOGIN
    # ======================================

    def authenticate_credentials(self, request: LoginRequest) -> UserRecord:
        """Check password and account state without issuing any token."""
        email = str(request.email).lower()

        password = (
            request.password.get_secret_value()
        )

        # ----------------------------------
        # FIND USER
        # ----------------------------------

        user = self.repository.find_user_by_email(
            email=email
        )

        if user is None:

            raise AuthenticationError(
                message="Invalid email or password."
            )

        # ----------------------------------
        # VERIFY PASSWORD
        # ----------------------------------

        password_is_valid = verify_password(
            plain_password=password,
            hashed_password=user.password_hash
        )

        if not password_is_valid:

            raise AuthenticationError(
                message="Invalid email or password."
            )

        # ----------------------------------
        # CHECK ACCOUNT STATUS
        # ----------------------------------

        if not user.is_active:

            raise AuthenticationError(
                message="Invalid email or password."
            )

        return user

    def token_for_user(self, user: UserRecord) -> TokenResponse:
        """Issue a JWT after all required authentication factors complete."""
        if not user.is_active:
            raise AuthenticationError(message="Authentication credentials are no longer valid.")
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

    def login(self, request: LoginRequest) -> TokenResponse:
        return self.token_for_user(self.authenticate_credentials(request))


    # ======================================
    # GET AUTHENTICATED USER RECORD
    # ======================================

    def get_current_user_record(
        self,
        token: str
    ) -> UserRecord:

        """
        Validate the access token,
        retrieve the user from storage,
        and verify current account data.

        This prevents relying only on
        potentially outdated JWT claims.
        """

        # ----------------------------------
        # VERIFY JWT
        # ----------------------------------

        claims = decode_access_token(
            token
        )

        # ----------------------------------
        # RETRIEVE USER
        # ----------------------------------

        user = self.repository.find_user_by_id(
            user_id=claims.user_id
        )

        if user is None:

            raise AuthenticationError(
                message="Authentication credentials are no longer valid."
            )

        # ----------------------------------
        # VERIFY USER STATUS
        # ----------------------------------

        if not user.is_active:

            raise AuthenticationError(
                message="Authentication credentials are no longer valid."
            )

        # ----------------------------------
        # VERIFY COMPANY
        # ----------------------------------

        if user.company_id != claims.company_id:

            raise AuthenticationError(
                message="Authentication credentials are no longer valid."
            )

        # ----------------------------------
        # VERIFY CURRENT ROLE
        # ----------------------------------

        if user.role.value != claims.role:

            raise AuthenticationError(
                message="Authentication credentials are no longer valid."
            )

        return user


    # ======================================
    # GET CURRENT USER
    # ======================================

    def get_current_user(
        self,
        token: str
    ) -> UserResponse:

        """
        Return the currently authenticated
        user's public profile.
        """

        user = self.get_current_user_record(
            token=token
        )

        return self._to_user_response(
            user
        )


    # ======================================
    # ADMIN AUTHORIZATION
    # ======================================

    @staticmethod
    def require_admin(
        current_user: UserRecord
    ) -> None:

        """
        Allow only active administrators
        to perform administrative actions.
        """

        if not current_user.is_active:

            raise AuthenticationError(
                message="Authentication credentials are no longer valid."
            )

        check_permission(current_user.role, "users:manage")


    # ======================================
    # CREATE EMPLOYEE
    # ======================================

    def create_employee(
        self,
        current_user: UserRecord,
        request: EmployeeCreateRequest
    ) -> UserResponse:

        """
        Create a new employee inside
        the authenticated Admin's company.

        The company ID is obtained from
        the authenticated user record.
        """

        # ----------------------------------
        # CHECK ADMIN PERMISSION
        # ----------------------------------

        self.require_admin(
            current_user
        )

        # ----------------------------------
        # NORMALIZE EMAIL
        # ----------------------------------

        email = str(request.email).lower()

        # ----------------------------------
        # CHECK EMAIL UNIQUENESS
        # ----------------------------------

        existing_user = (
            self.repository.find_user_by_email(
                email=email
            )
        )

        if existing_user is not None:

            raise ResourceConflictError(
                message="Email address is already registered."
            )

        # ----------------------------------
        # HASH EMPLOYEE PASSWORD
        # ----------------------------------

        password = (
            request.password.get_secret_value()
        )

        password_hash = hash_password(
            password
        )

        # ----------------------------------
        # CREATE EMPLOYEE RECORD
        # ----------------------------------

        employee = self.repository.create_employee(
            company_id=current_user.company_id,
            full_name=request.full_name,
            email=email,
            password_hash=password_hash
        )

        # ----------------------------------
        # RETURN SAFE RESPONSE
        # ----------------------------------

        return self._to_user_response(
            employee
        )


    # ======================================
    # LIST COMPANY USERS
    # ======================================

    def list_company_users(
        self,
        current_user: UserRecord,
        pagination: PaginationParams
    ) -> UserListResponse:

        """
        Return users belonging only
        to the authenticated Admin's company.
        """

        # ----------------------------------
        # CHECK ADMIN PERMISSION
        # ----------------------------------

        self.require_admin(
            current_user
        )

        # ----------------------------------
        # FETCH COMPANY USERS
        # ----------------------------------

        users, total = (
            self.repository.list_users_by_company(
                company_id=current_user.company_id,
                offset=pagination.offset,
                limit=pagination.limit
            )
        )

        # ----------------------------------
        # CONVERT TO PUBLIC RESPONSES
        # ----------------------------------

        user_responses = [
            self._to_user_response(user)
            for user in users
        ]

        # ----------------------------------
        # RETURN PAGINATED RESPONSE
        # ----------------------------------

        return UserListResponse(
            items=user_responses,
            total=total,
            page=pagination.page,
            page_size=pagination.page_size
        )