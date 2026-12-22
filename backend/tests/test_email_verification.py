from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from fastapi import HTTPException
from pydantic import SecretStr, ValidationError

from app.services import email_verification as email
from app.core.exceptions import AuthenticationError


def test_digest_is_bound_to_challenge_and_code():

    key = b"x" * 32
    identifier = uuid4()

    digest = email.code_digest(
        key,
        identifier,
        "000123",
    )

    assert len(digest) == 64

    assert digest == email.code_digest(
        key,
        identifier,
        "000123",
    )

    assert digest != email.code_digest(
        key,
        uuid4(),
        "000123",
    )

    assert digest != email.code_digest(
        key,
        identifier,
        "000124",
    )

    assert digest != email.code_digest(
        b"y" * 32,
        identifier,
        "000123",
    )


def test_email_verification_matches_current_address():

    user = {
        "email": "a@example.com",
        "email_verified_at": None,
    }

    assert not email.is_verified(user)

    user.update(
        email_verified_at=datetime.now(timezone.utc),
        email_verified_address="a@example.com",
    )

    assert email.is_verified(user)

    user["email"] = "b@example.com"

    assert not email.is_verified(user)


@pytest.mark.parametrize(
    "changes",
    [
        {"attempts": 5},
        {"consumed_at": True},
        {"token_hash": "wrong"},
        {"email": "other@example.com"},
        {"password_changed_at": True},
    ],
)
def test_unusable_challenges(changes):

    now = datetime.now(timezone.utc)

    user = {
        "email": "a@example.com",
        "password_changed_at": None,
        "locked_until": None,
    }

    row = {
        "email": user["email"],
        "password_changed_at": None,
        "consumed_at": None,
        "attempts": 0,
        "expires_at": now + timedelta(minutes=10),
        "token_hash": "hash",
    }

    assert email.usable(
        row,
        user,
        "hash",
        now,
    )

    assert not email.usable(
        row,
        user,
        "hash",
        row["expires_at"],
    )

    assert not email.usable(
        dict(row, **changes),
        user,
        "hash",
        now,
    )


@pytest.mark.parametrize(
    "code",
    [
        "12345",
        "1234567",
        "１２３４５６",
        "abcdef",
    ],
)
def test_code_format(code):

    with pytest.raises(ValidationError):

        email.VerifyEmailRequest(
            challenge_token="x" * 48,
            code=code,
        )


def test_send_requires_tls_and_does_not_return_code():

    settings = SimpleNamespace(
        AUTH_EMAIL_OTP_KEY=SecretStr("x" * 32),
        AUTH_SMTP_HOST="smtp.example.com",
        AUTH_SMTP_PORT=465,
        AUTH_SMTP_FROM="sender@example.com",
        AUTH_SMTP_USERNAME="sender",
        AUTH_SMTP_PASSWORD=SecretStr("password"),
    )

    with patch.object(
        email.smtplib,
        "SMTP_SSL",
    ) as smtp:

        assert email.deliver(
            settings,
            "user@example.com",
            "001234",
        ) is None

        client = smtp.return_value.__enter__.return_value

        message = client.send_message.call_args.args[0]

        assert message["To"] == "user@example.com"

        assert "001234" in message.get_content()

        assert smtp.call_args.kwargs["context"].check_hostname

    with patch.object(
        email.smtplib,
        "SMTP_SSL",
        side_effect=OSError("private"),
    ):

        with pytest.raises(HTTPException) as exc:

            email.deliver(
                settings,
                "user@example.com",
                "001234",
            )

        assert exc.value.status_code == 503

        assert "private" not in exc.value.detail


def test_gate_is_opt_in_and_rejects_unverified_users():

    user = {
        "email": "a@example.com",
    }

    email.require_verified(
        user,
        SimpleNamespace(),
    )

    settings = SimpleNamespace(
        AUTH_EMAIL_VERIFICATION_REQUIRED=True,
    )

    with pytest.raises(AuthenticationError):

        email.require_verified(
            user,
            settings,
        )

    user.update(
        email_verified_at=datetime.now(timezone.utc),
        email_verified_address=user["email"],
    )

    email.require_verified(
        user,
        settings,
    )