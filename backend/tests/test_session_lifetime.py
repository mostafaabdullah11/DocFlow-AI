from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import jwt
import pytest

from fastapi import Response

from app.core import security
from app.services import persistent_auth as auth


@pytest.fixture
def pg_settings(monkeypatch):

    settings = SimpleNamespace(
        AUTH_STORAGE="postgres",
        secure_cookies=True
    )

    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: settings
    )

    monkeypatch.setattr(
        auth,
        "get_settings",
        lambda: settings
    )

    monkeypatch.setattr(
        security,
        "get_jwt_secret",
        lambda: "unit-test-secret-not-for-deployment-123456"
    )

    return settings


def test_new_session_fixed_expiry(
    pg_settings,
    monkeypatch
):

    timestamp = datetime.now(
        timezone.utc
    ).replace(microsecond=0)

    monkeypatch.setattr(
        auth,
        "now",
        lambda: timestamp
    )

    session = MagicMock()

    session.execute.return_value.scalar_one.return_value = True

    user = {
        "id": uuid4(),
        "company_id": uuid4(),
        "role": "OWNER",
        "email": "test@example.com",
        "full_name": "Test User",
        "is_active": True
    }

    request = SimpleNamespace(
        client=SimpleNamespace(
            host="127.0.0.1"
        ),
        headers={}
    )

    refresh, payload, expiry = auth.issue_session(
        session,
        user,
        request
    )

    assert expiry == timestamp + timedelta(
        seconds=604800
    )

    params = session.execute.call_args_list[0].args[1]

    assert params["idle"] == expiry
    assert params["absolute"] == expiry

    claims = jwt.decode(
        payload["access_token"],
        security.get_jwt_secret(),
        algorithms=["HS256"],
        audience=security.JWT_AUDIENCE,
        issuer=security.JWT_ISSUER
    )

    assert claims["exp"] == int(
        expiry.timestamp()
    )

    assert claims["sid"] == str(
        params["family"]
    )

    response = Response()

    auth.put_cookies(
        response,
        refresh,
        expires_at=expiry
    )

    cookies = response.headers.getlist(
        "set-cookie"
    )

    assert len(cookies) == 2

    assert all(
        "expires=" in cookie.lower()
        and "secure" in cookie.lower()
        for cookie in cookies
    )

    assert "httponly" in cookies[0].lower()


def test_refresh_jwt_does_not_extend_expiry(
    pg_settings
):

    expiry = datetime.now(
        timezone.utc
    ) + timedelta(hours=2)

    user = uuid4()
    company = uuid4()
    sid = uuid4()

    token = security.create_access_token(
        user,
        company,
        "OWNER",
        sid,
        expires_at=expiry
    )

    claims = jwt.decode(
        token,
        security.get_jwt_secret(),
        algorithms=["HS256"],
        audience=security.JWT_AUDIENCE,
        issuer=security.JWT_ISSUER
    )

    assert claims["exp"] == int(
        expiry.timestamp()
    )

    with pytest.raises(ValueError):

        security.create_access_token(
            user,
            company,
            "OWNER",
            sid
        )

    with pytest.raises(ValueError):

        security.create_access_token(
            user,
            company,
            "OWNER",
            sid,
            expires_at=datetime.now(
                timezone.utc
            ) + timedelta(days=8)
        )


def test_cookie_expiry_normalizes_postgres_zoneinfo(pg_settings):

    from email.utils import parsedate_to_datetime
    from http.cookies import SimpleCookie
    from zoneinfo import ZoneInfo

    expires_at = datetime.now(
        ZoneInfo("Etc/UTC")
    ).replace(microsecond=0) + timedelta(days=7)

    response = Response()

    auth.put_cookies(
        response,
        "test-refresh",
        "test-csrf",
        expires_at=expires_at,
    )

    cookies = SimpleCookie()

    for header in response.headers.getlist("set-cookie"):
        cookies.load(header)

    for name in (auth.REFRESH_COOKIE, auth.CSRF_COOKIE):

        assert parsedate_to_datetime(
            cookies[name]["expires"]
        ) == expires_at

        assert cookies[name]["secure"]
        assert cookies[name]["samesite"] == "strict"

    assert cookies[auth.REFRESH_COOKIE]["httponly"]
    assert not cookies[auth.CSRF_COOKIE]["httponly"]
