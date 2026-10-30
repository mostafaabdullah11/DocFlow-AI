# ==========================================
# DOCFLOW AI - AUTHENTICATION API ROUTES
# ==========================================

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    status
)

from app.core.dependencies import BearerTokenDep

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
    UserResponse
)

from app.services.auth_service import AuthService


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


# ==========================================
# AUTH SERVICE DEPENDENCY
# ==========================================

def get_auth_service(
    repository: FakeAuthRepositoryDep
) -> AuthService:

    """
    Create an authentication service
    using the configured repository.

    Sprint 1:
        FakeAuthRepository.

    Sprint 2:
        PostgreSQL repository.

    The API routes should not need
    to change when storage changes.
    """

    return AuthService(
        repository=repository
    )


AuthServiceDep = Annotated[
    AuthService,
    Depends(get_auth_service)
]


# ==========================================
# REGISTER COMPANY ENDPOINT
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

    Register a new company and
    create its initial ADMIN user.

    Request:
        CompanyRegisterRequest

    Response:
        CompanyRegistrationResponse

    Success:
        HTTP 201 Created
    """

    return service.register_company(
        request=request
    )


# ==========================================
# LOGIN ENDPOINT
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

    Validate the user's credentials
    and create an access token.

    Request:
        LoginRequest

    Response:
        TokenResponse

    Success:
        HTTP 200 OK

    Errors:
        HTTP 401 Unauthorized
        HTTP 422 Validation Error
    """

    return service.login(
        request=request
    )


# ==========================================
# CURRENT USER ENDPOINT
# ==========================================

@router.get(
    "/me",
    response_model=UserResponse,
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
) -> UserResponse:

    """
    GET /auth/me

    Requires:
        Authorization: Bearer <token>

    Response:
        UserResponse

    Success:
        HTTP 200 OK

    Errors:
        HTTP 401 Unauthorized
    """

    return service.get_current_user(
        token=token
    )