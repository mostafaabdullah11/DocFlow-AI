
"""Offline regression checks for production security boundaries."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.integrations import connector_runtime as eta
from app.integrations import mail_oauth as oauth
from app.schemas.email_contracts import EmailProviderError
from app.services import email_verification as email


@pytest.fixture
def production():
    return {
        "APP_ENV": "production",
        "AUTH_STORAGE": "postgres",
        "DATABASE_URL": "postgresql+psycopg://user:example@localhost/docflow_test",
        "JWT_SECRET": "j" * 40,
        "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "AUTH_EMAIL_VERIFICATION_REQUIRED": True,
        "AUTH_EMAIL_OTP_KEY": "e" * 40,
        "AUTH_SMTP_HOST": "smtp.example.test",
        "AUTH_SMTP_FROM": "sender@example.test",
        "AUTH_SMTP_USERNAME": "sender",
        "AUTH_SMTP_PASSWORD": "synthetic-test-value",
        "CORS_ORIGINS": "https://docflow.example.test",
        "DEBUG": False,
        "COOKIE_SECURE": True,
    }


@pytest.mark.parametrize("changes,reason", [
    ({"COOKIE_SECURE": False}, "Secure cookies"),
    ({"DATABASE_URL": "sqlite:///test.db"}, "psycopg"),
    ({"JWT_SECRET": "short"}, "strong JWT_SECRET"),
    ({"MFA_ENCRYPTION_KEY": None}, "MFA_ENCRYPTION_KEY"),
    ({"MFA_ENCRYPTION_KEY": "invalid"}, "Invalid MFA"),
    ({"CORS_ORIGINS": ""}, "production CORS origin"),
    ({"CORS_ORIGINS": "http://docflow.example.test"}, "HTTPS origins"),
    ({"CORS_ORIGINS": "https://localhost"}, "HTTPS origins"),
    ({"CORS_ORIGINS": "https://docflow.example.test/path"}, "explicit HTTP"),
    ({"DEBUG": True}, "Debug mode"),
    ({"JWT_ALGORITHM": "none"}, "Unsupported JWT algorithm"),
])
def test_production_rejects_unsafe_configuration(
    production, changes, reason,
):
    with pytest.raises(ValidationError, match=reason):
        Settings(_env_file=None, **(production | changes))


@pytest.fixture
def smtp_settings():
    return SimpleNamespace(
        AUTH_EMAIL_OTP_KEY=SecretStr("e" * 40),
        AUTH_SMTP_HOST="smtp.example.test",
        AUTH_SMTP_PORT=465,
        AUTH_SMTP_FROM="sender@example.test",
        AUTH_SMTP_USERNAME="sender",
        AUTH_SMTP_PASSWORD=SecretStr("synthetic-test-value"),
    )


@pytest.mark.parametrize("field,value", [
    ("AUTH_EMAIL_OTP_KEY", None),
    ("AUTH_EMAIL_OTP_KEY", SecretStr("short")),
    ("AUTH_SMTP_HOST", ""),
    ("AUTH_SMTP_FROM", ""),
    ("AUTH_SMTP_USERNAME", ""),
    ("AUTH_SMTP_PASSWORD", None),
    ("AUTH_SMTP_PASSWORD", SecretStr("")),
])
def test_invalid_smtp_configuration_does_not_connect(
    smtp_settings, monkeypatch, field, value,
):
    setattr(smtp_settings, field, value)

    connect = Mock()

    monkeypatch.setattr(
        email.smtplib,
        "SMTP_SSL",
        connect,
    )

    with pytest.raises(HTTPException) as exc:
        email.deliver(
            smtp_settings,
            "recipient@example.test",
            "123456",
        )

    assert exc.value.status_code == 503

    connect.assert_not_called()


@pytest.mark.parametrize("module,reader,limit,error,category", [
    (
        eta,
        eta.read_json,
        "MAX_RESPONSE_BYTES",
        eta.EtaError,
        "INVALID_PROVIDER_DATA",
    ),
    (
        oauth,
        oauth.json_response,
        "MAX_JSON",
        EmailProviderError,
        "INVALID_PROVIDER_CONTENT",
    ),
])
@pytest.mark.parametrize("payload", [
    b"invalid",
    b"[]",
    b"null",
])
def test_invalid_provider_json_rejected(
    module, reader, limit, error, category, payload,
):
    response = Mock()

    response.iter_bytes.return_value = [payload]

    with pytest.raises(error, match=category):
        reader(response)


@pytest.mark.parametrize("module,reader,limit,error,category", [
    (
        eta,
        eta.read_json,
        "MAX_RESPONSE_BYTES",
        eta.EtaError,
        "PROVIDER_RESPONSE_TOO_LARGE",
    ),
    (
        oauth,
        oauth.json_response,
        "MAX_JSON",
        EmailProviderError,
        "CONTENT_TOO_LARGE",
    ),
])
def test_provider_response_size_limit(
    monkeypatch, module, reader, limit, error, category,
):
    monkeypatch.setattr(module, limit, 8)

    response = Mock()

    response.iter_bytes.return_value = [
        b'{"a":',
        b'12345}',
    ]

    with pytest.raises(error, match=category):
        reader(response)


@pytest.mark.parametrize("provider", [
    "GMAIL",
    "MICROSOFT365",
])
def test_oauth_requires_https_callback(
    monkeypatch, provider,
):
    prefix = f"DOCFLOW_{provider}_"

    monkeypatch.setenv(
        prefix + "CLIENT_ID",
        "test-client",
    )

    monkeypatch.setenv(
        prefix + "CLIENT_SECRET",
        "synthetic-test-value",
    )

    monkeypatch.setenv(
        prefix + "REDIRECT_URI",
        "http://example.test/callback",
    )

    with pytest.raises(
        EmailProviderError,
        match="EXTERNAL_ACCESS_PENDING",
    ):
        oauth.config(provider)


def test_eta_rejects_unapproved_operation_before_network(
    monkeypatch,
):
    transport = eta.EtaReadTransport(
        "test-client",
        "synthetic-test-value",
        sandbox=True,
    )

    client = Mock()

    monkeypatch.setattr(
        eta.httpx,
        "Client",
        client,
    )

    with pytest.raises(
        eta.EtaError,
        match="FORBIDDEN_PROVIDER_OPERATION",
    ):
        transport.get(
            f"https://{transport.api_host}"
            "/api/v1.0/documents/unsupported"
        )

    client.assert_not_called()
