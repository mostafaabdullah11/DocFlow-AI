"""
DocFlow AI - Security Tests

Sprint 1 - Backend

Tests included:
    - Password hashing
    - Password verification
    - JWT generation
    - JWT decoding
    - JWT expiration
    - JWT signature validation
    - JWT issuer validation
    - JWT audience validation
    - JWT claim validation

Security libraries:
    - pwdlib / Argon2
    - PyJWT

All tests use a test-only JWT secret.

No production secrets are used.
No database connection is required.
"""

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
import pytest

from app.core import security
from app.core.exceptions import AuthenticationError
from app.core.security import (
    JWT_AUDIENCE,
    JWT_ISSUER,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


# ============================================================
# 1. TEST CONFIGURATION
# ============================================================

TEST_JWT_SECRET = (
    "docflow-ai-security-tests-"
    "secret-key-2026-only"
)


@pytest.fixture(autouse=True)
def use_test_jwt_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Replace the real JWT secret with a test-only secret.

    This fixture runs automatically before each test.
    """

    monkeypatch.setattr(
        security,
        "get_jwt_secret",
        lambda: TEST_JWT_SECRET,
    )


@pytest.fixture
def sample_user_id() -> UUID:
    """
    Generate a random user UUID.
    """

    return uuid4()


@pytest.fixture
def sample_company_id() -> UUID:
    """
    Generate a random company UUID.
    """

    return uuid4()


@pytest.fixture
def valid_admin_token(
    sample_user_id: UUID,
    sample_company_id: UUID,
) -> str:
    """
    Generate a valid ADMIN JWT for testing.
    """

    return create_access_token(
        user_id=sample_user_id,
        company_id=sample_company_id,
        role="ADMIN",
    )


# ============================================================
# 2. PASSWORD HASHING TESTS
# ============================================================

def test_hash_password_returns_string() -> None:
    """
    Password hashing should return a string.
    """

    password = "StrongPassword123!"

    hashed_password = hash_password(password)

    assert isinstance(hashed_password, str)
    assert len(hashed_password) > 0


def test_hash_password_does_not_return_plaintext() -> None:
    """
    The hashed password must differ
    from the original password.
    """

    password = "StrongPassword123!"

    hashed_password = hash_password(password)

    assert hashed_password != password

    assert password not in hashed_password


def test_password_uses_argon2() -> None:
    """
    Passwords should be hashed using Argon2.
    """

    password = "StrongPassword123!"

    hashed_password = hash_password(password)

    assert hashed_password.startswith(
        "$argon2"
    )


def test_same_password_produces_different_hashes() -> None:
    """
    Argon2 uses random salts.

    Hashing the same password twice should
    normally produce two different hashes.
    """

    password = "StrongPassword123!"

    first_hash = hash_password(password)
    second_hash = hash_password(password)

    assert first_hash != second_hash

    assert verify_password(
        password,
        first_hash,
    ) is True

    assert verify_password(
        password,
        second_hash,
    ) is True


# ============================================================
# 3. PASSWORD VERIFICATION TESTS
# ============================================================

def test_verify_correct_password() -> None:
    """
    The correct password should match its hash.
    """

    password = "MySecurePassword123!"

    hashed_password = hash_password(password)

    result = verify_password(
        password,
        hashed_password,
    )

    assert result is True


def test_verify_wrong_password() -> None:
    """
    An incorrect password must not match.
    """

    correct_password = "CorrectPassword123!"

    wrong_password = "WrongPassword123!"

    hashed_password = hash_password(
        correct_password
    )

    result = verify_password(
        wrong_password,
        hashed_password,
    )

    assert result is False


def test_password_verification_is_case_sensitive() -> None:
    """
    Passwords must be case-sensitive.
    """

    password = "SecurePassword123!"

    hashed_password = hash_password(password)

    assert verify_password(
        password,
        hashed_password,
    ) is True

    assert verify_password(
        "securepassword123!",
        hashed_password,
    ) is False


def test_password_verification_supports_unicode() -> None:
    """
    Password hashing should support Unicode text.
    """

    password = "Secure-عبسلام-2026!"

    hashed_password = hash_password(password)

    assert verify_password(
        password,
        hashed_password,
    ) is True

    assert verify_password(
        "Secure-Other-2026!",
        hashed_password,
    ) is False


# ============================================================
# 4. JWT CREATION TESTS
# ============================================================

def test_create_access_token_returns_string(
    sample_user_id: UUID,
    sample_company_id: UUID,
) -> None:
    """
    JWT creation should return a non-empty string.
    """

    token = create_access_token(
        user_id=sample_user_id,
        company_id=sample_company_id,
        role="ADMIN",
    )

    assert isinstance(token, str)
    assert len(token) > 20


def test_jwt_has_three_segments(
    valid_admin_token: str,
) -> None:
    """
    A JWT normally contains three segments:

        HEADER.PAYLOAD.SIGNATURE
    """

    segments = valid_admin_token.split(".")

    assert len(segments) == 3

    assert all(
        len(segment) > 0
        for segment in segments
    )


def test_jwt_uses_hs256(
    valid_admin_token: str,
) -> None:
    """
    Access tokens must use HS256.
    """

    header = jwt.get_unverified_header(
        valid_admin_token
    )

    assert header["alg"] == "HS256"


def test_created_token_contains_required_claims(
    valid_admin_token: str,
    sample_user_id: UUID,
    sample_company_id: UUID,
) -> None:
    """
    A JWT must contain the information needed
    to identify its user, company, and validity.
    """

    payload = jwt.decode(
        valid_admin_token,
        TEST_JWT_SECRET,
        algorithms=["HS256"],
        issuer=JWT_ISSUER,
        audience=JWT_AUDIENCE,
    )

    required_claims = {
        "sub",
        "company_id",
        "role",
        "jti",
        "token_type",
        "iss",
        "aud",
        "iat",
        "nbf",
        "exp",
    }

    assert required_claims.issubset(
        payload.keys()
    )

    assert payload["sub"] == str(
        sample_user_id
    )

    assert payload["company_id"] == str(
        sample_company_id
    )

    assert payload["role"] == "ADMIN"

    assert payload["token_type"] == "access"

    assert payload["iss"] == JWT_ISSUER
    assert payload["aud"] == JWT_AUDIENCE


def test_jwt_contains_valid_unique_identifier(
    valid_admin_token: str,
) -> None:
    """
    Each JWT must contain a valid UUID
    as its unique token identifier (jti).
    """

    payload = jwt.decode(
        valid_admin_token,
        TEST_JWT_SECRET,
        algorithms=["HS256"],
        issuer=JWT_ISSUER,
        audience=JWT_AUDIENCE,
    )

    token_id = payload["jti"]

    parsed_uuid = UUID(token_id)

    assert str(parsed_uuid) == token_id


def test_two_tokens_have_different_jti(
    sample_user_id: UUID,
    sample_company_id: UUID,
) -> None:
    """
    Creating two tokens should produce
    distinct token identifiers.
    """

    first_token = create_access_token(
        user_id=sample_user_id,
        company_id=sample_company_id,
        role="ADMIN",
    )

    second_token = create_access_token(
        user_id=sample_user_id,
        company_id=sample_company_id,
        role="ADMIN",
    )

    first_payload = jwt.decode(
        first_token,
        options={
            "verify_signature": False
        },
    )

    second_payload = jwt.decode(
        second_token,
        options={
            "verify_signature": False
        },
    )

    assert (
        first_payload["jti"]
        != second_payload["jti"]
    )


# ============================================================
# 5. JWT DECODING TESTS
# ============================================================

def test_decode_valid_admin_token(
    valid_admin_token: str,
    sample_user_id: UUID,
    sample_company_id: UUID,
) -> None:
    """
    Decoding a valid ADMIN token should
    return the correct token claims.
    """

    claims = decode_access_token(
        valid_admin_token
    )

    assert claims.user_id == sample_user_id

    assert claims.company_id == (
        sample_company_id
    )

    assert claims.role == "ADMIN"

    assert isinstance(
        claims.token_id,
        UUID,
    )


def test_decode_valid_employee_token(
    sample_user_id: UUID,
    sample_company_id: UUID,
) -> None:
    """
    Employee tokens must preserve
    the EMPLOYEE role.
    """

    token = create_access_token(
        user_id=sample_user_id,
        company_id=sample_company_id,
        role="EMPLOYEE",
    )

    claims = decode_access_token(token)

    assert claims.user_id == sample_user_id

    assert claims.company_id == (
        sample_company_id
    )

    assert claims.role == "EMPLOYEE"


def test_decoded_token_has_expiration_datetime(
    valid_admin_token: str,
) -> None:
    """
    The decoded claims must include
    an expiration datetime.
    """

    claims = decode_access_token(
        valid_admin_token
    )

    assert isinstance(
        claims.expires_at,
        datetime,
    )

    assert claims.expires_at.tzinfo is not None

    assert claims.expires_at > datetime.now(
        timezone.utc
    )


# ============================================================
# 6. JWT EXPIRATION TESTS
# ============================================================

def test_new_token_has_future_expiration(
    valid_admin_token: str,
) -> None:
    """
    Newly generated tokens must expire
    sometime in the future.
    """

    payload = jwt.decode(
        valid_admin_token,
        options={
            "verify_signature": False
        },
    )

    current_timestamp = datetime.now(
        timezone.utc
    ).timestamp()

    assert payload["exp"] > current_timestamp

    assert payload["exp"] > payload["iat"]


def test_expired_token_is_rejected(
    valid_admin_token: str,
) -> None:
    """
    Expired JWT tokens must be rejected.
    """

    payload = jwt.decode(
        valid_admin_token,
        options={
            "verify_signature": False
        },
    )

    expired_time = datetime.now(
        timezone.utc
    ) - timedelta(hours=2)

    payload["exp"] = int(
        expired_time.timestamp()
    )

    expired_token = jwt.encode(
        payload,
        TEST_JWT_SECRET,
        algorithm="HS256",
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(
            expired_token
        )


def test_future_nbf_token_is_rejected(
    valid_admin_token: str,
) -> None:
    """
    A token must not be accepted before
    its 'not before' timestamp.
    """

    payload = jwt.decode(
        valid_admin_token,
        options={
            "verify_signature": False
        },
    )

    future_time = datetime.now(
        timezone.utc
    ) + timedelta(hours=1)

    payload["nbf"] = int(
        future_time.timestamp()
    )

    future_token = jwt.encode(
        payload,
        TEST_JWT_SECRET,
        algorithm="HS256",
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(
            future_token
        )


# ============================================================
# 7. INVALID JWT TESTS
# ============================================================

def test_empty_token_is_rejected() -> None:
    """
    Empty tokens must be rejected.
    """

    with pytest.raises(AuthenticationError):
        decode_access_token("")


def test_malformed_token_is_rejected() -> None:
    """
    Invalid JWT formats must be rejected.
    """

    invalid_token = "not.a.valid.jwt"

    with pytest.raises(AuthenticationError):
        decode_access_token(
            invalid_token
        )


def test_random_text_is_rejected() -> None:
    """
    Random text must not be accepted as a JWT.
    """

    with pytest.raises(AuthenticationError):
        decode_access_token(
            "random-invalid-token"
        )


def test_token_with_wrong_signature_is_rejected(
    valid_admin_token: str,
) -> None:
    """
    A token signed with a different secret
    must be rejected.
    """

    payload = jwt.decode(
        valid_admin_token,
        options={
            "verify_signature": False
        },
    )

    different_secret = (
        "completely-different-test-"
        "signing-secret-2026"
    )

    forged_token = jwt.encode(
        payload,
        different_secret,
        algorithm="HS256",
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(
            forged_token
        )


# ============================================================
# 8. ISSUER AND AUDIENCE VALIDATION
# ============================================================

def test_wrong_issuer_is_rejected(
    valid_admin_token: str,
) -> None:
    """
    Tokens issued by an unknown issuer
    must not be accepted.
    """

    payload = jwt.decode(
        valid_admin_token,
        options={
            "verify_signature": False
        },
    )

    payload["iss"] = "unknown-service"

    invalid_token = jwt.encode(
        payload,
        TEST_JWT_SECRET,
        algorithm="HS256",
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(
            invalid_token
        )


def test_wrong_audience_is_rejected(
    valid_admin_token: str,
) -> None:
    """
    Tokens intended for another API
    must not be accepted.
    """

    payload = jwt.decode(
        valid_admin_token,
        options={
            "verify_signature": False
        },
    )

    payload["aud"] = "another-application"

    invalid_token = jwt.encode(
        payload,
        TEST_JWT_SECRET,
        algorithm="HS256",
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(
            invalid_token
        )


# ============================================================
# 9. TOKEN IDENTITY VALIDATION
# ============================================================

def test_invalid_user_uuid_is_rejected(
    valid_admin_token: str,
) -> None:
    """
    The token's user ID must be a valid UUID.
    """

    payload = jwt.decode(
        valid_admin_token,
        options={
            "verify_signature": False
        },
    )

    payload["sub"] = "invalid-user-id"

    invalid_token = jwt.encode(
        payload,
        TEST_JWT_SECRET,
        algorithm="HS256",
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(
            invalid_token
        )


def test_invalid_company_uuid_is_rejected(
    valid_admin_token: str,
) -> None:
    """
    The token's company ID must be a valid UUID.
    """

    payload = jwt.decode(
        valid_admin_token,
        options={
            "verify_signature": False
        },
    )

    payload["company_id"] = "invalid-company-id"

    invalid_token = jwt.encode(
        payload,
        TEST_JWT_SECRET,
        algorithm="HS256",
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(
            invalid_token
        )


# ============================================================
# 10. UNSUPPORTED JWT ALGORITHM
# ============================================================

def test_unsigned_token_is_rejected(
    valid_admin_token: str,
) -> None:
    """
    Unsigned JWT tokens must never
    be accepted by the API.

    This helps protect against
    the JWT 'alg=none' attack.
    """

    payload = jwt.decode(
        valid_admin_token,
        options={
            "verify_signature": False
        },
    )

    unsigned_token = jwt.encode(
        payload,
        key="",
        algorithm="none",
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(
            unsigned_token
        )


# ============================================================
# END OF SECURITY TESTS
# ============================================================