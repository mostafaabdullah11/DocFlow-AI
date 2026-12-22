
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import live_business, release_workflow
from app.api.workflow import workflow_user
from app.repositories.account_repository import AccountRepository
from app.repositories.postgres_workflow_repository import get_line_item_ids
from app.schemas.auth import UserRole


SEARCH = "O'Reilly security regression"


@pytest.fixture
def database():
    factory = MagicMock()

    session = factory.begin.return_value.__enter__.return_value

    session.execute.return_value.scalar_one.return_value = 0

    session.execute.return_value.mappings.return_value.all.return_value = []

    return factory, session


def test_employee_search_bound(database):
    factory, session = database

    company = uuid4()

    repo = AccountRepository(SimpleNamespace(_sessions=factory))

    assert repo.list_users(company, search=SEARCH) == ([], 0)

    calls = [
        c for c in session.execute.call_args_list
        if "FROM users" in str(c.args[0])
    ]

    assert len(calls) == 2

    for call in calls:
        sql, params = call.args

        assert SEARCH not in str(sql)
        assert ":search" in str(sql)
        assert params["search"] == SEARCH
        assert params["cid"] == company

    assert str(session.execute.call_args_list[0].args[0]) == "SET LOCAL ROLE docflow_app"


@pytest.fixture
def document_client(database, monkeypatch):
    factory, session = database

    company = uuid4()

    monkeypatch.setattr(
        live_business,
        "get_session_factory",
        lambda: factory,
    )

    app = FastAPI()

    app.include_router(release_workflow.router)

    app.dependency_overrides[workflow_user] = lambda: SimpleNamespace(
        id=uuid4(),
        company_id=company,
        role=UserRole.ADMIN,
    )

    with TestClient(app) as client:
        yield client, session, company


def test_document_search_bound(document_client):
    client, session, company = document_client

    result = client.get(
        "/documents",
        params={
            "search": SEARCH,
            "supplier": SEARCH,
        },
    )

    assert result.status_code == 200

    calls = [
        c for c in session.execute.call_args_list
        if "FROM documents d" in str(c.args[0])
    ]

    assert len(calls) == 2

    for call in calls:
        sql, params = call.args

        assert SEARCH not in str(sql)
        assert ":search" in str(sql) and ":supplier" in str(sql)

        assert params["search"] == params["supplier"] == SEARCH

        assert params["company"] == company


@pytest.mark.parametrize("field", ["sort", "direction"])
def test_unknown_sort_rejected(document_client, field):
    client, session, _ = document_client

    assert client.get(
        "/documents",
        params={field: "unsupported_value"},
    ).status_code == 422

    session.execute.assert_not_called()


def test_unknown_user_field_rejected(database):
    factory, session = database

    repo = AccountRepository(SimpleNamespace(_sessions=factory))

    with pytest.raises(
        ValueError,
        match="Unsupported user field",
    ):
        repo.update_user(
            uuid4(),
            uuid4(),
            unrecognized_field="invalid",
        )

    session.execute.assert_not_called()


def test_unknown_item_table_rejected(database):
    _, session = database

    with pytest.raises(
        ValueError,
        match="Unsupported document type",
    ):
        get_line_item_ids(
            session,
            uuid4(),
            uuid4(),
            "UNKNOWN_TYPE",
        )

    session.execute.assert_not_called()
