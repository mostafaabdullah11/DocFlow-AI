
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from sqlalchemy.exc import IntegrityError

from app.api import email_change as change

from app.core.exceptions import (
    AuthenticationError,
    ResourceConflictError,
    register_exception_handlers,
)


@pytest.fixture
def ctx(monkeypatch):

    now = datetime.now(timezone.utc)

    claims = SimpleNamespace(
        company_id=uuid4(),
        user_id=uuid4(),
        session_id=uuid4(),
    )

    user = dict(
        company_id=claims.company_id,
        id=claims.user_id,
        role="EMPLOYEE",
        email="old@example.com",
        password_hash="hash",
        password_changed_at=None,
        mfa_secret_encrypted=b"factor",
    )

    live = MagicMock()

    live.now.return_value = now

    live.verify_password.return_value = True
    live.verify_factor.return_value = True

    session = (
        live.transaction.return_value
        .__enter__.return_value
    )

    session.execute.return_value.scalar_one_or_none.return_value = None

    monkeypatch.setattr(
        change.step_up,
        "active_user",
        lambda *args: user,
    )

    monkeypatch.setattr(
        change.email_gate,
        "configuration",
        lambda _: b"k" * 32,
    )

    deliver = MagicMock()

    monkeypatch.setattr(
        change.email_gate,
        "deliver",
        deliver,
    )

    monkeypatch.setattr(
        change.step_up,
        "revoke_trust",
        MagicMock(),
    )

    monkeypatch.setattr(
        change.step_up,
        "invalidate_challenges",
        MagicMock(),
    )

    return claims, user, live, session, now, deliver


def start_body(email="new@example.com"):

    return change.EmailChangeStart(
        new_email=email,
        current_password="current-password",
        mfa_code="123456",
    )


def challenge_row(ctx, cid, code="654321"):

    claims, user, _, _, now, _ = ctx

    return dict(
        new_email="new@example.com",

        binding_hash=change.binding_hash(
            user,
            claims,
        ),

        code_hash=change.code_hash(
            b"k" * 32,
            cid,
            code,
        ),

        consumed_at=None,
        attempts=0,

        expires_at=now + timedelta(minutes=10),
    )


def statements(session):

    return [
        (
            str(call.args[0]),
            call.args[1],
        )
        for call in session.execute.call_args_list
    ]


def test_start_requires_proof_and_does_not_change_user(ctx):

    claims, user, live, session, _, deliver = ctx

    result = change.start_change(
        claims,
        start_body(),
        None,
        live,
        None,
    )

    live.verify_password.assert_called_once_with(
        "current-password",
        user["password_hash"],
    )

    live.verify_factor.assert_called_once_with(
        session,
        user,
        "123456",
        allow_recovery=False,
    )

    _, email, code = deliver.call_args.args

    assert email == "new@example.com"

    assert len(code) == 6
    assert code.isascii()
    assert code.isdigit()

    insert = next(
        values
        for sql, values in statements(session)
        if "INSERT INTO auth_email_change" in sql
    )

    assert insert["hash"] == change.code_hash(
        b"k" * 32,
        result.challenge_id,
        code,
    )

    assert code not in insert.values()

    assert result.expires_in == 600

    assert not any(
        "UPDATE users" in sql
        for sql, _ in statements(session)
    )

    assert set(result.model_dump()) == {
        "challenge_id",
        "expires_in",
    }


def test_invalid_password_does_not_send(ctx):

    claims, _, live, session, _, deliver = ctx

    live.verify_password.return_value = False

    with pytest.raises(AuthenticationError):

        change.start_change(
            claims,
            start_body(),
            None,
            live,
            None,
        )

    deliver.assert_not_called()

    live.failed_login.assert_called_once()

    live.transaction.return_value.__exit__.assert_called_once_with(
        None,
        None,
        None,
    )

    assert not any(
        "INSERT" in sql
        for sql, _ in statements(session)
    )


def test_same_email_rejected(ctx):

    claims, _, live, _, _, deliver = ctx

    with pytest.raises(ResourceConflictError):

        change.start_change(
            claims,
            start_body("OLD@example.com"),
            None,
            live,
            None,
        )

    deliver.assert_not_called()


def test_resend_cooldown(ctx):

    claims, _, live, session, now, deliver = ctx

    session.execute.return_value.scalar_one_or_none.return_value = now

    with pytest.raises(HTTPException) as exc:

        change.start_change(
            claims,
            start_body(),
            None,
            live,
            None,
        )

    assert exc.value.status_code == 429

    deliver.assert_not_called()

    live.verify_factor.assert_not_called()


@pytest.mark.parametrize(
    "state",
    [
        "expired",
        "consumed",
        "exhausted",
        "wrong_session",
        "changed_factor",
    ],
)
def test_unusable_challenge(ctx, state):

    claims, user, _, _, now, _ = ctx

    row = challenge_row(
        ctx,
        uuid4(),
    )

    if state == "expired":
        row["expires_at"] = now

    elif state == "consumed":
        row["consumed_at"] = now

    elif state == "exhausted":
        row["attempts"] = 5

    elif state == "wrong_session":
        claims.session_id = uuid4()

    else:
        user["mfa_secret_encrypted"] = b"other-factor"

    assert not change.usable(
        row,
        user,
        claims,
        now,
    )


def test_wrong_otp_commits_attempt(ctx):

    claims, _, live, session, _, _ = ctx

    cid = uuid4()

    session.execute.return_value.mappings.return_value.one_or_none.return_value = challenge_row(
        ctx,
        cid,
    )

    body = change.EmailChangeConfirm(
        challenge_id=cid,
        code="111111",
    )

    with pytest.raises(AuthenticationError):

        change.confirm_change(
            claims,
            body,
            None,
            live,
            None,
        )

    assert any(
        "attempts=attempts+1" in sql
        for sql, _ in statements(session)
    )

    assert not any(
        "UPDATE users" in sql
        for sql, _ in statements(session)
    )

    live.failed_login.assert_called_once()

    live.revoke_all.assert_not_called()

    live.transaction.return_value.__exit__.assert_called_once_with(
        None,
        None,
        None,
    )


def test_confirm_updates_verified_email_and_revokes(ctx):

    claims, user, live, session, now, _ = ctx

    cid = uuid4()

    session.execute.return_value.mappings.return_value.one_or_none.return_value = challenge_row(
        ctx,
        cid,
    )

    change.confirm_change(
        claims,
        change.EmailChangeConfirm(
            challenge_id=cid,
            code="654321",
        ),
        None,
        live,
        None,
    )

    sql, values = next(
        (sql, values)
        for sql, values in statements(session)
        if "UPDATE users" in sql
    )

    assert "email_verified_address=:email" in sql

    assert values["email"] == "new@example.com"

    assert values["now"] == now

    assert any(
        "INSERT INTO notifications" in sql
        for sql, _ in statements(session)
    )

    live.revoke_all.assert_called_once_with(
        session,
        user,
        "email_changed",
    )

    change.step_up.revoke_trust.assert_called_once_with(
        session,
        user,
    )

    change.step_up.invalidate_challenges.assert_called_once_with(
        session,
        user,
    )

    live.audit.assert_called_once_with(
        session,
        user,
        None,
        "auth.email_changed",
    )


def test_duplicate_email_conflict_rolls_back(ctx):

    claims, _, live, session, _, _ = ctx

    cid = uuid4()

    row = challenge_row(
        ctx,
        cid,
    )

    query = MagicMock()

    query.mappings.return_value.one_or_none.return_value = row

    original = Exception("unique violation")

    original.diag = SimpleNamespace(
        constraint_name="uq_users_email_ci",
    )

    session.execute.side_effect = [
        query,
        IntegrityError(
            "update",
            {},
            original,
        ),
    ]

    with pytest.raises(ResourceConflictError):

        change.confirm_change(
            claims,
            change.EmailChangeConfirm(
                challenge_id=cid,
                code="654321",
            ),
            None,
            live,
            None,
        )

    live.revoke_all.assert_not_called()

    assert (
        live.transaction.return_value.__exit__.call_args.args[0]
        is IntegrityError
    )


def test_memory_mode_unavailable(monkeypatch):

    monkeypatch.setattr(
        change,
        "get_settings",
        lambda: SimpleNamespace(
            AUTH_STORAGE="memory",
        ),
    )

    app = FastAPI()

    register_exception_handlers(app)

    app.include_router(
        change.router,
        prefix="/users",
    )

    with TestClient(app) as client:

        payload = start_body().model_dump(mode="json")

        payload["current_password"] = "current-password"
        payload["mfa_code"] = "123456"

        assert client.post(
            "/users/me/email/change",
            json=payload,
        ).status_code == 401

        response = client.post(
            "/users/me/email/change",
            json=payload,
            headers={
                "Authorization": "Bearer test-token",
            },
        )

        assert response.status_code == 503
