from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid4

import jwt

from jwt.exceptions import (
    ExpiredSignatureError,
    InvalidTokenError,
)

from pwdlib import PasswordHash

from app.core.config import get_settings
from app.core.exceptions import (
    AuthenticationError,
    PermissionDeniedError,
)


JWT_ISSUER = "docflow-ai"

JWT_AUDIENCE = "docflow-ai-api"

TOKEN_TYPE = "access"

SUPPORTED_JWT_ALGORITHM = "HS256"


ALLOWED_ROLES = {
    "OWNER",
    "ADMIN",
    "MANAGER",
    "EMPLOYEE",
}

ALLOWED_PLATFORM_ROLES = {
    "SUPER_ADMIN",
    "PLATFORM_STAFF",
}


password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:

    if not password:

        raise ValueError(
            "Password cannot be empty."
        )

    return password_hasher.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:

    if not plain_password or not hashed_password:

        return False

    try:

        return password_hasher.verify(
            plain_password,
            hashed_password,
        )

    except Exception:

        return False


@dataclass(frozen=True)
class TokenClaims:

    user_id: UUID

    company_id: UUID

    role: Literal[
        "OWNER",
        "ADMIN",
        "MANAGER",
        "EMPLOYEE",
    ]

    token_id: UUID

    expires_at: datetime

    issued_at: datetime

    session_id: UUID | None = None


@dataclass(frozen=True)
class PlatformTokenClaims:

    user_id: UUID

    role: Literal[
        "SUPER_ADMIN",
        "PLATFORM_STAFF",
    ]

    token_id: UUID

    expires_at: datetime

    issued_at: datetime

    session_id: UUID | None = None


def get_jwt_secret() -> str:

    settings = get_settings()

    if settings.JWT_ALGORITHM != SUPPORTED_JWT_ALGORITHM:

        raise RuntimeError(
            "Unsupported JWT signing algorithm."
        )

    if settings.JWT_SECRET is None:

        raise RuntimeError(
            "JWT_SECRET is not configured."
        )

    secret = settings.JWT_SECRET.get_secret_value()

    if secret == "SET_RANDOM_SECRET_LOCALLY":

        raise RuntimeError(
            "Replace the placeholder JWT_SECRET."
        )

    if (
        not secret.strip()
        or len(secret.encode("utf-8")) < 32
    ):

        raise RuntimeError(
            "JWT_SECRET must contain at least 32 bytes."
        )

    return secret


def create_access_token(
    user_id: UUID | str,
    company_id: UUID | str,
    role: str,
    session_id: UUID | str | None = None,
    *,
    expires_at: datetime | None = None,
) -> str:

    settings = get_settings()

    normalized_role = role.upper()

    if normalized_role not in ALLOWED_ROLES:

        raise ValueError(
            "Invalid user role."
        )

    now = datetime.now(timezone.utc)

    if settings.AUTH_STORAGE == "postgres":

        if session_id is None or expires_at is None:
            raise ValueError("A persistent session and expiry are required.")
        if expires_at.utcoffset() is None:
            raise ValueError("Expiry must be timezone-aware.")
        if not now < expires_at <= now + timedelta(days=7):
            raise ValueError("Invalid persistent session expiry.")

    else:

        if expires_at is not None:
            raise ValueError("Explicit expiry is only for persistent sessions.")
        expires_at = now + timedelta(hours=settings.JWT_EXPIRATION_HOURS)

    claims = {
        "sub": str(UUID(str(user_id))),
        "company_id": str(UUID(str(company_id))),
        "role": normalized_role,
        "jti": str(uuid4()),
        "token_type": TOKEN_TYPE,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": now.timestamp(),
        "nbf": now,
        "exp": expires_at,
    }

    if session_id is not None:

        claims["sid"] = str(
            UUID(str(session_id))
        )

    return jwt.encode(
        claims,
        get_jwt_secret(),
        algorithm=SUPPORTED_JWT_ALGORITHM,
    )


def decode_access_token(
    token: str,
) -> TokenClaims:

    if not token:

        raise AuthenticationError(
            "Authentication token is required."
        )

    try:

        claims = jwt.decode(
            token,
            get_jwt_secret(),
            algorithms=[
                SUPPORTED_JWT_ALGORITHM
            ],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
            options={
                "require": [
                    "sub",
                    "role",
                    "jti",
                    "token_type",
                    "iss",
                    "aud",
                    "iat",
                    "nbf",
                    "exp",
                ]
            },
        )

    except ExpiredSignatureError as exc:

        raise AuthenticationError(
            "Authentication token has expired."
        ) from exc

    except InvalidTokenError as exc:

        raise AuthenticationError(
            "Invalid authentication token."
        ) from exc

    if (
        claims.get("scope") == "platform"
        or claims.get("role") in ALLOWED_PLATFORM_ROLES
    ):
        raise PermissionDeniedError(
            "Platform accounts cannot access tenant workspaces."
        )

    try:

        if claims["token_type"] != TOKEN_TYPE:

            raise ValueError(
                "Invalid token type."
            )

        if "company_id" not in claims:
            raise ValueError("Missing company_id.")

        role = claims["role"]

        if role not in ALLOWED_ROLES:

            raise ValueError(
                "Invalid role."
            )

        result = TokenClaims(
            user_id=UUID(str(claims["sub"])),

            company_id=UUID(
                str(claims["company_id"])
            ),

            role=role,

            token_id=UUID(
                str(claims["jti"])
            ),

            issued_at=datetime.fromtimestamp(
                claims["iat"],
                tz=timezone.utc,
            ),

            expires_at=datetime.fromtimestamp(
                claims["exp"],
                tz=timezone.utc,
            ),

            session_id=(
                UUID(str(claims["sid"]))
                if claims.get("sid")
                else None
            ),
        )

    except (
        KeyError,
        TypeError,
        ValueError,
        OverflowError,
    ) as exc:

        raise AuthenticationError(
            "Invalid authentication token."
        ) from exc

    if get_settings().AUTH_STORAGE == "postgres":

        if result.session_id is None:

            raise AuthenticationError(
                "A persistent session is required."
            )

        from app.services.persistent_auth import (
            validate_session,
        )

        validate_session(result)

    return result


def create_platform_access_token(
    user_id: UUID | str,
    role: str,
    session_id: UUID | str | None = None,
    *,
    expires_at: datetime | None = None,
) -> str:

    settings = get_settings()

    normalized_role = role.upper()

    if normalized_role not in ALLOWED_PLATFORM_ROLES:
        raise ValueError("Invalid platform role.")

    now = datetime.now(timezone.utc)

    if settings.AUTH_STORAGE == "postgres":
        if session_id is None or expires_at is None:
            raise ValueError("A persistent session and expiry are required.")
        if expires_at.utcoffset() is None:
            raise ValueError("Expiry must be timezone-aware.")
        if not now < expires_at <= now + timedelta(days=7):
            raise ValueError("Invalid persistent session expiry.")
    else:
        if expires_at is not None:
            raise ValueError("Explicit expiry is only for persistent sessions.")
        expires_at = now + timedelta(hours=settings.JWT_EXPIRATION_HOURS)

    claims = {
        "sub": str(UUID(str(user_id))),
        "scope": "platform",
        "role": normalized_role,
        "jti": str(uuid4()),
        "token_type": TOKEN_TYPE,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": now.timestamp(),
        "nbf": now,
        "exp": expires_at,
    }

    if session_id is not None:
        claims["sid"] = str(UUID(str(session_id)))

    return jwt.encode(
        claims,
        get_jwt_secret(),
        algorithm=SUPPORTED_JWT_ALGORITHM,
    )


def is_platform_jwt(token: str) -> bool:
    if not token:
        return False
    try:
        unverified = jwt.decode(
            token,
            options={
                "verify_signature": False,
                "verify_exp": False,
                "verify_nbf": False,
                "verify_aud": False,
                "verify_iss": False,
            },
        )
        return bool(
            isinstance(unverified, dict)
            and (
                unverified.get("scope") == "platform"
                or unverified.get("role") in ALLOWED_PLATFORM_ROLES
            )
        )
    except Exception:
        return False


def decode_platform_access_token(
    token: str,
    *,
    validate_db_session: bool = True,
) -> PlatformTokenClaims:

    if not token:
        raise AuthenticationError("Authentication token is required.")

    try:
        claims = jwt.decode(
            token,
            get_jwt_secret(),
            algorithms=[SUPPORTED_JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
            options={
                "require": [
                    "sub",
                    "role",
                    "jti",
                    "token_type",
                    "iss",
                    "aud",
                    "iat",
                    "nbf",
                    "exp",
                ]
            },
        )
    except ExpiredSignatureError as exc:
        raise AuthenticationError("Authentication token has expired.") from exc
    except InvalidTokenError as exc:
        raise AuthenticationError("Invalid authentication token.") from exc

    if claims.get("token_type") != TOKEN_TYPE:
        raise AuthenticationError("Invalid authentication token.")

    if (
        claims.get("role") in ALLOWED_ROLES
        or claims.get("scope") != "platform"
    ):
        raise PermissionDeniedError("Platform authorization is required.")

    role = claims.get("role")
    if role not in ALLOWED_PLATFORM_ROLES:
        raise AuthenticationError("Invalid authentication token.")

    try:
        result = PlatformTokenClaims(
            user_id=UUID(str(claims["sub"])),
            role=role,
            token_id=UUID(str(claims["jti"])),
            issued_at=datetime.fromtimestamp(claims["iat"], tz=timezone.utc),
            expires_at=datetime.fromtimestamp(claims["exp"], tz=timezone.utc),
            session_id=(
                UUID(str(claims["sid"]))
                if claims.get("sid")
                else None
            ),
        )
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise AuthenticationError("Invalid authentication token.") from exc

    if validate_db_session and get_settings().AUTH_STORAGE == "postgres":
        if result.session_id is None:
            raise AuthenticationError("A persistent session is required.")
        from app.services.platform_auth import validate_platform_session

        validate_platform_session(result)

    return result