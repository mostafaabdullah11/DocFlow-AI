
"""Offline regression tests: audit, tenant cache, email and extraction."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import httpx
import pytest

from app.core import release_support as rs
from app.integrations import imap_runtime as imap
from app.repositories.email_connections_repository import EmailConnectionsRepository
from app.repositories.extraction_v2_repository import persist_extraction_v2
from app.schemas.email_contracts import EmailProviderError
from app.schemas.extraction_v2 import ExtractionV2Metadata


# ============================================================
# 1. ANALYTICS CACHE
# ============================================================

@pytest.mark.parametrize(
    "ttl,capacity",
    [(0, 2), (61, 2), (5, 0)],
)
def test_cache_rejects_invalid_configuration(
    ttl,
    capacity,
):
    with pytest.raises(ValueError):
        rs.AnalyticsCache(ttl, capacity)


def test_cache_isolation_expiry_and_eviction(
    monkeypatch,
):
    clock = Mock(return_value=100)

    monkeypatch.setattr(
        rs,
        "monotonic",
        clock,
    )

    cache = rs.AnalyticsCache(10, 2)

    first, second, third = uuid4(), uuid4(), uuid4()

    original = {"amounts": [10]}

    cache.put(first, original)

    original["amounts"].append(20)

    result = cache.get(first)

    assert result == {"amounts": [10]}

    result["amounts"].append(30)

    assert cache.get(first) == {"amounts": [10]}

    assert cache.get(second) is None

    clock.return_value = 101

    cache.put(second, {"total": 2})

    clock.return_value = 102

    cache.put(third, {"total": 3})

    assert cache.get(first) is None

    assert cache.get(second) == {"total": 2}

    cache.invalidate(third)

    assert cache.get(third) is None

    clock.return_value = 111

    assert cache.get(second) is None

    cache.put(first, {})

    clock.return_value = 122

    cache.put(second, {})

    assert str(first) not in cache.entries


# ============================================================
# 2. AUDIT LOGGING
# ============================================================

def test_audit_records_safe_context_and_resets():

    session = MagicMock()

    session.execute.return_value.scalar_one_or_none.return_value = (
        "OWNER"
    )

    company, actor = uuid4(), uuid4()

    request = SimpleNamespace(
        client=SimpleNamespace(
            host="127.0.0.1",
        ),
        state=SimpleNamespace(
            request_id="request-1",
        ),
        headers={
            "user-agent": "a" * 300,
            "x-forwarded-for": "1.2.3.4",
        },
    )

    with rs.bind_request(request):

        rs.record_audit(
            session,
            company,
            actor,
            "user.update",
            "user",
            actor,
            {
                "changed_fields": ["role"],
                "password": "secret",
            },
        )

    lookup, insert = session.execute.call_args_list

    assert lookup.args[1] == {
        "company": company,
        "actor": actor,
    }

    data = insert.args[1]

    assert data["company"] == company

    assert data["request_id"] == "request-1"

    assert data["ip"] == "127.0.0.1"

    assert data["agent"] == "a" * 256

    assert json.loads(data["details"]) == {
        "changed_fields": ["role"],
    }

    assert rs.request_metadata.get() is None


def test_audit_context_resets_on_exception():

    request = SimpleNamespace(
        client=None,
        state=SimpleNamespace(),
        headers={},
    )

    with pytest.raises(
        RuntimeError,
        match="rollback",
    ):

        with rs.bind_request(request):

            assert rs.request_metadata.get()["ip"] is None

            raise RuntimeError("rollback")

    assert rs.request_metadata.get() is None


def test_invalid_audit_outcome_and_missing_actor():

    session = MagicMock()

    with pytest.raises(ValueError):

        rs.record_audit(
            session,
            uuid4(),
            uuid4(),
            "update",
            "user",
            outcome="UNKNOWN",
        )

    session.execute.assert_not_called()

    session.execute.return_value.scalar_one_or_none.return_value = None

    with pytest.raises(
        RuntimeError,
        match="actor not found",
    ):

        rs.record_audit(
            session,
            uuid4(),
            uuid4(),
            "update",
            "user",
        )

    assert session.execute.call_count == 1


# ============================================================
# 3. NOTIFICATIONS
# ============================================================

@pytest.mark.parametrize(
    "code,event",
    [
        ("N9", "password_changed"),
        ("N10", "role_changed"),
    ],
)
def test_notifications_are_tenant_scoped(
    code,
    event,
):

    session = MagicMock()

    company, user = uuid4(), uuid4()

    rs.notify_user(
        session,
        company,
        user,
        code,
        event,
    )

    sql, data = session.execute.call_args.args

    assert "u.company_id=:company" in str(sql)

    assert "u.is_active" in str(sql)

    assert data["company"] == company

    assert data["user"] == user

    assert data["code"] == code

    assert data["title"] == rs.SECURITY_MESSAGES[event][0]

    with pytest.raises(ValueError):

        rs.notify_user(
            session,
            company,
            user,
            "N1",
            event,
        )

    assert session.execute.call_count == 1


# ============================================================
# 4. USER MANAGEMENT AUDIT
# ============================================================

@pytest.mark.parametrize(
    "same,before,updates,reason,action,code",
    [
        (
            True,
            {},
            {"password_hash": "hash"},
            None,
            "auth.password_changed",
            "N9",
        ),
        (
            False,
            {},
            {"password_hash": "hash"},
            None,
            "user.password_reset",
            "N9",
        ),
        (
            False,
            {"role": "EMPLOYEE"},
            {"role": "MANAGER"},
            None,
            "user.role_changed",
            "N10",
        ),
        (
            False,
            {"approval_limit": 1},
            {"approval_limit": 2},
            None,
            "user.role_changed",
            "N10",
        ),
        (
            False,
            {"is_active": False},
            {"is_active": True},
            None,
            "user.reactivated",
            "N10",
        ),
        (
            False,
            {"is_active": True},
            {"is_active": False},
            None,
            "user.deactivated",
            None,
        ),
        (
            False,
            {},
            {},
            "admin_revoked",
            "session.revoke",
            None,
        ),
        (
            True,
            {},
            {"phone": "123"},
            None,
            "user.update",
            None,
        ),
    ],
)
def test_user_update_audit(
    monkeypatch,
    same,
    before,
    updates,
    reason,
    action,
    code,
):

    audit, notify = Mock(), Mock()

    monkeypatch.setattr(
        rs,
        "record_audit",
        audit,
    )

    monkeypatch.setattr(
        rs,
        "notify_user",
        notify,
    )

    session = MagicMock()

    company, actor = uuid4(), uuid4()

    target = actor if same else uuid4()

    rs.record_user_update(
        session,
        company,
        actor,
        target,
        before,
        updates,
        reason,
    )

    audit.assert_called_once()

    data = audit.call_args.kwargs

    assert data["action"] == action

    assert data["entity_id"] == target

    assert "hash" not in str(data["details"])

    if code:

        assert notify.call_args.args[:4] == (
            session,
            company,
            target,
            code,
        )

    else:

        notify.assert_not_called()


# ============================================================
# 5. WORKER COMPANY DISCOVERY
# ============================================================

def test_worker_discovery_and_failure(
    monkeypatch,
):

    company = uuid4()

    engine = MagicMock()

    connection = (
        engine.begin.return_value
        .__enter__.return_value
    )

    connection.execute.return_value.scalars.return_value.all.return_value = [
        company,
    ]

    monkeypatch.setattr(
        rs,
        "get_engine",
        lambda: engine,
    )

    assert rs.list_worker_companies(
        [company, company],
    ) == [company]

    engine.begin.assert_not_called()

    assert rs.list_worker_companies() == [
        company,
    ]

    assert str(
        connection.execute.call_args_list[0].args[0]
    ) == "SET LOCAL ROLE docflow_worker"

    assert "docflow_worker_companies()" in str(
        connection.execute.call_args_list[1].args[0]
    )

    engine.begin.side_effect = RuntimeError(
        "offline",
    )

    assert rs.worker_companies_for_cycle() == []


# ============================================================
# 6. API DOCUMENTATION
# ============================================================

def test_api_reference_includes_contract(
    tmp_path,
):

    target = tmp_path / "docs" / "api.md"

    rs.write_api_reference(
        {
            "paths": {
                "/items": {
                    "get": {
                        "summary": "List items",
                        "description": "Tenant items",
                        "parameters": [
                            {
                                "name": "limit",
                                "in": "query",
                                "required": False,
                            },
                        ],
                        "responses": {
                            "200": {
                                "description": "OK",
                            },
                        },
                    },
                    "post": {
                        "requestBody": {
                            "required": True,
                        },
                        "responses": {},
                    },
                    "parameters": [],
                },
            },
        },
        target,
    )

    text = target.read_text(
        encoding="utf-8",
    )

    for fragment in (
        "GET /items",
        "POST /items",
        "Tenant items",
        "limit: query",
        "Status: 200",
        '"required": true',
    ):

        assert fragment in text


# ============================================================
# 7. EMAIL CONNECTION REPOSITORY
# ============================================================

@pytest.fixture
def email_repo():

    factory = MagicMock()

    session = (
        factory.begin.return_value
        .__enter__.return_value
    )

    return (
        EmailConnectionsRepository(factory),
        session,
    )


@pytest.mark.parametrize(
    "operation",
    [
        "connect",
        "get",
        "disconnect",
        "list",
        "inbox",
        "attachments",
    ],
)
def test_email_repository_queries(
    email_repo,
    operation,
):

    repo, session = email_repo

    company, actor, connection, message = [
        uuid4()
        for _ in range(4)
    ]

    row = {
        "id": connection,
    }
    if operation in ("connect", "list"):
        row.update(provider="IMAP", readiness="EXTERNAL_ACCESS_PENDING", disconnected_at=None)

    result = session.execute.return_value

    result.mappings.return_value.one_or_none.return_value = row
    if operation == "connect":
        result.mappings.return_value.one_or_none.side_effect = [None, row]

    result.mappings.return_value.all.return_value = [
        row,
    ]

    result.scalar_one_or_none.return_value = connection

    arguments = {
        "connect": (
            company,
            actor,
            "IMAP",
            "test@example.com",
            ["read"],
        ),
        "get": (
            company,
            connection,
        ),
        "disconnect": (
            company,
            connection,
        ),
        "list": (
            company,
        ),
        "inbox": (
            company,
            connection,
        ),
        "attachments": (
            company,
            connection,
            message,
        ),
    }

    kwargs = (
        {"limit": 10, "offset": 0}
        if operation == "inbox"
        else {}
    )

    actual = getattr(
        repo,
        operation,
    )(
        *arguments[operation],
        **kwargs,
    )

    expected = (
        None
        if operation == "disconnect"
        else (
            row
            if operation in ("connect", "get")
            else [row]
        )
    )

    if operation == "connect":
        expected = {**row, "connection_status": "AWAITING_AUTHORIZATION"}
    if operation == "list":
        expected = [{**row, "connection_status": "AWAITING_AUTHORIZATION"}]
    assert actual == expected

    calls = session.execute.call_args_list

    assert str(calls[0].args[0]) == "SET LOCAL ROLE docflow_app"
    assert "app.company_id" in str(
        calls[1].args[0]
    )

    assert calls[1].args[1]["company"] == str(
        company
    )

    for call in calls[2:]:

        assert call.args[1]["company"] == company

        assert ":company" in str(
            call.args[0]
        )

    if operation == "disconnect":

        assert "lease_owner=NULL" in str(
            calls[-1].args[0]
        )


@pytest.mark.parametrize(
    "operation,category",
    [
        (
            "connect",
            "CONNECTION_EXISTS",
        ),
        (
            "get",
            "CONNECTION_UNAVAILABLE",
        ),
        (
            "disconnect",
            "CONNECTION_UNAVAILABLE",
        ),
    ],
)
def test_email_repository_rejects_missing_row(
    email_repo,
    operation,
    category,
):

    repo, session = email_repo

    company, connection = uuid4(), uuid4()

    session.execute.return_value.mappings.return_value.one_or_none.return_value = None

    session.execute.return_value.scalar_one_or_none.return_value = None

    args = (
        (
            company,
            uuid4(),
            "IMAP",
            "test@example.com",
            [],
        )
        if operation == "connect"
        else (
            company,
            connection,
        )
    )

    with pytest.raises(
        EmailProviderError,
        match=category,
    ):

        getattr(
            repo,
            operation,
        )(*args)

    assert session.execute.call_count == (4 if operation == "connect" else 3)


# ============================================================
# 8. EXTRACTION V2 PERSISTENCE
# ============================================================

@pytest.mark.parametrize(
    "kind",
    ["INVOICE", "PO"],
)
def test_extraction_persistence(kind):

    session = MagicMock()

    company = uuid4()

    document = uuid4()

    line_id = uuid4()

    box = {
        "page": 1,
        "bbox": [0.1, 0.1, 0.3, 0.3],
        "text": "100",
    }

    tiny = {
        "page": 1,
        "bbox": [
            0.1,
            0.1,
            0.100001,
            0.3,
        ],
    }

    metadata = ExtractionV2Metadata(
        language="en",
        fields={
            "po_reference": {
                "value": "PO-42",
                "evidence": [
                    box,
                    tiny,
                ],
            },
        },
        line_evidence=[
            {
                "line_no": 1,
                "evidence": [
                    box,
                    tiny,
                ],
            },
        ],
    )

    result = persist_extraction_v2(
        session,
        company,
        document,
        kind,
        metadata,
        1,
        line_item_ids={
            1: line_id,
        },
    )

    assert result == {
        "saved": 2,
        "skipped": 2,
    }

    calls = session.execute.call_args_list

    assert all(
        c.args[1]["company"] == company
        for c in calls
    )

    assert len(calls) == (
        4
        if kind == "INVOICE"
        else 3
    )

    assert calls[-1].args[1]["line_item_id"] == line_id

    assert calls[-1].args[1]["target"] == "LINE_ITEM"

    if kind == "INVOICE":

        assert calls[1].args[1]["po_reference"] == "PO-42"


@pytest.mark.parametrize(
    "kind,run",
    [
        ("INVOICE", 0),
        ("OTHER", 1),
    ],
)
def test_extraction_rejects_invalid_input(
    kind,
    run,
):

    session = MagicMock()

    with pytest.raises(ValueError):

        persist_extraction_v2(
            session,
            uuid4(),
            uuid4(),
            kind,
            ExtractionV2Metadata(),
            run,
        )

    session.execute.assert_not_called()


# ============================================================
# 9. IMAP CONFIGURATION
# ============================================================

@pytest.fixture
def imap_config(monkeypatch):

    connection = {
        "id": uuid4(),
        "company_id": uuid4(),
        "account_label": "mail@example.com",
        "provider": "IMAP",
    }

    prefix = imap.deployment_prefix(
        "IMAP",
        connection["company_id"],
        connection["id"],
    )

    settings = {
        "HOST": "imap.example.com",
        "USERNAME": "mail@example.com",
        "TOKEN_URL": "https://auth.example.com/token",
        "CLIENT_ID": "test-client",
        "CLIENT_SECRET": "test-secret",
        "REFRESH_TOKEN": "test-refresh",
        "SCOPE": "mail.read",
    }

    for key, value in settings.items():

        monkeypatch.setenv(
            prefix + key,
            value,
        )

    monkeypatch.setenv(
        "DOCFLOW_APPROVED_IMAP_HOSTS",
        settings["HOST"],
    )

    monkeypatch.setenv(
        "DOCFLOW_APPROVED_IMAP_TOKEN_ENDPOINTS",
        settings["TOKEN_URL"],
    )

    return connection, prefix


def test_imap_configuration(
    imap_config,
):

    connection, _ = imap_config

    assert (
        imap.configuration(connection)["username"]
        == "mail@example.com"
    )


@pytest.mark.parametrize(
    "key,value,category",
    [
        (
            "HOST",
            "unapproved.example.com",
            "EXTERNAL_ACCESS_PENDING",
        ),
        (
            "TOKEN_URL",
            "http://auth.example.com/token",
            "EXTERNAL_ACCESS_PENDING",
        ),
        (
            "CLIENT_SECRET",
            "",
            "EXTERNAL_ACCESS_PENDING",
        ),
        (
            "USERNAME",
            "other@example.com",
            "MAILBOX_IDENTITY_MISMATCH",
        ),
    ],
)
def test_imap_rejects_invalid_configuration(
    monkeypatch,
    imap_config,
    key,
    value,
    category,
):

    connection, prefix = imap_config

    monkeypatch.setenv(
        prefix + key,
        value,
    )

    with pytest.raises(
        EmailProviderError,
        match=category,
    ):

        imap.configuration(connection)


# ============================================================
# 10. IMAP TOKEN REFRESH
# ============================================================

@pytest.mark.parametrize(
    "status,overrides,category",
    [
        (
            200,
            {},
            None,
        ),
        (
            429,
            {},
            "TOKEN_PROVIDER_UNAVAILABLE",
        ),
        (
            503,
            {},
            "TOKEN_PROVIDER_UNAVAILABLE",
        ),
        (
            401,
            {},
            "PROVIDER_AUTHORIZATION_REQUIRED",
        ),
        (
            200,
            {"expires_in": 0},
            "INVALID_PROVIDER_CONTENT",
        ),
        (
            200,
            {"expires_in": "bad"},
            "INVALID_PROVIDER_CONTENT",
        ),
        (
            200,
            {"access_token": ""},
            "INVALID_PROVIDER_CONTENT",
        ),
        (
            200,
            {"access_token": "bad\nvalue"},
            "INVALID_PROVIDER_CONTENT",
        ),
        (
            200,
            {"scope": "mail.write"},
            "INVALID_PROVIDER_SCOPE",
        ),
        (
            200,
            {"scope": 123},
            "INVALID_PROVIDER_SCOPE",
        ),
    ],
)
def test_imap_refresh(
    monkeypatch,
    imap_config,
    status,
    overrides,
    category,
):

    config = imap.configuration(
        imap_config[0]
    )

    payload = {
        "access_token": "test-access",
        "expires_in": 999999,
        "token_type": "Bearer",
        "scope": "mail.read",
        **overrides,
    }

    client = MagicMock()

    response = (
        client.return_value
        .__enter__.return_value
        .stream.return_value
        .__enter__.return_value
    )

    response.status_code = status

    monkeypatch.setattr(
        imap.httpx,
        "Client",
        client,
    )

    monkeypatch.setattr(
        imap,
        "json_response",
        lambda _: payload,
    )

    monkeypatch.setattr(
        imap.time,
        "time",
        lambda: 1000,
    )

    if category:

        with pytest.raises(
            EmailProviderError,
            match=category,
        ):

            imap.refresh(
                config,
                "old-refresh",
            )

    else:

        token = imap.refresh(
            config,
            "old-refresh",
        )

        assert token["expires"] == 87400

        assert token["refresh_token"] == "old-refresh"

        assert token["mailbox"] == config["username"]

    assert client.call_args.kwargs[
        "follow_redirects"
    ] is False

    assert client.call_args.kwargs[
        "trust_env"
    ] is False


def test_imap_refresh_network_error(
    monkeypatch,
    imap_config,
):

    config = imap.configuration(
        imap_config[0]
    )

    monkeypatch.setattr(
        imap.httpx,
        "Client",
        Mock(
            side_effect=httpx.ConnectError(
                "offline"
            )
        ),
    )

    with pytest.raises(
        EmailProviderError,
    ) as error:

        imap.refresh(
            config,
            "old-refresh",
        )

    assert error.value.retryable is True

    with pytest.raises(
        EmailProviderError,
        match="EXTERNAL_ACCESS_PENDING",
    ):

        imap.refresh(
            config,
            "",
        )


# ============================================================
# 11. IMAP TOKEN LIFECYCLE
# ============================================================

@pytest.mark.parametrize(
    "state,category",
    [
        (
            "missing",
            "CONNECTION_UNAVAILABLE",
        ),
        (
            "wrong_mailbox",
            "MAILBOX_IDENTITY_MISMATCH",
        ),
        (
            "wrong_binding",
            "INVALID_CREDENTIAL_BINDING",
        ),
        (
            "cached",
            None,
        ),
        (
            "expired",
            None,
        ),
        (
            "new",
            None,
        ),
    ],
)
def test_imap_token_lifecycle(
    monkeypatch,
    imap_config,
    state,
    category,
):

    connection, _ = imap_config

    config = imap.configuration(
        connection
    )

    row = {
        **connection,
        "credential_envelope_ref": "sealed",
    }

    tokens = {
        "kind": "imap_tokens",
        "mailbox": config["username"],
        "host": config["host"],
        "endpoint": config["endpoint"],
        "client_id": config["client_id"],
        "expires": 2000,
        "refresh_token": "previous-refresh",
    }

    if state == "missing":

        row = None

    elif state == "wrong_mailbox":

        row["account_label"] = "other@example.com"

    elif state == "wrong_binding":

        tokens["host"] = "other.example.com"

    elif state == "expired":

        tokens["expires"] = 1000

    elif state == "new":

        row["credential_envelope_ref"] = None

    transaction = MagicMock()

    session = (
        transaction.return_value
        .__enter__.return_value
    )

    session.execute.return_value.mappings.return_value.one_or_none.return_value = row

    monkeypatch.setattr(
        imap,
        "transaction",
        transaction,
    )

    monkeypatch.setattr(
        imap,
        "open_envelope",
        Mock(return_value=tokens),
    )

    refreshed = {
        "access_token": "new-access",
    }

    refresh = Mock(
        return_value=refreshed,
    )

    monkeypatch.setattr(
        imap,
        "refresh",
        refresh,
    )

    monkeypatch.setattr(
        imap,
        "seal",
        Mock(
            return_value="new-envelope",
        ),
    )

    monkeypatch.setattr(
        imap.time,
        "time",
        lambda: 1000,
    )

    if category:

        with pytest.raises(
            EmailProviderError,
            match=category,
        ):

            imap.get_tokens(
                connection,
                config,
            )

        refresh.assert_not_called()

    elif state == "cached":

        assert imap.get_tokens(
            connection,
            config,
        ) == tokens

        refresh.assert_not_called()

    else:

        assert imap.get_tokens(
            connection,
            config,
        ) == refreshed

        refresh.assert_called_once_with(
            config,
            (
                "previous-refresh"
                if state == "expired"
                else config["refresh_token"]
            ),
        )

        assert session.execute.call_args.args[1][
            "envelope"
        ] == "new-envelope"

    transaction.assert_called_once_with(
        connection["company_id"]
    )

    first = session.execute.call_args_list[0]

    assert "FOR UPDATE" in str(
        first.args[0]
    )

    assert first.args[1]["company"] == connection["company_id"]

    assert first.args[1]["connection"] == connection["id"]


# ============================================================
# 12. IMAP AUTHENTICATION
# ============================================================

def test_imap_build_provider(
    monkeypatch,
    imap_config,
):

    connection, _ = imap_config

    monkeypatch.setattr(
        imap,
        "get_tokens",
        Mock(
            return_value={
                "access_token": "test-access",
            }
        ),
    )

    constructor = Mock()

    monkeypatch.setattr(
        imap.imaplib,
        "IMAP4_SSL",
        constructor,
    )

    provider = imap.build_imap(
        connection
    )

    assert provider.verification_mode == (
        "EXTERNAL_ACCESS_PENDING"
    )

    assert constructor.call_args.kwargs[
        "port"
    ] == 993

    mechanism, callback = (
        constructor.return_value
        .authenticate.call_args.args
    )

    assert mechanism == "XOAUTH2"

    assert callback(None) == (
        b"user=mail@example.com"
        b"\x01auth=Bearer test-access"
        b"\x01\x01"
    )


@pytest.mark.parametrize(
    "logout_fails",
    [False, True],
)
def test_imap_failed_login_closes_connection(
    monkeypatch,
    imap_config,
    logout_fails,
):

    monkeypatch.setattr(
        imap,
        "get_tokens",
        Mock(
            return_value={
                "access_token": "test-access",
            },
        ),
    )

    client = Mock()

    client.authenticate.side_effect = (
        imap.imaplib.IMAP4.error(
            "denied",
        )
    )

    if logout_fails:

        client.logout.side_effect = OSError(
            "closed",
        )

    monkeypatch.setattr(
        imap.imaplib,
        "IMAP4_SSL",
        Mock(return_value=client),
    )

    with pytest.raises(
        EmailProviderError,
        match="PROVIDER_AUTHORIZATION_REQUIRED",
    ):

        imap.build_imap(
            imap_config[0]
        )

    client.logout.assert_called_once()


# ============================================================
# 13. EMAIL PROVIDER SELECTION
# ============================================================

@pytest.mark.parametrize(
    "paused,kind,verified,category",
    [
        (
            True,
            "IMAP",
            False,
            "CONNECTION_PAUSED",
        ),
        (
            False,
            "IMAP",
            False,
            None,
        ),
        (
            False,
            "GMAIL",
            False,
            "MAILBOX_IDENTITY_MISMATCH",
        ),
        (
            False,
            "GMAIL",
            True,
            None,
        ),
    ],
)
def test_provider_selection(
    monkeypatch,
    imap_config,
    paused,
    kind,
    verified,
    category,
):

    connection = {
        **imap_config[0],
        "provider": kind,
    }

    provider = SimpleNamespace(
        mailbox_identity_verified=verified,
    )

    monkeypatch.setattr(
        imap,
        "is_paused",
        Mock(return_value=paused),
    )

    monkeypatch.setattr(
        imap,
        "build_imap",
        Mock(return_value=provider),
    )

    monkeypatch.setattr(
        imap,
        "authorized_provider",
        Mock(return_value=provider),
    )

    if category:

        with pytest.raises(
            EmailProviderError,
            match=category,
        ):

            imap.configured_mail_provider(
                connection
            )

    else:

        assert imap.configured_mail_provider(
            connection
        ) is provider

        if kind != "IMAP":

            assert provider.verification_mode == (
                "EXTERNAL_ACCESS_PENDING"
            )


# ============================================================
# END OF OFFLINE BACKEND REGRESSION TESTS
# ============================================================
