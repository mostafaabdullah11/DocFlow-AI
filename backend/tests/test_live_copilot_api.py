from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import live_copilot as copilot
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
        yield session

    query = SimpleNamespace(
        language="en",
        intent="find_documents",
        intent_confidence=0.95,
        slots={},
        reason=None,
    )

    nlu = SimpleNamespace(
        parse=Mock(return_value=query),
    )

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
        },

        render=Mock(
            return_value={
                "text": "Unsupported request.",
            },
        ),
    )

    document_id = uuid4()

    records = [
        {
            "document_id": document_id,
            "number": "INV-100",
            "currency": "EGP",
            "gross": "500.00",
        },
    ]

    mocks = {
        "scoped": Mock(side_effect=scoped),
        "rate_limit": Mock(),
        "ai_packages": Mock(return_value=(nlu, answers)),
        "supplier_context": Mock(return_value=[]),
        "audit_query": Mock(),
        "execute": Mock(
            return_value=(
                records,
                1,
                "POSTGRESQL_DOCUMENTS",
                "Stored document evidence.",
            ),
        ),
        "render_answer": Mock(
            return_value="One matching invoice.",
        ),
    }

    for name, value in mocks.items():
        monkeypatch.setattr(copilot, name, value)

    app = FastAPI()

    register_exception_handlers(app)
    app.include_router(copilot.router)

    app.dependency_overrides[workflow_user] = lambda: user

    with TestClient(app) as client:
        yield SimpleNamespace(
            client=client,
            user=user,
            session=session,
            query=query,
            nlu=nlu,
            answers=answers,
            records=records,
            document_id=document_id,
            mocks=mocks,
        )


@pytest.mark.parametrize(
    "question",
    ["", "   ", "x" * 501],
)
def test_invalid_questions_rejected_before_processing(
    environment, question
):
    env = environment

    response = env.client.post(
        "/copilot/query",
        json={"question": question},
    )

    assert response.status_code == 422

    env.nlu.parse.assert_not_called()

    env.mocks["execute"].assert_not_called()


def test_employee_only_receives_permitted_suggestions(
    environment,
):
    env = environment

    env.user.role = UserRole.EMPLOYEE

    response = env.client.get(
        "/copilot/suggestions"
    )

    assert response.status_code == 200

    assert response.headers["Cache-Control"] == "private, no-store"

    assert [
        item["intent"]
        for item in response.json()
    ] == ["find_documents"]


def test_admin_receives_financial_suggestions(environment):
    env = environment

    response = env.client.get(
        "/copilot/suggestions"
    )

    assert response.status_code == 200

    intents = {
        item["intent"]
        for item in response.json()
    }

    assert intents == {
        "find_documents",
        "total_spend",
    }


@pytest.mark.parametrize(
    "intent,confidence",
    [
        ("UNSUPPORTED", 0.95),
        ("find_documents", 0.40),
    ],
)
def test_unsupported_query_never_executes_financial_sql(
    environment, intent, confidence
):
    env = environment

    env.query.intent = intent
    env.query.intent_confidence = confidence

    response = env.client.post(
        "/copilot/query",
        json={
            "question": "Unsupported operation",
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["intent"] == "UNSUPPORTED"
    assert result["source"] == "NONE"
    assert result["total"] == 0
    assert result["data"] == []
    assert result["citations"] == []
    assert result["chart_spec"] is None

    env.mocks["execute"].assert_not_called()

    env.mocks["audit_query"].assert_called_once()


def test_employee_financial_query_returns_403(
    environment,
):
    env = environment

    env.user.role = UserRole.EMPLOYEE
    env.query.intent = "total_spend"

    response = env.client.post(
        "/copilot/query",
        json={
            "question": "Show company spending",
        },
    )

    assert response.status_code == 403

    env.mocks["execute"].assert_not_called()

    env.mocks["render_answer"].assert_not_called()


@pytest.mark.parametrize("language", ["en", "ar"])
def test_invalid_filters_return_no_financial_data(
    environment, language
):
    env = environment

    env.query.language = language
    env.query.intent = "total_spend"

    env.query.slots = {
        "unsupported_filter": "value",
    }

    response = env.client.post(
        "/copilot/query",
        json={
            "question": "Financial query",
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["source"] == "UNAVAILABLE"
    assert result["language"] == language
    assert result["data"] == []
    assert result["total"] == 0

    env.mocks["execute"].assert_not_called()

    env.mocks["audit_query"].assert_called_once()


def test_employee_document_search_keeps_owner_scope(
    environment,
):
    env = environment

    env.user.role = UserRole.EMPLOYEE

    response = env.client.post(
        "/copilot/query",
        json={
            "question": "Find my invoices",
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 1

    assert result["answer_text"] == (
        "One matching invoice."
    )

    assert result["data"][0]["document_id"] == str(
        env.document_id
    )

    assert result["citations"] == [
        {
            "document_id": str(env.document_id),
            "label": "INV-100",
        },
    ]

    _, intent, _, parameters = (
        env.mocks["execute"].call_args.args
    )

    assert intent == "find_documents"

    assert parameters["company"] == env.user.company_id
    assert parameters["actor"] == env.user.id
    assert parameters["own_only"] is True

    env.mocks["audit_query"].assert_called_once()

    assert response.headers["Cache-Control"] == "private, no-store"


def test_manager_financial_query_is_company_scoped(
    environment,
):
    env = environment

    env.user.role = UserRole.MANAGER
    env.query.intent = "total_spend"

    env.query.slots = {
        "currency": "EGP",
    }

    response = env.client.post(
        "/copilot/query",
        json={
            "question": "Total spending in EGP",
        },
    )

    assert response.status_code == 200

    params = env.mocks["execute"].call_args.args[3]

    assert params["company"] == env.user.company_id
    assert params["own_only"] is False
    assert params["currency"] == "EGP"


def test_document_result_count_is_not_exposed_in_each_row(
    monkeypatch,
):
    session = MagicMock()

    records = [
        {
            "document_id": uuid4(),
            "number": "INV-100",
            "result_count": 15,
        },
    ]

    rows = Mock(return_value=records)

    monkeypatch.setattr(copilot, "rows", rows)

    parameters = {
        "company": uuid4(),
        "actor": uuid4(),
        "own_only": True,
    }

    result, total, source, explanation = copilot.execute(
        session,
        "find_documents",
        {},
        parameters,
    )

    assert total == 15
    assert source == "POSTGRESQL_DOCUMENTS"

    assert "result_count" not in result[0]

    assert "own uploaded records" in explanation

    assert rows.call_args.args[2] == {
        **parameters,
        "mode": "find_documents",
    }


@pytest.mark.parametrize(
    "intent,source",
    [
        (
            "remaining_to_invoice",
            "POSTGRESQL_PO_VERSIONS",
        ),
        (
            "amendment_history",
            "POSTGRESQL_PO_VERSIONS",
        ),
        (
            "total_spend",
            "POSTED_RECONCILIATION_LEDGER",
        ),
        (
            "monthly_trend",
            "POSTED_RECONCILIATION_LEDGER",
        ),
        (
            "top_suppliers",
            "POSTED_RECONCILIATION_LEDGER",
        ),
        (
            "supplier_profile",
            "POSTED_RECONCILIATION_LEDGER",
        ),
    ],
)
def test_whitelisted_query_dispatch(
    monkeypatch, intent, source
):
    session = MagicMock()

    records = [
        {
            "currency": "EGP",
            "gross": "500.00",
        },
    ]

    rows = Mock(return_value=records)

    monkeypatch.setattr(copilot, "rows", rows)

    params = {
        "company": uuid4(),
        "actor": uuid4(),
        "own_only": False,
    }

    result, total, actual_source, explanation = (
        copilot.execute(
            session,
            intent,
            {},
            params,
        )
    )

    assert result == records
    assert total == 1
    assert actual_source == source
    assert explanation

    rows.assert_called_once()

    assert rows.call_args.args[2] == params