from decimal import Decimal as D
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api import financial_operations as ops
from app.api.auth import get_auth_service
from app.api.workspace import workspace_user
from app.core.config import get_settings
from app.core.exceptions import AppException
from app.main import app
from app.schemas.auth import UserRole
from app.schemas.workspace import ValidationIssue
from app.services.financial_ledger import sample_ledger
from app.services.workspace_service import MemoryWorkspace


@pytest.fixture
def scenario(monkeypatch):
    settings = get_settings()

    if settings.AUTH_STORAGE != "memory" or settings.is_production:
        pytest.skip("Requires non-production memory mode")

    store = MemoryWorkspace()
    company = uuid4()

    def member(role):
        return SimpleNamespace(
            id=uuid4(),
            company_id=company,
            role=role,
            full_name=str(role),
            is_active=True,
        )

    reviewer = member(UserRole.EMPLOYEE)
    admin = member(UserRole.ADMIN)
    second = member(UserRole.ADMIN)
    outsider = member(UserRole.ADMIN)
    outsider.company_id = uuid4()

    members = [reviewer, admin, second]
    current = SimpleNamespace(user=reviewer)

    service = SimpleNamespace(
        repository=SimpleNamespace(
            list_users_by_company=lambda *_: (
                members,
                len(members),
            )
        )
    )

    store.seed(company, reviewer.id)

    doc = next(
        e.document
        for e in store.entries.values()
        if e.document.file_name == "review-invoice.png"
    )

    monkeypatch.setattr(ops, "workspace", store)
    monkeypatch.setattr(ops, "companies", {})

    monkeypatch.setitem(
        app.dependency_overrides,
        workspace_user,
        lambda: current.user,
    )

    monkeypatch.setitem(
        app.dependency_overrides,
        get_auth_service,
        lambda: service,
    )

    with TestClient(app) as client:
        yield SimpleNamespace(
            client=client,
            store=store,
            current=current,
            reviewer=reviewer,
            admin=admin,
            second=second,
            outsider=outsider,
            doc=doc,
            service=service,
        )


def view(s):
    response = s.client.get("/operations")

    assert response.status_code == 200, response.text

    return next(
        x
        for x in response.json()["documents"]
        if x["id"] == str(s.doc.document_id)
    )


def action(s, name, reason="", revision=None):
    return s.client.post(
        f"/operations/documents/{s.doc.document_id}/actions",
        json={
            "action": name,
            "reason": reason,
            "revision": revision or view(s)["revision"],
        },
    )


def test_reject_reopen_archive_and_comments(scenario):
    s = scenario

    assert action(s, "comment", "   ").status_code == 422
    assert action(s, "comment", "Check supplier").status_code == 200
    assert view(s)["comments"][0]["body"] == "Check supplier"

    assert action(s, "archive").status_code == 403
    assert action(s, "review").status_code == 200

    s.current.user = s.admin

    assert action(s, "reject", "short").status_code == 422

    assert action(
        s,
        "reject",
        "Incorrect invoice amount",
    ).json()["status"] == "REJECTED"

    assert action(s, "archive").json()["archived"] is True
    assert action(s, "comment", "Blocked").status_code == 409
    assert action(s, "reopen").status_code == 409

    assert action(s, "restore").json()["archived"] is False
    assert action(s, "reopen").json()["status"] == "PENDING_REVIEW"

    assert action(s, "reopen").status_code == 409
    assert action(s, "restore").status_code == 409


def test_notifications_are_private_and_read_is_idempotent(scenario):
    s = scenario

    assert action(s, "review").status_code == 200

    s.current.user = s.admin

    notes = s.client.get("/operations").json()["notifications"]

    assert len(notes) == 1 and notes[0]["code"] == "N3"

    path = f"/operations/notifications/{notes[0]['id']}/read"

    s.current.user = s.second

    assert s.client.post(path).status_code == 404

    s.current.user = s.admin

    assert s.client.post(path).status_code == 200
    assert s.client.post(path).status_code == 200

    assert s.client.post(
        "/operations/notifications/read-all"
    ).json()["updated"] == 0

    s.current.user = s.second

    assert s.client.post(
        "/operations/notifications/read-all"
    ).json()["updated"] == 1

    assert s.client.post(
        "/operations/notifications/read-all"
    ).json()["updated"] == 0

    s.current.user = s.outsider

    assert s.client.get(
        "/operations"
    ).json()["notifications"] == []

    assert action(
        s,
        "comment",
        "Other tenant",
        revision="0" * 64,
    ).status_code == 404


def test_changed_evidence_requires_new_review(
    scenario,
    monkeypatch,
):
    s = scenario

    assert action(s, "review").status_code == 200

    old = view(s)["revision"]
    original = s.store.checks

    issue = ValidationIssue(
        id=uuid4(),
        document_id=s.doc.document_id,
        rule_code="R6",
        severity="WARNING",
        field_key="total_amount",
        message="New warning",
    )

    def checks(company, document):
        issues, duplicates = original(company, document)

        return (
            [*issues, issue]
            if document == s.doc.document_id
            else issues
        ), duplicates

    monkeypatch.setattr(s.store, "checks", checks)

    s.current.user = s.admin

    assert action(s, "approve", revision=old).status_code == 409

    assert not view(s)["can_approve"]
    assert view(s)["can_review"]
    assert action(s, "approve").status_code == 403

    s.current.user = s.reviewer

    assert action(s, "review").status_code == 200

    s.current.user = s.admin

    assert action(s, "approve").json()["status"] == "APPROVED"


def test_failed_recipient_lookup_does_not_commit_review(
    scenario,
    monkeypatch,
):
    s = scenario
    before = view(s)

    def unavailable(*_):
        raise AppException(
            "LOOKUP_FAILED",
            "User lookup unavailable",
            503,
        )

    monkeypatch.setattr(
        s.service.repository,
        "list_users_by_company",
        unavailable,
    )

    assert action(s, "review").status_code == 503

    after = view(s)

    assert after["revision"] == before["revision"]
    assert after["status"] == before["status"]
    assert after["timeline"] == []


def test_financial_api_post_retry_reverse_impact_and_copilot(scenario):
    s = scenario
    s.current.user = s.admin

    base = "/operations/financial"

    assert s.client.post(
        base + "/copilot",
        json={"question": "Total invoiced"},
    ).status_code == 409

    assert s.client.post(
        base + "/fixtures"
    ).status_code == 200

    payload = dict(
        key=str(uuid4()),
        invoice="INV-003",
        order="PO-001",
        quantity="10",
        gross="100000",
        reason="Test allocation",
    )

    first = s.client.post(
        base + "/allocations",
        json=payload,
    )

    assert first.status_code == 200, first.text

    assert s.client.post(
        base + "/allocations",
        json=payload,
    ).json() == first.json()

    assert s.client.post(
        base + "/allocations",
        json={**payload, "reason": "Changed"},
    ).status_code == 409

    answer = s.client.post(
        base + "/copilot",
        json={"question": "المتبقي للفوترة"},
    ).json()

    assert D(answer["data"][0]["amount"]) == D("150000")

    assert s.client.post(
        base + "/copilot",
        json={"question": "Unknown"},
    ).json()["intent"] == "UNSUPPORTED"

    impact = s.client.get(
        base + "/orders/PO-001/impact",
        params={"total": "400000"},
    ).json()

    assert impact["requires_review"] and not impact["applied"]

    assert s.client.get(
        base + "/orders/PO-001/impact",
        params={"total": "0"},
    ).status_code == 422

    assert s.client.post(
        base + "/reversals",
        json={
            "key": str(uuid4()),
            "target": payload["key"],
            "reason": "Test reverse",
        },
    ).status_code == 200

    snapshot = s.client.get("/operations").json()["financial"]

    assert D(
        snapshot["orders"][0]["remaining"]
    ) == D("150000")

    s.current.user = s.reviewer

    assert s.client.post(
        base + "/allocations",
        json=payload,
    ).status_code == 403

    assert s.client.get(
        "/operations"
    ).json()["financial"] is None


@pytest.mark.parametrize(
    "amount",
    [
        "0",
        "-1",
        "NaN",
        "Infinity",
        "1.001",
        "1000000000000",
    ],
)
def test_invalid_gross_does_not_mutate_ledger(amount):
    ledger = sample_ledger()
    before = ledger.snapshot()

    with pytest.raises(AppException):
        ledger.post(
            "admin",
            "invalid",
            "INV-003",
            "PO-001",
            D("1"),
            D(amount),
            "Invalid",
        )

    assert ledger.snapshot() == before


def test_two_approvals_require_distinct_admins(scenario):
    s = scenario

    entry = s.store.entries[s.doc.document_id]

    data = entry.document.extraction.model_dump(mode="json")
    invoice = data["invoice"]

    invoice.update(
        subtotal="60000",
        tax_amount="0",
        total_amount="60000",
    )

    invoice["line_items"][0].update(
        quantity="2",
        unit_price="30000",
        line_total="60000",
    )

    from app.schemas.documents import ExtractionResult

    entry.document = entry.document.model_copy(
        update={
            "extraction": ExtractionResult.model_validate(data),
            "uploaded_by": s.admin.id,
        }
    )

    # Reviewer and uploader are distinct.
    # Add a third administrator to approve.

    third = SimpleNamespace(
        id=uuid4(),
        company_id=s.admin.company_id,
        role=UserRole.ADMIN,
        full_name="Third",
        is_active=True,
    )

    members = [s.reviewer, s.admin, s.second, third]

    s.service.repository.list_users_by_company = (
        lambda *_: (members, len(members))
    )

    assert action(s, "review").status_code == 200

    s.current.user = s.admin

    assert view(s)["denial"] == "SOD_UPLOADER"
    assert action(s, "approve").status_code == 403

    s.current.user = s.second

    first = action(s, "approve")

    assert first.status_code == 200, first.text
    assert first.json()["status"] == "REVIEWED"
    assert first.json()["completed_steps"] == 1

    assert action(s, "approve").status_code == 403

    s.current.user = third

    assert any(
        n["code"] == "N4"
        for n in s.client.get(
            "/operations"
        ).json()["notifications"]
    )

    final = action(s, "approve")

    assert final.json()["status"] == "APPROVED"
    assert final.json()["completed_steps"] == 2

    assert action(s, "archive").status_code == 409


def test_ledger_rejects_incompatible_and_excess_allocations():
    from dataclasses import replace

    ledger = sample_ledger()

    def check(code, fn):
        before = ledger.snapshot()

        with pytest.raises(AppException) as exc:
            fn()

        assert exc.value.code == code
        assert ledger.snapshot() == before

    check(
        "NOT_FOUND",
        lambda: ledger.balance("missing"),
    )

    check(
        "NOT_FOUND",
        lambda: ledger.post(
            "admin", "bad", "missing", "PO-001",
            D("1"), D("10000"), "Missing",
        ),
    )

    check(
        "INVALID_TARGET",
        lambda: ledger.post(
            "admin", "bad", "INV-003", "PO-001",
            D("1"), D("10000"), "Target", "seed-1",
        ),
    )

    check(
        "INVALID_CREDIT_TARGET",
        lambda: ledger.post(
            "admin", "bad", "CN-001", "PO-002",
            D("1"), D("10000"), "Credit", "seed-1",
        ),
    )

    ledger.invoices["INV-003"] = replace(
        ledger.invoices["INV-003"],
        currency="USD",
    )

    check(
        "INCOMPATIBLE_LINES",
        lambda: ledger.post(
            "admin", "bad", "INV-003", "PO-001",
            D("1"), D("10000"), "Currency",
        ),
    )

    ledger.invoices["INV-003"] = replace(
        ledger.invoices["INV-003"],
        currency="EGP",
        quantity=D("20"),
        gross=D("200000"),
    )

    check(
        "PO_OVER_ALLOCATION",
        lambda: ledger.post(
            "admin", "bad", "INV-003", "PO-001",
            D("20"), D("200000"), "Over",
        ),
    )

    check(
        "NOT_FOUND",
        lambda: ledger.reverse(
            "admin", "bad", "missing", "Missing",
        ),
    )

    reverse = ledger.reverse(
        "admin", "r1", "seed-1", "Reverse",
    )

    assert ledger.reverse(
        "admin", "r1", "seed-1", "Reverse",
    ) == reverse

    check(
        "ALREADY_REVERSED",
        lambda: ledger.reverse(
            "admin", "bad", "seed-1", "Again",
        ),
    )

    check(
        "ALREADY_REVERSED",
        lambda: ledger.reverse(
            "admin", "bad", "r1", "Again",
        ),
    )


def test_credit_reversal_cannot_overfill_order():
    from dataclasses import replace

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

    ledger.invoices["INV-003"] = replace(
        ledger.invoices["INV-003"],
        quantity=D("17"),
        gross=D("170000"),
    )

    ledger.post(
        "admin",
        "fill",
        "INV-003",
        "PO-001",
        D("17"),
        D("170000"),
        "Fill",
    )

    assert ledger.balance("PO-001")["remaining"] == 0

    before = ledger.snapshot()

    with pytest.raises(AppException) as exc:
        ledger.reverse(
            "admin",
            "bad",
            "credit",
            "Reverse credit",
        )

    assert exc.value.code == "PO_OVER_ALLOCATION"
    assert ledger.snapshot() == before


def test_credit_cannot_exceed_original_posting():
    ledger = sample_ledger()

    ledger.post(
        "admin",
        "small",
        "INV-003",
        "PO-002",
        D("1"),
        D("10000"),
        "Small",
    )

    before = ledger.snapshot()

    with pytest.raises(AppException) as exc:
        ledger.post(
            "admin",
            "bad-credit",
            "CN-001",
            "PO-002",
            D("2"),
            D("20000"),
            "Excess",
            "small",
        )

    assert exc.value.code == "CREDIT_OVER_ALLOCATION"
    assert ledger.snapshot() == before


def test_admin_reviewer_cannot_approve_own_review(scenario):
    s = scenario
    s.current.user = s.admin

    assert action(s, "review").status_code == 200

    assert view(s)["denial"] == "SOD_REVIEWER"
    assert action(s, "approve").status_code == 403
    assert action(s, "review").status_code == 409

    s.current.user = s.second

    assert action(s, "approve").json()["status"] == "APPROVED"


def test_blank_financial_reasons_are_rejected(scenario):
    s = scenario
    s.current.user = s.admin

    base = "/operations/financial"

    assert s.client.post(
        base + "/fixtures"
    ).status_code == 200

    before = s.client.get("/operations").json()["financial"]

    payload = dict(
        key=str(uuid4()),
        invoice="INV-003",
        order="PO-001",
        quantity="1",
        gross="10000",
        reason="   ",
    )

    assert s.client.post(
        base + "/allocations",
        json=payload,
    ).status_code == 422

    assert s.client.post(
        base + "/reversals",
        json={
            "key": str(uuid4()),
            "target": "seed-1",
            "reason": "   ",
        },
    ).status_code == 422

    assert s.client.get(
        "/operations"
    ).json()["financial"] == before