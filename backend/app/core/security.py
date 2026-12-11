# ==========================================
# DOCFLOW AI - SECURITY MODULE
# ==========================================

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid4

import jwt

from jwt.exceptions import (
    ExpiredSignatureError,
    InvalidTokenError
)

from pwdlib import PasswordHash

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError


# ==========================================
# SECURITY CONSTANTS
# ==========================================

JWT_ISSUER = "docflow-ai"

JWT_AUDIENCE = "docflow-ai-api"

TOKEN_TYPE = "access"

SUPPORTED_JWT_ALGORITHM = "HS256"

ALLOWED_ROLES = {
    "OWNER",
    "ADMIN",
    "MANAGER",
    "EMPLOYEE"
}


# ==========================================
# PASSWORD HASHING CONFIGURATION
# ==========================================

# Uses Argon2 through pwdlib.

password_hasher = PasswordHash.recommended()


# ==========================================
# PASSWORD HASHING
# ==========================================

def hash_password(password: str) -> str:

    """
    Hash a user's password using Argon2.

    The original password must never
    be stored in the database.
    """

    if not password:
        raise ValueError(
            "Password cannot be empty."
        )

    return password_hasher.hash(password)


# ==========================================
# PASSWORD VERIFICATION
# ==========================================

def verify_password(
    plain_password: str,
    hashed_password: str
) -> bool:

    """
    Compare a plain-text password
    against its stored password hash.

    Returns True if the password matches.
    Returns False otherwise.
    """

    if not plain_password or not hashed_password:
        return False

    try:

        return password_hasher.verify(
            plain_password,
            hashed_password
        )

    except Exception:

        # Fail closed if the stored hash
        # is invalid or unsupported.

        return False


# ==========================================
# JWT TOKEN DATA MODEL
# ==========================================

@dataclass(frozen=True)
class TokenClaims:

    """
    Validated information extracted
    from a JWT access token.
    """

    user_id: UUID

    company_id: UUID

    role: Literal[
        "OWNER",
        "ADMIN",
        "MANAGER",
        "EMPLOYEE"
    ]

    token_id: UUID

    expires_at: datetime
    issued_at: datetime


# ==========================================
# JWT SECRET VALIDATION
# ==========================================

def get_jwt_secret() -> str:

    """
    Load the JWT signing secret.

    The secret must be configured
    through environment variables.

    Weak or placeholder secrets
    are not accepted.
    """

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
            "Replace the placeholder JWT_SECRET "
            "with a secure random secret."
        )

    if len(secret.encode("utf-8")) < 32:

        raise RuntimeError(
            "JWT_SECRET must contain at least "
            "32 bytes."
        )

    return secret


# ==========================================
# CREATE JWT ACCESS TOKEN
# ==========================================

def create_access_token(
    user_id: UUID | str,
    company_id: UUID | str,
    role: str
) -> str:

    """
    Create a signed JWT access token.

    The user and company identifiers
    must come from authenticated,
    trusted backend records.

    Never trust client-supplied role
    or company ownership information.
    """

    settings = get_settings()

    secret = get_jwt_secret()

    # Validate UUID identifiers.
    validated_user_id = UUID(str(user_id))

    validated_company_id = UUID(str(company_id))

    # Validate user role.
    normalized_role = role.upper()

    if normalized_role not in ALLOWED_ROLES:

        raise ValueError(
            "Invalid user role."
        )

    # Current UTC time.
    now = datetime.now(timezone.utc)

    # Token expiration.
    expires_at = now + timedelta(
        hours=settings.JWT_EXPIRATION_HOURS
    )

    # Unique identifier for the token.
    token_id = uuid4()

    # JWT payload.
    payload = {
        "sub": str(validated_user_id),
        "company_id": str(validated_company_id),
        "role": normalized_role,
        "jti": str(token_id),
        "token_type": TOKEN_TYPE,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": now.timestamp(),
        "nbf": now,
        "exp": expires_at
    }

    # Sign and encode the token.
    encoded_token = jwt.encode(
        payload,
        secret,
        algorithm=SUPPORTED_JWT_ALGORITHM
    )

    return encoded_token


# ==========================================
# DECODE AND VALIDATE JWT TOKEN
# ==========================================

def decode_access_token(
    token: str
) -> TokenClaims:

    """
    Validate a JWT access token.

    Checks:
    - Token signature.
    - Expiration time.
    - Issuer.
    - Audience.
    - Required claims.
    - Token type.
    - User and company identifiers.
    - User role.

    Returns validated token claims.
    """

    if not token:

        raise AuthenticationError(
            "Authentication token is required."
        )

    secret = get_jwt_secret()

    try:

        payload = jwt.decode(
            token,
            secret,
            algorithms=[
                SUPPORTED_JWT_ALGORITHM
            ],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
            options={
                "require": [
                    "sub",
                    "company_id",
                    "role",
                    "jti",
                    "token_type",
                    "iss",
                    "aud",
                    "iat",
                    "nbf",
                    "exp"
                ]
            }
        )

    except ExpiredSignatureError:

        raise AuthenticationError(
            "Authentication token has expired."
        )

    except InvalidTokenError:

        raise AuthenticationError(
            "Invalid authentication token."
        )

    # --------------------------------------
    # VALIDATE TOKEN CONTENT
    # --------------------------------------

    try:

        if payload["token_type"] != TOKEN_TYPE:

            raise ValueError(
                "Invalid token type."
            )

        role = payload["role"]

        if role not in ALLOWED_ROLES:

            raise ValueError(
                "Invalid role."
            )

        user_id = UUID(
            str(payload["sub"])
        )

        company_id = UUID(
            str(payload["company_id"])
        )

        token_id = UUID(
            str(payload["jti"])
        )

        expires_at = datetime.fromtimestamp(
            payload["exp"],
            tz=timezone.utc
        )
        issued_at = datetime.fromtimestamp(payload["iat"], tz=timezone.utc)

    except (
        KeyError,
        TypeError,
        ValueError,
        OverflowError
    ):

        raise AuthenticationError(
            "Invalid authentication token."
        )

    # --------------------------------------
    # RETURN VALIDATED CLAIMS
    # --------------------------------------

    return TokenClaims(
        user_id=user_id,
        company_id=company_id,
        role=role,
        token_id=token_id,
        expires_at=expires_at,
        issued_at=issued_at
    )