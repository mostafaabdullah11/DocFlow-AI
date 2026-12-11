import csv

from contextlib import contextmanager
from io import BytesIO, StringIO
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from openpyxl import load_workbook

from app.api import live_features
from app.api.workflow import workflow_user
from app.core.exceptions import register_exception_handlers
from app.schemas.auth import UserRole


def setup_client(
    monkeypatch,
    role=UserRole.EMPLOYEE,
):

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
        live_features,
        "scoped",
        scoped,
    )

    app = FastAPI()

    register_exception_handlers(app)

    app.include_router(
        live_features.router
    )

    app.dependency_overrides[
        workflow_user
    ] = lambda: user

    return TestClient(app), user, session


def test_comment_body_required(monkeypatch):

    client, _, session = setup_client(
        monkeypatch
    )

    response = client.post(
        f"/documents/{uuid4()}/comments",
        json={
            "body": "   ",
        },
    )

    assert response.status_code == 422

    session.execute.assert_not_called()


def test_missing_document_returns_404(
    monkeypatch,
):

    client, user, session = setup_client(
        monkeypatch
    )

    session.execute.return_value.scalar_one_or_none.return_value = None

    document = uuid4()

    response = client.get(
        f"/documents/{document}/comments"
    )

    assert response.status_code == 404

    sql, params = session.execute.call_args.args

    assert "company_id=:company" in str(sql)

    assert params == {
        "company": user.company_id,
        "document": document,
    }


def test_only_author_can_edit(monkeypatch):

    client, _, session = setup_client(
        monkeypatch,
        UserRole.OWNER,
    )

    session.execute.return_value.scalar_one_or_none.return_value = uuid4()

    response = client.patch(
        f"/comments/{uuid4()}",
        json={
            "body": "edited",
        },
    )

    assert response.status_code == 403

    assert session.execute.call_count == 1


def test_create_comment_and_audit(monkeypatch):

    client, user, session = setup_client(
        monkeypatch
    )

    document = uuid4()

    exists = MagicMock()

    inserted = MagicMock()

    exists.scalar_one_or_none.return_value = 1

    inserted.mappings.return_value.one.return_value = {
        "id": uuid4(),
        "body": "test",
    }

    session.execute.side_effect = [
        exists,
        inserted,
        MagicMock(),
    ]

    response = client.post(
        f"/documents/{document}/comments",
        json={
            "body": "test",
        },
    )

    assert response.status_code == 201

    audit_sql, audit_params = (
        session.execute.call_args.args
    )

    assert (
        "INSERT INTO audit_logs"
        in str(audit_sql)
    )

    assert audit_params["actor"] == user.id

    assert audit_params["id"] == document

    assert "body" not in audit_params


def test_employee_cannot_read_financial_reports(
    monkeypatch,
):

    client, _, session = setup_client(
        monkeypatch
    )

    for format in (
        "json",
        "csv",
        "xlsx",
    ):

        response = client.get(
            "/reports/monthly-spend",
            params={
                "from": "2026-01-01",
                "to": "2026-12-31",
                "format": format,
            },
        )

        assert response.status_code == 403

    session.execute.assert_not_called()


def test_report_csv_and_xlsx_avoid_formula_injection():

    columns = [
        "supplier",
        "amount",
    ]

    rows = [
        {
            "supplier": "=1+1",
            "amount": 20,
        },
    ]

    content, _ = live_features.report_file(
        columns,
        rows,
        "csv",
    )

    result = list(
        csv.reader(
            StringIO(
                content.decode("utf-8-sig")
            )
        )
    )

    assert result[1] == [
        "'=1+1",
        "20",
    ]

    content, _ = live_features.report_file(
        columns,
        rows,
        "xlsx",
    )

    sheet = load_workbook(
        BytesIO(content)
    ).active

    assert sheet["A2"].data_type != "f"

    assert sheet["A2"].value == "'=1+1"

    assert sheet["B2"].value == 20


def test_invalid_report_range(monkeypatch):

    client, _, session = setup_client(
        monkeypatch,
        UserRole.MANAGER,
    )

    response = client.get(
        "/reports/monthly-spend",
        params={
            "from": "2026-12-31",
            "to": "2026-01-01",
        },
    )

    assert response.status_code == 422

    session.execute.assert_not_called()