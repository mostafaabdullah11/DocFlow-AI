"""Persistent authentication and session security."""

import hashlib
import hmac
import ipaddress
import os
import secrets
import time

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from urllib.parse import quote
from uuid import UUID, uuid4

from cryptography.fernet import Fernet, InvalidToken
from dotenv import dotenv_values

from fastapi import HTTPException

from sqlalchemy import text

from app.core.config import ENV_FILE, get_settings
from app.core.exceptions import AuthenticationError
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.db.session import get_session_factory
from app.schemas.auth import UserResponse
from app.services.mfa_service import MFA_EMAIL_MISMATCH, generate_secret, totp
from app.core.release_support import notify_user
from app.services import email_verification as email_gate
from app.services import registration as registration_flow
from app.services import trusted_devices as trusted
from app.services import step_up


SESSION_LIFETIME = timedelta(days=7)
MFA_TIMEOUT = timedelta(minutes=5)
LOCKOUT_TIMEOUT = timedelta(minutes=15)

REFRESH_COOKIE = "docflow_refresh"
CSRF_COOKIE = "docflow_csrf"


def now():
    return datetime.now(timezone.utc)


def token_hash(token):
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


@lru_cache(maxsize=1)
def encryption():
    key = (
        os.environ.get("MFA_ENCRYPTION_KEY")
        or dotenv_values(ENV_FILE).get(
            "MFA_ENCRYPTION_KEY"
        )
    )

    if not key:
        raise HTTPException(
            503,
            "MFA encryption key is not configured.",
        )

    try:
        return Fernet(key.encode("ascii"))

    except (ValueError, UnicodeError) as exc:
        raise HTTPException(
            503,
            "MFA encryption key is invalid.",
        ) from exc


def encrypt_secret(secret):
    return encryption().encrypt(
        secret.encode("ascii")
    )


def decrypt_secret(value):
    try:
        return encryption().decrypt(
            bytes(value)
        ).decode("ascii")

    except (InvalidToken, ValueError, TypeError) as exc:
        raise HTTPException(
            503,
            "MFA configuration cannot be decrypted.",
        ) from exc


def tenant(session, company_id):
    session.execute(
        text("""
            SELECT set_config(
                'app.company_id',
                :company,
                true
            )
        """),
        {"company": str(company_id)},
    )


@contextmanager
def transaction(company_id=None):
    with get_session_factory().begin() as session:
        session.execute(
            text("SET LOCAL ROLE docflow_app")
        )

        if company_id is not None:
            tenant(session, company_id)

        yield session


def user_row(session, company_id, user_id):
    return session.execute(
        text("""
            SELECT
                u.*,
                coalesce(
                    to_jsonb(co)->>'status',
                    'ACTIVE'
                ) AS company_status,
                coalesce(
                    (to_jsonb(co)->>'registration_pending')::boolean,
                    FALSE
                ) AS company_registration_pending,
                coalesce(
                    c.require_2fa_for_privileged,
                    TRUE
                ) AS require_privileged_mfa

            FROM users u

            JOIN companies co ON co.id=u.company_id

            LEFT JOIN company_settings c
              ON c.company_id=u.company_id

            WHERE u.company_id=:company
              AND u.id=:user

            FOR UPDATE OF u
        """),
        {
            "company": company_id,
            "user": user_id,
        },
    ).mappings().one_or_none()


MFA_POLICY_ROLES = frozenset({"OWNER", "ADMIN", "MANAGER", "EMPLOYEE"})


def needs_mfa(user):
    if email_gate.enabled(get_settings()):
        return True

    # The company's two-step verification policy covers every account the
    # company creates (employees and managers included), not only admins.
    return (
        user["role"] in MFA_POLICY_ROLES
        and user["require_privileged_mfa"]
    )


def require_active(user):
    if (
        user is None
        or not user["is_active"]
        or user["must_change_password"]
    ):
        raise AuthenticationError(
            "Authentication credentials are no longer valid."
        )

    if user.get("company_status") == "SUSPENDED":
        raise HTTPException(
            403,
            "This company account is currently suspended.",
        )


def request_ip(request):
    try:
        return str(
            ipaddress.ip_address(
                request.client.host
            )
        )

    except (ValueError, AttributeError):
        # No trust in arbitrary X-Forwarded-For values.
        return "0.0.0.0"


def audit(
    session,
    user,
    request,
    action,
    outcome="SUCCESS",
    reason=None,
):
    import json

    session.execute(
        text("""
            INSERT INTO audit_logs(
                company_id,
                actor_user_id,
                actor_role,
                action,
                entity_type,
                entity_id,
                outcome,
                ip_address,
                user_agent,
                request_id,
                details
            )
            VALUES(
                :company,
                :actor,
                :role,
                :action,
                'user',
                :actor,
                :outcome,
                CAST(:ip AS inet),
                :agent,
                :request_id,
                CAST(:details AS jsonb)
            )
        """),
        {
            "company": user["company_id"],
            "actor": user["id"],
            "role": user["role"],
            "action": action,
            "outcome": outcome,
            "ip": request_ip(request),
            "agent": request.headers.get(
                "user-agent", ""
            )[:256],
            "request_id": getattr(
                request.state,
                "request_id",
                None,
            ),
            "details": json.dumps(
                {"reason_code": reason}
                if reason else {}
            ),
        },
    )

    security_events = {
        "auth.mfa_enabled": "mfa_enabled",
        "auth.mfa_disable": "mfa_disabled",
        "auth.refresh_reuse": "refresh_reuse",
        "auth.lockout": "account_locked",
    }

    event = security_events.get(action)

    if event is not None:

        previously_locked = (
            user.get("locked_until") is not None
            and user["locked_until"] > now()
        )

        if (
            action != "auth.lockout"
            or not previously_locked
        ):

            notify_user(
                session,
                user["company_id"],
                user["id"],
                "N9",
                event,
            )


def lock_key(session, key):
    session.execute(
        text("""
            SELECT pg_advisory_xact_lock(
                hashtextextended(:key, 202612)
            )
        """),
        {"key": key},
    )


def check_ip_limit(session, request):
    ip = request_ip(request)

    lock_key(session, f"auth-ip:{ip}")

    count = session.execute(
        text("""
            SELECT auth_ip_attempts_recent(
                CAST(:ip AS inet),
                :since
            )
        """),
        {
            "ip": ip,
            "since": now() - timedelta(minutes=1),
        },
    ).scalar_one()

    if count >= 20:
        raise HTTPException(
            429,
            "Too many authentication attempts.",
            headers={"Retry-After": "60"},
        )


def record_attempt(session, request, email, success):
    session.execute(
        text("""
            SELECT login_attempts_record(
                :email,
                CAST(:ip AS inet),
                :success
            )
        """),
        {
            "email": email.strip().lower(),
            "ip": request_ip(request),
            "success": success,
        },
    )


def recent_failures(session, email):
    return session.execute(
        text("""
            SELECT login_attempts_recent(
                :email,
                :since
            )
        """),
        {
            "email": email.strip().lower(),
            "since": now() - LOCKOUT_TIMEOUT,
        },
    ).scalar_one()


def failed_login(session, user, request, reason):
    record_attempt(
        session,
        request,
        user["email"],
        False,
    )

    failures = recent_failures(
        session, user["email"]
    )

    locked = failures >= 5

    session.execute(
        text("""
            UPDATE users
            SET
                failed_login_count=:count,
                locked_until=CASE
                    WHEN :locked
                    THEN :until
                    ELSE locked_until
                END
            WHERE company_id=:company
              AND id=:user
        """),
        {
            "company": user["company_id"],
            "user": user["id"],
            "count": failures,
            "locked": locked,
            "until": now() + LOCKOUT_TIMEOUT,
        },
    )

    audit(
        session,
        user,
        request,
        "auth.login",
        "FAILURE",
        reason,
    )

    if locked:
        audit(
            session,
            user,
            request,
            "auth.lockout",
            "DENIED",
            "ATTEMPT_LIMIT",
        )


@lru_cache(maxsize=1)
def dummy_hash():
    return hash_password(
        secrets.token_urlsafe(32)
    )


def parse_opaque_token(token):
    try:
        if not token or len(token) > 300:
            raise ValueError

        company, identifier, secret = token.split(".")

        if len(secret) < 40:
            raise ValueError

        return UUID(company), UUID(identifier)

    except (ValueError, AttributeError) as exc:
        raise AuthenticationError(
            "Invalid authentication token."
        ) from exc


def new_opaque_token(company, identifier):
    return (
        f"{company}.{identifier}."
        f"{secrets.token_urlsafe(48)}"
    )


def put_cookies(response, refresh, csrf=None, *, expires_at=None):
    secure = get_settings().secure_cookies
    if expires_at is None:
        if get_settings().AUTH_STORAGE == "postgres":
            raise ValueError("Persistent cookies require a session expiry.")
        lifetime = {"max_age": get_settings().SESSION_ABSOLUTE_HOURS * 3600}
    else:
        if expires_at.utcoffset() is None:
            raise ValueError("Session expiry must be timezone-aware.")
        lifetime = {"expires": expires_at.astimezone(timezone.utc)}

    response.set_cookie(
        REFRESH_COOKIE,
        refresh,
        httponly=True,
        secure=secure,
        samesite="strict",
        path="/auth",
        **lifetime,
    )

    response.set_cookie(
        CSRF_COOKIE,
        csrf or secrets.token_urlsafe(32),
        httponly=False,
        secure=secure,
        samesite="strict",
        path="/",
        **lifetime,
    )

    response.headers["Cache-Control"] = "no-store"


def clear_cookies(response):
    secure = get_settings().secure_cookies

    response.delete_cookie(
        REFRESH_COOKIE,
        path="/auth",
        secure=secure,
        httponly=True,
        samesite="strict",
    )

    response.delete_cookie(
        CSRF_COOKIE,
        path="/",
        secure=secure,
        samesite="strict",
    )

    response.headers["Cache-Control"] = "no-store"


def check_csrf(cookie, header):
    if (
        not cookie
        or not header
        or len(header) > 128
        or not secrets.compare_digest(cookie, header)
    ):
        raise HTTPException(
            403,
            "CSRF token missing or invalid.",
        )


def user_response(user):
    return UserResponse(
        id=user["id"],
        company_id=user["company_id"],
        full_name=user["full_name"],
        email=user["email"],
        role=user["role"],
        is_active=user["is_active"],
        created_at=user.get("created_at"),
    )


def issue_session(
    session,
    user,
    request,
    *,
    family_id=None,
    absolute_expires_at=None,
    previous_hash=None,
    idle_expires_at=None,
):
    settings = get_settings()

    registration_flow.require_session_ready(user)

    email_gate.require_verified(user, settings)

    if email_gate.enabled(settings) and not user["mfa_enabled"]:
        raise AuthenticationError(
            "MFA enrollment is required."
        )

    timestamp = now()

    new_family = family_id is None

    family_id = family_id or uuid4()
    row_id = uuid4()

    absolute = (
        absolute_expires_at
        or timestamp.replace(microsecond=0) + SESSION_LIFETIME
    )
    idle = min(idle_expires_at or absolute, absolute)

    if idle <= timestamp:
        raise AuthenticationError(
            "Session has expired."
        )

    refresh = new_opaque_token(
        user["company_id"],
        row_id,
    )

    session.execute(
        text("""
            INSERT INTO user_sessions(
                id,
                company_id,
                user_id,
                refresh_token_hash,
                previous_token_hash,
                family_id,
                user_agent,
                ip_address,
                created_at,
                last_used_at,
                idle_expires_at,
                absolute_expires_at
            )
            VALUES(
                :id,
                :company,
                :user,
                :hash,
                :previous,
                :family,
                :agent,
                CAST(:ip AS inet),
                :timestamp,
                :timestamp,
                :idle,
                :absolute
            )
        """),
        {
            "id": row_id,
            "company": user["company_id"],
            "user": user["id"],
            "hash": token_hash(refresh),
            "previous": previous_hash,
            "family": family_id,
            "agent": request.headers.get(
                "user-agent", ""
            )[:256],
            "ip": request_ip(request),
            "timestamp": timestamp,
            "idle": idle,
            "absolute": absolute,
        },
    )

    if new_family and not trusted.enabled(settings):

        known_client = session.execute(
            text("""
                SELECT EXISTS(
                    SELECT 1
                    FROM user_sessions
                    WHERE company_id=:company
                      AND user_id=:user
                      AND id<>:current
                      AND COALESCE(user_agent, '')=:agent
                )
            """),
            {
                "company": user["company_id"],
                "user": user["id"],
                "current": row_id,
                "agent": request.headers.get(
                    "user-agent",
                    "",
                )[:256],
            },
        ).scalar_one()

        if not known_client:

            notify_user(
                session,
                user["company_id"],
                user["id"],
                "N9",
                "new_session",
            )

    access = create_access_token(
        user_id=user["id"],
        company_id=user["company_id"],
        role=user["role"],
        session_id=family_id,
        expires_at=absolute,
    )

    return refresh, {
        "access_token": access,
        "token_type": "bearer",
        "user": user_response(user),
    }, absolute


def revoke_family(session, company, user, family, reason):
    session.execute(
        text("""
            UPDATE user_sessions
            SET
                revoked_at=clock_timestamp(),
                revoked_reason=:reason
            WHERE company_id=:company
              AND user_id=:user
              AND family_id=:family
              AND revoked_at IS NULL
        """),
        {
            "company": company,
            "user": user,
            "family": family,
            "reason": reason,
        },
    )


def revoke_all(session, user, reason):
    session.execute(
        text("""
            UPDATE user_sessions
            SET
                revoked_at=clock_timestamp(),
                revoked_reason=:reason
            WHERE company_id=:company
              AND user_id=:user
              AND revoked_at IS NULL
        """),
        {
            "company": user["company_id"],
            "user": user["id"],
            "reason": reason,
        },
    )


def validate_session(claims):
    with transaction(claims.company_id) as session:

        user = user_row(
            session,
            claims.company_id,
            claims.user_id,
        )

        require_active(user)

        registration_flow.require_session_ready(user)

        email_gate.require_verified(
            user,
            get_settings(),
        )

        if (
            user["role"] != claims.role
            or (
                needs_mfa(user)
                and not user["mfa_enabled"]
            )
            or (
                user["password_changed_at"] is not None
                and claims.issued_at
                    <= user["password_changed_at"]
            )
        ):
            raise AuthenticationError(
                "Session is no longer authorized."
            )

        timestamp = now()

        result = session.execute(
            text("""
                UPDATE user_sessions

                SET
                    last_used_at=GREATEST(last_used_at, :timestamp)

                WHERE company_id=:company
                  AND user_id=:user
                  AND family_id=:family
                  AND revoked_at IS NULL
                  AND idle_expires_at>:timestamp
                  AND absolute_expires_at>:timestamp

                RETURNING id
            """),
            {
                "company": claims.company_id,
                "user": claims.user_id,
                "family": claims.session_id,
                "timestamp": timestamp,
            },
        ).scalars().all()

        if len(result) != 1:
            raise AuthenticationError(
                "Session expired or revoked."
            )


def refresh_session(request, response, token, csrf):
    company, row_id = parse_opaque_token(token)

    result = None

    with transaction(company) as session:

        identity = session.execute(
            text("""
                SELECT user_id
                FROM user_sessions
                WHERE company_id=:company
                  AND id=:id
            """),
            {
                "company": company,
                "id": row_id,
            },
        ).scalar_one_or_none()

        if identity is None:
            raise AuthenticationError(
                "Invalid refresh session."
            )

        user = user_row(
            session,
            company,
            identity,
        )

        require_active(user)

        registration_flow.require_session_ready(user)

        email_gate.require_verified(
            user,
            get_settings(),
        )

        stored = session.execute(
            text("""
                SELECT *
                FROM user_sessions
                WHERE company_id=:company
                  AND id=:id
                  AND user_id=:user
                FOR UPDATE
            """),
            {
                "company": company,
                "id": row_id,
                "user": identity,
            },
        ).mappings().one_or_none()

        if (
            stored is None
            or not hmac.compare_digest(
                stored["refresh_token_hash"],
                token_hash(token),
            )
        ):
            raise AuthenticationError(
                "Invalid refresh session."
            )

        if stored["revoked_at"] is not None:

            if stored["revoked_reason"] == "rotated":
                revoke_family(
                    session,
                    company,
                    identity,
                    stored["family_id"],
                    "refresh_reuse",
                )

                if trusted.enabled(get_settings()):
                    trusted.revoke_all(session, user)

                audit(
                    session,
                    user,
                    request,
                    "auth.refresh_reuse",
                    "DENIED",
                    "TOKEN_REUSED",
                )

            # Failure is raised after the transaction commits.

        elif (
            stored["idle_expires_at"] <= now()
            or stored["absolute_expires_at"] <= now()
            or (
                user["password_changed_at"]
                and stored["created_at"]
                    <= user["password_changed_at"]
            )
            or (
                needs_mfa(user)
                and not user["mfa_enabled"]
            )
        ):
            revoke_family(
                session,
                company,
                identity,
                stored["family_id"],
                "session_expired",
            )

        else:
            session.execute(
                text("""
                    UPDATE user_sessions
                    SET
                        revoked_at=clock_timestamp(),
                        revoked_reason='rotated'
                    WHERE company_id=:company
                      AND id=:id
                """),
                {
                    "company": company,
                    "id": row_id,
                },
            )

            result = issue_session(
                session,
                user,
                request,
                family_id=stored["family_id"],
                absolute_expires_at=(
                    stored["absolute_expires_at"]
                ),
                previous_hash=(
                    stored["refresh_token_hash"]
                ),
                idle_expires_at=stored["idle_expires_at"],
            )

    if result is None:
        raise AuthenticationError(
            "Refresh session expired or revoked."
        )

    refresh, payload, expires_at = result

    put_cookies(response, refresh, csrf=csrf, expires_at=expires_at)

    return payload


def logout_session(request, response, token):
    if token:

        company, row_id = parse_opaque_token(token)

        with transaction(company) as session:

            identity = session.execute(
                text("""
                    SELECT user_id
                    FROM user_sessions
                    WHERE company_id=:company
                      AND id=:id
                """),
                {
                    "company": company,
                    "id": row_id,
                },
            ).scalar_one_or_none()

            if identity is not None:

                user = user_row(
                    session, company, identity
                )

                stored = session.execute(
                    text("""
                        SELECT
                            refresh_token_hash,
                            family_id
                        FROM user_sessions
                        WHERE company_id=:company
                          AND id=:id
                          AND user_id=:user
                        FOR UPDATE
                    """),
                    {
                        "company": company,
                        "id": row_id,
                        "user": identity,
                    },
                ).mappings().one_or_none()

                if (
                    user is not None
                    and stored is not None
                    and hmac.compare_digest(
                        stored["refresh_token_hash"],
                        token_hash(token),
                    )
                ):
                    revoke_family(
                        session,
                        company,
                        identity,
                        stored["family_id"],
                        "logout",
                    )

                    audit(
                        session,
                        user,
                        request,
                        "auth.logout",
                    )

    clear_cookies(response)


def setup_uri(secret, email):
    return (
        "otpauth://totp/"
        + quote("DocFlow AI:" + email, safe="")
        + "?secret=" + secret
        + "&issuer=DocFlow%20AI"
        + "&algorithm=SHA1&digits=6&period=30"
    )


def valid_totp_step(secret, code, last_step=-1):
    if (
        len(code) != 6
        or not code.isascii()
        or not code.isdigit()
    ):
        return None

    current = int(time.time() // 30)

    for step in (
        current - 1,
        current,
        current + 1,
    ):
        if (
            step > last_step
            and hmac.compare_digest(
                totp(secret, timestamp=step * 30),
                code,
            )
        ):
            return step

    return None


def create_challenge(session, user, enrollment=False):

    registration_flow.require_setup_allowed(
        user,
        get_settings(),
    )

    email_gate.require_verified(
        user,
        get_settings(),
    )

    challenge_id = uuid4()

    token = new_opaque_token(
        user["company_id"],
        challenge_id,
    )

    secret = (
        generate_secret()
        if enrollment
        else None
    )

    session.execute(
        text("""
            UPDATE auth_mfa_challenges
            SET
                consumed_at=clock_timestamp(),
                pending_secret_encrypted=NULL
            WHERE company_id=:company
              AND user_id=:user
              AND consumed_at IS NULL
        """),
        {
            "company": user["company_id"],
            "user": user["id"],
        },
    )

    session.execute(
        text("""
            INSERT INTO auth_mfa_challenges(
                id,
                company_id,
                user_id,
                token_hash,
                purpose,
                pending_secret_encrypted,
                account_role,
                account_email,
                password_changed_at,
                expires_at
            )
            VALUES(
                :id,
                :company,
                :user,
                :hash,
                :purpose,
                :secret,
                :role,
                :email,
                :password_changed,
                :expiry
            )
        """),
        {
            "id": challenge_id,
            "company": user["company_id"],
            "user": user["id"],
            "hash": token_hash(token),
            "purpose": (
                "ENROLL" if enrollment else "LOGIN"
            ),
            "secret": (
                encrypt_secret(secret)
                if secret else None
            ),
            "role": user["role"],
            "email": user["email"].strip().lower(),
            "password_changed": (
                user["password_changed_at"]
            ),
            "expiry": now() + MFA_TIMEOUT,
        },
    )

    return {
        "mfa_required": True,
        "challenge_token": token,
        "enrollment_required": enrollment,
        "secret": secret,
        "otpauth_uri": (
            setup_uri(secret, user["email"])
            if secret else None
        ),
    }


def create_recovery_codes(session, user):
    codes = [
        secrets.token_hex(16)
        for _ in range(10)
    ]

    params = {
        "company": user["company_id"],
        "user": user["id"],
    }

    session.execute(
        text("""
            DELETE FROM user_recovery_codes
            WHERE company_id=:company
              AND user_id=:user
        """),
        params,
    )

    for code in codes:

        session.execute(
            text("""
                INSERT INTO user_recovery_codes(
                    company_id,
                    user_id,
                    code_hash
                )
                VALUES(
                    :company,
                    :user,
                    :hash
                )
            """),
            {
                **params,
                "hash": token_hash(code),
            },
        )

    return codes


def enable_mfa(session, user, encrypted_secret, step):
    session.execute(
        text("""
            UPDATE users
            SET
                mfa_enabled=TRUE,
                mfa_secret_encrypted=:secret,
                mfa_enrolled_at=clock_timestamp(),
                mfa_setup_expires_at=NULL,
                mfa_last_step=:step
            WHERE company_id=:company
              AND id=:user
        """),
        {
            "company": user["company_id"],
            "user": user["id"],
            "secret": bytes(encrypted_secret),
            "step": step,
        },
    )

    revoke_all(
        session,
        user,
        "mfa_enabled",
    )

    return create_recovery_codes(
        session, user
    )


def verify_factor(
    session,
    user,
    code,
    allow_recovery=True,
):
    if not user["mfa_enabled"]:
        return False

    params = {
        "company": user["company_id"],
        "user": user["id"],
    }

    step = valid_totp_step(
        decrypt_secret(
            user["mfa_secret_encrypted"]
        ),
        code,
        user["mfa_last_step"],
    )

    if step is not None:

        session.execute(
            text("""
                UPDATE users
                SET mfa_last_step=:step
                WHERE company_id=:company
                  AND id=:user
            """),
            {
                **params,
                "step": step,
            },
        )

        return True

    if (
        allow_recovery
        and len(code) == 32
        and all(
            ch in "0123456789abcdef"
            for ch in code.lower()
        )
    ):
        result = session.execute(
            text("""
                UPDATE user_recovery_codes
                SET used_at=clock_timestamp()
                WHERE company_id=:company
                  AND user_id=:user
                  AND code_hash=:hash
                  AND used_at IS NULL
                RETURNING id
            """),
            {
                **params,
                "hash": token_hash(
                    code.lower()
                ),
            },
        ).scalar_one_or_none()

        return result is not None

    return False


def successful_login(session, user, request):
    session.execute(
        text("""
            UPDATE users
            SET
                failed_login_count=0,
                locked_until=NULL,
                last_login_at=clock_timestamp()
            WHERE company_id=:company
              AND id=:user
        """),
        {
            "company": user["company_id"],
            "user": user["id"],
        },
    )

    record_attempt(
        session,
        request,
        user["email"],
        True,
    )

    audit(
        session,
        user,
        request,
        "auth.login",
    )

    return issue_session(
        session,
        user,
        request,
    )


def password_login(body, request, response):
    email = str(body.email).strip().lower()

    password = body.password.get_secret_value()

    result = None
    error = None
    email_delivery = None

    settings = get_settings()

    with transaction() as session:

        check_ip_limit(session, request)

        lock_key(
            session,
            f"auth-email:{email}",
        )

        identity = session.execute(
            text("""
                SELECT id,company_id
                FROM auth_find_user_by_email(:email)
            """),
            {"email": email},
        ).mappings().one_or_none()

        if identity is None:

            verify_password(
                password,
                dummy_hash(),
            )

            record_attempt(
                session,
                request,
                email,
                False,
            )

            error = "INVALID"

        else:
            tenant(
                session,
                identity["company_id"],
            )

            user = user_row(
                session,
                identity["company_id"],
                identity["id"],
            )

            if user is None:
                raise AuthenticationError(
                    "Invalid email or password."
                )

            correct = verify_password(
                password,
                user["password_hash"],
            )

            if (
                user["locked_until"]
                and user["locked_until"] > now()
            ):

                record_attempt(
                    session,
                    request,
                    email,
                    False,
                )

                error = "INVALID"

            elif (
                not correct
                or not user["is_active"]
            ):
                failed_login(
                    session,
                    user,
                    request,
                    "INVALID_CREDENTIALS",
                )

                error = "INVALID"

            elif user.get("company_status") == "SUSPENDED":

                record_attempt(
                    session,
                    request,
                    email,
                    False,
                )

                audit(
                    session,
                    user,
                    request,
                    "auth.login",
                    "DENIED",
                    "COMPANY_SUSPENDED",
                )

                error = "COMPANY_SUSPENDED"

            elif user["must_change_password"]:

                record_attempt(
                    session,
                    request,
                    email,
                    True,
                )

                error = "PASSWORD_CHANGE"

            elif not registration_flow.setup_allowed(user, settings):

                record_attempt(
                    session,
                    request,
                    email,
                    False,
                )

                error = "INVALID"

            elif (
                email_gate.enabled(settings)
                and not email_gate.is_verified(user)
            ):

                record_attempt(
                    session,
                    request,
                    email,
                    True,
                )

                result, email_delivery = email_gate.begin(
                    session,
                    user,
                    settings,
                )

            elif trusted.enabled(settings) and trusted.match(
                session, user, request, settings, request_ip(request), now()
            ):
                audit(session, user, request, "auth.trusted_device_login")
                result = successful_login(session, user, request)

            elif (
                user["mfa_enabled"]
                or needs_mfa(user)
            ):
                record_attempt(
                    session,
                    request,
                    email,
                    True,
                )

                result = create_challenge(
                    session,
                    user,
                    enrollment=(
                        not user["mfa_enabled"]
                    ),
                )

                audit(
                    session,
                    user,
                    request,
                    "auth.mfa_challenge",
                )

            else:
                result = successful_login(
                    session,
                    user,
                    request,
                )

    response.headers["Cache-Control"] = "no-store"

    if error == "COMPANY_SUSPENDED":
        raise HTTPException(
            403,
            "This company account is currently suspended.",
        )

    if error == "PASSWORD_CHANGE":
        raise HTTPException(
            403,
            "Password change required before login.",
        )

    if error or result is None:
        raise AuthenticationError(
            "Invalid email or password."
        )

    if email_delivery is not None:
        email_gate.deliver(
            settings,
            *email_delivery,
        )

    if isinstance(result, tuple):

        refresh, payload, expires_at = result

        put_cookies(response, refresh, expires_at=expires_at)

        return payload

    return result


def complete_challenge(
    challenge_token,
    code,
    request,
    response,
    *,
    trust_device=False,
    expected_email=None,
):
    settings = get_settings()
    credential = None
    normalized_expected_email = (
        str(expected_email).strip().lower()
        if expected_email
        else None
    )
    company, challenge_id = parse_opaque_token(
        challenge_token
    )

    result = None
    failure_reason = "INVALID_MFA"

    with transaction(company) as session:

        check_ip_limit(session, request)

        identity = session.execute(
            text("""
                SELECT user_id
                FROM auth_mfa_challenges
                WHERE company_id=:company
                  AND id=:challenge
            """),
            {
                "company": company,
                "challenge": challenge_id,
            },
        ).scalar_one_or_none()

        if identity is None:
            raise AuthenticationError(
                "Invalid or expired MFA challenge."
            )

        user = user_row(
            session, company, identity
        )

        require_active(user)

        registration_flow.require_setup_allowed(
            user,
            get_settings(),
        )

        email_gate.require_verified(
            user,
            get_settings(),
        )

        challenge = session.execute(
            text("""
                SELECT *
                FROM auth_mfa_challenges
                WHERE company_id=:company
                  AND id=:challenge
                  AND user_id=:user
                FOR UPDATE
            """),
            {
                "company": company,
                "challenge": challenge_id,
                "user": identity,
            },
        ).mappings().one_or_none()

        if (
            challenge is None
            or challenge["consumed_at"] is not None
            or challenge["expires_at"] <= now()
            or challenge["attempts"] >= 5
            or challenge["account_role"] != user["role"]
            or challenge["account_email"] != user["email"].strip().lower()
            or challenge["password_changed_at"]
                != user["password_changed_at"]
            or (
                user["locked_until"]
                and user["locked_until"] > now()
            )
            or not hmac.compare_digest(
                challenge["token_hash"],
                token_hash(challenge_token),
            )
        ):
            raise AuthenticationError(
                "Invalid or expired MFA challenge."
            )

        codes = None
        if (
            normalized_expected_email is not None
            and normalized_expected_email
            != user["email"].strip().lower()
        ):
            valid = False
            failure_reason = "MFA_IDENTITY_MISMATCH"

        elif challenge["purpose"] == "ENROLL":

            step = valid_totp_step(
                decrypt_secret(
                    challenge["pending_secret_encrypted"]
                ),
                code,
            )

            valid = (
                not user["mfa_enabled"]
                and step is not None
            )

            if valid:

                codes = enable_mfa(
                    session,
                    user,
                    challenge[
                        "pending_secret_encrypted"
                    ],
                    step,
                )

                audit(
                    session,
                    user,
                    request,
                    "auth.mfa_enabled",
                )

        else:
            valid = verify_factor(
                session,
                user,
                code,
            )

        params = {
            "company": company,
            "challenge": challenge_id,
        }

        if not valid:

            session.execute(
                text("""
                    UPDATE auth_mfa_challenges
                    SET
                        attempts=attempts+1,

                        consumed_at=CASE
                            WHEN attempts+1>=5
                            THEN clock_timestamp()
                            ELSE consumed_at
                        END,

                        pending_secret_encrypted=CASE
                            WHEN attempts+1>=5
                            THEN NULL
                            ELSE pending_secret_encrypted
                        END

                    WHERE company_id=:company
                      AND id=:challenge
                """),
                params,
            )

            failed_login(
                session,
                user,
                request,
                failure_reason,
            )

        else:
            session.execute(
                text("""
                    UPDATE auth_mfa_challenges
                    SET
                        consumed_at=clock_timestamp(),
                        pending_secret_encrypted=NULL
                    WHERE company_id=:company
                      AND id=:challenge
                """),
                params,
            )

            audit(
                session,
                user,
                request,
                "auth.mfa_verified",
            )

            if (
                codes is not None
                and email_gate.enabled(get_settings())
            ):
                user = user_row(
                    session,
                    company,
                    identity,
                )

                require_active(user)

            user = registration_flow.activate_after_mfa(
                session,
                user,
                request,
                get_settings(),
                audit,
            )

            if email_gate.enabled(settings) and not trusted.totp_only(code):

                revoke_all(
                    session,
                    user,
                    "recovery_code_used",
                )

                step_up.revoke_trust(
                    session,
                    user,
                )

                step_up.invalidate_challenges(
                    session,
                    user,
                )

                audit(
                    session,
                    user,
                    request,
                    "auth.recovery_code_used",
                )

                notify_user(
                    session,
                    user["company_id"],
                    user["id"],
                    "N9",
                    "recovery_used",
                )

            refresh, payload, expires_at = successful_login(
                session,
                user,
                request,
            )

            if trusted.enabled(settings):
                if not trusted.totp_only(code):
                    trusted.revoke_all(session, user)
                elif trust_device:
                    credential = trusted.remember(
                        session, user, request, settings, request_ip(request), now()
                    )
                    if credential is not None:
                        audit(session, user, request, "auth.trusted_device_registered")
                notify_user(session, user["company_id"], user["id"], "N9", "new_session")

            if codes is not None:
                payload["recovery_codes"] = codes

            result = refresh, payload, expires_at

    # Failed MFA attempts and lockouts are committed
    # before returning an authentication error.

    if result is None:
        raise AuthenticationError(
            MFA_EMAIL_MISMATCH if failure_reason == "MFA_IDENTITY_MISMATCH"
            else "Invalid or expired verification code."
        )

    refresh, payload, expires_at = result

    put_cookies(response, refresh, expires_at=expires_at)
    if credential is not None:
        trusted.set_cookie(response, credential)

    return payload


def optional_setup(user, request):
    with transaction(user.company_id) as session:

        current = user_row(
            session,
            user.company_id,
            user.id,
        )

        require_active(current)

        if current["mfa_enabled"]:
            raise HTTPException(
                409,
                "MFA is already enabled.",
            )

        secret = generate_secret()

        session.execute(
            text("""
                UPDATE users
                SET
                    mfa_secret_encrypted=:secret,
                    mfa_setup_expires_at=:expiry,
                    mfa_last_step=-1
                WHERE company_id=:company
                  AND id=:user
            """),
            {
                "company": user.company_id,
                "user": user.id,
                "secret": encrypt_secret(secret),
                "expiry": now() + timedelta(minutes=10),
            },
        )

        audit(
            session,
            current,
            request,
            "auth.mfa_setup",
        )

    return {
        "secret": secret,
        "otpauth_uri": setup_uri(
            secret,
            current["email"],
        ),
    }


def optional_enable(user, code, request, *, expected_email=None):
    result = None

    with transaction(user.company_id) as session:
        check_ip_limit(session, request)

        current = user_row(
            session, user.company_id, user.id
        )

        require_active(current)

        if (
            current["mfa_enabled"]
            or not current["mfa_secret_encrypted"]
            or not current["mfa_setup_expires_at"]
            or current["mfa_setup_expires_at"] <= now()
        ):
            raise HTTPException(
                409,
                "MFA setup is missing or expired.",
            )

        mismatch = expected_email is not None and expected_email.strip().lower() != current["email"].strip().lower()
        step = None if mismatch else valid_totp_step(
            decrypt_secret(
                current["mfa_secret_encrypted"]
            ),
            code,
        )

        if step is None:

            failed_login(
                session,
                current,
                request,
                "MFA_IDENTITY_MISMATCH" if mismatch else "INVALID_MFA_SETUP",
            )

            if recent_failures(
                session, current["email"]
            ) >= 5:

                session.execute(
                    text("""
                        UPDATE users
                        SET
                            mfa_secret_encrypted=NULL,
                            mfa_setup_expires_at=NULL
                        WHERE company_id=:company
                          AND id=:user
                    """),
                    {
                        "company": user.company_id,
                        "user": user.id,
                    },
                )

        else:
            result = enable_mfa(
                session,
                current,
                current["mfa_secret_encrypted"],
                step,
            )

            audit(
                session,
                current,
                request,
                "auth.mfa_enabled",
            )

    if result is None:
        raise AuthenticationError(
            MFA_EMAIL_MISMATCH if mismatch else "Invalid verification code."
        )

    return result


def sensitive_mfa_action(
    user,
    password,
    code,
    request,
    action,
):
    result = None
    success = False

    with transaction(user.company_id) as session:

        current = user_row(
            session,
            user.company_id,
            user.id,
        )

        require_active(current)

        if (
            current["locked_until"]
            and current["locked_until"] > now()
        ):
            raise AuthenticationError(
                "Authentication is temporarily locked."
            )

        if (
            action == "disable"
            and needs_mfa(current)
        ):
            raise HTTPException(
                403,
                "Company policy requires MFA.",
            )

        valid = (
            verify_password(
                password,
                current["password_hash"],
            )
            and verify_factor(
                session,
                current,
                code,
                allow_recovery=False,
            )
        )

        if not valid:

            failed_login(
                session,
                current,
                request,
                "INVALID_SECURITY_VERIFICATION",
            )

        else:

            if action == "disable":

                session.execute(
                    text("""
                        UPDATE users
                        SET
                            mfa_enabled=FALSE,
                            mfa_secret_encrypted=NULL,
                            mfa_enrolled_at=NULL,
                            mfa_setup_expires_at=NULL,
                            mfa_last_step=-1
                        WHERE company_id=:company
                          AND id=:user
                    """),
                    {
                        "company": user.company_id,
                        "user": user.id,
                    },
                )

                session.execute(
                    text("""
                        DELETE FROM user_recovery_codes
                        WHERE company_id=:company
                          AND user_id=:user
                    """),
                    {
                        "company": user.company_id,
                        "user": user.id,
                    },
                )

            elif action == "recovery_codes":

                result = create_recovery_codes(
                    session, current
                )

                step_up.revoke_trust(
                    session,
                    current,
                )

                step_up.invalidate_challenges(
                    session,
                    current,
                )

                notify_user(
                    session,
                    current["company_id"],
                    current["id"],
                    "N9",
                    "recovery_regenerated",
                )

            else:
                raise ValueError(
                    "Unsupported MFA action."
                )

            revoke_all(
                session,
                current,
                f"mfa_{action}",
            )

            audit(
                session,
                current,
                request,
                f"auth.mfa_{action}",
            )

            success = True

    if not success:
        raise AuthenticationError(
            "Password or verification code is invalid."
        )

    return result


def list_sessions(user, current_family):
    with transaction(user.company_id) as session:

        result = session.execute(
            text("""
                SELECT
                    family_id AS id,
                    user_agent,
                    host(ip_address) AS ip_address,
                    created_at,
                    last_used_at,
                    idle_expires_at,
                    absolute_expires_at,
                    family_id=:current AS is_current
                FROM user_sessions
                WHERE company_id=:company
                  AND user_id=:user
                  AND revoked_at IS NULL
                  AND idle_expires_at>now()
                  AND absolute_expires_at>now()
                ORDER BY last_used_at DESC
            """),
            {
                "company": user.company_id,
                "user": user.id,
                "current": current_family,
            },
        ).mappings().all()

        return [
            dict(row)
            for row in result
        ]


def revoke_session(user, family, request):
    with transaction(user.company_id) as session:

        current = user_row(
            session,
            user.company_id,
            user.id,
        )

        require_active(current)

        revoke_family(
            session,
            user.company_id,
            user.id,
            family,
            "user_revoked",
        )

        audit(
            session,
            current,
            request,
            "auth.session_revoked",
        )


def logout_all(user, request, response):
    with transaction(user.company_id) as session:

        current = user_row(
            session,
            user.company_id,
            user.id,
        )

        require_active(current)

        revoke_all(
            session,
            current,
            "logout_all",
        )

        audit(
            session,
            current,
            request,
            "auth.logout_all",
        )

    clear_cookies(response)


def revoke_other_sessions(user, current_family, request):

    if current_family is None:
        raise AuthenticationError("Persistent session required.")

    with transaction(user.company_id) as session:

        current = user_row(
            session,
            user.company_id,
            user.id
        )

        require_active(current)

        params = {
            "company": user.company_id,
            "user": user.id,
            "current": current_family
        }

        valid = session.execute(text("""
            SELECT EXISTS (
                SELECT 1 FROM user_sessions
                WHERE company_id=:company
                  AND user_id=:user
                  AND family_id=:current
                  AND revoked_at IS NULL
                  AND idle_expires_at>clock_timestamp()
                  AND absolute_expires_at>clock_timestamp()
            )
        """), params).scalar_one()

        if not valid:
            raise AuthenticationError(
                "Session expired or revoked."
            )

        session.execute(
            text("""
                UPDATE user_sessions
                SET revoked_at=clock_timestamp(),
                    revoked_reason='user_revoked_other'
                WHERE company_id=:company
                  AND user_id=:user
                  AND family_id<>:current
                  AND revoked_at IS NULL
            """),
            params,
        )

        audit(
            session,
            current,
            request,
            "auth.other_sessions_revoked"
        )
