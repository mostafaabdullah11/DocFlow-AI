import json

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cryptography.fernet import Fernet
from fastapi import HTTPException
from pydantic import SecretStr

from app.core.exceptions import AuthenticationError
from app.services import step_up


@pytest.fixture
def ctx():

    now = datetime.now(timezone.utc)

    claims = SimpleNamespace(
        company_id=uuid4(),
        user_id=uuid4(),
        session_id=uuid4(),

        role="EMPLOYEE",

        expires_at=now + timedelta(days=1),

        issued_at=now,
    )

    user = dict(
        id=claims.user_id,

        company_id=claims.company_id,

        role=claims.role,

        mfa_enabled=True,

        email="a@example.com",

        password_hash="hash",

        email_verified_at=now,

        email_verified_address="a@example.com",

        mfa_secret_encrypted=b"old-encrypted",

        password_changed_at=None,
    )

    live = MagicMock()

    live.user_row.return_value = user

    live.now.return_value = now

    live.get_settings.return_value = SimpleNamespace(
        AUTH_EMAIL_VERIFICATION_REQUIRED=True
    )

    live.encryption.return_value = Fernet(
        Fernet.generate_key()
    )

    live.generate_secret.return_value = "B" * 32

    live.decrypt_secret.return_value = "A" * 32

    live.valid_totp_step.return_value = 123

    live.verify_password.return_value = True

    live.verify_factor.return_value = True

    live.enable_mfa.return_value = ["new-code"]

    session = (
        live.transaction.return_value
        .__enter__.return_value
    )

    session.execute.return_value.scalars.return_value.all.return_value = [
        uuid4()
    ]

    session.execute.return_value.rowcount = 1

    session.execute.return_value.scalar_one.return_value = True

    return claims, user, live, session


def test_revoked_session_rejected(ctx):

    claims, _, live, session = ctx

    session.execute.return_value.scalars.return_value.all.return_value = []

    with pytest.raises(AuthenticationError):

        step_up.active_user(
            session,
            claims,
            live,
        )


@pytest.mark.parametrize(
    "code",
    [
        "x" * 32,
        "12345",
        "abcdef",
    ],
)
def test_sensitive_proof_disallows_recovery(ctx, code):

    _, user, live, session = ctx

    assert not step_up.verify_proof(
        session,
        user,
        "password",
        code,
        None,
        live,
    )

    live.verify_factor.assert_not_called()

    live.failed_login.assert_called_once()


def test_missing_password_step_up_code(ctx):

    claims, _, live, _ = ctx

    with pytest.raises(HTTPException) as exc:

        step_up.change_password(
            claims,
            SimpleNamespace(mfa_code=None),
            None,
            live,
            MagicMock(),
        )

    assert exc.value.status_code == 403

    live.transaction.assert_not_called()


def test_password_change_is_atomic(
    ctx,
    monkeypatch,
):

    claims, user, live, session = ctx

    audit = MagicMock()

    monkeypatch.setattr(
        step_up,
        "record_user_update",
        audit,
    )

    body = SimpleNamespace(

        current_password=SecretStr(
            "old-password-123"
        ),

        new_password=SecretStr(
            "New-Strong-Phrase-582"
        ),

        mfa_code=SecretStr(
            "123456"
        ),
    )

    step_up.change_password(
        claims,
        body,
        None,
        live,
        MagicMock(),
    )

    live.verify_factor.assert_called_once_with(
        session,
        user,
        "123456",
        allow_recovery=False,
    )

    live.revoke_all.assert_called_once_with(
        session,
        user,
        "password_changed",
    )

    audit.assert_called_once()


def test_failed_password_change_commits_attempt(ctx):

    claims, _, live, session = ctx

    live.verify_factor.return_value = False

    body = SimpleNamespace(

        current_password=SecretStr(
            "old-password-123"
        ),

        new_password=SecretStr(
            "New-Strong-Phrase-582"
        ),

        mfa_code=SecretStr(
            "123456"
        ),
    )

    with pytest.raises(AuthenticationError):

        step_up.change_password(
            claims,
            body,
            None,
            live,
            MagicMock(),
        )

    live.failed_login.assert_called_once()

    live.hash_password.assert_not_called()

    assert (
        live.transaction.return_value
        .__exit__.call_args.args
        == (None, None, None)
    )

    assert not any(
        "UPDATE users" in str(c.args[0])
        for c in session.execute.call_args_list
    )


def test_reset_token_is_bound_to_factor_and_session(ctx):

    claims, user, live, _ = ctx

    token = step_up.reset_setup(
        claims,
        live,
    )["reset_token"]

    assert step_up.read_reset_token(
        token,
        user,
        claims,
        live,
    ) == "B" * 32

    with pytest.raises(AuthenticationError):

        step_up.read_reset_token(
            token,

            dict(
                user,
                mfa_secret_encrypted=b"changed",
            ),

            claims,
            live,
        )

    with pytest.raises(AuthenticationError):

        step_up.read_reset_token(
            token,
            user,

            SimpleNamespace(
                **{
                    **vars(claims),
                    "session_id": uuid4(),
                }
            ),

            live,
        )


def test_reset_token_expired(ctx):

    claims, user, live, _ = ctx

    payload = {
        **step_up.binding(user, claims),

        "secret": "B" * 32,
    }

    token = live.encryption().encrypt_at_time(
        json.dumps(payload).encode(),

        int(live.now().timestamp()) - 301,
    ).decode()

    with pytest.raises(AuthenticationError):

        step_up.read_reset_token(
            token,
            user,
            claims,
            live,
        )


def test_reset_requires_old_and_new_factor(
    ctx,
    monkeypatch,
):

    claims, user, live, session = ctx

    monkeypatch.setattr(
        step_up,
        "notify_user",
        MagicMock(),
    )

    token = step_up.reset_setup(
        claims,
        live,
    )["reset_token"]

    body = step_up.ResetRequest(
        reset_token=token,

        password="password",

        current_code="a" * 32,

        new_code="123456",
    )

    live.verify_factor.return_value = False

    with pytest.raises(AuthenticationError):

        step_up.reset_confirm(
            claims,
            body,
            None,
            live,
        )

    live.enable_mfa.assert_not_called()

    live.verify_factor.return_value = True

    live.valid_totp_step.return_value = None

    with pytest.raises(AuthenticationError):

        step_up.reset_confirm(
            claims,
            body,
            None,
            live,
        )

    live.enable_mfa.assert_not_called()

    live.valid_totp_step.return_value = 123

    assert step_up.reset_confirm(
        claims,
        body,
        None,
        live,
    ) == ["new-code"]

    live.enable_mfa.assert_called_once_with(
        session,
        user,
        live.encrypt_secret.return_value,
        123,
    )