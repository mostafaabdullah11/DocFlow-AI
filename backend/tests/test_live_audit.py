from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import live_audit
from app.api.workflow import workflow_user
from app.core.exceptions import register_exception_handlers
from app.schemas.auth import UserRole


def test_audit_csv_escapes_formulas():

    result = live_audit.csv_content([{
        "id": "1",
        "action": "=1+1",
        "details": {},
    }])

    assert "'=1+1" in result


def setup_client(monkeypatch, role):

    user = SimpleNamespace(
        id=uuid4(),
        company_id=uuid4(),
        role=role,
    )

    session = MagicMock()

    @contextmanager
    def scoped(actor):

        assert actor.company_id == user.company_id

        yield session

    monkeypatch.setattr(
        live_audit,
        "scoped",
        scoped,
    )

    app = FastAPI()

    register_exception_handlers(app)

    app.include_router(
        live_audit.router
    )

    app.dependency_overrides[
        workflow_user
    ] = lambda: user

    return TestClient(app), user, session


def test_employee_cannot_read_export_or_verify(
    monkeypatch,
):

    client, _, session = setup_client(
        monkeypatch,
        UserRole.EMPLOYEE,
    )

    for path in (
        "/audit-logs",
        "/audit-logs/export",
        "/audit-logs/verify",
    ):

        assert client.get(path).status_code == 403

    session.execute.assert_not_called()


def test_list_applies_company_and_actor_filters(
    monkeypatch,
):

    client, user, session = setup_client(
        monkeypatch,
        UserRole.ADMIN,
    )

    actor_id = uuid4()

    count = MagicMock()

    result = MagicMock()

    count.scalar_one.return_value = 1

    result.mappings.return_value.all.return_value = [
        {"id": "1"}
    ]

    session.execute.side_effect = [
        count,
        result,
    ]

    response = client.get(
        "/audit-logs",
        params={
            "actor": str(actor_id),
            "page": 2,
            "size": 10,
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "items": [{"id": "1"}],
        "total": 1,
        "page": 2,
        "size": 10,
    }

    for call in session.execute.call_args_list:

        sql, values = call.args

        assert "company_id = :company" in str(sql)

        assert values["company"] == user.company_id

        assert values["actor"] == actor_id

        assert values["offset"] == 10


def test_invalid_date_range(monkeypatch):

    client, _, session = setup_client(
        monkeypatch,
        UserRole.OWNER,
    )

    response = client.get(
        "/audit-logs",
        params={
            "from": "2026-12-12T00:00:00Z",
            "to": "2026-12-11T00:00:00Z",
        },
    )

    assert response.status_code == 422

    session.execute.assert_not_called()


def test_verify_uses_database_chain_function(
    monkeypatch,
):

    client, user, session = setup_client(
        monkeypatch,
        UserRole.OWNER,
    )

    session.execute.return_value.mappings.return_value.one.return_value = {
        "valid": False,
        "first_broken_id": "9007199254740993",
        "checked": 2,
    }

    response = client.get(
        "/audit-logs/verify"
    )

    assert response.status_code == 200

    assert (
        response.json()["first_broken_id"]
        == "9007199254740993"
    )

    sql, values = session.execute.call_args.args

    assert "verify_audit_chain" in str(sql)

    assert values["company"] == user.company_id


def test_export_is_audited_and_tenant_scoped(
    monkeypatch,
):

    client, user, session = setup_client(
        monkeypatch,
        UserRole.ADMIN,
    )

    rows = MagicMock()

    rows.mappings.return_value.all.return_value = [
        {
            "id": "1",
            "action": "=1+1",
            "details": {},
        }
    ]

    session.execute.side_effect = [
        rows,
        MagicMock(),
    ]

    response = client.get(
        "/audit-logs/export"
    )

    assert response.status_code == 200

    assert (
        "attachment"
        in response.headers["Content-Disposition"]
    )

    assert (
        response.headers["Cache-Control"]
        == "private, no-store"
    )

    assert "'=1+1" in response.text

    read, insert = (
        session.execute.call_args_list
    )

    assert (
        read.args[1]["company"]
        == user.company_id
    )

    assert (
        "INSERT INTO audit_logs"
        in str(insert.args[0])
    )

    assert (
        insert.args[1]["actor"]
        == user.id
    )