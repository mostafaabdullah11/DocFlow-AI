
"""Authorized read-only connector runtime."""

import imaplib
import json
import os
import re
import ssl
import time

from urllib.parse import urlsplit
from uuid import UUID

import httpx

from sqlalchemy import text

from app.db.session import get_session_factory
from app.integrations.email_providers import IMAPProvider
from app.integrations.eta_connector import EtaConnector, EtaError
from app.integrations.mail_oauth import authorized_provider
from app.repositories.processing_jobs_repository import tenant
from app.core.observability import record_connector_cleanup_failure
from app.schemas.email_contracts import EmailProviderError


MAX_RESPONSE_BYTES = 25 * 1024 * 1024

CONTROL_FOLDER = "__DOCFLOW_CONTROL__"


def deployment_prefix(provider, company, connection):
    return (
        f"DOCFLOW_{provider}_"
        f"{UUID(str(company)).hex.upper()}_"
        f"{UUID(str(connection)).hex.upper()}_"
    )


def deployment_reference(provider, company, connection):
    return (
        f"deployment:{provider.lower()}:"
        f"{UUID(str(company))}:"
        f"{UUID(str(connection))}"
    )


def is_paused(company, connection):

    with get_session_factory().begin() as session:

        tenant(session, company)

        return bool(
            session.execute(
                text("""
                    SELECT EXISTS (
                        SELECT 1
                        FROM sync_cursors

                        WHERE company_id=:company
                          AND connection_id=:connection
                          AND folder_key=:folder
                          AND cursor_value='PAUSED'
                    )
                """),
                {
                    "company": company,
                    "connection": connection,
                    "folder": CONTROL_FOLDER,
                },
            ).scalar_one()
        )


class ManagedIMAPProvider(IMAPProvider):

    def close(self):

        try:
            self.client.logout()

        except (
            imaplib.IMAP4.error,
            OSError,
        ):
            pass


def build_imap_provider(connection):

    prefix = deployment_prefix(
        "IMAP",
        connection["company_id"],
        connection["id"],
    )

    host = os.getenv(
        prefix + "HOST", ""
    ).strip().lower()

    username = os.getenv(
        prefix + "USERNAME", ""
    ).strip()

    access_token = os.getenv(
        prefix + "ACCESS_TOKEN", ""
    )

    approved_hosts = {
        value.strip().lower()

        for value in os.getenv(
            "DOCFLOW_APPROVED_IMAP_HOSTS", ""
        ).split(",")

        if value.strip()
    }

    if (
        not host
        or host not in approved_hosts
        or not username
        or not access_token
    ):
        raise EmailProviderError(
            "EXTERNAL_ACCESS_PENDING"
        )

    if (
        not re.fullmatch(
            r"[a-z0-9.-]{1,253}",
            host,
        )
        or any(
            char in username + access_token
            for char in ("\r", "\n", "\x01")
        )
    ):
        raise EmailProviderError(
            "INVALID_PROVIDER_CONFIGURATION"
        )

    if (
        username.casefold()
        != connection["account_label"].casefold()
    ):
        raise EmailProviderError(
            "MAILBOX_IDENTITY_MISMATCH"
        )

    client = None

    try:

        client = imaplib.IMAP4_SSL(
            host=host,
            port=993,
            ssl_context=ssl.create_default_context(),
            timeout=20,
        )

        credentials = (
            f"user={username}\x01"
            f"auth=Bearer {access_token}\x01\x01"
        ).encode("utf-8")

        client.authenticate(
            "XOAUTH2",
            lambda _: credentials,
        )

        provider = ManagedIMAPProvider(client)

        provider.verification_mode = "LIVE_VERIFIED"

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

        raise EmailProviderError(
            "PROVIDER_AUTHORIZATION_REQUIRED"
        ) from None


def build_mail_provider(connection):

    if is_paused(
        connection["company_id"],
        connection["id"],
    ):
        raise EmailProviderError(
            "CONNECTION_PAUSED"
        )

    if connection["provider"] == "IMAP":

        return build_imap_provider(connection)

    provider = authorized_provider(connection)

    # Existing OAuth consent is sufficient for authorized
    # reads, but must not be mistaken for independently
    # verified mailbox identity.

    provider.verification_mode = (
        "EXTERNAL_ACCESS_PENDING"
    )

    return provider


def read_json(response):

    raw = bytearray()

    for chunk in response.iter_bytes():

        raw.extend(chunk)

        if len(raw) > MAX_RESPONSE_BYTES:

            raise EtaError(
                "PROVIDER_RESPONSE_TOO_LARGE"
            )

    try:

        data = json.loads(raw)

    except (ValueError, UnicodeError):

        raise EtaError(
            "INVALID_PROVIDER_DATA"
        ) from None

    if not isinstance(data, dict):

        raise EtaError(
            "INVALID_PROVIDER_DATA"
        )

    return data


class EtaReadTransport:

    def __init__(
        self,
        client_id,
        client_secret,
        *,
        sandbox,
    ):

        self.client_id = client_id
        self.client_secret = client_secret

        self.sandbox = sandbox

        self.api_host = (
            "api.preprod.invoicing.eta.gov.eg"
            if sandbox
            else "api.invoicing.eta.gov.eg"
        )

        self.identity_url = (
            "https://id.preprod.eta.gov.eg/connect/token"
            if sandbox
            else "https://id.eta.gov.eg/connect/token"
        )

        self._access_token = None
        self._expires_at = 0.0
        self._last_request = 0.0

    def token(self):

        if (
            self._access_token
            and time.monotonic() < self._expires_at
        ):
            return self._access_token

        try:

            with httpx.Client(
                timeout=20,
                follow_redirects=False,
                trust_env=False,
            ) as client:

                with client.stream(
                    "POST",
                    self.identity_url,
                    auth=(
                        self.client_id,
                        self.client_secret,
                    ),
                    data={
                        "grant_type": "client_credentials",
                    },
                ) as response:

                    if response.status_code != 200:

                        raise EtaError(
                            "ETA_AUTHENTICATION_FAILED"
                        )

                    data = read_json(response)

            token = data.get("access_token")

            expiry = int(
                data.get("expires_in", 0)
            )

            if (
                not isinstance(token, str)
                or not token
                or expiry < 1
                or data.get(
                    "token_type", ""
                ).lower() != "bearer"
            ):
                raise EtaError(
                    "INVALID_PROVIDER_DATA"
                )

            self._access_token = token

            self._expires_at = (
                time.monotonic()
                + max(0, min(expiry, 3600) - 60)
            )

            return token

        except (
            httpx.HTTPError,
            ValueError,
            TypeError,
        ):

            raise EtaError(
                "ETA_AUTHENTICATION_FAILED"
            ) from None

    def allowed(self, url):

        parts = urlsplit(url)

        if (
            parts.scheme != "https"
            or parts.netloc != self.api_host
            or parts.username
            or parts.password
            or parts.fragment
        ):
            return False

        return bool(
            re.fullmatch(
                r"/api/v1\.0/documents/"
                r"(?:search|[A-Za-z0-9-]{1,128}/"
                r"(?:raw|details))",
                parts.path,
            )
        )

    def get(self, url, *, params=None):

        if not self.allowed(url):

            raise EtaError(
                "FORBIDDEN_PROVIDER_OPERATION"
            )

        for attempt in range(3):

            wait = (
                2.0
                - (
                    time.monotonic()
                    - self._last_request
                )
            )

            if wait > 0:
                time.sleep(wait)

            self._last_request = time.monotonic()

            try:

                with httpx.Client(
                    timeout=25,
                    follow_redirects=False,
                    trust_env=False,
                ) as client:

                    with client.stream(
                        "GET",
                        url,
                        params=params,
                        headers={
                            "Authorization": (
                                "Bearer " + self.token()
                            ),
                            "Accept": "application/json",
                        },
                    ) as response:

                        if response.status_code == 200:

                            return read_json(response)

                        if (
                            response.status_code == 401
                            and attempt == 0
                        ):

                            self._access_token = None

                            continue

                        if (
                            response.status_code == 429
                            or response.status_code >= 500
                        ):

                            try:
                                delay = int(
                                    response.headers.get(
                                        "Retry-After",
                                        "0",
                                    )
                                )

                            except ValueError:
                                delay = 0

                            if attempt < 2:

                                time.sleep(
                                    min(
                                        30,
                                        max(
                                            2 ** attempt,
                                            delay,
                                        ),
                                    )
                                )

                                continue

                        raise EtaError(
                            "ETA_PROVIDER_FAILED"
                        )

            except httpx.HTTPError:

                if attempt < 2:

                    time.sleep(2 ** attempt)

                    continue

                raise EtaError(
                    "ETA_PROVIDER_UNAVAILABLE"
                ) from None

        raise EtaError(
            "ETA_PROVIDER_UNAVAILABLE"
        )


class TenantEtaConnector(EtaConnector):

    def __init__(
        self,
        transport,
        *,
        sandbox,
        tax_id,
    ):

        super().__init__(
            transport,
            sandbox=sandbox,
        )

        self.tax_id = tax_id

    def search(
        self,
        start,
        end,
        direction,
        max_pages=5,
    ):

        records, more = super().search(
            start,
            end,
            direction,
            max_pages,
        )

        for record in records:

            identity = (
                record.issuer_tax_id
                if direction == "Sent"
                else record.receiver_tax_id
            )

            if identity != self.tax_id:

                raise EtaError(
                    "ETA_TAX_IDENTITY_MISMATCH"
                )

        return records, more


def build_eta_connector(connection):

    company = connection["company_id"]

    connection_id = connection["id"]

    expected = deployment_reference(
        "ETA",
        company,
        connection_id,
    )

    if (
        connection.get("credential_envelope_ref")
        != expected
    ):
        raise EtaError(
            "EXTERNAL_ACCESS_PENDING"
        )

    prefix = deployment_prefix(
        "ETA",
        company,
        connection_id,
    )

    client_id = os.getenv(
        prefix + "CLIENT_ID", ""
    ).strip()

    client_secret = os.getenv(
        prefix + "CLIENT_SECRET", ""
    )

    tax_id = os.getenv(
        prefix + "TAX_ID", ""
    ).strip()

    environment = os.getenv(
        prefix + "ENVIRONMENT",
        "sandbox",
    ).lower()

    if (
        not client_id
        or not client_secret
        or not re.fullmatch(
            r"\d{9}",
            tax_id,
        )
        or environment not in {
            "sandbox",
            "production",
        }
    ):
        raise EtaError(
            "EXTERNAL_ACCESS_PENDING"
        )

    sandbox = environment == "sandbox"

    return TenantEtaConnector(
        EtaReadTransport(
            client_id,
            client_secret,
            sandbox=sandbox,
        ),
        sandbox=sandbox,
        tax_id=tax_id,
    )
