"""Optional 30-day browser trust after successful TOTP verification."""

import hashlib
import hmac
import re
import secrets

from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException

from sqlalchemy import text

from app.services import email_verification as email_gate
from app.services import registration as registration_flow


COOKIE = "docflow_trusted_device"

LIFETIME = timedelta(days=30)


def enabled(settings):

    return bool(
        getattr(
            settings,
            "AUTH_TRUSTED_DEVICES_ENABLED",
            False,
        )
    )


def eligible(user, settings):

    return bool(
        enabled(settings)

        and email_gate.enabled(settings)

        and settings.secure_cookies

        and user.get("is_active")

        and not user.get("must_change_password")

        and user.get("mfa_enabled")

        and email_gate.is_verified(user)

        and not registration_flow.pending(user)
    )


def digest(token):

    if (
        not isinstance(token, str)

        or not re.fullmatch(
            r"[A-Za-z0-9_-]{43}",
            token,
        )
    ):

        return None

    return hashlib.sha256(
        token.encode("ascii")
    ).hexdigest()


def totp_only(code):

    return (
        isinstance(code, str)

        and re.fullmatch(
            r"[0-9]{6}",
            code,
        ) is not None
    )


def params_for(user):

    return {
        "company": user["company_id"],
        "user": user["id"],
    }


def match(
    session,
    user,
    request,
    settings,
    ip,
    timestamp,
):

    if (
        not eligible(user, settings)
        or ip == "0.0.0.0"
    ):

        return False

    hashed = digest(
        request.cookies.get(COOKIE)
    )

    agent = request.headers.get(
        "user-agent",
        "",
    )[:256]

    if not hashed or not agent:

        return False

    return session.execute(
        text("""
            UPDATE auth_trusted_devices

            SET last_used_at=:now

            WHERE company_id=:company
              AND user_id=:user
              AND token_hash=:hash
              AND revoked_at IS NULL
              AND expires_at>:now
              AND user_agent=:agent
              AND ip_address=CAST(:ip AS inet)

            RETURNING id
        """),
        {
            **params_for(user),

            "hash": hashed,
            "now": timestamp,
            "agent": agent,
            "ip": ip,
        },
    ).scalar_one_or_none() is not None


def remember(
    session,
    user,
    request,
    settings,
    ip,
    timestamp,
):

    """Caller must have verified a fresh TOTP in this transaction."""

    if (
        not eligible(user, settings)
        or ip == "0.0.0.0"
    ):

        return None

    agent = request.headers.get(
        "user-agent",
        "",
    )[:256]

    if not agent:

        return None

    old = digest(
        request.cookies.get(COOKIE)
    )

    if old:

        session.execute(
            text("""
                UPDATE auth_trusted_devices

                SET revoked_at=:now

                WHERE company_id=:company
                  AND user_id=:user
                  AND token_hash=:hash
                  AND revoked_at IS NULL
            """),
            {
                **params_for(user),

                "hash": old,
                "now": timestamp,
            },
        )

    token = secrets.token_urlsafe(32)

    expires = timestamp + LIFETIME

    session.execute(
        text("""
            INSERT INTO auth_trusted_devices (
                id,
                company_id,
                user_id,
                token_hash,
                user_agent,
                ip_address,
                created_at,
                last_used_at,
                expires_at
            )
            VALUES (
                :id,
                :company,
                :user,
                :hash,
                :agent,
                CAST(:ip AS inet),
                :now,
                :now,
                :expires
            )
        """),
        {
            **params_for(user),

            "id": uuid4(),
            "hash": digest(token),
            "agent": agent,
            "ip": ip,
            "now": timestamp,
            "expires": expires,
        },
    )

    return token, expires


def set_cookie(response, credential):

    token, expires = credential

    response.set_cookie(
        COOKIE,
        token,

        httponly=True,
        secure=True,
        samesite="strict",

        path="/auth",
        expires=expires,
    )


def revoke_all(session, user):

    session.execute(
        text("""
            UPDATE auth_trusted_devices

            SET revoked_at=clock_timestamp()

            WHERE company_id=:company
              AND user_id=:user
              AND revoked_at IS NULL
        """),
        params_for(user),
    )


def list_devices(session, user, request):

    hashed = digest(
        request.cookies.get(COOKIE)
    )

    rows = session.execute(
        text("""
            SELECT
                id,
                user_agent,
                host(ip_address) AS ip_address,

                created_at,
                expires_at,
                last_used_at,

                COALESCE(
                    token_hash=:hash,
                    FALSE
                ) AS is_current

            FROM auth_trusted_devices

            WHERE company_id=:company
              AND user_id=:user
              AND revoked_at IS NULL
              AND expires_at>clock_timestamp()

            ORDER BY last_used_at DESC
        """),
        {
            **params_for(user),
            "hash": hashed,
        },
    ).mappings().all()

    return [
        dict(row)
        for row in rows
    ]


def revoke(
    session,
    user,
    device_id,
    request,
):

    hashed = session.execute(
        text("""
            UPDATE auth_trusted_devices

            SET revoked_at=clock_timestamp()

            WHERE company_id=:company
              AND user_id=:user
              AND id=:id
              AND revoked_at IS NULL

            RETURNING token_hash
        """),
        {
            **params_for(user),
            "id": device_id,
        },
    ).scalar_one_or_none()

    if hashed is None:

        raise HTTPException(
            404,
            "Trusted device not found.",
        )

    current = digest(
        request.cookies.get(COOKIE)
    )

    return (
        current is not None

        and hmac.compare_digest(
            hashed,
            current,
        )
    )