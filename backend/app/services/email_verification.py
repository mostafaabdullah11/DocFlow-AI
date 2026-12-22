"""Password-bound email verification for PostgreSQL authentication."""

import hashlib
import hmac
import secrets
import smtplib
import ssl

from datetime import timedelta
from email.message import EmailMessage
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError


class EmailChallenge(BaseModel):

    model_config = ConfigDict(extra="forbid")

    email_verification_required: Literal[True]
    challenge_token: str
    expires_in: int = 600


class VerifyEmailRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )

    challenge_token: str = Field(
        min_length=40,
        max_length=300,
    )

    code: str = Field(
        pattern=r"^[0-9]{6}$"
    )


def enabled(settings):

    return getattr(
        settings,
        "AUTH_EMAIL_VERIFICATION_REQUIRED",
        False,
    )


def is_verified(user):

    return bool(
        user.get("email_verified_at")
        and user.get("email_verified_address")
        == user["email"].strip().lower()
    )


def require_verified(user, settings):

    if enabled(settings) and not is_verified(user):

        raise AuthenticationError(
            "Email verification is required."
        )


def code_digest(key, challenge_id, code):

    return hmac.new(
        key,
        f"email-otp:{challenge_id}:{code}".encode(),
        hashlib.sha256,
    ).hexdigest()


def configuration(settings):

    key = settings.AUTH_EMAIL_OTP_KEY
    password = settings.AUTH_SMTP_PASSWORD

    if (
        key is None
        or len(key.get_secret_value().encode()) < 32
        or not settings.AUTH_SMTP_HOST
        or not settings.AUTH_SMTP_FROM
        or not settings.AUTH_SMTP_USERNAME
        or password is None
        or not password.get_secret_value()
    ):

        raise HTTPException(
            503,
            "Email verification is unavailable.",
        )

    return key.get_secret_value().encode()


def deliver(settings, address, code):

    configuration(settings)

    try:

        message = EmailMessage()

        message["From"] = settings.AUTH_SMTP_FROM
        message["To"] = address
        message["Subject"] = (
            "DocFlow AI email verification"
        )

        message.set_content(
            f"Your verification code is {code}. "
            "It expires in 10 minutes. "
            "Do not share it."
        )

        with smtplib.SMTP_SSL(
            settings.AUTH_SMTP_HOST,
            settings.AUTH_SMTP_PORT,
            timeout=10,
            context=ssl.create_default_context(),
        ) as smtp:

            smtp.login(
                settings.AUTH_SMTP_USERNAME,
                settings.AUTH_SMTP_PASSWORD.get_secret_value(),
            )

            smtp.send_message(message)

    except (
        OSError,
        smtplib.SMTPException,
        ValueError,
    ):

        raise HTTPException(
            503,
            "Email delivery failed. Try again later.",
        ) from None


def begin(session, user, settings):

    # Caller has verified the password and holds
    # the user's database row lock.

    from app.services import persistent_auth as live

    key = configuration(settings)

    timestamp = live.now()

    params = {
        "company": user["company_id"],
        "user": user["id"],
    }

    previous = session.execute(
        text("""
            SELECT created_at
            FROM auth_email_challenges
            WHERE company_id=:company
              AND user_id=:user
        """),
        params,
    ).scalar_one_or_none()

    if (
        previous is not None
        and timestamp < previous + timedelta(seconds=60)
    ):

        raise HTTPException(
            429,
            "Please wait before requesting another code.",
            headers={"Retry-After": "60"},
        )

    challenge_id = uuid4()

    token = live.new_opaque_token(
        user["company_id"],
        challenge_id,
    )

    code = f"{secrets.randbelow(1000000):06d}"

    address = user["email"].strip().lower()

    session.execute(
        text("""
            INSERT INTO auth_email_challenges (
                id,
                company_id,
                user_id,
                email,
                token_hash,
                code_hash,
                password_changed_at,
                created_at,
                expires_at
            )
            VALUES (
                :id,
                :company,
                :user,
                :email,
                :token_hash,
                :code_hash,
                :password_changed,
                :created,
                :expires
            )
            ON CONFLICT (company_id, user_id)
            DO UPDATE SET
                id=EXCLUDED.id,
                email=EXCLUDED.email,
                token_hash=EXCLUDED.token_hash,
                code_hash=EXCLUDED.code_hash,
                password_changed_at=
                    EXCLUDED.password_changed_at,
                created_at=EXCLUDED.created_at,
                expires_at=EXCLUDED.expires_at,
                attempts=0,
                consumed_at=NULL
        """),
        {
            **params,
            "id": challenge_id,
            "email": address,
            "token_hash": live.token_hash(token),

            "code_hash": code_digest(
                key,
                challenge_id,
                code,
            ),

            "password_changed": user["password_changed_at"],
            "created": timestamp,
            "expires": timestamp + timedelta(minutes=10),
        },
    )

    return (
        EmailChallenge(
            email_verification_required=True,
            challenge_token=token,
        ).model_dump(),

        (address, code),
    )


def usable(challenge, user, token_hash, timestamp):

    return bool(
        challenge is not None

        and challenge["consumed_at"] is None

        and challenge["attempts"] < 5

        and timestamp < challenge["expires_at"]

        and challenge["email"]
        == user["email"].strip().lower()

        and challenge["password_changed_at"]
        == user["password_changed_at"]

        and not (
            user["locked_until"]
            and user["locked_until"] > timestamp
        )

        and hmac.compare_digest(
            challenge["token_hash"],
            token_hash,
        )
    )


def confirm(body, request, response):

    from app.services import persistent_auth as live

    settings = get_settings()

    if (
        settings.AUTH_STORAGE != "postgres"
        or not enabled(settings)
    ):

        raise HTTPException(
            503,
            "Email verification is unavailable.",
        )

    key = configuration(settings)

    company, challenge_id = live.parse_opaque_token(
        body.challenge_token
    )

    result = None

    with live.transaction(company) as session:

        live.check_ip_limit(session, request)

        identity = session.execute(
            text("""
                SELECT user_id
                FROM auth_email_challenges
                WHERE company_id=:company
                  AND id=:id
            """),
            {
                "company": company,
                "id": challenge_id,
            },
        ).scalar_one_or_none()

        if identity is None:

            raise AuthenticationError(
                "Invalid or expired email challenge."
            )

        user = live.user_row(
            session,
            company,
            identity,
        )

        live.require_active(user)

        params = {
            "company": company,
            "user": identity,
            "id": challenge_id,
        }

        challenge = session.execute(
            text("""
                SELECT *
                FROM auth_email_challenges
                WHERE company_id=:company
                  AND user_id=:user
                  AND id=:id
                FOR UPDATE
            """),
            params,
        ).mappings().one_or_none()

        timestamp = live.now()

        if not usable(
            challenge,
            user,
            live.token_hash(body.challenge_token),
            timestamp,
        ):

            raise AuthenticationError(
                "Invalid or expired email challenge."
            )

        if not hmac.compare_digest(
            challenge["code_hash"],
            code_digest(
                key,
                challenge_id,
                body.code,
            ),
        ):

            session.execute(
                text("""
                    UPDATE auth_email_challenges
                    SET
                        attempts=attempts+1,

                        consumed_at=CASE
                            WHEN attempts+1>=5
                            THEN :now
                            ELSE NULL
                        END

                    WHERE company_id=:company
                      AND user_id=:user
                      AND id=:id
                """),
                {
                    **params,
                    "now": timestamp,
                },
            )

            live.failed_login(
                session,
                user,
                request,
                "INVALID_EMAIL_OTP",
            )

        else:

            session.execute(
                text("""
                    UPDATE auth_email_challenges
                    SET consumed_at=:now
                    WHERE company_id=:company
                      AND user_id=:user
                      AND id=:id
                """),
                {
                    **params,
                    "now": timestamp,
                },
            )

            session.execute(
                text("""
                    UPDATE users
                    SET
                        email_verified_at=:now,
                        email_verified_address=:email
                    WHERE company_id=:company
                      AND id=:user
                """),
                {
                    "company": company,
                    "user": identity,
                    "now": timestamp,
                    "email": challenge["email"],
                },
            )

            live.revoke_all(
                session,
                user,
                "email_verified",
            )

            live.record_attempt(
                session,
                request,
                user["email"],
                True,
            )

            live.audit(
                session,
                user,
                request,
                "auth.email_verified",
            )

            updated = dict(
                user,
                email_verified_at=timestamp,
                email_verified_address=challenge["email"],
            )

            result = live.create_challenge(
                session,
                updated,
                enrollment=not updated["mfa_enabled"],
            )

    if result is None:

        raise AuthenticationError(
            "Invalid or expired verification code."
        )

    response.headers["Cache-Control"] = "no-store"

    return result