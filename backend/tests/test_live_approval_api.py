from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import live_approval as approval
from app.api.workflow import workflow_user
from app.core.exceptions import register_exception_handlers
from app.schemas.auth import UserRole


REVISION = datetime(
    2026, 12, 1, 12, 0,
    tzinfo=timezone.utc,
)


@pytest.fixture
def environment(monkeypatch):
    user = SimpleNamespace(
        id=uuid4(),
        company_id=uuid4(),
        role=UserRole.ADMIN,
    )

    document_id = uuid4()
    counterparty_id = uuid4()
    order_id = uuid4()

    session = MagicMock()

    @contextmanager
    def scoped(actor):
        assert actor.company_id == user.company_id
        yield session

    scope = Mock(side_effect=scoped)

    document = {
        "id": document_id,
        "doc_type": "PO",
        "status": "APPROVED",
        "updated_at": REVISION,
        "revision": 7,
        "archived_at": None,
        "counterparty_id": counterparty_id,
        "supplier_name": "Example Supplier",
        "analysis_status": "SUCCESS",
        "risk_level": "LOW",
        "rejection_reason": None,
    }

    po = {
        "id": order_id,
        "po_number": "PO-100",
        "currency": "EGP",
        "total_amount": Decimal("114.00"),
    }

    lines = [
        {
            "line_no": 1,
            "description": "Equipment",
            "quantity": Decimal("2"),
            "unit_price": Decimal("50.00"),
            "line_total": Decimal("114.00"),
        },
    ]

    state = {
        "document": document,
        "required_steps": 2,
        "approvals": [{"step_number": 1}],
        "next_step_roles": ["ADMIN", "OWNER"],
        "can_approve": True,
        "reason": None,
        "steps": [],
    }

    mocks = {
        "scoped": scope,
        "lock_company": Mock(),
        "document_state": Mock(return_value=document),
        "active_actor": Mock(return_value=user),
        "get_po": Mock(return_value=po),
        "get_po_lines": Mock(return_value=lines),
        "audit_document": Mock(),
        "approval_state": Mock(return_value=state),
        "approve_in_transaction": Mock(
            return_value={"status": "APPROVED"}
        ),
        "reject_document": Mock(),
        "reopen_document": Mock(),
    }

    for name, value in mocks.items():
        monkeypatch.setattr(approval, name, value)

    session.execute.return_value.scalar_one.return_value = False
    session.execute.return_value.mappings.return_value.all.return_value = []

    app = FastAPI()

    register_exception_handlers(app)
    app.include_router(approval.router)

    app.dependency_overrides[workflow_user] = lambda: user

    with TestClient(app) as client:
        yield SimpleNamespace(
            client=client,
            user=user,
            session=session,
            document=document,
            document_id=document_id,
            counterparty_id=counterparty_id,
            po=po,
            lines=lines,
            state=state,
            mocks=mocks,
            base=f"/documents/{document_id}",
        )


@pytest.fixture
def canonical():
    return {
        "revision": REVISION.isoformat(),
        "verified": True,
        "note": "Verified against the original purchase order.",
        "lines": [
            {
                "line_no": 1,
                "uom": "EA",
                "item_code": "ITEM-100",
                "discount_amount": "0.00",
                "tax_amount": "14.00",
            },
        ],
    }


def test_approval_status_exposes_current_revision(environment):
    env = environment

    response = env.client.get(
        f"{env.base}/approval"
    )

    assert response.status_code == 200

    assert response.headers["Cache-Control"] == "private, no-store"

    result = response.json()

    assert result["document_id"] == str(env.document_id)
    assert result["document_revision"] == 7
    assert result["required_steps"] == 2
    assert result["completed_steps"] == 1
    assert result["can_approve"] is True

    env.mocks["approval_state"].assert_called_once_with(
        env.session,
        env.user.company_id,
        env.user.id,
        env.document_id,
    )


@pytest.mark.parametrize(
    "path,body",
    [
        (
            "approval/confirm",
            {"expected_steps": 1},
        ),
        (
            "reject",
            {"reason": "Invalid supplier information"},
        ),
        (
            "identity",
            {
                "tax_id": "123456789",
                "verified": True,
                "note": "Verified original supplier identity",
            },
        ),
    ],
)
def test_employee_cannot_execute_privileged_workflow(
    environment, path, body
):
    env = environment

    env.user.role = UserRole.EMPLOYEE

    response = env.client.post(
        f"{env.base}/{path}",
        json={
            "revision": REVISION.isoformat(),
            **body,
        },
    )

    assert response.status_code == 403

    env.mocks["scoped"].assert_not_called()


@pytest.mark.parametrize("steps", [-1, 11])
def test_invalid_expected_steps_are_rejected(
    environment, steps
):
    env = environment

    response = env.client.post(
        f"{env.base}/approval/confirm",
        json={
            "revision": REVISION.isoformat(),
            "expected_steps": steps,
        },
    )

    assert response.status_code == 422

    env.mocks["approve_in_transaction"].assert_not_called()


def test_approval_binds_authenticated_actor_and_revision(
    environment,
):
    env = environment

    response = env.client.post(
        f"{env.base}/approval/confirm",
        json={
            "revision": REVISION.isoformat(),
            "expected_steps": 1,
            "comment": "Verified financial evidence",
        },
    )

    assert response.status_code == 200

    assert response.json()["status"] == "APPROVED"

    env.mocks["approve_in_transaction"].assert_called_once_with(
        env.session,
        env.user.company_id,
        env.user.id,
        env.document_id,
        REVISION,
        expected_steps=1,
        comment="Verified financial evidence",
    )


def test_rejection_requires_meaningful_reason(environment):
    env = environment

    response = env.client.post(
        f"{env.base}/reject",
        json={
            "revision": REVISION.isoformat(),
            "reason": "short",
        },
    )

    assert response.status_code == 422

    env.mocks["reject_document"].assert_not_called()


def test_rejection_passes_authenticated_context(environment):
    env = environment

    reason = "The original invoice could not be verified."

    response = env.client.post(
        f"{env.base}/reject",
        json={
            "revision": REVISION.isoformat(),
            "reason": reason,
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "status": "REJECTED",
    }

    env.mocks["reject_document"].assert_called_once_with(
        env.session,
        env.user.company_id,
        env.user.id,
        env.document_id,
        REVISION,
        reason,
    )


def test_reopen_uses_revision_and_tenant_scope(environment):
    env = environment

    response = env.client.post(
        f"{env.base}/reopen",
        json={
            "revision": REVISION.isoformat(),
        },
    )

    assert response.status_code == 200

    assert response.json()["status"] == "PENDING_REVIEW"

    env.mocks["reopen_document"].assert_called_once_with(
        env.session,
        env.user.company_id,
        env.user.id,
        env.document_id,
        REVISION,
    )


def identity_request(verified=True):
    return {
        "revision": REVISION.isoformat(),
        "tax_id": "abc-123",
        "verified": verified,
        "note": "Verified supplier tax registration.",
    }


def test_identity_requires_human_verification(environment):
    env = environment

    response = env.client.post(
        f"{env.base}/identity",
        json=identity_request(False),
    )

    assert response.status_code == 422

    env.mocks["scoped"].assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "APPROVED"),
        ("archived_at", REVISION),
        ("supplier_name", " "),
    ],
)
def test_invalid_document_cannot_have_identity_changed(
    environment, field, value
):
    env = environment

    env.document["status"] = "PENDING_REVIEW"

    env.document[field] = value

    response = env.client.post(
        f"{env.base}/identity",
        json=identity_request(),
    )

    assert response.status_code == 409

    env.session.execute.assert_not_called()

    env.mocks["audit_document"].assert_not_called()


def test_verified_existing_supplier_is_linked(environment):
    env = environment

    env.document["status"] = "REVIEWED"

    env.session.execute.return_value.mappings.return_value.all.return_value = [
        {
            "id": env.counterparty_id,
            "display_name": "Example Supplier",
            "kind": "SUPPLIER",
        },
    ]

    response = env.client.post(
        f"{env.base}/identity",
        json=identity_request(),
    )

    assert response.status_code == 200, response.text

    assert response.json()["counterparty_id"] == str(
        env.counterparty_id
    )

    sql, parameters = env.session.execute.call_args.args

    assert "UPDATE documents" in str(sql)
    assert "company_id=:company" in str(sql)

    assert parameters["company"] == env.user.company_id
    assert parameters["document"] == env.document_id
    assert parameters["tax_id"] == "ABC-123"

    env.mocks["audit_document"].assert_called_once()


def test_canonical_version_requires_verified_source(
    environment, canonical
):
    env = environment

    response = env.client.post(
        f"{env.base}/canonical-po",
        json={
            **canonical,
            "verified": False,
        },
    )

    assert response.status_code == 422

    env.mocks["scoped"].assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("doc_type", "INVOICE"),
        ("status", "REVIEWED"),
        ("archived_at", REVISION),
        ("counterparty_id", None),
    ],
)
def test_canonical_version_requires_approved_po_identity(
    environment, canonical, field, value
):
    env = environment

    env.document[field] = value

    response = env.client.post(
        f"{env.base}/canonical-po",
        json=canonical,
    )

    assert response.status_code == 409

    env.mocks["get_po"].assert_not_called()

    env.mocks["audit_document"].assert_not_called()


def test_existing_canonical_version_cannot_be_recreated(
    environment, canonical
):
    env = environment

    env.session.execute.return_value.scalar_one.return_value = True

    response = env.client.post(
        f"{env.base}/canonical-po",
        json=canonical,
    )

    assert response.status_code == 409

    env.mocks["audit_document"].assert_not_called()


def test_duplicate_line_verification_is_rejected(
    environment, canonical
):
    env = environment

    canonical["lines"] *= 2

    response = env.client.post(
        f"{env.base}/canonical-po",
        json=canonical,
    )

    assert response.status_code == 409
    assert "exactly once" in response.text

    env.mocks["audit_document"].assert_not_called()


@pytest.mark.parametrize(
    "discount,tax",
    [
        ("101.00", "14.00"),
        ("0.00", "15.00"),
        ("10.00", "14.00"),
    ],
)
def test_unreconciled_line_cannot_create_version(
    environment, canonical, discount, tax
):
    env = environment

    canonical["lines"][0]["discount_amount"] = discount
    canonical["lines"][0]["tax_amount"] = tax

    response = env.client.post(
        f"{env.base}/canonical-po",
        json=canonical,
    )

    assert response.status_code == 409

    env.mocks["audit_document"].assert_not_called()


def test_header_and_line_totals_must_reconcile(
    environment, canonical
):
    env = environment

    env.po["total_amount"] = Decimal("115.00")

    response = env.client.post(
        f"{env.base}/canonical-po",
        json=canonical,
    )

    assert response.status_code == 409

    assert "PO total" in response.text


def test_verified_reconciled_po_creates_canonical_version(
    environment, canonical
):
    env = environment

    version_id = uuid4()

    no_version = MagicMock()
    no_version.scalar_one.return_value = False

    created_version = MagicMock()
    created_version.scalar_one.return_value = version_id

    inserted_line = MagicMock()

    env.session.execute.side_effect = [
        no_version,
        created_version,
        inserted_line,
    ]

    response = env.client.post(
        f"{env.base}/canonical-po",
        json=canonical,
    )

    assert response.status_code == 200, response.text

    assert response.json() == {
        "po_version_id": str(version_id),
        "version_no": 1,
        "status": "EFFECTIVE",
    }

    assert env.session.execute.call_count == 3

    sql, params = env.session.execute.call_args.args

    assert "INSERT INTO po_version_lines" in str(sql)

    assert params["company"] == env.user.company_id
    assert params["version"] == version_id
    assert params["quantity"] == Decimal("2")
    assert params["unit_price"] == Decimal("50.00")
    assert params["tax"] == Decimal("14.00")

    env.mocks["audit_document"].assert_called_once()