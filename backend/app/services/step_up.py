"""Operation-bound password and MFA checks; no reusable step-up access token."""

import hashlib
import json

from cryptography.fernet import InvalidToken
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, SecretStr
from sqlalchemy import text

from app.core.exceptions import (
    AuthenticationError,
    ResourceConflictError,
)

from app.core.release_support import (
    notify_user,
    record_user_update,
)

from app.services import email_verification as email_gate
from app.services import registration as registration_flow
from app.services import trusted_devices as trusted


RESET_TTL = 300


class ResetRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )

    reset_token: SecretStr
    password: SecretStr
    current_code: SecretStr
    new_code: SecretStr


def active_user(session, claims, live):

    user = live.user_row(
        session,
        claims.company_id,
        claims.user_id,
    )

    live.require_active(user)

    registration_flow.require_session_ready(user)

    email_gate.require_verified(
        user,
        live.get_settings(),
    )

    timestamp = live.now()

    changed = user.get("password_changed_at")

    if (
        not user["mfa_enabled"]

        or not claims.session_id

        or claims.role != user["role"]

        or claims.expires_at <= timestamp

        or (
            changed is not None
            and claims.issued_at <= changed
        )

        or (
            user.get("locked_until")
            and user["locked_until"] > timestamp
        )
    ):

        raise AuthenticationError(
            "Fresh authentication is required."
        )

    ids = session.execute(
        text("""
            SELECT id
            FROM user_sessions

            WHERE company_id=:company
              AND user_id=:user
              AND family_id=:family
              AND revoked_at IS NULL
              AND idle_expires_at>:now
              AND absolute_expires_at>:now

            FOR UPDATE
        """),
        {
            "company": claims.company_id,
            "user": claims.user_id,
            "family": claims.session_id,
            "now": timestamp,
        },
    ).scalars().all()

    if len(ids) != 1:

        raise AuthenticationError(
            "Session expired or revoked."
        )

    return user


def verify_proof(
    session,
    user,
    password,
    code,
    request,
    live,
    *,
    recovery=False,
):

    valid = live.verify_password(
        password,
        user["password_hash"],
    ) and (
        (recovery or trusted.totp_only(code))

        and live.verify_factor(
            session,
            user,
            code,
            allow_recovery=recovery,
        )
    )

    if not valid:

        live.failed_login(
            session,
            user,
            request,
            "INVALID_STEP_UP",
        )

    return valid


def revoke_trust(session, user):

    # Safe for installations without migration 143.

    exists = session.execute(
        text(
            "SELECT to_regclass("
            "'public.auth_trusted_devices'"
            ") IS NOT NULL"
        )
    ).scalar_one()

    if exists is True:

        trusted.revoke_all(
            session,
            user,
        )


def invalidate_challenges(session, user):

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


def change_password(
    claims,
    body,
    request,
    live,
    validate_new_password,
):

    if body.mfa_code is None:

        raise HTTPException(
            403,
            "A fresh authenticator code is required.",
        )

    success = False

    with live.transaction(claims.company_id) as session:

        live.check_ip_limit(
            session,
            request,
        )

        user = active_user(
            session,
            claims,
            live,
        )

        old = body.current_password.get_secret_value()

        new = body.new_password.get_secret_value()

        try:

            validate_new_password(
                body.new_password,
                email=user["email"],
            )

        except ValueError as exc:

            raise HTTPException(
                422,
                str(exc),
            ) from exc

        if old == new:

            raise ResourceConflictError(
                "New password must be different."
            )

        if verify_proof(
            session,
            user,
            old,
            body.mfa_code.get_secret_value(),
            request,
            live,
        ):

            updates = {
                "password_hash": live.hash_password(new),

                "password_changed_at": live.now(),

                "must_change_password": False,
            }

            result = session.execute(
                text("""
                    UPDATE users

                    SET
                        password_hash=:password_hash,

                        password_changed_at=:password_changed_at,

                        must_change_password=FALSE

                    WHERE company_id=:company
                      AND id=:user
                """),
                {
                    **updates,

                    "company": user["company_id"],

                    "user": user["id"],
                },
            )

            if result.rowcount != 1:

                raise AuthenticationError(
                    "Account changed."
                )

            live.revoke_all(
                session,
                user,
                "password_changed",
            )

            invalidate_challenges(
                session,
                user,
            )

            revoke_trust(
                session,
                user,
            )

            record_user_update(
                session,
                user["company_id"],
                user["id"],
                user["id"],
                user,
                updates,
                "password_changed",
            )

            success = True

    # Commit failed-attempt counters before returning errors.

    if not success:

        raise AuthenticationError(
            "Password or verification code is invalid."
        )


def binding(user, claims):

    return {
        "purpose": "docflow-mfa-reset-v1",

        "company": str(claims.company_id),

        "user": str(claims.user_id),

        "family": str(claims.session_id),

        "role": user["role"],

        "password_changed": str(
            user.get("password_changed_at")
        ),

        "email": user["email"],

        "factor": hashlib.sha256(
            bytes(user["mfa_secret_encrypted"])
        ).hexdigest(),
    }


def reset_setup(claims, live):

    with live.transaction(claims.company_id) as session:

        user = active_user(
            session,
            claims,
            live,
        )

        secret = live.generate_secret()

        payload = {
            **binding(user, claims),
            "secret": secret,
        }

        token = live.encryption().encrypt(
            json.dumps(payload).encode()
        ).decode("ascii")

        return {
            "reset_token": token,

            "secret": secret,

            "otpauth_uri": live.setup_uri(
                secret,
                user["email"],
            ),

            "expires_in": RESET_TTL,
        }


def read_reset_token(
    token,
    user,
    claims,
    live,
):

    try:

        if len(token) > 4096:

            raise ValueError(
                "Invalid length"
            )

        payload = json.loads(
            live.encryption().decrypt(
                token.encode("ascii"),
                ttl=RESET_TTL,
            )
        )

        expected = binding(
            user,
            claims,
        )

        if not isinstance(payload, dict) or any(
            payload.get(k) != v
            for k, v in expected.items()
        ):

            raise ValueError(
                "Invalid binding"
            )

        secret = payload["secret"]

        if (
            not isinstance(secret, str)

            or len(secret) != 32

            or any(
                c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
                for c in secret
            )
        ):

            raise ValueError(
                "Invalid secret"
            )

        if secret == live.decrypt_secret(
            user["mfa_secret_encrypted"]
        ):

            raise ValueError(
                "Factor unchanged"
            )

        return secret

    except (
        InvalidToken,
        ValueError,
        KeyError,
        TypeError,
    ) as exc:

        raise AuthenticationError(
            "Invalid or expired reset request."
        ) from exc


def reset_confirm(
    claims,
    body,
    request,
    live,
):

    codes = None

    with live.transaction(claims.company_id) as session:

        live.check_ip_limit(
            session,
            request,
        )

        user = active_user(
            session,
            claims,
            live,
        )

        secret = read_reset_token(
            body.reset_token.get_secret_value(),
            user,
            claims,
            live,
        )

        new_step = live.valid_totp_step(
            secret,
            body.new_code.get_secret_value(),
        )

        if new_step is None:

            live.failed_login(
                session,
                user,
                request,
                "INVALID_NEW_MFA",
            )

        elif verify_proof(
            session,
            user,
            body.password.get_secret_value(),
            body.current_code.get_secret_value(),
            request,
            live,
            recovery=True,
        ):

            codes = live.enable_mfa(
                session,
                user,
                live.encrypt_secret(secret),
                new_step,
            )

            invalidate_challenges(
                session,
                user,
            )

            revoke_trust(
                session,
                user,
            )

            live.audit(
                session,
                user,
                request,
                "auth.mfa_reset",
            )

            notify_user(
                session,
                user["company_id"],
                user["id"],
                "N9",
                "mfa_reset",
            )

    if codes is None:

        raise AuthenticationError(
            "Password or verification code is invalid."
        )

    return codes