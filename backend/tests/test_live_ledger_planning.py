from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api import live_ledger_actions as ledger
from app.schemas.auth import UserRole


D = Decimal


@pytest.fixture
def environment(monkeypatch):
    user = SimpleNamespace(
        id=uuid4(),
        company_id=uuid4(),
        role=UserRole.ADMIN,
    )

    session = MagicMock()

    counterparty = uuid4()
    project = uuid4()
    target = uuid4()
    evidence_id = uuid4()

    invoice = {
        "id": target,
        "document_id": uuid4(),
        "status": "APPROVED",
        "archived_at": None,
        "currency": "EGP",
        "total_amount": D("500.00"),
        "counterparty_id": counterparty,
        "tax_id": "123456789",
    }

    evidence = {
        "id": evidence_id,
        "status": "APPROVED",
        "archived_at": None,
        "doc_type": "PAYMENT_CONFIRMATION",
        "counterparty_id": counterparty,
        "project_id": project,
        "has_manual_source": True,
    }

    balance = {
        "invoice_gross": D("500.00"),
        "allocated_gross": D("500.00"),
        "credited_gross": D("0.00"),
        "paid_gross": D("150.00"),
        "outstanding_gross": D("350.00"),
    }

    line = {
        "id": target,
        "quantity": D("10.000"),
        "uom": "EA",
        "is_effective": True,
        "version_status": "EFFECTIVE",
        "document_status": "APPROVED",
        "archived_at": None,
        "counterparty_id": counterparty,
        "project_id": project,
    }

    monkeypatch.setattr(
        ledger,
        "invoice_record",
        Mock(return_value=invoice),
    )

    monkeypatch.setattr(
        ledger,
        "invoice_balance",
        Mock(return_value=balance),
    )

    session.execute.return_value.scalar_one.return_value = False

    session.execute.return_value.mappings.return_value.one.return_value = {
        "fulfilled": D("4.000"),
        "reused": 0,
    }

    def action(kind="PAYMENT", **changes):
        values = {
            "kind": kind,
            "target_id": target,
            "evidence_document_id": evidence_id,
            "amount": "125.50",
            "quantity": "2.000",
            "occurred_at": datetime(
                2026, 1, 1,
                tzinfo=timezone.utc,
            ),
            "note": "Reviewed against independently verified evidence.",
            "verified": True,
            "idempotency_key": uuid4(),
        }

        values.update(changes)

        return ledger.ActionInput(**values)

    return SimpleNamespace(
        user=user,
        session=session,
        invoice=invoice,
        evidence=evidence,
        balance=balance,
        line=line,
        action=action,
    )


def payment_plan(env, **changes):
    body = env.action(**changes)

    return ledger.payment_plan(
        env.session,
        env.user,
        body,
        ledger.params(env.user, body),
    )


def fulfilment_plan(env, **changes):
    body = env.action(
        kind="FULFILMENT",
        **changes,
    )

    return ledger.fulfilment_plan(
        env.session,
        env.user,
        body,
        ledger.params(env.user, body),
    )


def test_payment_reduces_outstanding_by_exact_decimal(
    environment, monkeypatch
):
    env = environment

    evidence_lookup = Mock(
        return_value=env.evidence
    )

    monkeypatch.setattr(
        ledger,
        "evidence_document",
        evidence_lookup,
    )

    result = payment_plan(env)

    assert result["amount"] == D("125.50")
    assert result["currency"] == "EGP"

    assert result["outstanding_after"] == D("224.50")

    assert evidence_lookup.call_args.kwargs == {
        "manual_required": True,
    }

    assert evidence_lookup.call_args.args[2] == {
        "PAYMENT_CONFIRMATION",
        "OTHER",
    }


def test_payment_exactly_settles_outstanding(
    environment, monkeypatch
):
    env = environment

    monkeypatch.setattr(
        ledger,
        "evidence_document",
        Mock(return_value=env.evidence),
    )

    result = payment_plan(
        env,
        amount="350.00",
    )

    assert result["outstanding_after"] == D("0.00")


def test_payment_cannot_exceed_outstanding(
    environment, monkeypatch
):
    env = environment

    monkeypatch.setattr(
        ledger,
        "evidence_document",
        Mock(return_value=env.evidence),
    )

    with pytest.raises(HTTPException) as error:
        payment_plan(
            env,
            amount="350.01",
        )

    assert error.value.status_code == 409

    assert "exceeds" in error.value.detail


@pytest.mark.parametrize(
    "field",
    ["amount", "occurred_at"],
)
def test_payment_requires_amount_and_date(
    environment, field
):
    env = environment

    with pytest.raises(HTTPException) as error:
        payment_plan(
            env,
            **{field: None},
        )

    assert error.value.status_code == 422

    env.session.execute.assert_not_called()


def test_payment_evidence_cannot_be_reused(
    environment, monkeypatch
):
    env = environment

    monkeypatch.setattr(
        ledger,
        "evidence_document",
        Mock(return_value=env.evidence),
    )

    env.session.execute.return_value.scalar_one.return_value = True

    with pytest.raises(HTTPException) as error:
        payment_plan(env)

    assert error.value.status_code == 409

    assert "already used" in error.value.detail


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "PENDING_REVIEW"),
        ("archived_at", "2026-01-01"),
        ("doc_type", "INVOICE"),
        ("counterparty_id", None),
    ],
)
def test_invalid_payment_evidence_is_rejected(
    environment, monkeypatch, field, value
):
    env = environment

    env.evidence[field] = value

    monkeypatch.setattr(
        ledger,
        "one",
        Mock(return_value=env.evidence),
    )

    with pytest.raises(HTTPException) as error:
        payment_plan(env)

    assert error.value.status_code == 409

    env.session.execute.assert_not_called()


def test_payment_email_alone_is_not_verified_evidence(
    environment, monkeypatch
):
    env = environment

    env.evidence["has_manual_source"] = False

    monkeypatch.setattr(
        ledger,
        "one",
        Mock(return_value=env.evidence),
    )

    with pytest.raises(HTTPException) as error:
        payment_plan(env)

    assert error.value.status_code == 409

    assert "An email alone is not sufficient" in error.value.detail


def test_missing_supporting_document_is_rejected(
    environment,
):
    env = environment

    with pytest.raises(HTTPException) as error:
        payment_plan(
            env,
            evidence_document_id=None,
        )

    assert error.value.status_code == 422


@pytest.fixture
def delivery(environment, monkeypatch):
    env = environment

    env.evidence["doc_type"] = "DELIVERY_NOTE"

    monkeypatch.setattr(
        ledger,
        "one",
        Mock(return_value=env.line),
    )

    monkeypatch.setattr(
        ledger,
        "evidence_document",
        Mock(return_value=env.evidence),
    )

    return env


def test_delivery_changes_quantities_not_monetary_balance(
    delivery,
):
    env = delivery

    result = fulfilment_plan(env)

    assert result["quantity"] == D("2.000")
    assert result["fulfilled_before"] == D("4.000")
    assert result["fulfilled_after"] == D("6.000")
    assert result["remaining_after"] == D("4.000")
    assert result["uom"] == "EA"

    assert "outstanding_after" not in result


def test_delivery_can_complete_remaining_quantity(
    delivery,
):
    result = fulfilment_plan(
        delivery,
        quantity="6.000",
    )

    assert result["fulfilled_after"] == D("10.000")
    assert result["remaining_after"] == D("0.000")


def test_delivery_cannot_exceed_remaining_quantity(
    delivery,
):
    with pytest.raises(HTTPException) as error:
        fulfilment_plan(
            delivery,
            quantity="6.001",
        )

    assert error.value.status_code == 409

    assert "remaining quantity" in error.value.detail


@pytest.mark.parametrize(
    "field,value",
    [
        ("is_effective", False),
        ("version_status", "DRAFT"),
        ("document_status", "REVIEWED"),
        ("archived_at", "2026-01-01"),
    ],
)
def test_delivery_requires_approved_effective_po(
    delivery, field, value
):
    delivery.line[field] = value

    with pytest.raises(HTTPException) as error:
        fulfilment_plan(delivery)

    assert error.value.status_code == 409


def test_delivery_project_must_match(delivery):
    delivery.evidence["project_id"] = uuid4()

    with pytest.raises(HTTPException) as error:
        fulfilment_plan(delivery)

    assert error.value.status_code == 409

    assert "project does not match" in error.value.detail


def test_delivery_evidence_cannot_be_recorded_twice(
    delivery,
):
    delivery.session.execute.return_value.mappings.return_value.one.return_value = {
        "fulfilled": D("4.000"),
        "reused": 1,
    }

    with pytest.raises(HTTPException) as error:
        fulfilment_plan(delivery)

    assert error.value.status_code == 409

    assert "already recorded" in error.value.detail


@pytest.mark.parametrize(
    "field",
    ["quantity", "occurred_at"],
)
def test_delivery_requires_quantity_and_date(
    delivery, field
):
    with pytest.raises(HTTPException) as error:
        fulfilment_plan(
            delivery,
            **{field: None},
        )

    assert error.value.status_code == 422


@pytest.fixture
def reversal(environment, monkeypatch):
    env = environment

    allocation = {
        "id": uuid4(),
        "invoice_id": env.invoice["id"],
    }

    original = {
        "event_kind": "INVOICE",
        "signed_gross": D("200.00"),
        "signed_quantity": D("2.000"),
        "currency": "EGP",
    }

    monkeypatch.setattr(
        ledger,
        "allocation_record",
        Mock(return_value=allocation),
    )

    monkeypatch.setattr(
        ledger,
        "original_event",
        Mock(return_value=original),
    )

    env.original = original

    return env


def reverse(env):
    body = env.action(
        kind="REVERSAL",
    )

    return ledger.reversal_plan(
        env.session,
        env.user,
        body,
        ledger.params(env.user, body),
    )


def test_invoice_reversal_preserves_payment_history(
    reversal,
):
    result = reverse(reversal)

    assert result["allocated_after"] == D("300.00")
    assert result["credited_after"] == D("0.00")

    assert result["outstanding_after"] == D("350.00")

    assert result["gross_adjustment"] == D("-200.00")
    assert result["quantity_adjustment"] == D("-2.000")

    assert reversal.balance["paid_gross"] == D("150.00")


def test_active_credits_block_invoice_reversal(
    reversal,
):
    reversal.balance["credited_gross"] = D("50.00")

    with pytest.raises(HTTPException) as error:
        reverse(reversal)

    assert error.value.status_code == 409

    assert "active credit adjustments" in error.value.detail


def test_reversal_cannot_create_negative_allocation(
    reversal,
):
    reversal.balance["allocated_gross"] = D("100.00")

    with pytest.raises(HTTPException) as error:
        reverse(reversal)

    assert error.value.status_code == 409

    assert "inconsistent invoice balance" in error.value.detail


def test_credit_reversal_restores_invoice_outstanding(
    reversal,
):
    reversal.original["event_kind"] = "CREDIT"
    reversal.original["signed_gross"] = D("-50.00")
    reversal.original["signed_quantity"] = D("-1.000")

    reversal.balance["credited_gross"] = D("50.00")
    reversal.balance["outstanding_gross"] = D("300.00")

    result = reverse(reversal)

    assert result["allocated_after"] == D("500.00")
    assert result["credited_after"] == D("0.00")
    assert result["outstanding_after"] == D("350.00")

    assert result["gross_adjustment"] == D("50.00")


def test_credit_reversal_cannot_exceed_active_credits(
    reversal,
):
    reversal.original["event_kind"] = "CREDIT"
    reversal.original["signed_gross"] = D("-100.00")

    reversal.balance["credited_gross"] = D("50.00")

    with pytest.raises(HTTPException) as error:
        reverse(reversal)

    assert error.value.status_code == 409