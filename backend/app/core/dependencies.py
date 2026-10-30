# ==========================================
# DOCFLOW AI - DEPENDENCY INJECTION
# ==========================================

from typing import Annotated

from fastapi import Depends, Query
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)

from pydantic import BaseModel, Field

from app.core.config import (
    Settings,
    get_settings
)

from app.core.exceptions import AuthenticationError


# ==========================================
# SECURITY SCHEME
# ==========================================

# Extracts Bearer tokens from HTTP requests.
#
# auto_error=False allows us to handle
# missing authentication consistently.

bearer_scheme = HTTPBearer(
    scheme_name="BearerAuth",
    description="JWT Bearer authentication",
    auto_error=False
)


# ==========================================
# APPLICATION SETTINGS DEPENDENCY
# ==========================================

def get_app_settings() -> Settings:

    """
    Return application configuration.

    Uses the cached settings instance
    defined in core/config.py.
    """

    return get_settings()


# Reusable dependency for application settings.

SettingsDep = Annotated[
    Settings,
    Depends(get_app_settings)
]


# ==========================================
# OPTIONAL BEARER TOKEN DEPENDENCY
# ==========================================

async def get_optional_bearer_token(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme)
    ]
) -> str | None:

    """
    Extract a Bearer token if provided.

    This function only extracts the token.
    It does not verify JWT signatures,
    expiration, or user permissions.
    """

    if credentials is None:
        return None

    if credentials.scheme.lower() != "bearer":
        return None

    token = credentials.credentials.strip()

    if not token:
        return None

    return token


# ==========================================
# REQUIRED BEARER TOKEN DEPENDENCY
# ==========================================

async def require_bearer_token(
    token: Annotated[
        str | None,
        Depends(get_optional_bearer_token)
    ]
) -> str:

    """
    Require an Authorization Bearer token.

    JWT validation will be performed
    by the authentication layer.
    """

    if token is None:

        raise AuthenticationError(
            message="Missing or invalid authentication token."
        )

    return token


# ==========================================
# REUSABLE AUTHENTICATION DEPENDENCIES
# ==========================================

OptionalBearerTokenDep = Annotated[
    str | None,
    Depends(get_optional_bearer_token)
]


BearerTokenDep = Annotated[
    str,
    Depends(require_bearer_token)
]


# ==========================================
# PAGINATION MODEL
# ==========================================

class PaginationParams(BaseModel):

    """
    Shared pagination parameters.

    Used for APIs that return
    lists of database records.
    """

    page: int = Field(
        default=1,
        ge=1
    )

    page_size: int = Field(
        default=20,
        ge=1,
        le=100
    )

    @property
    def offset(self) -> int:

        """
        Calculate the database query offset.
        """

        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:

        """
        Return the maximum number
        of records per page.
        """

        return self.page_size


# ==========================================
# PAGINATION DEPENDENCY
# ==========================================

def get_pagination_params(
    page: Annotated[
        int,
        Query(
            ge=1,
            description="Page number starting from 1"
        )
    ] = 1,

    page_size: Annotated[
        int,
        Query(
            ge=1,
            le=100,
            description="Number of records per page"
        )
    ] = 20

) -> PaginationParams:

    """
    Validate and return pagination settings.
    """

    return PaginationParams(
        page=page,
        page_size=page_size
    )


# ==========================================
# REUSABLE PAGINATION DEPENDENCY
# ==========================================

PaginationDep = Annotated[
    PaginationParams,
    Depends(get_pagination_params)
]