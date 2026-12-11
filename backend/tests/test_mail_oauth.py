
from uuid import uuid4

import pytest

from cryptography.fernet import Fernet

from app.integrations.mail_oauth import (
    allowed_url,
    config,
    open_envelope,
    pkce_challenge,
    seal,
)

from app.schemas.email_contracts import (
    EmailProviderError,
)


@pytest.fixture
def row(monkeypatch):

    monkeypatch.setenv(
        "DOCFLOW_CONNECTOR_ENCRYPTION_KEY",
        Fernet.generate_key().decode(),
    )

    return {
        "id": uuid4(),
        "company_id": uuid4(),
        "provider": "GMAIL",
    }


def test_pkce_rfc7636():

    verifier = (
        "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    )

    expected = (
        "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
    )

    assert pkce_challenge(verifier) == expected


def test_encrypted_envelope(row):

    data = {
        "kind": "tokens",
        "access_token": "private-value",
    }

    envelope = seal(row, data)

    assert "private-value" not in envelope

    result = open_envelope(
        {
            **row,
            "credential_envelope_ref": envelope,
        }
    )

    assert result == data


@pytest.mark.parametrize(
    "field",
    [
        "company_id",
        "id",
        "provider",
    ],
)
def test_binding_rejects_cross_tenant_or_provider(
    row,
    field,
):

    envelope = seal(
        row,
        {
            "kind": "tokens",
        },
    )

    wrong = {
        **row,

        "credential_envelope_ref": envelope,

        field: (
            uuid4()

            if field != "provider"

            else "MICROSOFT365"
        ),
    }

    with pytest.raises(
        EmailProviderError,
        match="INVALID_CREDENTIAL_BINDING",
    ):

        open_envelope(wrong)


@pytest.mark.parametrize(
    "url",
    [
        "http://gmail.googleapis.com/gmail/v1/users/me/messages",

        "https://gmail.googleapis.com.evil.test/gmail/v1/users/me/messages",

        "https://gmail.googleapis.com@evil.test/gmail/v1/users/me/messages",

        "https://evil.test/gmail/v1/users/me/messages",

        "https://gmail.googleapis.com/gmail/v1/users/other/messages",
    ],
)
def test_rejects_unsafe_urls(url):

    assert not allowed_url(
        "GMAIL",
        url,
    )


def test_allowed_provider_url():

    assert allowed_url(

        "GMAIL",

        "https://gmail.googleapis.com"
        "/gmail/v1/users/me/messages",
    )

    assert allowed_url(

        "MICROSOFT365",

        "https://graph.microsoft.com"
        "/v1.0/me/mailFolders/inbox/messages",
    )


def test_no_credential_configuration(
    monkeypatch,
):

    monkeypatch.delenv(
        "DOCFLOW_GMAIL_CLIENT_ID",
        raising=False,
    )

    with pytest.raises(
        EmailProviderError,
        match="EXTERNAL_ACCESS_PENDING",
    ):

        config("GMAIL")


def test_mail_body_is_inert():

    from datetime import datetime, timezone

    from app.integrations.email_providers import (
        parse_mime,
    )

    raw = (
        b"Subject: invoice\r\n"

        b"Content-Type: text/html; charset=utf-8\r\n\r\n"

        b"<p>Invoice due</p>"

        b"<script>run()</script>"

        b'<img src="https://evil.test/a">'
    )

    message = parse_mime(
        raw,
        "m",
        "t",
        datetime.now(timezone.utc),
    )

    assert "Invoice due" in message.body

    assert "run()" not in message.body

    assert "evil.test" not in message.body


def test_graph_transport_rejects_other_endpoints():

    assert not allowed_url(

        "MICROSOFT365",

        "https://graph.microsoft.com"
        "/v1.0/me/sendMail",
    )

    assert not allowed_url(

        "MICROSOFT365",

        "https://graph.microsoft.com"
        "/v1.0/me/messages",
    )
