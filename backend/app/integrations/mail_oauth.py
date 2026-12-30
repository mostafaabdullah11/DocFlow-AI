
"""Tenant-bound, read-only Gmail and Microsoft OAuth integration."""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time

from contextlib import contextmanager
from urllib.parse import urlencode, urlsplit

import httpx

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import text

from app.db.session import get_session_factory

from app.integrations.email_providers import (
    GmailProvider,
    GraphProvider,
)

from app.repositories.processing_jobs_repository import tenant

from app.schemas.email_contracts import EmailProviderError


PREFIX = "docflow-mail-v1:"
MAX_JSON = 40 * 1024 * 1024

AUTH_FAILURE_CATEGORIES = frozenset({
    "TOKEN_EXCHANGE_FAILED",
    "PROVIDER_AUTHORIZATION_REQUIRED",
    "INVALID_PROVIDER_SCOPE",
    "MAILBOX_IDENTITY_MISMATCH",
    "INVALID_CREDENTIAL_BINDING",
})

PROVIDERS = {
    "GMAIL": (
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        GmailProvider.SCOPES,
    ),
    "MICROSOFT365": (
        "https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize",
        "https://login.microsoftonline.com/organizations/oauth2/v2.0/token",
        ("Mail.Read", "User.Read", "offline_access"),
    ),
}


def fail(category):

    raise EmailProviderError(category)


def config(provider):

    if provider not in PROVIDERS:

        fail("EXTERNAL_ACCESS_PENDING")

    prefix = f"DOCFLOW_{provider}_"

    client_id = os.getenv(
        prefix + "CLIENT_ID", ""
    ).strip()

    client_secret = os.getenv(
        prefix + "CLIENT_SECRET", ""
    )

    redirect = os.getenv(
        prefix + "REDIRECT_URI", ""
    ).strip()

    try:

        parts = urlsplit(redirect)

        local_dev = (
            os.getenv("APP_ENV", "").lower() == "development"
            and parts.scheme == "http"
            and parts.hostname == "localhost"
            and parts.port == 8080
            and parts.path == "/email"
        )

        valid = (
            (parts.scheme == "https" and bool(parts.hostname))
            or local_dev
        ) and (
            not parts.username
            and not parts.password
            and not parts.fragment
            and not parts.query
        )

    except ValueError:

        valid = False

    if not client_id or not client_secret or not valid:

        fail("EXTERNAL_ACCESS_PENDING")

    return client_id, client_secret, redirect


def cipher():

    try:

        return Fernet(
            os.environ[
                "DOCFLOW_CONNECTOR_ENCRYPTION_KEY"
            ].encode("ascii")
        )

    except (KeyError, ValueError, UnicodeError):

        fail("EXTERNAL_ACCESS_PENDING")


def binding(row):

    return [
        str(row["company_id"]),
        str(row["id"]),
        row["provider"],
    ]


def seal(row, data):

    raw = json.dumps(
        {
            "binding": binding(row),
            "data": data,
        },
        separators=(",", ":"),
    ).encode()

    return PREFIX + cipher().encrypt(raw).decode("ascii")


def open_envelope(row):

    value = row.get("credential_envelope_ref") or ""

    if not isinstance(value, str) or not value.startswith(PREFIX):

        fail("EXTERNAL_ACCESS_PENDING")

    try:

        result = json.loads(
            cipher().decrypt(
                value[len(PREFIX):].encode("ascii")
            )
        )

        if (
            result["binding"] != binding(row)
            or not isinstance(result["data"], dict)
        ):

            fail("INVALID_CREDENTIAL_BINDING")

        return result["data"]

    except (
        InvalidToken,
        ValueError,
        TypeError,
        KeyError,
        UnicodeError,
    ):

        fail("INVALID_CREDENTIAL_BINDING")


@contextmanager
def transaction(company):

    with get_session_factory().begin() as session:

        session.execute(
            text("SET LOCAL ROLE docflow_app")
        )

        tenant(session, company)

        yield session


def describe_mail_connection(row):

    item = dict(row)
    envelope = item.pop("credential_envelope_ref", None)
    item.pop("deleted_at", None)

    provider = item.get("provider")
    readiness = item.get("readiness") or "EXTERNAL_ACCESS_PENDING"
    last_err = item.get("last_error_category")

    if item.get("disconnected_at") is not None:
        status = "DISCONNECTED"
    elif provider in ("GMAIL", "MICROSOFT365"):
        if readiness in ("MOCK_VERIFIED", "SANDBOX_VERIFIED"):
            status = "CONNECTED"
        elif envelope:
            try:
                data = open_envelope({**item, "credential_envelope_ref": envelope})
                expected = str(item.get("account_label") or "").strip().casefold()
                verified = str(data.get("verified_mailbox") or "").strip().casefold()
                if (
                    data.get("kind") == "tokens"
                    and verified == expected
                    and readiness != "FAILED"
                ):
                    status = "CONNECTED"
                    if readiness == "EXTERNAL_ACCESS_PENDING":
                        item["readiness"] = "LIVE_VERIFIED"
                elif readiness == "FAILED" or last_err in AUTH_FAILURE_CATEGORIES:
                    status = "RECONNECT_REQUIRED"
                else:
                    status = "AWAITING_AUTHORIZATION"
            except EmailProviderError as exc:
                if (
                    exc.category == "INVALID_CREDENTIAL_BINDING"
                    or readiness == "FAILED"
                    or last_err in AUTH_FAILURE_CATEGORIES
                ):
                    status = "RECONNECT_REQUIRED"
                else:
                    status = "AWAITING_AUTHORIZATION"
        elif readiness == "FAILED" or last_err in AUTH_FAILURE_CATEGORIES:
            status = "RECONNECT_REQUIRED"
        else:
            status = "AWAITING_AUTHORIZATION"
    elif provider == "IMAP":
        if readiness in ("LIVE_VERIFIED", "MOCK_VERIFIED", "SANDBOX_VERIFIED"):
            status = "CONNECTED"
        elif readiness == "FAILED" or last_err in AUTH_FAILURE_CATEGORIES:
            status = "RECONNECT_REQUIRED"
        else:
            status = "AWAITING_AUTHORIZATION"
    else:
        status = (
            "CONNECTED"
            if readiness in ("LIVE_VERIFIED", "MOCK_VERIFIED", "SANDBOX_VERIFIED")
            else "AWAITING_AUTHORIZATION"
        )

    item["connection_status"] = status
    return item


def locked(session, company, connection, *, allow_disconnected=False):

    row = session.execute(
        text("""
            SELECT
                id,
                company_id,
                provider,
                account_label,
                consented_by,
                scopes,
                readiness,
                disconnected_at,
                credential_envelope_ref,
                connected_at,
                last_error_category

            FROM external_connections

            WHERE company_id=:company
              AND id=:connection
              AND provider IN ('GMAIL','MICROSOFT365')
              AND (
                  :allow_disconnected
                  OR disconnected_at IS NULL
              )
              AND COALESCE(
                  (to_jsonb(external_connections)->>'deleted_at') IS NULL,
                  TRUE
              )

            FOR UPDATE
        """),
        {
            "company": company,
            "connection": connection,
            "allow_disconnected": allow_disconnected,
        },
    ).mappings().one_or_none()

    if row is None:

        fail("CONNECTION_UNAVAILABLE")

    return dict(row)


def update(
    session,
    row,
    envelope,
    error=None,
    scopes=None,
    *,
    readiness="EXTERNAL_ACCESS_PENDING",
    clear_disconnected=False,
):

    session.execute(
        text("""
            UPDATE external_connections

            SET credential_envelope_ref=:envelope,

                readiness=:readiness,

                last_error_category=:error,

                disconnected_at=CASE
                    WHEN :clear_disconnected THEN NULL
                    ELSE disconnected_at
                END,

                scopes=COALESCE(
                    CAST(:scopes AS text[]),
                    scopes
                )

            WHERE company_id=:company
              AND id=:connection
              AND (
                  :clear_disconnected
                  OR disconnected_at IS NULL
              )
        """),
        {
            "company": row["company_id"],
            "connection": row["id"],
            "envelope": envelope,
            "readiness": readiness,
            "error": error,
            "clear_disconnected": clear_disconnected,
            "scopes": list(scopes) if scopes else None,
        },
    )


def pkce_challenge(verifier):

    return base64.urlsafe_b64encode(
        hashlib.sha256(
            verifier.encode("ascii")
        ).digest()
    ).rstrip(b"=").decode("ascii")


def start_consent(company, connection, actor, *, reconnect=False):

    with transaction(company) as session:

        row = locked(
            session,
            company,
            connection,
            allow_disconnected=reconnect,
        )

        provider = row["provider"]

        client_id, _, redirect = config(provider)

        authorize, _, scopes = PROVIDERS[provider]

        if row["credential_envelope_ref"] and not reconnect:

            try:
                existing = open_envelope(row)
            except EmailProviderError:
                existing = {}

            if (
                existing.get("kind") == "tokens"
                and row.get("readiness") != "FAILED"
            ):

                fail(
                    "DISCONNECT_BEFORE_REAUTHORIZING"
                )

        verifier = secrets.token_urlsafe(48)

        state = secrets.token_urlsafe(32)

        envelope = seal(
            row,
            {
                "kind": "pending",
                "actor": str(actor),
                "state": state,
                "verifier": verifier,
                "expires": int(time.time()) + 600,
                "redirect": redirect,
                "client_id": client_id,
                "account_label": row["account_label"],
            },
        )

        update(
            session,
            row,
            envelope,
            scopes=scopes,
            readiness="EXTERNAL_ACCESS_PENDING",
            clear_disconnected=reconnect,
        )

    params = {
        "client_id": client_id,
        "redirect_uri": redirect,
        "response_type": "code",
        "scope": " ".join(scopes),
        "state": state,
        "code_challenge": pkce_challenge(verifier),
        "code_challenge_method": "S256",
        "prompt": "consent",
        "login_hint": row["account_label"],
    }

    if provider == "GMAIL":

        params["access_type"] = "offline"

        params["include_granted_scopes"] = "false"

    return {
        "authorization_url": (
            authorize + "?" + urlencode(params)
        ),
        "expires_in": 600,
    }


def json_response(response):

    data = bytearray()

    for chunk in response.iter_bytes():

        if len(data) + len(chunk) > MAX_JSON:

            fail("CONTENT_TOO_LARGE")

        data.extend(chunk)

    try:

        result = json.loads(data)

    except (ValueError, UnicodeError):

        fail("INVALID_PROVIDER_CONTENT")

    if not isinstance(result, dict):

        fail("INVALID_PROVIDER_CONTENT")

    return result


def normalize_scope(provider, scope):

    value = scope.lower().strip()

    if provider == "MICROSOFT365":

        prefix = "https://graph.microsoft.com/"

        if value.startswith(prefix):

            value = value[len(prefix):]

    return value


def request_tokens(
    provider,
    fields,
    previous_refresh=None,
):

    client_id, client_secret, _ = config(provider)

    _, url, scopes = PROVIDERS[provider]

    try:

        with httpx.Client(
            timeout=15.0,
            follow_redirects=False,
            trust_env=False,
        ) as client:

            with client.stream(
                "POST",
                url,
                data={
                    **fields,
                    "client_id": client_id,
                    "client_secret": client_secret,
                },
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

                    fail("TOKEN_EXCHANGE_FAILED")

                data = json_response(response)

    except httpx.HTTPError:

        raise EmailProviderError(
            "TOKEN_PROVIDER_UNAVAILABLE",
            retryable=True,
        ) from None

    access = data.get("access_token")

    refresh = (
        data.get("refresh_token")
        or previous_refresh
    )

    if (
        not isinstance(access, str)
        or not access
        or not isinstance(refresh, str)
        or not refresh
    ):

        fail("TOKEN_EXCHANGE_FAILED")

    if data.get(
        "token_type", ""
    ).lower() != "bearer":

        fail("INVALID_PROVIDER_CONTENT")

    granted = data.get("scope")

    if granted is None:

        granted = " ".join(scopes)

    if not isinstance(granted, str):

        fail("INVALID_PROVIDER_SCOPE")

    actual = {
        normalize_scope(provider, item)
        for item in granted.split()
    }

    required = {
        normalize_scope(provider, item)
        for item in scopes
        if item != "offline_access"
    }

    allowed = {
        normalize_scope(provider, item)
        for item in scopes
    }

    if (
        not required <= actual
        or not actual <= allowed
    ):

        fail("INVALID_PROVIDER_SCOPE")

    try:

        expires_in = int(data["expires_in"])

        if expires_in < 1:

            raise ValueError

    except (ValueError, TypeError, KeyError):

        fail("INVALID_PROVIDER_CONTENT")

    return {
        "kind": "tokens",
        "access_token": access,
        "refresh_token": refresh,
        "expires": (
            int(time.time()) + min(expires_in, 86400)
        ),
        "scopes": list(scopes),
    }


def allowed_url(provider, url):

    try:

        parts = urlsplit(url)

    except ValueError:

        return False

    if (
        parts.scheme != "https"
        or parts.username
        or parts.password
        or parts.fragment
    ):

        return False

    if provider == "GMAIL":

        return (
            parts.netloc == "gmail.googleapis.com"

            and bool(
                re.fullmatch(
                    r"/gmail/v1/users/me/"
                    r"(?:profile|messages(?:/[A-Za-z0-9_-]+)?)",
                    parts.path,
                )
            )
        )

    if provider == "MICROSOFT365":

        return (
            parts.netloc == "graph.microsoft.com"

            and (
                parts.path == "/v1.0/me"

                or bool(
                    re.fullmatch(
                        r"/v1\.0/me/"
                        r"(?:mailFolders/inbox/messages"
                        r"|messages/[^/]+/attachments)",
                        parts.path,
                    )
                )
            )
        )

    return False


class ReadOnlyTransport:

    def __init__(self, provider, access_token):

        self.provider = provider

        self.access_token = access_token

    def get(self, url, *, params=None):

        if not allowed_url(self.provider, url):

            fail("INVALID_PROVIDER_URL")

        headers = {
            "Authorization": (
                "Bearer " + self.access_token
            ),
            "Accept": "application/json",
        }

        if self.provider == "MICROSOFT365":

            headers["Prefer"] = (
                'outlook.body-content-type="text"'
            )

        try:

            with httpx.Client(
                timeout=15.0,
                follow_redirects=False,
                trust_env=False,
            ) as client:

                with client.stream(
                    "GET",
                    url,
                    params=params,
                    headers=headers,
                ) as response:

                    if (
                        response.status_code == 429
                        or response.status_code >= 500
                    ):

                        raise EmailProviderError(
                            "PROVIDER_RETRY",
                            retryable=True,
                        )

                    if response.status_code in (401, 403):

                        fail(
                            "PROVIDER_AUTHORIZATION_REQUIRED"
                        )

                    if response.status_code == 410:

                        fail("CURSOR_EXPIRED")

                    if (
                        response.status_code == 400
                        and (
                            (params or {}).get("pageToken")
                            or "$skiptoken" in url.lower()
                            or "%24skiptoken" in url.lower()
                        )
                    ):

                        fail("CURSOR_EXPIRED")

                    if response.status_code != 200:

                        fail("PROVIDER_REQUEST_FAILED")

                    return json_response(response)

        except httpx.HTTPError:

            raise EmailProviderError(
                "PROVIDER_UNAVAILABLE",
                retryable=True,
            ) from None


def verify_mailbox(provider, access_token, expected):

    transport = ReadOnlyTransport(
        provider,
        access_token,
    )

    if provider == "GMAIL":

        profile = transport.get(
            "https://gmail.googleapis.com"
            "/gmail/v1/users/me/profile"
        )

        identity = profile.get("emailAddress")

    elif provider == "MICROSOFT365":

        profile = transport.get(
            "https://graph.microsoft.com/v1.0/me",
            params={
                "$select": (
                    "id,mail,userPrincipalName"
                ),
            },
        )

        identity = (
            profile.get("mail")
            or profile.get("userPrincipalName")
        )

    else:

        fail("EXTERNAL_ACCESS_PENDING")

    if (
        not isinstance(identity, str)
        or not identity.strip()
        or identity.strip().casefold()
        != expected.strip().casefold()
    ):

        fail("MAILBOX_IDENTITY_MISMATCH")

    return identity.strip().casefold()


def finish_consent(
    company,
    connection,
    actor,
    state,
    code,
):

    with transaction(company) as session:

        row = locked(
            session,
            company,
            connection,
        )

        pending = open_envelope(row)

        client_id, _, redirect = config(
            row["provider"]
        )

        if (
            pending.get("kind") != "pending"

            or pending.get("actor") != str(actor)

            or pending.get("expires", 0) <= time.time()

            or pending.get("redirect") != redirect

            or pending.get("client_id") != client_id

            or pending.get("account_label")
            != row["account_label"]

            or not hmac.compare_digest(
                str(pending.get("state", "")),
                state,
            )
        ):

            fail("INVALID_OAUTH_STATE")

        marker = seal(
            row,
            {
                "kind": "exchanging",
                "nonce": secrets.token_urlsafe(32),
            },
        )

        update(session, row, marker)

    try:

        tokens = request_tokens(
            row["provider"],
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect,
                "code_verifier": pending["verifier"],
            },
        )

        tokens["verified_mailbox"] = verify_mailbox(
            row["provider"],
            tokens["access_token"],
            row["account_label"],
        )

    except EmailProviderError as exc:

        with transaction(company) as session:

            active = locked(
                session,
                company,
                connection,
            )

            if active["credential_envelope_ref"] == marker:

                update(
                    session,
                    active,
                    None,
                    exc.category,
                    readiness=(
                        "EXTERNAL_ACCESS_PENDING"
                        if exc.retryable
                        else "FAILED"
                    ),
                )

        raise

    with transaction(company) as session:

        active = locked(
            session,
            company,
            connection,
        )

        if (
            active["credential_envelope_ref"] != marker
            or active["account_label"] != row["account_label"]
        ):

            fail("CONNECTION_CHANGED")

        update(
            session,
            active,
            seal(active, tokens),
            scopes=tokens["scopes"],
            readiness="LIVE_VERIFIED",
        )

    return {
        "connection_id": connection,
        "authorized": True,
        "mailbox_identity_verified": True,
        "readiness": "LIVE_VERIFIED",
        "connection_status": "CONNECTED",
    }


def reconcile_provider_error(company, connection_id, exc: EmailProviderError):

    if exc.retryable or exc.category not in AUTH_FAILURE_CATEGORIES:
        return

    with transaction(company) as session:
        session.execute(
            text("""
                UPDATE external_connections
                SET readiness='FAILED',
                    last_error_category=:error,
                    credential_envelope_ref=CASE
                        WHEN :clear_env THEN NULL
                        ELSE credential_envelope_ref
                    END
                WHERE company_id=:company
                  AND id=:connection
                  AND disconnected_at IS NULL
            """),
            {
                "company": company,
                "connection": connection_id,
                "error": exc.category,
                "clear_env": exc.category in {
                    "TOKEN_EXCHANGE_FAILED",
                    "PROVIDER_AUTHORIZATION_REQUIRED",
                    "INVALID_CREDENTIAL_BINDING",
                    "MAILBOX_IDENTITY_MISMATCH",
                },
            },
        )


def authorized_provider(connection):

    provider = connection["provider"]

    if provider not in PROVIDERS:

        fail("EXTERNAL_ACCESS_PENDING")

    try:
        with transaction(
            connection["company_id"]
        ) as session:

            active = locked(
                session,
                connection["company_id"],
                connection["id"],
            )

            if active["provider"] != provider:

                fail("INVALID_CREDENTIAL_BINDING")

            data = open_envelope(active)

            if data.get("kind") != "tokens":

                fail("EXTERNAL_ACCESS_PENDING")

            expected = active["account_label"].strip().casefold()

            if data["expires"] <= time.time() + 60:

                data = request_tokens(
                    provider,
                    {
                        "grant_type": "refresh_token",
                        "refresh_token": data["refresh_token"],
                    },
                    data["refresh_token"],
                )

                data["verified_mailbox"] = verify_mailbox(
                    provider,
                    data["access_token"],
                    expected,
                )

                update(
                    session,
                    active,
                    seal(active, data),
                    scopes=data["scopes"],
                    readiness="LIVE_VERIFIED",
                )

            elif data.get("verified_mailbox") != expected:

                data["verified_mailbox"] = verify_mailbox(
                    provider,
                    data["access_token"],
                    expected,
                )

                update(
                    session,
                    active,
                    seal(active, data),
                    scopes=PROVIDERS[provider][2],
                    readiness="LIVE_VERIFIED",
                )
    except EmailProviderError as exc:
        reconcile_provider_error(
            connection["company_id"],
            connection["id"],
            exc,
        )
        raise

    transport = ReadOnlyTransport(
        provider,
        data["access_token"],
    )

    if provider == "GMAIL":

        result = GmailProvider(transport)

    else:

        result = GraphProvider(transport)

    result.mailbox_identity_verified = True

    return result
