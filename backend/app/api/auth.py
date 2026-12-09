# ==========================================
# DOCFLOW AI - AUTHENTICATION API ROUTES
# ==========================================

from typing import Annotated
import secrets

from fastapi import Cookie, Header, HTTPException, Response

from app.core.permissions import get_permissions
from app.schemas.auth import CurrentUserResponse
from app.services.session_service import InMemorySessionService

from fastapi import (
    APIRouter,
    Depends,
    status
)

from app.core.dependencies import BearerTokenDep
from app.core.config import get_settings

from app.services.auth_service import (
    AuthRepository,
    AuthService
)

from app.repositories.postgres_auth_repository import (
    PostgresAuthRepository
)

from app.repositories.auth_repository import (
    FakeAuthRepository,
    get_fake_auth_repository
)

from app.schemas.auth import (
    APIError,
    CompanyRegisterRequest,
    CompanyRegistrationResponse,
    LoginRequest,
    TokenResponse,
)


# Development/testing only: sessions are in process memory and are not
# suitable for a shared or multi-worker production deployment.
_dev_sessions = InMemorySessionService()
_REFRESH_COOKIE = "docflow_refresh"
_CSRF_COOKIE = "docflow_csrf"


def _require_dev_sessions() -> None:
    settings = get_settings()
    if settings.AUTH_STORAGE != "memory" or settings.is_production:
        raise HTTPException(
            status_code=503,
            detail="Persistent session storage is not configured.",
        )


def _put_session_cookies(response: Response, refresh_token: str) -> None:
    csrf = secrets.token_urlsafe(32)
    # Local HTTP development only; production sessions are disabled above.
    response.set_cookie(
        _REFRESH_COOKIE, refresh_token, httponly=True, secure=False,
        samesite="strict", path="/auth", max_age=7 * 24 * 3600,
    )
    response.set_cookie(
        _CSRF_COOKIE, csrf, httponly=False, secure=False,
        samesite="strict", path="/auth", max_age=7 * 24 * 3600,
    )
    response.headers["Cache-Control"] = "no-store"


def _clear_session_cookies(response: Response) -> None:
    response.delete_cookie(_REFRESH_COOKIE, path="/auth")
    response.delete_cookie(_CSRF_COOKIE, path="/auth")
    response.headers["Cache-Control"] = "no-store"


def _validate_csrf(cookie: str | None, header: str | None) -> None:
    if not cookie or not header or not secrets.compare_digest(cookie, header):
        raise HTTPException(403, "CSRF token missing or invalid.")


# ==========================================
# AUTHENTICATION ROUTER
# ==========================================

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


# ==========================================
# REPOSITORY DEPENDENCY
# ==========================================

FakeAuthRepositoryDep = Annotated[
    FakeAuthRepository,
    Depends(get_fake_auth_repository)
]


def get_auth_repository(
    fake_repository: FakeAuthRepositoryDep
) -> AuthRepository:

    """
    Select a repository based on AUTH_STORAGE.

    memory:
        Sprint 1 in-memory repository.

    postgres:
        Persistent PostgreSQL repository.
    """

    settings = get_settings()

    if (
        settings.is_production
        and settings.AUTH_STORAGE != "postgres"
    ):
        raise RuntimeError(
            "Production authentication requires "
            "AUTH_STORAGE=postgres."
        )

    if settings.AUTH_STORAGE == "postgres":
        return PostgresAuthRepository()

    return fake_repository


AuthRepositoryDep = Annotated[
    AuthRepository,
    Depends(get_auth_repository)
]


# ==========================================
# AUTH SERVICE DEPENDENCY
# ==========================================

def get_auth_service(
    repository: AuthRepositoryDep
) -> AuthService:

    """
    Create an authentication service
    using the configured repository.
    """

    return AuthService(
        repository=repository
    )


AuthServiceDep = Annotated[
    AuthService,
    Depends(get_auth_service)
]


# ==========================================
# REGISTER COMPANY
# ==========================================

@router.post(
    "/register-company",
    response_model=CompanyRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a New Company",
    description=(
        "Create a company and its first "
        "administrator account."
    ),
    responses={
        409: {
            "model": APIError,
            "description": "Email address already registered"
        },
        422: {
            "model": APIError,
            "description": "Invalid registration data"
        },
        500: {
            "model": APIError,
            "description": "Internal server error"
        }
    }
)
def register_company(
    request: CompanyRegisterRequest,
    service: AuthServiceDep
) -> CompanyRegistrationResponse:

    """
    POST /auth/register-company

    Register a new company and create
    its initial ADMIN user.
    """

    return service.register_company(
        request=request
    )


# ==========================================
# LOGIN
# ==========================================

@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="User Login",
    description=(
        "Authenticate a user using email "
        "and password, then return a JWT."
    ),
    responses={
        401: {
            "model": APIError,
            "description": "Invalid login credentials"
        },
        422: {
            "model": APIError,
            "description": "Invalid request data"
        },
        500: {
            "model": APIError,
            "description": "Internal server error"
        }
    }
)
def login(
    request: LoginRequest,
    service: AuthServiceDep,
    response: Response,
) -> TokenResponse:

    """
    POST /auth/login

    Validate user credentials and
    create an access token.
    """

    result = service.login(request=request)
    # Keep the original login response contract; issue a refresh cookie only
    # while running an isolated in-memory development/testing backend.
    if get_settings().AUTH_STORAGE == "memory" and not get_settings().is_production:
        refresh, _ = _dev_sessions.issue(result.user.id, result.user.company_id)
        _put_session_cookies(response, refresh)
    return result


# ==========================================
# CURRENT USER
# ==========================================

@router.get(
    "/me",
    response_model=CurrentUserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Current User",
    description=(
        "Return the authenticated user's "
        "current account information."
    ),
    responses={
        401: {
            "model": APIError,
            "description": "Missing, expired or invalid token"
        },
        500: {
            "model": APIError,
            "description": "Internal server error"
        }
    }
)
def get_current_user(
    token: BearerTokenDep,
    service: AuthServiceDep
) -> CurrentUserResponse:

    user = service.get_current_user(token=token)

    return CurrentUserResponse(
        **user.model_dump(),
        permissions=get_permissions(user.role)
    )

@router.post("/refresh", response_model=TokenResponse)
def refresh_session(
    response: Response,
    service: AuthServiceDep,
    refresh_token: Annotated[str | None, Cookie(alias=_REFRESH_COOKIE)] = None,
    csrf_cookie: Annotated[str | None, Cookie(alias=_CSRF_COOKIE)] = None,
    csrf_header: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> TokenResponse:
    """Rotate a development refresh token and issue a new access JWT."""
    _require_dev_sessions()
    _validate_csrf(csrf_cookie, csrf_header)
    if not refresh_token:
        raise HTTPException(401, "Refresh session missing.")
    # Token reuse detection is performed inside the synchronized store.
    rotated_token, session = _dev_sessions.rotate(refresh_token)
    user = service.repository.find_user_by_id(session.user_id)
    if (
        user is None or not user.is_active
        or user.company_id != session.company_id
    ):
        _dev_sessions.revoke(rotated_token)
        raise HTTPException(401, "Refresh session is no longer valid.")
    from app.core.security import create_access_token

    access = create_access_token(
        user_id=user.id, company_id=user.company_id, role=user.role.value,
    )
    _put_session_cookies(response, rotated_token)
    return TokenResponse(
        access_token=access, token_type="bearer",
        user=service._to_user_response(user),
    )


@router.post("/logout", status_code=204)
def logout_session(
    response: Response,
    refresh_token: Annotated[str | None, Cookie(alias=_REFRESH_COOKIE)] = None,
    csrf_cookie: Annotated[str | None, Cookie(alias=_CSRF_COOKIE)] = None,
    csrf_header: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> None:
    """Revoke this browser's development refresh session."""
    _require_dev_sessions()
    _validate_csrf(csrf_cookie, csrf_header)
    if refresh_token:
        _dev_sessions.revoke(refresh_token)
    _clear_session_cookies(response)
