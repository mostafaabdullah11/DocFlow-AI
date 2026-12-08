# ==========================================
# DOCFLOW AI - AUTHENTICATION API ROUTES
# ==========================================

from typing import Annotated

from app.core.permissions import get_permissions
from app.schemas.auth import CurrentUserResponse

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
    service: AuthServiceDep
) -> TokenResponse:

    """
    POST /auth/login

    Validate user credentials and
    create an access token.
    """

    return service.login(
        request=request
    )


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