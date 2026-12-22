from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import HTTPException, Response
from pydantic import ValidationError

from app.core.config import Settings
from app.services import trusted_devices as trust


@pytest.fixture
def state():

    return dict(
        id=uuid4(),
        company_id=uuid4(),

        is_active=True,
        mfa_enabled=True,

        email="a@example.com",
        email_verified_at=True,
        email_verified_address="a@example.com",
    )


@pytest.fixture
def settings():

    return SimpleNamespace(
        AUTH_TRUSTED_DEVICES_ENABLED=True,
        AUTH_EMAIL_VERIFICATION_REQUIRED=True,
        secure_cookies=True,
    )


@pytest.fixture
def request_data():

    return SimpleNamespace(
        cookies={},

        headers={
            "user-agent": "Test browser"
        },
    )


@pytest.mark.parametrize(
    "change",
    [
        {"is_active": False},
        {"mfa_enabled": False},
        {"email_verified_at": None},
        {"registration_pending": True},
        {"company_registration_pending": True},
        {"must_change_password": True},
    ],
)
def test_ineligible(state, settings, change):

    assert trust.eligible(
        state,
        settings,
    )

    assert not trust.eligible(
        dict(state, **change),
        settings,
    )


def test_feature_requires_secure_postgres_email():

    with pytest.raises(ValidationError):

        Settings(
            AUTH_STORAGE="memory",
            AUTH_TRUSTED_DEVICES_ENABLED=True,
        )

    with pytest.raises(ValidationError):

        Settings(
            AUTH_STORAGE="postgres",

            AUTH_EMAIL_VERIFICATION_REQUIRED=True,

            COOKIE_SECURE=False,

            AUTH_TRUSTED_DEVICES_ENABLED=True,
        )

    assert not trust.enabled(
        SimpleNamespace()
    )


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "x" * 42,
        "x" * 44,
        "!" * 43,
    ],
)
def test_invalid_token(value):

    assert trust.digest(value) is None


def test_no_cookie_no_bypass(
    state,
    settings,
    request_data,
):

    session = MagicMock()

    assert not trust.match(
        session,
        state,
        request_data,
        settings,
        "127.0.0.1",
        datetime.now(timezone.utc),
    )

    session.execute.assert_not_called()


def test_fixed_expiry_hash_and_secure_cookie(
    state,
    settings,
    request_data,
):

    session = MagicMock()

    now = datetime.now(timezone.utc)

    token, expiry = trust.remember(
        session,
        state,
        request_data,
        settings,
        "127.0.0.1",
        now,
    )

    assert expiry == now + trust.LIFETIME

    values = session.execute.call_args.args[1]

    assert values["hash"] == trust.digest(token)

    assert token not in values.values()

    assert values["user"] == state["id"]

    response = Response()

    trust.set_cookie(
        response,
        (token, expiry),
    )

    header = response.headers[
        "set-cookie"
    ].lower()

    assert "httponly" in header

    assert "secure" in header

    assert "samesite=strict" in header


def test_match_scoped_and_non_sliding(
    state,
    settings,
    request_data,
):

    session = MagicMock()

    now = datetime.now(timezone.utc)

    request_data.cookies[
        trust.COOKIE
    ] = "x" * 43

    session.execute.return_value.scalar_one_or_none.return_value = None

    assert not trust.match(
        session,
        state,
        request_data,
        settings,
        "127.0.0.1",
        now,
    )

    session.execute.return_value.scalar_one_or_none.return_value = uuid4()

    assert trust.match(
        session,
        state,
        request_data,
        settings,
        "127.0.0.1",
        now,
    )

    sql, values = session.execute.call_args.args

    assert "expires_at>:now" in str(sql)

    assert "SET last_used_at=:now" in str(sql)

    assert values["company"] == state["company_id"]

    assert values["user"] == state["id"]

    assert values["hash"] == trust.digest(
        "x" * 43
    )


def test_revoke_missing_is_not_found(
    state,
    request_data,
):

    session = MagicMock()

    session.execute.return_value.scalar_one_or_none.return_value = None

    with pytest.raises(HTTPException) as exc:

        trust.revoke(
            session,
            state,
            uuid4(),
            request_data,
        )

    assert exc.value.status_code == 404


def test_only_totp_can_enroll_trust():

    assert trust.totp_only("123456")

    assert not trust.totp_only("a" * 32)

    assert not trust.totp_only("１２３４５６")