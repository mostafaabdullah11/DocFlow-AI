
"""Authorized IMAPS runtime with encrypted OAuth refresh tokens."""

import imaplib
import os
import ssl
import time

from urllib.parse import urlsplit

import httpx

from sqlalchemy import text

from app.integrations.connector_runtime import (
    ManagedIMAPProvider,
    deployment_prefix,
    is_paused,
)

from app.integrations.mail_oauth import (
    authorized_provider,
    json_response,
    open_envelope,
    seal,
    transaction,
)

from app.core.observability import record_connector_cleanup_failure

from app.schemas.email_contracts import EmailProviderError


def fail(category):

    raise EmailProviderError(category)


def configuration(connection):

    prefix = deployment_prefix(
        "IMAP",
        connection["company_id"],
        connection["id"],
    )

    def setting(name):
        return os.getenv(
            prefix + name,
            "",
        ).strip()

    approved_hosts = {
        value.strip().lower()
        for value in os.getenv(
            "DOCFLOW_APPROVED_IMAP_HOSTS",
            "",
        ).split(",")
        if value.strip()
    }

    approved_endpoints = {
        value.strip()
        for value in os.getenv(
            "DOCFLOW_APPROVED_IMAP_TOKEN_ENDPOINTS",
            "",
        ).split(",")
        if value.strip()
    }

    host = setting("HOST").lower()
    username = setting("USERNAME")
    endpoint = setting("TOKEN_URL")
    client_id = setting("CLIENT_ID")
    client_secret = setting("CLIENT_SECRET")
    refresh_token = setting("REFRESH_TOKEN")
    scope = setting("SCOPE")

    try:

        parts = urlsplit(endpoint)

        valid = (
            parts.scheme == "https"
            and bool(parts.hostname)
            and not parts.username
            and not parts.password
            and not parts.query
            and not parts.fragment
        )

    except ValueError:
        valid = False

    if (
        host not in approved_hosts
        or endpoint not in approved_endpoints
        or not valid
        or not username
        or not client_id
        or not client_secret
    ):
        fail("EXTERNAL_ACCESS_PENDING")

    if username.casefold() != connection[
        "account_label"
    ].strip().casefold():

        fail("MAILBOX_IDENTITY_MISMATCH")

    if any(
        char in username
        for char in ("\r", "\n", "\x01")
    ):
        fail("INVALID_PROVIDER_CONFIGURATION")

    return {
        "host": host,
        "username": username,
        "endpoint": endpoint,
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "scope": scope,
    }


def refresh(config, old_refresh):

    if not old_refresh:
        fail("EXTERNAL_ACCESS_PENDING")

    body = {
        "grant_type": "refresh_token",
        "refresh_token": old_refresh,
        "client_id": config["client_id"],
        "client_secret": config["client_secret"],
    }

    if config["scope"]:
        body["scope"] = config["scope"]

    try:

        with httpx.Client(
            timeout=15,
            follow_redirects=False,
            trust_env=False,
        ) as client:

            with client.stream(
                "POST",
                config["endpoint"],
                data=body,
            ) as response:

                if (
                    response.status_code == 429
                    or response.status_code >= 500
                ):

                    raise EmailProviderError(
                        "TOKEN_PROVIDER_UNAVAILABLE",
                        retryable=True,
                    )

                if response.status_code != 200:
                    fail("PROVIDER_AUTHORIZATION_REQUIRED")

                data = json_response(response)

    except httpx.HTTPError:

        raise EmailProviderError(
            "TOKEN_PROVIDER_UNAVAILABLE",
            retryable=True,
        ) from None

    access = data.get("access_token")

    new_refresh = (
        data.get("refresh_token")
        or old_refresh
    )

    try:
        expires = int(data["expires_in"])

    except (KeyError, ValueError, TypeError):
        fail("INVALID_PROVIDER_CONTENT")

    if (
        not isinstance(access, str)
        or not access
        or not isinstance(new_refresh, str)
        or not new_refresh
        or expires <= 0
        or data.get("token_type", "").lower() != "bearer"
    ):
        fail("INVALID_PROVIDER_CONTENT")

    if any(
        char in access
        for char in ("\r", "\n", "\x01")
    ):
        fail("INVALID_PROVIDER_CONTENT")

    granted = data.get("scope")

    if granted is not None:

        if (
            not isinstance(granted, str)
            or not config["scope"]
        ):
            fail("INVALID_PROVIDER_SCOPE")

        expected = set(config["scope"].split())

        actual = set(granted.split())

        if actual != expected:
            fail("INVALID_PROVIDER_SCOPE")

    return {
        "kind": "imap_tokens",
        "access_token": access,
        "refresh_token": new_refresh,
        "expires": int(time.time()) + min(expires, 86400),
        "mailbox": config["username"].casefold(),
        "host": config["host"],
        "endpoint": config["endpoint"],
        "client_id": config["client_id"],
    }


def get_tokens(connection, config):

    with transaction(
        connection["company_id"]
    ) as session:

        row = session.execute(
            text("""
                SELECT
                    id,
                    company_id,
                    provider,
                    account_label,
                    credential_envelope_ref

                FROM external_connections

                WHERE company_id=:company
                  AND id=:connection
                  AND provider='IMAP'
                  AND disconnected_at IS NULL

                FOR UPDATE
            """),
            {
                "company": connection["company_id"],
                "connection": connection["id"],
            },
        ).mappings().one_or_none()

        if row is None:
            fail("CONNECTION_UNAVAILABLE")

        row = dict(row)

        if row["account_label"].strip().casefold() != (
            config["username"].casefold()
        ):
            fail("MAILBOX_IDENTITY_MISMATCH")

        if row["credential_envelope_ref"]:

            tokens = open_envelope(row)

            if (
                tokens.get("kind") != "imap_tokens"
                or tokens.get("mailbox")
                != config["username"].casefold()
                or tokens.get("host") != config["host"]
                or tokens.get("endpoint") != config["endpoint"]
                or tokens.get("client_id") != config["client_id"]
            ):
                fail("INVALID_CREDENTIAL_BINDING")

            if tokens["expires"] > time.time() + 60:
                return tokens

            old_refresh = tokens["refresh_token"]

        else:

            old_refresh = config["refresh_token"]

        tokens = refresh(
            config,
            old_refresh,
        )

        session.execute(
            text("""
                UPDATE external_connections

                SET credential_envelope_ref=:envelope,
                    last_error_category=NULL

                WHERE company_id=:company
                  AND id=:connection
                  AND disconnected_at IS NULL
            """),
            {
                "company": row["company_id"],
                "connection": row["id"],
                "envelope": seal(row, tokens),
            },
        )

        return tokens


def build_imap(connection):

    config = configuration(connection)

    tokens = get_tokens(
        connection,
        config,
    )

    client = None

    try:

        client = imaplib.IMAP4_SSL(
            host=config["host"],
            port=993,
            ssl_context=ssl.create_default_context(),
            timeout=20,
        )

        credentials = (
            f'user={config["username"]}\x01'
            f'auth=Bearer {tokens["access_token"]}\x01\x01'
        ).encode("utf-8")

        client.authenticate(
            "XOAUTH2",
            lambda _: credentials,
        )

        provider = ManagedIMAPProvider(client)

        # A successful login alone is not release evidence.
        provider.verification_mode = "EXTERNAL_ACCESS_PENDING"

        return provider

    except (
        imaplib.IMAP4.error,
        OSError,
        ssl.SSLError,
    ):

        if client is not None:

            try:
                client.logout()

            except Exception:
                record_connector_cleanup_failure()

        fail("PROVIDER_AUTHORIZATION_REQUIRED")


def configured_mail_provider(connection):

    if is_paused(
        connection["company_id"],
        connection["id"],
    ):
        fail("CONNECTION_PAUSED")

    if connection["provider"] == "IMAP":
        return build_imap(connection)

    provider = authorized_provider(connection)

    if not getattr(
        provider,
        "mailbox_identity_verified",
        False,
    ):

        fail("MAILBOX_IDENTITY_MISMATCH")

    provider.verification_mode = "EXTERNAL_ACCESS_PENDING"

    return provider
