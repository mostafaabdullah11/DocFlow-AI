from decimal import Decimal as D
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.exceptions import AppException
from app.services.financial_ledger import sample_ledger


def test_required_scenario():
    ledger = sample_ledger()
    balance = ledger.balance("PO-001")

    assert balance["gross"] == D("500000")
    assert balance["invoiced"] == D("350000")
    assert balance["remaining"] == D("150000")
    assert balance["progress"] == D("70.00")
    assert balance["payment_status"] == "NOT_VERIFIED"


def test_credit_and_reversal():
    ledger = sample_ledger()

    ledger.post(
        "admin",
        "credit",
        "CN-001",
        "PO-001",
        D("2"),
        D("20000"),
        "Credit",
        "seed-1",
    )

    assert ledger.balance("PO-001")["remaining"] == D("170000")

    with pytest.raises(AppException) as exc:
        ledger.reverse(
            "admin",
            "invalid",
            "seed-1",
            "Reverse",
        )

    assert exc.value.code == "REVERSE_CREDIT_FIRST"

    ledger.reverse(
        "admin",
        "reverse-credit",
        "credit",
        "Reverse credit",
    )

    assert ledger.balance("PO-001")["remaining"] == D("150000")

    ledger.reverse(
        "admin",
        "reverse-invoice",
        "seed-1",
        "Reverse invoice",
    )

    assert ledger.balance("PO-001")["invoiced"] == D("150000")


def test_many_to_many_and_replay():
    ledger = sample_ledger()

    args = (
        "admin",
        "post1",
        "INV-003",
        "PO-001",
        D("5"),
        D("50000"),
        "Split",
    )

    assert ledger.post(*args) == ledger.post(*args)

    ledger.post(
        "admin",
        "post2",
        "INV-003",
        "PO-002",
        D("5"),
        D("50000"),
        "Split",
    )

    assert len(ledger.events) == 4

    with pytest.raises(AppException) as exc:
        ledger.post(
            "admin",
            "post3",
            "INV-003",
            "PO-002",
            D("1"),
            D("10000"),
            "Extra",
        )

    assert exc.value.code == "INVOICE_OVER_ALLOCATION"

    with pytest.raises(AppException) as exc:
        ledger.post(
            "admin",
            "post1",
            "INV-003",
            "PO-002",
            D("5"),
            D("50000"),
            "Changed",
        )

    assert exc.value.code == "IDEMPOTENCY_CONFLICT"


def test_invalid_amount():
    ledger = sample_ledger()

    with pytest.raises(AppException):
        ledger.post(
            "admin",
            "bad",
            "INV-003",
            "PO-001",
            D("1"),
            D("10000.001"),
            "Invalid",
        )

    with pytest.raises(AppException):
        ledger.post(
            "admin",
            "bad",
            "INV-003",
            "PO-001",
            D("1"),
            D("1"),
            "Invalid",
        )

    assert len(ledger.events) == 2


def test_integrated_routes_and_tenant_isolation(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import financial_operations as operations
    from app.api.workspace import workspace_user
    from app.core.config import get_settings
    from app.main import app
    from app.schemas.auth import UserRole
    from app.services.workspace_service import MemoryWorkspace

    settings = get_settings()

    if (
        not (settings.is_development or settings.is_testing)
        or settings.AUTH_STORAGE != "memory"
    ):
        pytest.skip(
            "Requires development-memory configuration"
        )

    monkeypatch.setattr(
        operations,
        "workspace",
        MemoryWorkspace(),
    )

    monkeypatch.setattr(
        operations,
        "companies",
        {},
    )

    company_a = uuid4()
    company_b = uuid4()

    current = SimpleNamespace(
        id=uuid4(),
        company_id=company_a,
        role=UserRole.ADMIN,
        full_name="Test",
    )

    previous = app.dependency_overrides.copy()

    try:
        with TestClient(app) as client:
            assert client.get("/operations").status_code == 401

            app.dependency_overrides[
                workspace_user
            ] = lambda: current

            assert client.post(
                "/operations/financial/fixtures"
            ).status_code == 200

            data = client.get("/operations").json()

            assert (
                data["financial"]["orders"][0]["remaining"]
                == "150000"
            )

            current.company_id = company_b

            assert client.get(
                "/operations"
            ).json()["financial"] is None

            current.company_id = company_a
            current.role = UserRole.EMPLOYEE

            assert client.get(
                "/operations"
            ).json()["financial"] is None

            assert client.post(
                "/operations/financial/fixtures"
            ).status_code == 403

    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_document_review_approval_and_stale_revision(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import financial_operations as operations
    from app.api.auth import get_auth_service
    from app.api.workspace import workspace_user
    from app.core.config import get_settings
    from app.main import app
    from app.schemas.auth import UserRole
    from app.services.workspace_service import MemoryWorkspace

    settings = get_settings()

    if (
        not (settings.is_development or settings.is_testing)
        or settings.AUTH_STORAGE != "memory"
    ):
        pytest.skip(
            "Requires development-memory configuration"
        )

    store = MemoryWorkspace()

    monkeypatch.setattr(operations, "workspace", store)
    monkeypatch.setattr(operations, "companies", {})

    company = uuid4()

    employee = SimpleNamespace(
        id=uuid4(),
        company_id=company,
        role=UserRole.EMPLOYEE,
        full_name="Reviewer",
        is_active=True,
    )

    admin = SimpleNamespace(
        id=uuid4(),
        company_id=company,
        role=UserRole.ADMIN,
        full_name="Approver",
        is_active=True,
    )

    store.seed(company, employee.id)

    current = employee

    service = SimpleNamespace(
        repository=SimpleNamespace(
            list_users_by_company=lambda *_: (
                [employee, admin],
                2,
            )
        )
    )

    previous = app.dependency_overrides.copy()

    try:
        app.dependency_overrides[
            workspace_user
        ] = lambda: current

        app.dependency_overrides[
            get_auth_service
        ] = lambda: service

        with TestClient(app) as client:
            document = next(
                item
                for item in client.get(
                    "/operations"
                ).json()["documents"]
                if item["name"] == "review-invoice.png"
            )

            path = (
                f"/operations/documents/{document['id']}/actions"
            )

            original = document["revision"]

            reviewed = client.post(
                path,
                json={
                    "action": "review",
                    "revision": original,
                },
            )

            assert reviewed.status_code == 200, reviewed.text

            assert client.post(
                path,
                json={
                    "action": "approve",
                    "revision": reviewed.json()["revision"],
                },
            ).status_code == 403

            current = admin

            assert client.post(
                path,
                json={
                    "action": "approve",
                    "revision": original,
                },
            ).status_code == 409

            data = client.get("/operations").json()

            assert len(data["notifications"]) == 1

            document = next(
                item
                for item in data["documents"]
                if item["id"] == document["id"]
            )

            approved = client.post(
                path,
                json={
                    "action": "approve",
                    "revision": document["revision"],
                },
            )

            assert approved.status_code == 200, approved.text
            assert approved.json()["status"] == "APPROVED"

            from uuid import UUID

            assert store.get(
                company,
                UUID(document["id"]),
            ).status == "APPROVED"

    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)