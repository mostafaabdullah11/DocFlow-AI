import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api import live_copilot
from app.api.live_ledger_actions import (
    ActionInput,
    ConfirmInput,
    canonical_json,
    digest,
    params,
    require_approved_invoice,
    require_verified,
)
from app.schemas.auth import UserRole
from app.services.live_intelligence import (
    check_revision,
    json_value,
    require_editable,
)


COMPANY_ID = UUID("00000000-0000-4000-8000-000000000001")
ACTOR_ID = UUID("00000000-0000-4000-8000-000000000002")
TARGET_ID = UUID("00000000-0000-4000-8000-000000000003")
ACTION_ID = UUID("00000000-0000-4000-8000-000000000004")


def make_user(role=UserRole.ADMIN, actor=ACTOR_ID):
    return SimpleNamespace(
        id=actor,
        company_id=COMPANY_ID,
        role=role,
    )


def make_action(**overrides):
    values = {
        "kind": "PAYMENT",
        "target_id": TARGET_ID,
        "amount": "125.50",
        "note": "Verified financial evidence",
        "verified": True,
        "idempotency_key": ACTION_ID,
    }

    values.update(overrides)

    return ActionInput(**values)


# COPILOT PERMISSIONS


@pytest.mark.parametrize(
    "role",
    list(UserRole),
)
def test_document_intent_available_to_all_roles(role):
    assert live_copilot.permitted(
        make_user(role),
        "find_documents",
    )


@pytest.mark.parametrize(
    "role,allowed",
    [
        (UserRole.OWNER, True),
        (UserRole.ADMIN, True),
        (UserRole.MANAGER, True),
        (UserRole.EMPLOYEE, False),
    ],
)
def test_financial_intent_permission(role, allowed):
    user = make_user(role)

    assert live_copilot.permitted(
        user,
        "total_spend",
    ) is allowed

    assert live_copilot.own_documents_only(
        user
    ) is not allowed


def test_employee_suggestions_exclude_financial_queries():
    answers = SimpleNamespace(
        EXAMPLES={
            "find_documents": {
                "en": "Find documents",
                "ar": "ابحث عن المستندات",
            },
            "total_spend": {
                "en": "Total spend",
                "ar": "إجمالي الإنفاق",
            },
            "unsupported": {
                "en": "Unknown",
                "ar": "غير معروف",
            },
        }
    )

    result = live_copilot.suggestion_list(
        make_user(UserRole.EMPLOYEE),
        answers,
    )

    assert [item["intent"] for item in result] == [
        "find_documents",
    ]


@pytest.mark.parametrize(
    "intent,slots,expected",
    [
        ("total_spend", {"currency": "EGP"}, True),
        ("total_spend", {"unknown": "value"}, False),
        ("supplier_profile", {}, False),
        ("supplier_profile", {"supplier": {"id": "s1"}}, True),
        ("compare_periods", {}, False),
        (
            "compare_periods",
            {"period": {"compare_to": "previous"}},
            True,
        ),
        ("remaining_to_invoice", {}, False),
        (
            "remaining_to_invoice",
            {"document_number": "PO-100"},
            True,
        ),
        (
            "documents_by_status",
            {"status": "APPROVED"},
            True,
        ),
        (
            "documents_by_status",
            {"status": "INVALID"},
            False,
        ),
        (
            "anomalies",
            {"risk_level": "HIGH"},
            True,
        ),
        (
            "find_documents",
            {"risk_level": "HIGH"},
            False,
        ),
        (
            "monthly_trend",
            {"period": {"compare_to": "previous"}},
            False,
        ),
    ],
)
def test_supported_copilot_filters(intent, slots, expected):
    assert live_copilot.valid_filters(
        intent,
        slots,
    ) is expected


@pytest.mark.parametrize(
    "requested,expected",
    [
        (-5, 1),
        (0, 1),
        (5, 5),
        (100, 20),
    ],
)
def test_query_limit_is_bounded(requested, expected):
    result = live_copilot.build_params(
        make_user(),
        {"top_n": requested},
    )

    assert result["top_n"] == expected

    assert result["company"] == COMPANY_ID
    assert result["actor"] == ACTOR_ID


def test_employee_query_remains_tenant_and_owner_scoped():
    result = live_copilot.build_params(
        make_user(UserRole.EMPLOYEE),
        {
            "period": {
                "start": "2026-01-01",
                "end": "2026-12-31",
            },
            "status": "NEEDS_REVIEW",
            "currency": "EGP",
            "supplier": {"id": "supplier-1"},
        },
    )

    assert result["company"] == COMPANY_ID
    assert result["actor"] == ACTOR_ID
    assert result["own_only"] is True
    assert result["start"] == date(2026, 1, 1)
    assert result["end"] == date(2026, 12, 31)
    assert result["status"] == "PENDING_REVIEW"
    assert result["currency"] == "EGP"
    assert result["supplier_id"] == "supplier-1"


# COPILOT RATE LIMIT


def test_rate_limit_is_isolated_per_actor_and_expires(monkeypatch):
    clock = [100.0]

    monkeypatch.setattr(
        live_copilot,
        "rate_buckets",
        {},
    )

    monkeypatch.setattr(
        live_copilot,
        "monotonic",
        lambda: clock[0],
    )

    user = make_user()

    for _ in range(live_copilot.RATE_LIMIT):
        live_copilot.rate_limit(user)

    with pytest.raises(HTTPException) as error:
        live_copilot.rate_limit(user)

    assert error.value.status_code == 429
    assert error.value.headers == {
        "Retry-After": "60",
    }

    second_user = make_user(
        actor=TARGET_ID,
    )

    live_copilot.rate_limit(second_user)

    clock[0] += live_copilot.RATE_WINDOW

    live_copilot.rate_limit(user)


# FINANCIAL CHARTS


def test_mixed_currencies_never_share_one_chart():
    rows = [
        {
            "currency": "EGP",
            "month": "2026-01",
            "gross": Decimal("100.00"),
        },
        {
            "currency": "USD",
            "month": "2026-02",
            "gross": Decimal("50.00"),
        },
    ]

    assert live_copilot.build_chart(
        "monthly_trend",
        rows,
    ) is None


def test_monthly_chart_preserves_exact_amounts():
    result = live_copilot.build_chart(
        "monthly_trend",
        [
            {
                "currency": "EGP",
                "month": "2026-01",
                "gross": Decimal("125.50"),
            },
            {
                "currency": "EGP",
                "month": "2026-02",
                "gross": Decimal("200.25"),
            },
        ],
    )

    assert result == {
        "type": "line",
        "currency": "EGP",
        "x": ["2026-01", "2026-02"],
        "y": ["125.50", "200.25"],
    }


def test_citations_are_unique_and_exclude_missing_documents():
    result = live_copilot.document_citations(
        [
            {
                "document_id": TARGET_ID,
                "number": "INV-100",
            },
            {
                "document_id": TARGET_ID,
                "number": "Duplicate citation",
            },
            {
                "document_id": None,
            },
            {
                "document_id": ACTOR_ID,
            },
        ],
    )

    assert result == [
        {
            "document_id": str(TARGET_ID),
            "label": "INV-100",
        },
        {
            "document_id": str(ACTOR_ID),
            "label": "Source document",
        },
    ]


# HUMAN CONFIRMATION


def test_financial_action_requires_human_verification():
    with pytest.raises(HTTPException) as error:
        require_verified(
            make_action(verified=False)
        )

    assert error.value.status_code == 422


def test_future_actual_financial_event_is_rejected():
    with pytest.raises(HTTPException) as error:
        require_verified(
            make_action(
                occurred_at=datetime.now(timezone.utc)
                + timedelta(days=1),
            )
        )

    assert error.value.status_code == 422


def test_verified_historical_action_is_accepted():
    require_verified(
        make_action(
            occurred_at=datetime.now(timezone.utc)
            - timedelta(days=1),
        )
    )


@pytest.mark.parametrize(
    "amount",
    ["0", "-1", "1.001", "NaN", "Infinity"],
)
def test_invalid_financial_amounts_are_rejected(amount):
    with pytest.raises(ValidationError):
        make_action(amount=amount)


def test_ledger_parameters_use_authenticated_tenant():
    result = params(
        make_user(),
        make_action(),
    )

    assert result["company"] == COMPANY_ID
    assert result["actor"] == ACTOR_ID
    assert result["target"] == TARGET_ID
    assert result["amount"] == Decimal("125.50")
    assert result["key"] == str(ACTION_ID)


def test_preview_digest_is_independent_of_dictionary_order():
    action = make_action()

    assert digest(
        action,
        {"a": 1, "b": 2},
    ) == digest(
        action,
        {"b": 2, "a": 1},
    )


def test_preview_digest_changes_after_amount_change():
    plan = {"remaining": "500.00"}

    assert digest(
        make_action(amount="100.00"),
        plan,
    ) != digest(
        make_action(amount="101.00"),
        plan,
    )


def test_preview_digest_changes_after_plan_change():
    action = make_action()

    assert digest(
        action,
        {"remaining": "500.00"},
    ) != digest(
        action,
        {"remaining": "499.00"},
    )


def test_confirm_digest_matches_original_preview():
    action = make_action()

    plan = {"remaining": "500.00"}

    preview = digest(action, plan)

    confirmation = ConfirmInput(
        **action.model_dump(),
        preview_digest=preview,
    )

    assert digest(confirmation, plan) == preview


# INVOICE PRECONDITIONS


def approved_invoice():
    return {
        "status": "APPROVED",
        "archived_at": None,
        "total_amount": Decimal("500.00"),
        "currency": "EGP",
        "counterparty_id": TARGET_ID,
        "tax_id": "123456789",
    }


def test_complete_approved_invoice_is_accepted():
    require_approved_invoice(
        approved_invoice()
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "PENDING_REVIEW"),
        ("archived_at", "2026-01-01"),
        ("total_amount", None),
        ("currency", ""),
        ("counterparty_id", None),
        ("tax_id", None),
    ],
)
def test_incomplete_invoice_cannot_be_posted(field, value):
    invoice = approved_invoice()

    invoice[field] = value

    with pytest.raises(HTTPException) as error:
        require_approved_invoice(invoice)

    assert error.value.status_code == 409


# REVISION CONTROL


@pytest.mark.parametrize(
    "status",
    ["PENDING_REVIEW", "REVIEWED"],
)
def test_editable_document_states(status):
    require_editable({
        "status": status,
        "archived_at": None,
    })


@pytest.mark.parametrize(
    "status,archived_at",
    [
        ("APPROVED", None),
        ("REJECTED", None),
        ("REVIEWED", "2026-01-01"),
    ],
)
def test_noneditable_documents_are_rejected(
    status,
    archived_at,
):
    with pytest.raises(HTTPException) as error:
        require_editable({
            "status": status,
            "archived_at": archived_at,
        })

    assert error.value.status_code == 409


def test_stale_revision_cannot_overwrite_document():
    with pytest.raises(HTTPException) as error:
        check_revision(
            {"updated_at": "revision-2"},
            "revision-1",
        )

    assert error.value.status_code == 409


def test_current_revision_is_accepted():
    check_revision(
        {"updated_at": "revision-2"},
        "revision-2",
    )


def test_financial_json_preserves_decimal_and_unicode():
    result = canonical_json({
        "amount": Decimal("125.50"),
        "name": "فاتورة",
    })

    assert json.loads(result) == {
        "amount": "125.50",
        "name": "فاتورة",
    }


@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_nonfinite_analysis_json_is_rejected(value):
    with pytest.raises(ValueError):
        json_value({"amount": value})