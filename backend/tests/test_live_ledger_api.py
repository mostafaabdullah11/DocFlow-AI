from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import live_ledger_actions as ledger
from app.api.workflow import workflow_user
from app.core.exceptions import register_exception_handlers
from app.schemas.auth import UserRole


@pytest.fixture
def environment(monkeypatch):
    user = SimpleNamespace(
        id=uuid4(),
        company_id=uuid4(),
        role=UserRole.ADMIN,
    )

    session = MagicMock()

    @contextmanager
    def scoped(actor):
        assert actor.company_id == user.company_id
        assert actor.id == user.id
        yield session

    scope = Mock(side_effect=scoped)

    lock = Mock()

    plan = {
        "currency": "EGP",
        "amount": Decimal("125.50"),
        "outstanding_after": Decimal("224.50"),
        "evidence": {
            "sha256": "private-document-hash",
            "has_manual_source": True,
        },
    }

    build = Mock(return_value=plan)

    existing = Mock(return_value=None)

    audit = Mock(return_value=uuid4())

    monkeypatch.setattr(ledger, "scoped", scope)
    monkeypatch.setattr(ledger, "lock_company", lock)
    monkeypatch.setattr(ledger, "build_plan", build)
    monkeypatch.setattr(ledger, "existing_action", existing)
    monkeypatch.setattr(ledger, "audit_event", audit)

    writers = {}

    for name in (
        "insert_payment",
        "insert_fulfilment",
        "insert_reversal",
        "insert_credit",
        "apply_version",
    ):
        writer = Mock()
        monkeypatch.setattr(ledger, name, writer)
        writers[name] = writer

    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(ledger.router)
    app.dependency_overrides[workflow_user] = lambda: user

    with TestClient(app) as client:
        yield SimpleNamespace(
            client=client,
            user=user,
            session=session,
            scope=scope,
            lock=lock,
            plan=plan,
            build=build,
            existing=existing,
            audit=audit,
            writers=writers,
        )


@pytest.fixture
def payment():
    return {
        "kind": "PAYMENT",
        "target_id": str(uuid4()),
        "evidence_document_id": str(uuid4()),
        "amount": "125.50",
        "note": "Verified against original financial evidence.",
        "verified": True,
        "idempotency_key": str(uuid4()),
    }


def preview(env, body):
    result = env.client.post(
        "/ledger/actions/preview",
        json=body,
    )

    assert result.status_code == 200, result.text

    return result.json()


def confirm(env, body, preview_digest):
    return env.client.post(
        "/ledger/actions/confirm",
        json={
            **body,
            "preview_digest": preview_digest,
        },
    )


def assert_no_postings(env):
    env.audit.assert_not_called()

    for writer in env.writers.values():
        writer.assert_not_called()


def test_employee_cannot_preview_financial_actions(
    environment, payment
):
    env = environment
    env.user.role = UserRole.EMPLOYEE

    response = env.client.post(
        "/ledger/actions/preview",
        json=payment,
    )

    assert response.status_code == 403

    env.scope.assert_not_called()
    env.build.assert_not_called()

    assert_no_postings(env)


def test_employee_cannot_confirm_financial_actions(
    environment, payment
):
    env = environment
    env.user.role = UserRole.EMPLOYEE

    response = confirm(env, payment, "a" * 64)

    assert response.status_code == 403

    env.scope.assert_not_called()

    assert_no_postings(env)


@pytest.mark.parametrize(
    "field,value",
    [
        ("amount", "0"),
        ("amount", "-100"),
        ("amount", "1.123"),
        ("amount", "NaN"),
        ("amount", "Infinity"),
        ("note", "short"),
        ("target_id", "invalid"),
        ("idempotency_key", "invalid"),
        ("kind", "UNSUPPORTED"),
    ],
)
def test_invalid_action_payload_is_rejected(
    environment, payment, field, value
):
    env = environment

    response = env.client.post(
        "/ledger/actions/preview",
        json={**payment, field: value},
    )

    assert response.status_code == 422

    env.build.assert_not_called()

    assert_no_postings(env)


def test_client_cannot_override_company_scope(
    environment, payment
):
    env = environment

    response = env.client.post(
        "/ledger/actions/preview",
        json={
            **payment,
            "company_id": str(uuid4()),
        },
    )

    assert response.status_code == 422

    env.scope.assert_not_called()


def test_preview_is_read_only_and_hides_internal_hashes(
    environment, payment
):
    env = environment

    response = env.client.post(
        "/ledger/actions/preview",
        json=payment,
    )

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "private, no-store"

    result = response.json()

    assert result["posted"] is False
    assert result["kind"] == "PAYMENT"

    assert result["impact"]["amount"] == "125.50"
    assert result["impact"]["outstanding_after"] == "224.50"

    assert result["impact"]["evidence"] == {}

    assert len(result["preview_digest"]) == 64

    env.lock.assert_called_once_with(
        env.session,
        env.user.company_id,
    )

    parameters = env.build.call_args.args[3]

    assert parameters["company"] == env.user.company_id
    assert parameters["actor"] == env.user.id
    assert parameters["amount"] == Decimal("125.50")

    assert_no_postings(env)


def test_confirmation_requires_human_verification(
    environment, payment
):
    env = environment

    response = confirm(
        env,
        {**payment, "verified": False},
        "a" * 64,
    )

    assert response.status_code == 422

    env.scope.assert_not_called()

    assert_no_postings(env)


def test_stale_financial_preview_cannot_be_confirmed(
    environment, payment
):
    env = environment

    original = preview(env, payment)

    env.build.return_value = {
        **env.plan,
        "outstanding_after": Decimal("200.00"),
    }

    response = confirm(
        env,
        payment,
        original["preview_digest"],
    )

    assert response.status_code == 409
    assert "Financial state changed" in response.text

    assert_no_postings(env)


def test_changed_amount_invalidates_preview(
    environment, payment
):
    env = environment

    original = preview(env, payment)

    response = confirm(
        env,
        {**payment, "amount": "130.00"},
        original["preview_digest"],
    )

    assert response.status_code == 409

    assert_no_postings(env)


@pytest.mark.parametrize(
    "kind,expected_writer",
    [
        ("PAYMENT", "insert_payment"),
        ("FULFILMENT", "insert_fulfilment"),
        ("REVERSAL", "insert_reversal"),
        ("CREDIT", "insert_credit"),
        ("AMENDMENT", "apply_version"),
        ("CANCELLATION", "apply_version"),
    ],
)
def test_confirmation_dispatches_one_authorized_operation(
    environment, payment, kind, expected_writer
):
    env = environment

    body = {
        **payment,
        "kind": kind,
    }

    original = preview(env, body)

    response = confirm(
        env,
        body,
        original["preview_digest"],
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert result["posted"] is True
    assert result["replayed"] is False
    assert result["kind"] == kind

    env.audit.assert_called_once()

    details = env.audit.call_args.args[6]

    assert details["idempotency_key"] == body["idempotency_key"]
    assert details["preview_digest"] == original["preview_digest"]
    assert details["result"] == result

    for name, writer in env.writers.items():
        if name == expected_writer:
            writer.assert_called_once()
        else:
            writer.assert_not_called()


@pytest.mark.parametrize(
    "kind",
    ["AMENDMENT", "CANCELLATION"],
)
def test_manager_cannot_apply_order_version_changes(
    environment, payment, kind
):
    env = environment

    env.user.role = UserRole.MANAGER

    response = confirm(
        env,
        {**payment, "kind": kind},
        "a" * 64,
    )

    assert response.status_code == 403

    env.build.assert_not_called()

    assert_no_postings(env)


def test_idempotent_replay_does_not_post_again(
    environment, payment
):
    env = environment

    event_id = str(uuid4())

    env.existing.return_value = {
        "kind": "PAYMENT",
        "event_id": event_id,
        "posted": True,
        "replayed": True,
    }

    response = confirm(
        env,
        payment,
        "a" * 64,
    )

    assert response.status_code == 200

    assert response.json()["event_id"] == event_id
    assert response.json()["replayed"] is True

    env.build.assert_not_called()

    assert_no_postings(env)


def test_malformed_preview_digest_is_rejected(
    environment, payment
):
    env = environment

    response = confirm(
        env,
        payment,
        "invalid-digest",
    )

    assert response.status_code == 422

    env.scope.assert_not_called()

    assert_no_postings(env)