
"""Offline regression tests for security, financial and integration contracts.

Database calls are mocked; these are not PostgreSQL/RLS integration evidence.
"""

from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException, Response

from app.core.exceptions import AuthenticationError
from app.integrations import connector_runtime as connector
from app.integrations import email_classifier as classifier
from app.integrations.eta_connector import EtaError
from app.repositories import email_ingestion_repository as ingestion
from app.repositories.postgres_auth_repository import PostgresAuthRepository
from app.services import persistent_auth as auth
from app.services import workflow_integration as workflow
from app.services.approval_policy import ApprovalPolicy
from app.api import live_ledger_actions as ledger
from app.schemas.email_contracts import EmailProviderError


# ============================================================
# 1. AUTHENTICATION FIXTURES
# ============================================================

@pytest.fixture
def identity():
    return dict(
        id=uuid4(),
        company_id=uuid4(),
        email="test@example.com",
        full_name="Test User",
        role="OWNER",
        is_active=True,
        must_change_password=False,
        require_privileged_mfa=True,
        mfa_enabled=True,
        password_changed_at=None,
        password_hash="test-hash",
    )


@pytest.fixture
def request_meta():
    return SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"),
        headers={"user-agent": "test-agent"},
        state=SimpleNamespace(request_id="test-request"),
    )


@pytest.fixture
def auth_transaction(monkeypatch, identity):
    session = MagicMock()
    tx = Mock(return_value=nullcontext(session))

    monkeypatch.setattr(auth, "transaction", tx)

    monkeypatch.setattr(
        auth,
        "user_row",
        Mock(return_value=identity),
    )

    return session, tx


# ============================================================
# 2. TOKEN VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "token",
    [None, "", "x", "x.y.z", "x" * 301],
)
def test_opaque_token_invalid(token):
    with pytest.raises(AuthenticationError):
        auth.parse_opaque_token(token)


def test_opaque_token_round_trip():
    company, session = uuid4(), uuid4()

    token = auth.new_opaque_token(company, session)

    assert auth.parse_opaque_token(token) == (
        company,
        session,
    )

    assert len(auth.token_hash(token)) == 64
    assert auth.token_hash(token) != token


# ============================================================
# 3. CSRF SECURITY
# ============================================================

@pytest.mark.parametrize(
    "cookie,header",
    [
        (None, "a"),
        ("a", None),
        ("a", "b"),
        ("a", "a" * 129),
    ],
)
def test_csrf_rejects(cookie, header):
    with pytest.raises(HTTPException) as exc:
        auth.check_csrf(cookie, header)

    assert exc.value.status_code == 403


def test_csrf_matching():
    assert auth.check_csrf("token", "token") is None


# ============================================================
# 4. MFA POLICY
# ============================================================

@pytest.mark.parametrize(
    "role,required,expected",
    [
        ("OWNER", True, True),
        ("ADMIN", True, True),
        ("ADMIN", False, False),
        # The company policy covers every account it creates.
        ("MANAGER", True, True),
        ("EMPLOYEE", True, True),
        ("EMPLOYEE", False, False),
    ],
)
def test_mfa_policy(role, required, expected):
    assert auth.needs_mfa(
        dict(
            role=role,
            require_privileged_mfa=required,
        )
    ) == expected


@pytest.mark.parametrize(
    "overrides",
    [
        None,
        {"is_active": False},
        {"must_change_password": True},
    ],
)
def test_inactive_or_temporary_account_denied(
    identity,
    overrides,
):
    user = (
        None
        if overrides is None
        else {**identity, **overrides}
    )

    with pytest.raises(AuthenticationError):
        auth.require_active(user)


# ============================================================
# 5. MFA ENCRYPTION
# ============================================================

@pytest.mark.parametrize(
    "key",
    [None, "invalid"],
)
def test_invalid_mfa_encryption(monkeypatch, key):
    monkeypatch.delenv(
        "MFA_ENCRYPTION_KEY",
        raising=False,
    )

    monkeypatch.setattr(
        auth,
        "dotenv_values",
        lambda _: {},
    )

    if key:
        monkeypatch.setenv("MFA_ENCRYPTION_KEY", key)

    auth.encryption.cache_clear()

    try:
        with pytest.raises(HTTPException) as exc:
            auth.encryption()

        assert exc.value.status_code == 503

    finally:
        auth.encryption.cache_clear()


def test_mfa_secret_roundtrip(monkeypatch):
    monkeypatch.setenv(
        "MFA_ENCRYPTION_KEY",
        Fernet.generate_key().decode(),
    )

    auth.encryption.cache_clear()

    try:
        secret = "JBSWY3DPEHPK3PXP"

        encrypted = auth.encrypt_secret(secret)

        assert secret.encode() not in encrypted
        assert auth.decrypt_secret(encrypted) == secret

        with pytest.raises(HTTPException) as exc:
            auth.decrypt_secret(b"invalid ciphertext")

        assert exc.value.status_code == 503

    finally:
        auth.encryption.cache_clear()


# ============================================================
# 6. LOGIN RATE LIMITING
# ============================================================

@pytest.mark.parametrize(
    "count",
    [0, 19, 20, 25],
)
def test_auth_rate_limit(request_meta, count):
    session = MagicMock()

    session.execute.return_value.scalar_one.return_value = count

    if count >= 20:
        with pytest.raises(HTTPException) as exc:
            auth.check_ip_limit(session, request_meta)

        assert exc.value.status_code == 429
        assert exc.value.headers["Retry-After"] == "60"

    else:
        auth.check_ip_limit(session, request_meta)

    assert "pg_advisory_xact_lock" in str(
        session.execute.call_args_list[0].args[0]
    )

    assert session.execute.call_args.args[1]["ip"] == (
        "127.0.0.1"
    )


@pytest.mark.parametrize(
    "failures",
    [1, 4, 5, 6],
)
def test_failed_login_lockout(
    monkeypatch,
    identity,
    request_meta,
    failures,
):
    session = MagicMock()

    monkeypatch.setattr(
        auth,
        "recent_failures",
        Mock(return_value=failures),
    )

    audit = Mock()

    monkeypatch.setattr(auth, "audit", audit)

    auth.failed_login(
        session,
        identity,
        request_meta,
        "INVALID_PASSWORD",
    )

    params = session.execute.call_args.args[1]

    assert params["company"] == identity["company_id"]
    assert params["user"] == identity["id"]
    assert params["locked"] == (failures >= 5)
    assert params["count"] == failures

    assert audit.call_count == (
        2 if failures >= 5 else 1
    )


# ============================================================
# 7. SESSION VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "scenario",
    [
        "ok",
        "wrong_role",
        "mfa_disabled",
        "password_changed",
        "revoked",
        "duplicate",
    ],
)
def test_session_validation(
    monkeypatch,
    identity,
    auth_transaction,
    scenario,
):
    session, tx = auth_transaction

    timestamp = datetime.now(timezone.utc)

    claims = SimpleNamespace(
        company_id=identity["company_id"],
        user_id=identity["id"],
        role=identity["role"],
        issued_at=timestamp,
        session_id=uuid4(),
    )

    if scenario == "wrong_role":
        claims.role = "EMPLOYEE"

    if scenario == "mfa_disabled":
        identity["mfa_enabled"] = False

    if scenario == "password_changed":
        identity["password_changed_at"] = timestamp

    session.execute.return_value.scalars.return_value.all.return_value = (
        []
        if scenario == "revoked"
        else [uuid4(), uuid4()]
        if scenario == "duplicate"
        else [uuid4()]
    )

    if scenario == "ok":
        auth.validate_session(claims)

    else:
        with pytest.raises(AuthenticationError):
            auth.validate_session(claims)

    tx.assert_called_once_with(identity["company_id"])

    if scenario in {
        "wrong_role",
        "mfa_disabled",
        "password_changed",
    }:
        session.execute.assert_not_called()

    else:
        sql, params = session.execute.call_args.args

        assert "revoked_at IS NULL" in str(sql)

        assert params["family"] == claims.session_id

        assert params["company"] == identity["company_id"]


# ============================================================
# 8. REFRESH TOKEN ROTATION
# ============================================================

@pytest.mark.parametrize(
    "case",
    [
        "rotate",
        "reuse",
        "revoked",
        "idle",
        "absolute",
        "wrong_hash",
        "no_session",
        "no_identity",
        "password_changed",
        "mfa_disabled",
    ],
)
def test_refresh_rotation_and_revocation(
    monkeypatch,
    identity,
    request_meta,
    auth_transaction,
    case,
):
    session, tx = auth_transaction

    timestamp = datetime.now(timezone.utc)

    row_id, family = uuid4(), uuid4()

    token = auth.new_opaque_token(
        identity["company_id"],
        row_id,
    )

    stored = dict(
        refresh_token_hash=auth.token_hash(token),
        revoked_at=None,
        revoked_reason=None,
        family_id=family,
        idle_expires_at=timestamp + timedelta(minutes=20),
        absolute_expires_at=timestamp + timedelta(hours=2),
        created_at=timestamp - timedelta(minutes=1),
    )

    if case in {"reuse", "revoked"}:
        stored.update(
            revoked_at=timestamp,
            revoked_reason=(
                "rotated"
                if case == "reuse"
                else "logout"
            ),
        )

    if case == "idle":
        stored["idle_expires_at"] = (
            timestamp - timedelta(seconds=1)
        )

    if case == "absolute":
        stored["absolute_expires_at"] = (
            timestamp - timedelta(seconds=1)
        )

    if case == "wrong_hash":
        stored["refresh_token_hash"] = "0" * 64

    if case == "password_changed":
        identity["password_changed_at"] = timestamp

    if case == "mfa_disabled":
        identity["mfa_enabled"] = False

    session.execute.return_value.scalar_one_or_none.return_value = (
        None
        if case == "no_identity"
        else identity["id"]
    )

    session.execute.return_value.mappings.return_value.one_or_none.return_value = (
        None
        if case == "no_session"
        else stored
    )

    issued = Mock(
        return_value=(
            "rotated-token",
            {"access_token": "new"},
            stored["absolute_expires_at"],
        )
    )

    cookies = Mock()
    revoke = Mock()
    audit = Mock()

    for name, replacement in [
        ("issue_session", issued),
        ("put_cookies", cookies),
        ("revoke_family", revoke),
        ("audit", audit),
    ]:
        monkeypatch.setattr(
            auth,
            name,
            replacement,
        )

    response = Response()

    if case == "rotate":
        assert auth.refresh_session(
            request_meta,
            response,
            token,
            "csrf",
        ) == {"access_token": "new"}

        assert issued.call_args.kwargs["family_id"] == family
        assert issued.call_args.kwargs["absolute_expires_at"] == stored["absolute_expires_at"]
        assert issued.call_args.kwargs["idle_expires_at"] == stored["idle_expires_at"]

        assert issued.call_args.kwargs["previous_hash"] == (
            stored["refresh_token_hash"]
        )

        cookies.assert_called_once_with(
            response,
            "rotated-token",
            csrf="csrf",
            expires_at=stored["absolute_expires_at"],
        )

        assert "revoked_reason='rotated'" in str(
            session.execute.call_args.args[0]
        )

    else:
        with pytest.raises(AuthenticationError):
            auth.refresh_session(
                request_meta,
                response,
                token,
                "csrf",
            )

        issued.assert_not_called()
        cookies.assert_not_called()

    if case == "reuse":
        revoke.assert_called_once_with(
            session,
            identity["company_id"],
            identity["id"],
            family,
            "refresh_reuse",
        )

        assert audit.call_args.args[3] == (
            "auth.refresh_reuse"
        )

    elif case in {
        "idle",
        "absolute",
        "password_changed",
        "mfa_disabled",
    }:
        assert revoke.call_args.args[-1] == (
            "session_expired"
        )

    else:
        revoke.assert_not_called()

    tx.assert_called_once_with(identity["company_id"])


# ============================================================
# 9. TOTP SECURITY
# ============================================================

@pytest.mark.parametrize(
    "value",
    ["bad", "12345", "１２３４５６"],
)
def test_totp_invalid_format(value):
    assert auth.valid_totp_step(
        "JBSWY3DPEHPK3PXP",
        value,
    ) is None


def test_totp_replay(monkeypatch):
    secret = "JBSWY3DPEHPK3PXP"

    monkeypatch.setattr(
        auth.time,
        "time",
        lambda: 3000,
    )

    code = auth.totp(
        secret,
        timestamp=3000,
    )

    assert auth.valid_totp_step(
        secret,
        code,
        99,
    ) == 100

    assert auth.valid_totp_step(
        secret,
        code,
        100,
    ) is None


@pytest.mark.parametrize(
    "mode",
    [
        "disabled",
        "totp",
        "recovery",
        "used",
        "wrong",
        "recovery_denied",
    ],
)
def test_verify_factor(
    monkeypatch,
    identity,
    mode,
):
    session = MagicMock()

    identity.update(
        mfa_enabled=mode != "disabled",
        mfa_secret_encrypted=b"cipher",
        mfa_last_step=100,
    )

    monkeypatch.setattr(
        auth,
        "decrypt_secret",
        Mock(return_value="secret"),
    )

    monkeypatch.setattr(
        auth,
        "valid_totp_step",
        Mock(
            return_value=101
            if mode == "totp"
            else None
        ),
    )

    session.execute.return_value.scalar_one_or_none.return_value = (
        uuid4()
        if mode == "recovery"
        else None
    )

    code = (
        "a" * 32
        if mode in {
            "recovery",
            "used",
            "recovery_denied",
        }
        else "123456"
    )

    assert auth.verify_factor(
        session,
        identity,
        code,
        allow_recovery=mode != "recovery_denied",
    ) == (mode in {"totp", "recovery"})

    if mode in {
        "disabled",
        "wrong",
        "recovery_denied",
    }:
        session.execute.assert_not_called()

    else:
        sql, params = session.execute.call_args.args

        assert params["company"] == identity["company_id"]

        if mode == "totp":
            assert params["step"] == 101

        else:
            assert "used_at IS NULL" in str(sql)
            assert params["hash"] == auth.token_hash(code)


# ============================================================
# 10. EMAIL INGESTION FIXTURES
# ============================================================

@pytest.fixture
def email_repo():
    factory = MagicMock()

    session = (
        factory.begin.return_value
        .__enter__.return_value
    )

    return (
        ingestion.EmailIngestionRepository(factory),
        session,
    )


@pytest.mark.parametrize(
    "days",
    [0, 91],
)
def test_invalid_email_backfill(email_repo, days):
    repo, session = email_repo

    with pytest.raises(ValueError):
        repo.acquire(
            uuid4(),
            uuid4(),
            days=days,
        )

    session.execute.assert_not_called()


# ============================================================
# 11. EMAIL CURSOR ACQUISITION
# ============================================================

@pytest.mark.parametrize(
    "case",
    ["ok", "missing", "busy"],
)
def test_mail_cursor_acquisition(email_repo, case):
    repo, session = email_repo

    company, connection = uuid4(), uuid4()

    result = session.execute.return_value.mappings.return_value

    row = dict(
        account_label="test@example.com",
        consented_by=uuid4(),
        provider="IMAP",
        readiness="READY",
    )

    cursor = dict(
        id=uuid4(),
        cursor_value="next",
        history_start_at=datetime.now(timezone.utc),
        watermark_at=None,
    )

    result.one_or_none.side_effect = [
        None if case == "missing" else row,
        None if case == "busy" else cursor,
    ]

    if case == "ok":
        lease = repo.acquire(
            company,
            connection,
        )

        assert lease["company"] == company
        assert lease["connection"] == connection

        assert lease["id"] == cursor["id"]
        assert lease["token"]

        assert session.execute.call_args.args[1][
            "company"
        ] == company

    else:
        with pytest.raises(
            EmailProviderError,
            match=(
                "CONNECTION_UNAVAILABLE"
                if case == "missing"
                else "SYNC_BUSY"
            ),
        ):
            repo.acquire(
                company,
                connection,
            )


@pytest.mark.parametrize(
    "owned",
    [True, False],
)
def test_reset_cursor_checks_lease(email_repo, owned):
    repo, session = email_repo

    lease = dict(
        company=uuid4(),
        connection=uuid4(),
        id=uuid4(),
        token="owned-token",
    )

    session.execute.return_value.scalar_one_or_none.return_value = (
        lease["id"]
        if owned
        else None
    )

    if owned:
        repo.reset_cursor(lease)

    else:
        with pytest.raises(
            EmailProviderError,
            match="SYNC_LEASE_LOST",
        ):
            repo.reset_cursor(lease)

    sql, params = session.execute.call_args.args

    assert "lease_owner=:token" in str(sql)

    assert params["company"] == lease["company"]

    repo.release(lease)

    assert "lease_owner=:token" in str(
        session.execute.call_args.args[0]
    )


# ============================================================
# 12. EMAIL PAGE PERSISTENCE
# ============================================================

@pytest.mark.parametrize(
    "active,owned,more",
    [
        (True, True, True),
        (True, True, False),
        (False, True, False),
        (True, False, False),
    ],
)
def test_mail_save_page(
    monkeypatch,
    email_repo,
    active,
    owned,
    more,
):
    repo, session = email_repo

    monkeypatch.setattr(
        ingestion,
        "lock_company",
        Mock(),
    )

    process = Mock()

    monkeypatch.setattr(
        repo,
        "_message",
        process,
    )

    timestamp = datetime.now(timezone.utc)

    lease = dict(
        company=uuid4(),
        connection=uuid4(),
        id=uuid4(),
        token="lease",
        started=timestamp,
        history_start_at=(
            timestamp - timedelta(days=30)
        ),
    )

    session.execute.return_value.scalar_one_or_none.side_effect = [
        uuid4() if active else None,
        uuid4() if owned else None,
    ]

    page = SimpleNamespace(
        messages=[object()],
        next_cursor="cursor-2",
        has_more=more,
    )

    if not active or not owned:
        with pytest.raises(
            EmailProviderError,
            match="SYNC_LEASE_LOST",
        ):
            repo.save_page(
                lease,
                page,
                Mock(),
            )

        process.assert_not_called()

    else:
        repo.save_page(
            lease,
            page,
            Mock(),
        )

        process.assert_called_once()

        params = session.execute.call_args.args[1]

        assert params["cursor"] == (
            "cursor-2"
            if more
            else None
        )

        assert params["next_start"] == (
            timestamp - timedelta(minutes=5)
        )

        assert params["company"] == lease["company"]


# ============================================================
# 13. EMAIL ATTACHMENT INGESTION
# ============================================================

@pytest.mark.parametrize(
    "case",
    [
        "changed",
        "duplicate_link",
        "invalid",
        "review",
        "duplicate_file",
        "new",
    ],
)
def test_attachment_ingestion(
    monkeypatch,
    email_repo,
    case,
):
    repo, session = email_repo

    lease = dict(
        company=uuid4(),
        connection=uuid4(),
        consented_by=uuid4(),
    )

    content = b"example file"

    attachment = SimpleNamespace(
        content=content,
        filename="invoice.pdf",
        provider_id="attachment-1",
        mime_type="application/pdf",
    )

    session.execute.return_value.mappings.return_value.one.return_value = dict(
        id=uuid4(),
        source_sha256=(
            "bad"
            if case == "changed"
            else sha256(content).hexdigest()
        ),
    )

    session.execute.return_value.scalar_one_or_none.side_effect = [
        uuid4()
        if case == "duplicate_link"
        else None,
        uuid4()
        if case == "duplicate_file"
        else None,
    ]

    inspect = Mock(return_value=1)

    if case == "invalid":
        inspect.side_effect = HTTPException(
            422,
            "invalid",
        )

    monkeypatch.setattr(
        ingestion,
        "inspect_file",
        inspect,
    )

    monkeypatch.setattr(
        ingestion,
        "refresh_duplicates",
        Mock(),
    )

    enqueue = Mock()

    monkeypatch.setattr(
        ingestion,
        "enqueue",
        enqueue,
    )

    counts = dict(
        messages=0,
        documents=0,
        duplicates=0,
        review=0,
        rejected=0,
    )

    classify = Mock(
        return_value=(
            None
            if case == "review"
            else "INVOICE"
        )
    )

    if case == "changed":
        with pytest.raises(
            EmailProviderError,
            match="ATTACHMENT_ID_CHANGED",
        ):
            repo._attachment(
                session,
                lease,
                uuid4(),
                object(),
                attachment,
                classify,
                counts,
            )

        enqueue.assert_not_called()

        return

    repo._attachment(
        session,
        lease,
        uuid4(),
        object(),
        attachment,
        classify,
        counts,
    )

    bucket = {
        "duplicate_link": "duplicates",
        "invalid": "rejected",
        "review": "review",
        "duplicate_file": "duplicates",
        "new": "documents",
    }[case]

    assert counts[bucket] == 1

    assert sum(counts.values()) == 1

    assert enqueue.called == (case == "new")

    if case in {
        "invalid",
        "review",
        "duplicate_file",
        "new",
    }:
        assert session.execute.call_args.args[1][
            "result"
        ] == {
            "invalid": "REJECTED",
            "review": "PENDING_REVIEW",
            "duplicate_file": "LINKED",
            "new": "LINKED",
        }[case]

    assert all(
        call.args[1]["company"] == lease["company"]
        for call in session.execute.call_args_list
    )


# ============================================================
# 14. POSTGRES AUTH REPOSITORY
# ============================================================

@pytest.mark.parametrize(
    "case",
    ["ok", "missing", "cross_tenant"],
)
def test_postgres_scoped_auth_lookup(identity, case):
    factory = MagicMock()

    factory.kw = {
        "bind": SimpleNamespace(
            dialect=SimpleNamespace(
                name="postgresql",
            ),
        ),
    }

    session = (
        factory.begin.return_value
        .__enter__.return_value
    )

    repo = PostgresAuthRepository(factory)

    session.execute.return_value.mappings.return_value.first.return_value = (
        identity
        if case == "ok"
        else None
    )

    company = (
        identity["company_id"]
        if case != "cross_tenant"
        else uuid4()
    )

    found = repo.find_user_by_id_scoped(
        company,
        identity["id"],
    )

    assert (found is not None) == (
        case == "ok"
    )

    assert session.execute.call_args_list[0].args[1][
        "cid"
    ] == str(company)

    assert session.execute.call_args.args[1] == {
        "cid": company,
        "uid": identity["id"],
    }


@pytest.mark.parametrize(
    "found",
    [True, False],
)
def test_postgres_auth_email_lookup(identity, found):
    factory = MagicMock()

    factory.kw = {
        "bind": SimpleNamespace(
            dialect=SimpleNamespace(
                name="postgresql",
            ),
        ),
    }

    session = (
        factory.begin.return_value
        .__enter__.return_value
    )

    repo = PostgresAuthRepository(factory)

    session.execute.return_value.mappings.return_value.first.side_effect = [
        identity if found else None,
        identity,
    ]

    result = repo.find_user_by_email(
        " TEST@EXAMPLE.COM "
    )

    assert (result is not None) == found

    assert session.execute.call_args_list[0].args[1] == {
        "email": "test@example.com",
    }

    assert "auth_find_user_by_email" in str(
        session.execute.call_args_list[0].args[0]
    )

    if found:
        assert result.id == identity["id"]

        assert session.execute.call_args.args[1][
            "cid"
        ] == identity["company_id"]

    else:
        assert session.execute.call_count == 1

    with pytest.raises(
        RuntimeError,
        match="company ID",
    ):
        repo.find_user_by_id(identity["id"])


# ============================================================
# 15. EMAIL AI CLASSIFICATION
# ============================================================

@pytest.mark.parametrize(
    "prediction,expected",
    [
        (
            {
                "decision": "AUTO",
                "label": "INVOICE",
                "confidence": 0.95,
            },
            "INVOICE",
        ),
        (
            {
                "decision": "AUTO",
                "label": "PURCHASE_ORDER",
                "confidence": 0.90,
            },
            "PO",
        ),
        (
            {
                "decision": "AUTO",
                "label": "INVOICE",
                "confidence": 0.89,
            },
            None,
        ),
        (
            {
                "decision": "AUTO",
                "label": "INVOICE",
                "confidence": 1.1,
            },
            None,
        ),
        (
            {
                "decision": "AUTO",
                "label": "INVOICE",
                "confidence": 0.99,
                "embedded_instructions": True,
            },
            None,
        ),
        (
            {
                "decision": "AUTO",
                "label": "INVOICE",
                "confidence": 0.99,
                "flags": ["DUPLICATE"],
            },
            None,
        ),
        (
            {
                "decision": "REVIEW_REQUIRED",
                "label": "INVOICE",
                "confidence": 0.99,
            },
            None,
        ),
        (
            {
                "decision": "AUTO",
                "label": "UNKNOWN",
                "confidence": 0.99,
            },
            None,
        ),
    ],
)
def test_classifier_conservative(prediction, expected):
    attachment = object()

    adapter = classifier.MailClassifierAdapter(
        predict=Mock(
            return_value=prediction,
        )
    )

    message = SimpleNamespace(
        attachments=[attachment],
    )

    assert adapter(
        message,
        attachment,
    ) == expected


def test_classifier_multiple_and_failure():
    predict = Mock(
        side_effect=RuntimeError(
            "provider error"
        )
    )

    adapter = classifier.MailClassifierAdapter(
        predict=predict,
    )

    result = adapter.evaluate(
        SimpleNamespace(
            attachments=[1, 2]
        ),
        1,
    )

    assert result["flags"] == [
        "MULTIPLE_ATTACHMENTS",
    ]

    predict.assert_not_called()

    result = adapter.evaluate(
        SimpleNamespace(
            attachments=[1]
        ),
        1,
    )

    assert result["flags"] == [
        "CLASSIFICATION_UNAVAILABLE",
    ]

    assert result["decision"] == "REVIEW_REQUIRED"


# ============================================================
# 16. ETA RESPONSE VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "data,error",
    [
        (b'{"ok":true}', None),
        (
            b"not json",
            "INVALID_PROVIDER_DATA",
        ),
        (
            b"[]",
            "INVALID_PROVIDER_DATA",
        ),
        (
            b" " * 101,
            "PROVIDER_RESPONSE_TOO_LARGE",
        ),
    ],
)
def test_eta_bounded_json(monkeypatch, data, error):
    monkeypatch.setattr(
        connector,
        "MAX_RESPONSE_BYTES",
        100,
    )

    response = Mock()

    response.iter_bytes.return_value = [
        data,
    ]

    if error:
        with pytest.raises(
            EtaError,
            match=error,
        ):
            connector.read_json(response)

    else:
        assert connector.read_json(response) == {
            "ok": True,
        }


# ============================================================
# 17. ETA READ-ONLY SECURITY
# ============================================================

@pytest.mark.parametrize(
    "path,allowed",
    [
        (
            "/api/v1.0/documents/search",
            True,
        ),
        (
            "/api/v1.0/documents/ABC-123/raw",
            True,
        ),
        (
            "/api/v1.0/documents/ABC/details",
            True,
        ),
        (
            "/api/v1.0/documents/submit",
            False,
        ),
        (
            "/api/v1.0/documents/ABC/raw#fragment",
            False,
        ),
        (
            "/api/v1.0/documents/../raw",
            False,
        ),
    ],
)
def test_eta_read_only_paths(path, allowed):
    transport = connector.EtaReadTransport(
        "id",
        "secret",
        sandbox=True,
    )

    assert transport.allowed(
        "https://" + transport.api_host + path
    ) == allowed

    assert not transport.allowed(
        "http://" + transport.api_host + path
    )

    assert not transport.allowed(
        "https://other.example.com" + path
    )


# ============================================================
# 18. ETA RETRY POLICY
# ============================================================

@pytest.mark.parametrize(
    "statuses,expected",
    [
        ([200], None),
        ([401, 200], None),
        ([429, 200], None),
        ([503, 503, 200], None),
        (
            [403],
            "ETA_PROVIDER_FAILED",
        ),
        (
            [503, 503, 503],
            "ETA_PROVIDER_FAILED",
        ),
    ],
)
def test_eta_retry_policy(
    monkeypatch,
    statuses,
    expected,
):
    transport = connector.EtaReadTransport(
        "id",
        "secret",
        sandbox=True,
    )

    monkeypatch.setattr(
        transport,
        "token",
        Mock(return_value="token"),
    )

    monkeypatch.setattr(
        connector.time,
        "sleep",
        Mock(),
    )

    client = MagicMock()

    responses = []

    for status in statuses:
        response = MagicMock(
            status_code=status,
            headers={},
        )

        response.iter_bytes.return_value = [
            b'{"ok":true}',
        ]

        responses.append(
            nullcontext(response)
        )

    client.return_value.__enter__.return_value.stream.side_effect = responses

    monkeypatch.setattr(
        connector.httpx,
        "Client",
        client,
    )

    url = (
        "https://"
        + transport.api_host
        + "/api/v1.0/documents/search"
    )

    if expected:
        with pytest.raises(
            EtaError,
            match=expected,
        ):
            transport.get(url)

    else:
        assert transport.get(url) == {
            "ok": True,
        }

    stream = (
        client.return_value
        .__enter__.return_value.stream
    )

    assert stream.call_count == len(statuses)

    assert all(
        call.args[0] == "GET"
        for call in stream.call_args_list
    )

    assert client.call_args.kwargs[
        "follow_redirects"
    ] is False


def test_eta_network_failure(monkeypatch):
    transport = connector.EtaReadTransport(
        "id",
        "secret",
        sandbox=False,
    )

    monkeypatch.setattr(
        connector.time,
        "sleep",
        Mock(),
    )

    client = Mock(
        side_effect=httpx.ConnectError(
            "offline"
        )
    )

    monkeypatch.setattr(
        connector.httpx,
        "Client",
        client,
    )

    with pytest.raises(
        EtaError,
        match="ETA_PROVIDER_UNAVAILABLE",
    ):
        transport.get(
            "https://"
            + transport.api_host
            + "/api/v1.0/documents/search"
        )

    assert client.call_count == 3


# ============================================================
# 19. DOCUMENT APPROVAL FIXTURE
# ============================================================

@pytest.fixture
def reviewed_doc(identity):
    return dict(
        id=uuid4(),
        company_id=identity["company_id"],
        doc_type="INVOICE",
        status="REVIEWED",
        uploaded_by=uuid4(),
        reviewed_by=uuid4(),
        updated_at=datetime.now(timezone.utc),
        revision=1,
        archived_at=None,
        analysis_status="READY",
        risk_level="LOW",
        amount=Decimal("100"),
        currency="EGP",
    )


# ============================================================
# 20. WORKFLOW STATE
# ============================================================

@pytest.mark.parametrize(
    "update,expected",
    [
        ({}, None),
        (
            {"archived_at": "archived"},
            "DOCUMENT_ARCHIVED",
        ),
        (
            {"status": "PENDING_REVIEW"},
            "DOCUMENT_NOT_REVIEWED",
        ),
        (
            {"analysis_status": "FAILED"},
            "ANALYSIS_REQUIRED",
        ),
        (
            {"risk_level": None},
            "ANALYSIS_REQUIRED",
        ),
    ],
)
def test_workflow_state(
    monkeypatch,
    identity,
    reviewed_doc,
    update,
    expected,
):
    reviewed_doc.update(update)

    actor = SimpleNamespace(
        **identity,
        approval_limit=None,
    )

    monkeypatch.setattr(
        workflow,
        "document_state",
        Mock(
            return_value=reviewed_doc,
        ),
    )

    monkeypatch.setattr(
        workflow,
        "active_actor",
        Mock(
            return_value=actor,
        ),
    )

    monkeypatch.setattr(
        workflow,
        "company_policy",
        Mock(
            return_value=(
                ApprovalPolicy(),
                "digest",
            )
        ),
    )

    monkeypatch.setattr(
        workflow,
        "approval_steps",
        Mock(return_value=[]),
    )

    result = workflow.approval_state(
        MagicMock(),
        identity["company_id"],
        identity["id"],
        reviewed_doc["id"],
    )

    assert result["reason"] == expected

    assert result["can_approve"] == (
        expected is None
    )


# ============================================================
# 21. AUTOMATIC DOCUMENT ANALYSIS
# ============================================================

@pytest.mark.parametrize(
    "case",
    [
        "skip_status",
        "archived",
        "other",
        "ok",
        "failure",
    ],
)
def test_automatic_analysis(
    monkeypatch,
    reviewed_doc,
    case,
):
    from app.services import live_intelligence

    if case == "skip_status":
        reviewed_doc["status"] = "UPLOADED"

    if case == "archived":
        reviewed_doc["archived_at"] = "archived"

    if case == "other":
        reviewed_doc["doc_type"] = "OTHER"

    monkeypatch.setattr(
        workflow,
        "document_state",
        Mock(return_value=reviewed_doc),
    )

    analyzer = Mock(
        side_effect=(
            RuntimeError("failed")
            if case == "failure"
            else None
        )
    )

    monkeypatch.setattr(
        live_intelligence,
        "analyze_document",
        analyzer,
    )

    session = MagicMock()

    result = workflow.run_automatic_analysis(
        session,
        reviewed_doc["company_id"],
        reviewed_doc["id"],
    )

    assert result == (case == "ok")

    if case in {
        "skip_status",
        "archived",
        "other",
    }:
        analyzer.assert_not_called()
        session.execute.assert_not_called()

    else:
        sql, params = session.execute.call_args.args

        assert (
            "READY"
            if case == "ok"
            else "FAILED"
        ) in str(sql)

        assert params["company"] == (
            reviewed_doc["company_id"]
        )


# ============================================================
# 22. APPROVAL TRANSACTION
# ============================================================

@pytest.mark.parametrize(
    "case",
    [
        "ok",
        "stale",
        "wrong_progress",
        "denied",
        "dual",
    ],
)
def test_approval_transaction(
    monkeypatch,
    identity,
    reviewed_doc,
    case,
):
    actor = SimpleNamespace(**identity)

    state = dict(
        document=reviewed_doc,
        actor=actor,
        policy_digest="digest",
        steps=[],
        approvals=[],
        required_steps=(
            2
            if case == "dual"
            else 1
        ),
        can_approve=case != "denied",
        reason=(
            "SOD_UPLOADER"
            if case == "denied"
            else None
        ),
    )

    monkeypatch.setattr(
        workflow,
        "lock_company",
        Mock(),
    )

    monkeypatch.setattr(
        workflow,
        "approval_state",
        Mock(return_value=state),
    )

    checks = Mock()

    monkeypatch.setattr(
        workflow,
        "require_approval_checks",
        checks,
    )

    step = Mock()

    monkeypatch.setattr(
        workflow,
        "record_step",
        step,
    )

    monkeypatch.setattr(
        workflow,
        "audit_document",
        Mock(),
    )

    notify = Mock()

    monkeypatch.setattr(
        workflow,
        "notify_approval",
        notify,
    )

    monkeypatch.setattr(
        workflow,
        "document_row",
        Mock(),
    )

    monkeypatch.setattr(
        workflow,
        "full_document",
        Mock(return_value={"ok": True}),
    )

    session = MagicMock()

    args = (
        session,
        identity["company_id"],
        identity["id"],
        reviewed_doc["id"],
        None
        if case == "stale"
        else reviewed_doc["updated_at"],
    )

    if case in {
        "stale",
        "wrong_progress",
        "denied",
    }:
        with pytest.raises(HTTPException) as exc:
            workflow.approve_in_transaction(
                *args,
                expected_steps=(
                    1
                    if case == "wrong_progress"
                    else 0
                ),
            )

        assert exc.value.status_code == (
            403
            if case == "denied"
            else 409
        )

        step.assert_not_called()
        checks.assert_not_called()

    else:
        assert workflow.approve_in_transaction(
            *args,
            expected_steps=0,
        ) == {"ok": True}

        step.assert_called_once()

        checks.assert_called_once_with(
            session,
            reviewed_doc,
        )

        assert notify.call_args.args[2] == (
            "N4"
            if case == "dual"
            else "N5"
        )

        assert session.execute.called == (
            case == "ok"
        )


# ============================================================
# 23. FINANCIAL PAYMENT PLAN
# ============================================================

@pytest.mark.parametrize(
    "case",
    [
        "ok",
        "missing_amount",
        "missing_date",
        "duplicate",
        "overpayment",
        "unapproved",
        "archived",
        "missing_tax",
    ],
)
def test_financial_payment_plan(
    monkeypatch,
    identity,
    case,
):
    invoice = dict(
        id=uuid4(),
        status="APPROVED",
        archived_at=None,
        total_amount=Decimal("100"),
        currency="EGP",
        counterparty_id=uuid4(),
        tax_id="123",
    )

    if case == "unapproved":
        invoice["status"] = "REVIEWED"

    if case == "archived":
        invoice["archived_at"] = "archived"

    if case == "missing_tax":
        invoice["tax_id"] = None

    body = SimpleNamespace(
        target_id=invoice["id"],
        amount=(
            None
            if case == "missing_amount"
            else Decimal(
                "101"
                if case == "overpayment"
                else "40"
            )
        ),
        occurred_at=(
            None
            if case == "missing_date"
            else datetime.now(timezone.utc)
        ),
    )

    monkeypatch.setattr(
        ledger,
        "invoice_record",
        Mock(return_value=invoice),
    )

    evidence = Mock(
        return_value={"id": uuid4()},
    )

    monkeypatch.setattr(
        ledger,
        "evidence_document",
        evidence,
    )

    monkeypatch.setattr(
        ledger,
        "invoice_balance",
        Mock(
            return_value={
                "outstanding_gross": Decimal("100"),
            },
        ),
    )

    session = MagicMock()

    session.execute.return_value.scalar_one.return_value = (
        case == "duplicate"
    )

    params = {
        "company": identity["company_id"],
    }

    if case == "ok":
        result = ledger.payment_plan(
            session,
            SimpleNamespace(**identity),
            body,
            params,
        )

        assert result["outstanding_after"] == (
            Decimal("60")
        )

        assert result["currency"] == "EGP"

        assert evidence.call_args.kwargs[
            "manual_required"
        ] is True

        assert session.execute.call_args.args[1][
            "company"
        ] == identity["company_id"]

    else:
        with pytest.raises(HTTPException) as exc:
            ledger.payment_plan(
                session,
                SimpleNamespace(**identity),
                body,
                params,
            )

        assert exc.value.status_code == (
            422
            if case.startswith("missing_")
            and case != "missing_tax"
            else 409
        )

        if case in {
            "unapproved",
            "archived",
            "missing_tax",
            "missing_amount",
            "missing_date",
        }:
            evidence.assert_not_called()


# ============================================================
# 24. LIVE API FIXTURE
# ============================================================

@pytest.fixture
def live_api(monkeypatch, identity):
    from app.api import live_business
    from app.schemas.auth import UserRole

    session = MagicMock()

    user = SimpleNamespace(
        id=identity["id"],
        company_id=identity["company_id"],
        role=UserRole.OWNER,
    )

    scope = Mock(
        return_value=nullcontext(session),
    )

    monkeypatch.setattr(
        live_business,
        "scoped",
        scope,
    )

    return (
        live_business,
        session,
        user,
        scope,
    )


# ============================================================
# 25. DASHBOARD CONTRACT
# ============================================================

@pytest.mark.parametrize(
    "found",
    [True, False],
)
def test_dashboard_contract(live_api, found):
    api, session, user, scope = live_api

    response = Response()

    row = {
        "uploaded": 12,
        "approved": 4,
    }

    session.execute.return_value.mappings.return_value.one_or_none.return_value = (
        row
        if found
        else None
    )

    if found:
        assert api.dashboard(
            user,
            response,
        ) == row

    else:
        with pytest.raises(HTTPException) as exc:
            api.dashboard(
                user,
                response,
            )

        assert exc.value.status_code == 404

    assert response.headers["Cache-Control"] == (
        "private, no-store"
    )

    assert session.execute.call_args.args[1] == {
        "company": user.company_id,
    }

    scope.assert_called_once_with(user)


# ============================================================
# 26. LIVE BUSINESS PAGINATION
# ============================================================

@pytest.mark.parametrize(
    "name,kwargs",
    [
        (
            "monthly",
            {
                "currency": "EGP",
                "supplier_id": None,
            },
        ),
        (
            "suppliers",
            {
                "currency": "EGP",
                "page": 2,
                "size": 10,
            },
        ),
        (
            "orders",
            {
                "page": 2,
                "size": 10,
            },
        ),
    ],
)
def test_live_list_contract(
    live_api,
    name,
    kwargs,
):
    api, session, user, _ = live_api

    session.execute.return_value.mappings.return_value.__iter__.return_value = iter(
        [
            {
                "amount": Decimal("10.25"),
            },
        ]
    )

    session.execute.return_value.scalar_one.return_value = 1

    response = Response()

    result = getattr(
        api,
        name,
    )(
        user,
        response,
        **kwargs,
    )

    assert result["items"] == [
        {
            "amount": "10.25",
        },
    ]

    assert response.headers["Cache-Control"] == (
        "private, no-store"
    )

    for call in session.execute.call_args_list:
        assert call.args[1]["company"] == user.company_id

    if name != "monthly":
        assert result["page"] == 2
        assert result["size"] == 10

        assert session.execute.call_args.args[1][
            "offset"
        ] == 10


# ============================================================
# 27. ORDER DETAILS
# ============================================================

@pytest.mark.parametrize(
    "found",
    [True, False],
)
def test_live_order_detail(live_api, found):
    api, session, user, _ = live_api

    order = uuid4()

    session.execute.return_value.mappings.return_value.one_or_none.return_value = (
        {"po_number": "PO-1"}
        if found
        else None
    )

    session.execute.return_value.mappings.return_value.__iter__.side_effect = [
        iter(
            [{"description": "Item"}]
        ),
        iter(
            [{"version_no": 1}]
        ),
    ]

    if found:
        result = api.order_detail(
            order,
            user,
            Response(),
        )

        assert result == {
            "order": {
                "po_number": "PO-1",
            },
            "lines": [
                {
                    "description": "Item",
                },
            ],
            "versions": [
                {
                    "version_no": 1,
                },
            ],
        }

    else:
        with pytest.raises(HTTPException) as exc:
            api.order_detail(
                order,
                user,
                Response(),
            )

        assert exc.value.status_code == 404

    assert all(
        call.args[1] == {
            "company": user.company_id,
            "order": order,
        }
        for call in session.execute.call_args_list
    )


# ============================================================
# 28. FINANCIAL ROLE AUTHORIZATION
# ============================================================

@pytest.mark.parametrize(
    "name,args",
    [
        ("analytics", ()),
        ("monthly", ()),
        ("suppliers", ()),
        ("orders", ()),
        ("order_detail", (uuid4(),)),
    ],
)
def test_financial_read_denies_employee(
    live_api,
    name,
    args,
):
    from app.core.exceptions import PermissionDeniedError
    from app.schemas.auth import UserRole

    api, session, user, scope = live_api

    user.role = UserRole.EMPLOYEE

    with pytest.raises(PermissionDeniedError):
        getattr(
            api,
            name,
        )(
            *args,
            user,
            Response(),
        )

    scope.assert_not_called()

    session.execute.assert_not_called()


# ============================================================
# 29. NOTIFICATION ISOLATION
# ============================================================

def test_notifications_scope_and_read_count(live_api):
    api, session, user, _ = live_api

    session.execute.return_value.mappings.return_value.one.return_value = {
        "total": 2,
        "unread": 1,
    }

    session.execute.return_value.mappings.return_value.__iter__.return_value = iter(
        [
            {
                "code": "N9",
                "read": False,
            },
        ]
    )

    session.execute.return_value.scalar_one.return_value = 1

    response = Response()

    result = api.notifications(
        user,
        response,
        unread_only=True,
        page=2,
        size=1,
    )

    assert result == {
        "items": [
            {
                "code": "N9",
                "read": False,
            },
        ],
        "total": 2,
        "unread": 1,
        "page": 2,
        "size": 1,
    }

    for call in session.execute.call_args_list:
        assert call.args[1]["company"] == user.company_id
        assert call.args[1]["user"] == user.id

    assert api.unread_count(
        user,
        response,
    ) == {"unread": 1}

    assert session.execute.call_args.args[1] == {
        "company": user.company_id,
        "user": user.id,
    }

    assert response.headers["Cache-Control"] == (
        "private, no-store"
    )


@pytest.mark.parametrize(
    "found",
    [True, False],
)
def test_mark_notification_read(live_api, found):
    api, session, user, _ = live_api

    notification = uuid4()

    session.execute.return_value.scalar_one_or_none.return_value = (
        notification
        if found
        else None
    )

    if found:
        assert api.mark_read(
            notification,
            user,
            Response(),
        ) == {"ok": True}

    else:
        with pytest.raises(HTTPException) as exc:
            api.mark_read(
                notification,
                user,
                Response(),
            )

        assert exc.value.status_code == 404

    assert session.execute.call_args.args[1] == {
        "company": user.company_id,
        "user": user.id,
        "id": notification,
    }

    session.execute.return_value.rowcount = 3

    assert api.mark_all(
        user,
        Response(),
    ) == {"updated": 3}

    assert session.execute.call_args.args[1] == {
        "company": user.company_id,
        "user": user.id,
    }


# ============================================================
# 30. ORDER EXECUTION STATUS
# ============================================================

@pytest.mark.parametrize(
    "quantities,expected",
    [
        (
            [],
            "NOT_EVALUATED",
        ),
        (
            [(10, 11)],
            "REVIEW_REQUIRED",
        ),
        (
            [(10, 10), (3, 3)],
            "COMPLETED",
        ),
        (
            [(10, 0), (3, 0)],
            "PENDING",
        ),
        (
            [(10, 5), (3, 0)],
            "PARTIALLY_COMPLETED",
        ),
    ],
)
def test_execution_status(quantities, expected):
    from app.api.live_ledger import execution_status

    assert execution_status(
        [
            dict(
                ordered_quantity=Decimal(ordered),
                fulfilled_quantity=Decimal(fulfilled),
            )
            for ordered, fulfilled in quantities
        ]
    ) == expected


# ============================================================
# 31. INVOICE PAYMENT STATUS
# ============================================================

@pytest.mark.parametrize(
    "invoices,expected",
    [
        (
            [],
            "NOT_EVALUATED",
        ),
        (
            [(None, 0, "APPROVED")],
            "REVIEW_REQUIRED",
        ),
        (
            [(-1, 10, "APPROVED")],
            "REVIEW_REQUIRED",
        ),
        (
            [(1, 0, "REVIEWED")],
            "REVIEW_REQUIRED",
        ),
        (
            [(0, 10, "APPROVED")],
            "PAID",
        ),
        (
            [(10, 0, "APPROVED")],
            "UNPAID",
        ),
        (
            [(5, 5, "APPROVED")],
            "PARTIALLY_PAID",
        ),
    ],
)
def test_payment_status(invoices, expected):
    from app.api.live_ledger import payment_status

    assert payment_status(
        [
            dict(
                outstanding_gross=(
                    None
                    if outstanding is None
                    else Decimal(outstanding)
                ),
                paid_gross=Decimal(paid),
                approval_status=status,
            )
            for outstanding, paid, status in invoices
        ]
    ) == expected


# ============================================================
# 32. PAYMENT EVIDENCE SECURITY
# ============================================================

@pytest.mark.parametrize(
    "case",
    [
        "ok",
        "missing",
        "wrong_status",
        "archived",
        "wrong_type",
        "wrong_party",
        "no_manual_source",
    ],
)
def test_payment_evidence_requirements(
    monkeypatch,
    case,
):
    party = uuid4()
    evidence = uuid4()

    doc = dict(
        id=evidence,
        status="APPROVED",
        archived_at=None,
        doc_type="PAYMENT_CONFIRMATION",
        counterparty_id=party,
        has_manual_source=True,
    )

    if case == "wrong_status":
        doc["status"] = "REVIEWED"

    if case == "archived":
        doc["archived_at"] = "archived"

    if case == "wrong_type":
        doc["doc_type"] = "INVOICE"

    if case == "wrong_party":
        doc["counterparty_id"] = uuid4()

    if case == "no_manual_source":
        doc["has_manual_source"] = False

    one = Mock(return_value=doc)

    monkeypatch.setattr(
        ledger,
        "one",
        one,
    )

    params = {
        "company": uuid4(),
        "evidence": (
            None
            if case == "missing"
            else evidence
        ),
    }

    if case == "ok":
        assert ledger.evidence_document(
            MagicMock(),
            params,
            {"PAYMENT_CONFIRMATION"},
            party,
            manual_required=True,
        ) == doc

    else:
        with pytest.raises(HTTPException) as exc:
            ledger.evidence_document(
                MagicMock(),
                params,
                {"PAYMENT_CONFIRMATION"},
                party,
                manual_required=True,
            )

        assert exc.value.status_code == (
            422
            if case == "missing"
            else 409
        )

    if case == "missing":
        one.assert_not_called()

    else:
        assert one.call_args.args[2] == params

        assert "company_id=:company" in (
            one.call_args.args[1]
        )


# ============================================================
# 33. DELIVERY VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "case",
    [
        "ok",
        "missing_quantity",
        "missing_date",
        "not_effective",
        "wrong_version",
        "unapproved",
        "archived",
        "wrong_project",
        "reused",
        "excess",
    ],
)
def test_delivery_plan(
    monkeypatch,
    case,
):
    line = dict(
        id=uuid4(),
        quantity=Decimal("10"),
        uom="EA",
        is_effective=True,
        version_status="EFFECTIVE",
        document_status="APPROVED",
        archived_at=None,
        counterparty_id=uuid4(),
        project_id=uuid4(),
    )

    changes = {
        "not_effective": {
            "is_effective": False,
        },
        "wrong_version": {
            "version_status": "DRAFT",
        },
        "unapproved": {
            "document_status": "REVIEWED",
        },
        "archived": {
            "archived_at": "archived",
        },
    }

    line.update(
        changes.get(case, {})
    )

    body = SimpleNamespace(
        quantity=(
            None
            if case == "missing_quantity"
            else Decimal(
                "9"
                if case == "excess"
                else "3"
            )
        ),
        occurred_at=(
            None
            if case == "missing_date"
            else datetime.now(timezone.utc)
        ),
    )

    monkeypatch.setattr(
        ledger,
        "one",
        Mock(return_value=line),
    )

    evidence = Mock(
        return_value=dict(
            id=uuid4(),
            project_id=(
                uuid4()
                if case == "wrong_project"
                else line["project_id"]
            ),
        )
    )

    monkeypatch.setattr(
        ledger,
        "evidence_document",
        evidence,
    )

    session = MagicMock()

    session.execute.return_value.mappings.return_value.one.return_value = {
        "fulfilled": Decimal("2"),
        "reused": int(case == "reused"),
    }

    params = {
        "company": uuid4(),
        "target": line["id"],
    }

    if case == "ok":
        plan = ledger.fulfilment_plan(
            session,
            object(),
            body,
            params,
        )

        assert plan["fulfilled_after"] == Decimal("5")

        assert plan["remaining_after"] == Decimal("5")

        assert plan["uom"] == "EA"

    else:
        with pytest.raises(HTTPException) as exc:
            ledger.fulfilment_plan(
                session,
                object(),
                body,
                params,
            )

        assert exc.value.status_code == (
            422
            if case.startswith("missing")
            else 409
        )

        if case in changes or case.startswith("missing"):
            evidence.assert_not_called()


# ============================================================
# END OF BACKEND RELEASE REGRESSION TESTS
# ============================================================
