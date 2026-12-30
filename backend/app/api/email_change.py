
"""Authenticated email changes with password, TOTP and new-email OTP."""

import hashlib
import hmac
import json
import secrets

from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
)

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.dependencies import BearerTokenDep

from app.core.exceptions import (
    AuthenticationError,
    ResourceConflictError,
)

from app.services import email_verification as email_gate
from app.services import step_up
from app.services import trusted_devices as trusted


router = APIRouter(
    prefix="/me/email",
    tags=["Account Management"],
)

TTL = 600
COOLDOWN = 60


class EmailChangeStart(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )

    new_email: EmailStr = Field(max_length=254)

    current_password: SecretStr = Field(max_length=1024)

    mfa_code: SecretStr = Field(
        min_length=6,
        max_length=6,
    )


class EmailChangeConfirm(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )

    challenge_id: UUID

    code: str = Field(pattern=r"^[0-9]{6}$")


class EmailChangeChallenge(BaseModel):

    challenge_id: UUID
    expires_in: int


def binding_hash(user, claims):

    binding = step_up.binding(user, claims)

    binding["purpose"] = "docflow-email-change-v1"

    return hashlib.sha256(
        json.dumps(
            binding,
            sort_keys=True,
        ).encode()
    ).hexdigest()


def code_hash(key, challenge_id, code):

    return hmac.new(
        key,
        f"email-change:{challenge_id}:{code}".encode(),
        hashlib.sha256,
    ).hexdigest()


def usable(row, user, claims, timestamp):

    return bool(
        row is not None

        and row["consumed_at"] is None

        and row["attempts"] < 5

        and timestamp < row["expires_at"]

        and hmac.compare_digest(
            row["binding_hash"],
            binding_hash(user, claims),
        )

        and row["new_email"] != user["email"].strip().lower()
    )


def require_enabled(settings):

    if (
        settings.AUTH_STORAGE != "postgres"
        or not email_gate.enabled(settings)
    ):

        raise HTTPException(
            503,
            "Email change is unavailable.",
        )


def start_change(
    claims,
    body,
    request,
    live,
    settings,
):

    key = email_gate.configuration(settings)

    address = str(body.new_email).strip().lower()

    result = None

    with live.transaction(claims.company_id) as session:

        live.check_ip_limit(session, request)

        user = step_up.active_user(
            session,
            claims,
            live,
        )

        if address == user["email"].strip().lower():

            raise ResourceConflictError(
                "New email must be different."
            )

        if (
            body.current_password.get_secret_value().casefold()
            == address.casefold()
        ):

            raise ResourceConflictError(
                "New email must not equal your password."
            )

        params = {
            "company": user["company_id"],
            "user": user["id"],
        }

        timestamp = live.now()

        previous = session.execute(
            text("""
                SELECT created_at
                FROM auth_email_change_challenges

                WHERE company_id=:company
                  AND user_id=:user
            """),
            params,
        ).scalar_one_or_none()

        if (
            previous is not None
            and timestamp < previous + timedelta(seconds=COOLDOWN)
        ):

            raise HTTPException(
                429,
                "Please wait before requesting another code.",
                headers={
                    "Retry-After": str(COOLDOWN)
                },
            )

        if step_up.verify_proof(
            session,
            user,
            body.current_password.get_secret_value(),
            body.mfa_code.get_secret_value(),
            request,
            live,
        ):

            challenge_id = uuid4()

            code = f"{secrets.randbelow(1_000_000):06d}"

            session.execute(
                text("""
                    INSERT INTO auth_email_change_challenges (
                        id,
                        company_id,
                        user_id,
                        new_email,
                        binding_hash,
                        code_hash,
                        created_at,
                        expires_at
                    )

                    VALUES (
                        :id,
                        :company,
                        :user,
                        :email,
                        :binding,
                        :hash,
                        :created,
                        :expires
                    )

                    ON CONFLICT (company_id, user_id)

                    DO UPDATE SET
                        id=EXCLUDED.id,
                        new_email=EXCLUDED.new_email,
                        binding_hash=EXCLUDED.binding_hash,
                        code_hash=EXCLUDED.code_hash,
                        created_at=EXCLUDED.created_at,
                        expires_at=EXCLUDED.expires_at,
                        attempts=0,
                        consumed_at=NULL
                """),
                {
                    **params,

                    "id": challenge_id,

                    "email": address,

                    "binding": binding_hash(
                        user,
                        claims,
                    ),

                    "hash": code_hash(
                        key,
                        challenge_id,
                        code,
                    ),

                    "created": timestamp,

                    "expires": timestamp + timedelta(
                        seconds=TTL
                    ),
                },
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
                "auth.email_change_requested",
            )

            result = EmailChangeChallenge(
                challenge_id=challenge_id,
                expires_in=TTL,
            )

    if result is None:

        raise AuthenticationError(
            "Password or authenticator code is invalid."
        )

    # Commit the challenge before sending the email.
    # SMTP failure must not undo the TOTP consumption
    # or allow immediate repeated email requests.

    email_gate.deliver(
        settings,
        address,
        code,
    )

    return result


def confirm_change(
    claims,
    body,
    request,
    live,
    settings,
):

    key = email_gate.configuration(settings)

    success = False

    try:

        with live.transaction(claims.company_id) as session:

            live.check_ip_limit(
                session,
                request,
            )

            user = step_up.active_user(
                session,
                claims,
                live,
            )

            params = {
                "company": user["company_id"],
                "user": user["id"],
                "id": body.challenge_id,
            }

            row = session.execute(
                text("""
                    SELECT *
                    FROM auth_email_change_challenges

                    WHERE company_id=:company
                      AND user_id=:user
                      AND id=:id

                    FOR UPDATE
                """),
                params,
            ).mappings().one_or_none()

            timestamp = live.now()

            if not usable(
                row,
                user,
                claims,
                timestamp,
            ):

                raise AuthenticationError(
                    "Invalid or expired email change challenge."
                )

            if not hmac.compare_digest(
                row["code_hash"],
                code_hash(
                    key,
                    body.challenge_id,
                    body.code,
                ),
            ):

                session.execute(
                    text("""
                        UPDATE auth_email_change_challenges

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
                    "INVALID_EMAIL_CHANGE_OTP",
                )

            else:

                session.execute(
                    text("""
                        UPDATE users

                        SET
                            email=:email,

                            email_verified_address=:email,

                            email_verified_at=:now,

                            mfa_setup_expires_at=NULL,

                            mfa_secret_encrypted=CASE WHEN mfa_enabled THEN mfa_secret_encrypted ELSE NULL END

                        WHERE company_id=:company
                          AND id=:user
                    """),
                    {
                        **params,
                        "email": row["new_email"],
                        "now": timestamp,
                    },
                )

                session.execute(
                    text("""
                        UPDATE auth_email_change_challenges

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
                        UPDATE auth_email_challenges

                        SET consumed_at=:now

                        WHERE company_id=:company
                          AND user_id=:user
                          AND consumed_at IS NULL
                    """),
                    {
                        **params,
                        "now": timestamp,
                    },
                )

                live.revoke_all(
                    session,
                    user,
                    "email_changed",
                )

                step_up.revoke_trust(
                    session,
                    user,
                )

                step_up.invalidate_challenges(
                    session,
                    user,
                )

                live.audit(
                    session,
                    user,
                    request,
                    "auth.email_changed",
                )

                session.execute(
                    text("""
                        INSERT INTO notifications (
                            company_id,
                            user_id,
                            event_code,
                            title,
                            body,
                            entity_type,
                            entity_id
                        )

                        VALUES (
                            :company,
                            :user,
                            'N9',
                            'Email changed',
                            'Your email was changed and previous sessions revoked.',
                            'user',
                            :user
                        )
                    """),
                    params,
                )

                live.record_attempt(
                    session,
                    request,
                    user["email"],
                    True,
                )

                success = True

    except IntegrityError as exc:

        diag = getattr(
            exc.orig,
            "diag",
            None,
        )

        if getattr(
            diag,
            "constraint_name",
            None,
        ) == "uq_users_email_ci":

            raise ResourceConflictError(
                "Email address is unavailable."
            ) from None

        raise

    if not success:

        raise AuthenticationError(
            "Invalid or expired verification code."
        )


@router.post(
    "/change",
    response_model=EmailChangeChallenge,
)
def request_email_change(
    body: EmailChangeStart,
    request: Request,
    response: Response,
    token: BearerTokenDep,
):

    settings = get_settings()

    require_enabled(settings)

    from app.core.security import decode_access_token
    from app.services import persistent_auth as live

    result = start_change(
        decode_access_token(token),
        body,
        request,
        live,
        settings,
    )

    response.headers["Cache-Control"] = "no-store"

    return result


@router.post(
    "/confirm",
    status_code=204,
    response_class=Response,
)
def confirm_email_change(
    body: EmailChangeConfirm,
    request: Request,
    token: BearerTokenDep,
):

    settings = get_settings()

    require_enabled(settings)

    from app.core.security import decode_access_token
    from app.services import persistent_auth as live

    confirm_change(
        decode_access_token(token),
        body,
        request,
        live,
        settings,
    )

    response = Response(
        status_code=204,
    )

    live.clear_cookies(response)

    response.delete_cookie(
        trusted.COOKIE,
        path="/auth",
        secure=True,
        httponly=True,
        samesite="strict",
    )

    return response
