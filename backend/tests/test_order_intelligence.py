from datetime import timedelta
from decimal import Decimal as D
from uuid import uuid4

import pytest

from app.api import order_intelligence as intel
from app.core.exceptions import AppException
from app.schemas.documents import ExtractionResult
from app.services.financial_ledger import sample_ledger
from app.services.workspace_service import now
from test_financial_regressions import scenario  # noqa: F401


def test_versions_preview_and_stale_posting():
    ledger = sample_ledger()
    before = ledger.snapshot()

    revision = ledger.balance("PO-001")["revision"]

    args = (
        "PO-001",
        revision,
        "AMEND",
        D("600000"),
        D("60"),
        "admin",
        "Increase order quantity",
    )

    assert (
        ledger.change_order(
            *args,
            preview=True,
        )["remaining"]
        == D("250000")
    )

    assert ledger.snapshot() == before

    ledger.change_order(*args)

    assert [
        v.gross
        for v in ledger.history("PO-001")
    ] == [
        D("500000"),
        D("600000"),
    ]

    assert ledger.balance(
        "PO-001"
    )["remaining"] == D("250000")

    with pytest.raises(AppException) as exc:
        ledger.change_order(*args)

    assert exc.value.code == "CONFLICT"

    revision = ledger.balance(
        "PO-001"
    )["revision"]

    ledger.post(
        "admin",
        "new",
        "INV-003",
        "PO-001",
        D("10"),
        D("100000"),
        "Allocation",
    )

    with pytest.raises(AppException) as exc:
        ledger.change_order(
            "PO-001",
            revision,
            "AMEND",
            D("550000"),
            D("55"),
            "admin",
            "Changed quantity",
        )

    assert exc.value.code == "CONFLICT"


def test_cancellation_reconciles_totals_and_blocks_posting():
    ledger = sample_ledger()
    before = ledger.snapshot()

    revision = ledger.balance(
        "PO-001"
    )["revision"]

    with pytest.raises(AppException) as exc:
        ledger.change_order(
            "PO-001",
            revision,
            "CANCEL",
            None,
            None,
            "admin",
            "Cancel purchase order",
        )

    assert exc.value.code == "ACTIVE_POSTINGS"
    assert ledger.snapshot() == before

    revision = ledger.balance(
        "PO-002"
    )["revision"]

    result = ledger.change_order(
        "PO-002",
        revision,
        "CANCEL",
        None,
        None,
        "admin",
        "Cancel unused order",
    )

    assert result["order"]["order_status"] == "CANCELLED"
    assert result["order"]["remaining"] == 0

    assert ledger.snapshot()[
        "analytics"
    ]["EGP"]["total"] == D("500000")

    with pytest.raises(AppException) as exc:
        ledger.post(
            "admin",
            "new",
            "INV-003",
            "PO-002",
            D("1"),
            D("10000"),
            "Allocation",
        )

    assert exc.value.code == "ORDER_CANCELLED"


@pytest.mark.parametrize(
    "gross,quantity",
    [
        ("349999", "50"),
        ("500000", "34"),
        ("0", "50"),
        ("600000", "0"),
    ],
)
def test_invalid_amendments_leave_ledger_unchanged(
    gross,
    quantity,
):
    ledger = sample_ledger()
    before = ledger.snapshot()

    with pytest.raises(AppException):
        ledger.change_order(
            "PO-001",
            ledger.balance("PO-001")["revision"],
            "AMEND",
            D(gross),
            D(quantity),
            "admin",
            "Change order quantity",
        )

    assert ledger.snapshot() == before


def test_order_api_and_permissions(scenario):
    s = scenario

    path = "/operations/order-history"

    assert s.client.get(path).status_code == 403

    s.current.user = s.admin

    assert s.client.get(
        path
    ).json()["loaded"] is False

    assert s.client.post(
        "/operations/financial/fixtures"
    ).status_code == 200

    order = s.client.get(
        path
    ).json()["orders"][0]

    payload = {
        "revision": order["revision"],
        "action": "AMEND",
        "gross": "600000",
        "quantity": "60",
        "reason": "Increase agreed order",
    }

    endpoint = path + "/PO-001"

    assert s.client.post(
        endpoint + "/preview",
        json=payload,
    ).json()["applied"] is False

    assert s.client.post(
        endpoint + "/apply",
        json=payload,
    ).status_code == 200

    assert s.client.post(
        endpoint + "/apply",
        json=payload,
    ).status_code == 409

    order = s.client.get(
        path
    ).json()["orders"][0]

    assert order["version"] == 2

    assert s.client.get(
        "/operations"
    ).json()["financial"]["orders"][0] == order

    s.current.user = s.outsider

    assert s.client.get(
        path
    ).json()["orders"] == []

    assert s.client.post(
        endpoint + "/apply",
        json=payload,
    ).status_code == 409


def test_actual_ai_and_review_state(
    scenario,
    monkeypatch,
):
    s = scenario

    monkeypatch.setattr(intel, "reviews", {})

    s.current.user = s.admin

    path = (
        f"/operations/intelligence/documents/"
        f"{s.doc.document_id}"
    )

    entry = s.store.entries[s.doc.document_id]

    data = entry.document.extraction.model_dump(
        mode="json"
    )

    data["invoice"]["invoice_date"] = (
        now().date() + timedelta(days=1)
    ).isoformat()

    entry.document = entry.document.model_copy(
        update={
            "extraction": ExtractionResult.model_validate(
                data
            )
        }
    )

    po = ExtractionResult.model_validate({
        "document_type": "PO",
        "outcome": "SUCCESS",
        "method": "MOCK",

        "purchase_order": {
            "po_number": "PO-RISK",
            "supplier_name": "Demo Supplier B",
            "order_date": now().date().isoformat(),
            "currency": "EGP",
            "total_amount": "200",

            "line_items": [
                {
                    "description": "Demo item",
                    "quantity": "4",
                    "unit_price": "50",
                    "line_total": "200",
                }
            ],
        },
    })

    candidate = s.store.add(
        s.admin.company_id,
        s.admin.id,
        "PO",
        "po.png",
        "image/png",
        b"po",
        extraction=po,
        status="APPROVED",
        fixture=True,
    )

    # Identical candidate from another tenant
    # must never leak.

    s.store.add(
        s.outsider.company_id,
        s.outsider.id,
        "PO",
        "private.png",
        "image/png",
        b"other",
        extraction=po,
        status="APPROVED",
        fixture=True,
    )

    first = s.client.get(path)

    assert first.status_code == 200, first.text

    result = first.json()

    assert result["risk_score"] >= 20
    assert result["duplicates"]

    assert [
        c["po_id"]
        for c in result["candidates"]
    ] == [
        str(candidate.document_id)
    ]

    signal = next(
        x
        for x in result["signals"]
        if x["code"] == "A5"
    )

    payload = {
        "revision": result["revision"],
        "kind": "signal",
        "target": signal["key"],
        "action": "DISMISS",
        "reason": "Reviewed document date",
    }

    response = s.client.post(
        path + "/decisions",
        json=payload,
    )

    assert response.status_code == 200, response.text

    assert (
        response.json()["risk_score"]
        == result["risk_score"] - 20
    )

    assert s.client.post(
        path + "/decisions",
        json=payload,
    ).status_code == 409

    new = response.json()

    assert s.client.post(
        path + "/decisions",
        json={
            **payload,
            "revision": new["revision"],
        },
    ).status_code == 409

    assert s.client.post(
        path + "/decisions",
        json={
            **payload,
            "revision": new["revision"],
            "target": str(uuid4()),
        },
    ).status_code == 422

    s.current.user = s.outsider

    assert s.client.get(path).status_code == 404

    s.current.user = s.reviewer

    assert s.client.get(path).status_code == 403


@pytest.mark.parametrize(
    "action,gross,quantity,reason,code",
    [
        (
            "OTHER",
            None,
            None,
            "Valid change reason",
            "INVALID_ACTION",
        ),
        (
            "AMEND",
            D("600000"),
            D("60"),
            "short",
            "REASON_REQUIRED",
        ),
        (
            "CANCEL",
            D("1"),
            None,
            "Valid change reason",
            "INVALID_AMOUNT",
        ),
        (
            "AMEND",
            None,
            D("50"),
            "Valid change reason",
            "INVALID_AMOUNT",
        ),
        (
            "AMEND",
            D("500000"),
            D("50"),
            "Valid change reason",
            "NO_CHANGE",
        ),
    ],
)
def test_invalid_version_actions(
    action,
    gross,
    quantity,
    reason,
    code,
):
    ledger = sample_ledger()
    before = ledger.snapshot()

    with pytest.raises(AppException) as exc:
        ledger.change_order(
            "PO-001",
            ledger.balance("PO-001")["revision"],
            action,
            gross,
            quantity,
            "admin",
            reason,
        )

    assert exc.value.code == code
    assert ledger.snapshot() == before


def test_cancelled_order_cannot_be_amended():
    ledger = sample_ledger()

    ledger.change_order(
        "PO-002",
        ledger.balance("PO-002")["revision"],
        "CANCEL",
        None,
        None,
        "admin",
        "Cancel unused order",
    )

    with pytest.raises(AppException) as exc:
        ledger.change_order(
            "PO-002",
            ledger.balance("PO-002")["revision"],
            "AMEND",
            D("100000"),
            D("10"),
            "admin",
            "Invalid reopening",
        )

    assert exc.value.code == "ORDER_CANCELLED"


def test_intelligence_decisions_and_history(
    scenario,
    monkeypatch,
):
    s = scenario

    monkeypatch.setattr(intel, "reviews", {})

    s.current.user = s.admin

    path = (
        f"/operations/intelligence/documents/"
        f"{s.doc.document_id}"
    )

    doc = s.store.entries[s.doc.document_id]

    data = doc.document.extraction.model_dump(
        mode="json"
    )

    data["invoice"]["invoice_date"] = (
        now().date().isoformat()
    )

    doc.document = doc.document.model_copy(
        update={
            "extraction": ExtractionResult.model_validate(
                data
            )
        }
    )

    history = {
        **data["invoice"],
        "invoice_number": "HIST-1",
        "invoice_date": (
            now().date() - timedelta(days=1)
        ).isoformat(),
    }

    s.store.add(
        s.admin.company_id,
        s.admin.id,
        "INVOICE",
        "history.png",
        "image/png",
        b"history",
        extraction=ExtractionResult.model_validate({
            **data,
            "invoice": history,
        }),
        status="APPROVED",
        fixture=True,
    )

    po_data = {
        "document_type": "PO",
        "outcome": "SUCCESS",
        "method": "MOCK",

        "purchase_order": {
            "po_number": "PO-1",
            "supplier_name": "Demo Supplier B",
            "order_date": now().date().isoformat(),
            "currency": "EGP",
            "total_amount": "200",

            "line_items": [
                {
                    "description": "Demo item",
                    "quantity": "4",
                    "unit_price": "50",
                    "line_total": "200",
                }
            ],
        },
    }

    po1 = s.store.add(
        s.admin.company_id,
        s.admin.id,
        "PO",
        "po1.png",
        "image/png",
        b"po1",
        extraction=ExtractionResult.model_validate(
            po_data
        ),
        status="APPROVED",
        fixture=True,
    )

    po2 = s.store.add(
        s.admin.company_id,
        s.admin.id,
        "PO",
        "po2.png",
        "image/png",
        b"po2",
        extraction=ExtractionResult.model_validate(
            po_data
        ),
        status="APPROVED",
        fixture=True,
    )

    po_data["purchase_order"]["currency"] = "USD"

    po3 = s.store.add(
        s.admin.company_id,
        s.admin.id,
        "PO",
        "po3.png",
        "image/png",
        b"po3",
        extraction=ExtractionResult.model_validate(
            po_data
        ),
        status="APPROVED",
        fixture=True,
    )

    assert s.client.get(
        "/operations/intelligence/documents"
    ).status_code == 200

    assert s.client.get(
        f"/operations/intelligence/documents/"
        f"{po1.document_id}"
    ).status_code == 422

    result = s.client.get(path).json()

    def decide(kind, target, action, expected):
        nonlocal result

        res = s.client.post(
            path + "/decisions",
            json={
                "revision": result["revision"],
                "kind": kind,
                "target": str(target),
                "action": action,
                "reason": "Reviewed source evidence",
            },
        )

        assert res.status_code == expected, res.text

        if expected == 200:
            result = res.json()

    decide(
        "candidate",
        po3.document_id,
        "ACCEPT",
        422,
    )

    decide(
        "candidate",
        po1.document_id,
        "ACCEPT",
        200,
    )

    decide(
        "candidate",
        po2.document_id,
        "ACCEPT",
        422,
    )

    decide(
        "candidate",
        po2.document_id,
        "DISMISS",
        200,
    )

    decide(
        "duplicate",
        result["duplicates"][0]["candidate_id"],
        "RESOLVE",
        200,
    )

    assert len(result["decisions"]) == 3

    assert s.client.get(
        path
    ).json()["revision"] == result["revision"]

    assert s.client.get(
        "/operations"
    ).json()["financial"] is None

    assert s.store.get(
        s.admin.company_id,
        s.doc.document_id,
    ).status == "PENDING_REVIEW"

    doc.document = doc.document.model_copy(
        update={
            "updated_at": now(),
        }
    )

    new = s.client.get(path).json()

    assert new["decisions"] == []
    assert len(new["history"]) == 3


def test_missing_and_unsafe_evidence(
    scenario,
    monkeypatch,
):
    s = scenario

    monkeypatch.setattr(intel, "reviews", {})

    s.current.user = s.admin

    path = (
        f"/operations/intelligence/documents/"
        f"{s.doc.document_id}"
    )

    entry = s.store.entries[s.doc.document_id]
    doc = entry.document

    entry.document = doc.model_copy(
        update={"extraction": None}
    )

    assert s.client.get(path).status_code == 422

    entry.document = doc.model_copy(
        update={"status": "FAILED"}
    )

    assert s.client.get(path).status_code == 409

    data = doc.extraction.model_dump(mode="json")

    data["invoice"]["total_amount"] = "1000000000000"

    entry.document = doc.model_copy(
        update={
            "extraction": ExtractionResult.model_validate(
                data
            )
        }
    )

    assert s.client.get(path).status_code == 422

    data["invoice"]["total_amount"] = "0.0000001"

    entry.document = doc.model_copy(
        update={
            "extraction": ExtractionResult.model_validate(
                data
            )
        }
    )

    assert s.client.get(path).status_code == 422

    data["invoice"]["total_amount"] = "110"

    data["invoice"]["line_items"] *= 41

    entry.document = doc.model_copy(
        update={
            "extraction": ExtractionResult.model_validate(
                data
            )
        }
    )

    assert s.client.get(path).status_code == 422

    entry.document = doc


def test_analysis_excludes_unusable_history(
    scenario,
    monkeypatch,
):
    s = scenario

    monkeypatch.setattr(intel, "reviews", {})

    s.current.user = s.admin

    doc = s.store.entries[
        s.doc.document_id
    ].document

    path = (
        f"/operations/intelligence/documents/"
        f"{doc.document_id}"
    )

    raw = doc.extraction.model_dump(mode="json")

    raw["invoice"]["invoice_date"] = (
        now().date() - timedelta(days=1)
    ).isoformat()

    raw["invoice"]["invoice_number"] = "PARTIAL-1"

    raw["invoice"]["line_items"][0][
        "unit_price"
    ] = None

    raw["invoice"]["tax_amount"] = None

    s.store.add(
        s.admin.company_id,
        s.admin.id,
        "INVOICE",
        "partial.png",
        "image/png",
        b"partial",
        extraction=ExtractionResult.model_validate(
            raw
        ),
        status="APPROVED",
        fixture=True,
    )

    raw["invoice"]["total_amount"] = (
        "1000000000000"
    )

    s.store.add(
        s.admin.company_id,
        s.admin.id,
        "INVOICE",
        "invalid.png",
        "image/png",
        b"invalid",
        extraction=ExtractionResult.model_validate(
            raw
        ),
        status="APPROVED",
        fixture=True,
    )

    s.store.add(
        s.admin.company_id,
        s.admin.id,
        "INVOICE",
        "missing.png",
        "image/png",
        b"missing",
        status="PENDING_REVIEW",
        fixture=True,
    )

    result = s.client.get(path)

    assert result.status_code == 200, result.text

    assert result.json()[
        "skipped_invalid_documents"
    ] == 1

    assert result.json()["risk_score"] >= 0

    # Unexpected errors must not be mislabeled
    # as bad historical evidence.

    original = intel.canonical

    def unavailable(entry):
        if entry.document.file_name == "invalid.png":
            raise AppException(
                "UNAVAILABLE",
                "Storage unavailable",
                503,
            )

        return original(entry)

    monkeypatch.setattr(
        intel,
        "canonical",
        unavailable,
    )

    assert s.client.get(path).status_code == 503


def test_review_history_limit_preserves_prior_decisions(
    scenario,
    monkeypatch,
):
    s = scenario

    s.current.user = s.admin

    key = (
        s.admin.company_id,
        s.doc.document_id,
    )

    history = [
        {"evidence": "old"}
        for _ in range(200)
    ]

    monkeypatch.setattr(
        intel,
        "reviews",
        {key: history},
    )

    path = (
        f"/operations/intelligence/documents/"
        f"{s.doc.document_id}"
    )

    result = s.client.get(path).json()

    response = s.client.post(
        path + "/decisions",
        json={
            "revision": result["revision"],
            "kind": "duplicate",
            "target": result["duplicates"][0][
                "candidate_id"
            ],
            "action": "DISMISS",
            "reason": "Reviewed duplicate evidence",
        },
    )

    assert response.status_code == 409
    assert len(history) == 200


def test_missing_ai_dependency_is_explicit(
    monkeypatch,
):
    import builtins

    original = builtins.__import__

    def unavailable(name, *args, **kwargs):
        if name == "ai.intelligence":
            raise ImportError(
                "Missing local AI dependency"
            )

        return original(
            name,
            *args,
            **kwargs,
        )

    monkeypatch.setattr(
        builtins,
        "__import__",
        unavailable,
    )

    with pytest.raises(AppException) as exc:
        intel.ai_modules()

    assert exc.value.code == "AI_UNAVAILABLE"
    assert exc.value.status_code == 503


def test_existing_workflow_limits_and_seed_replay(
    scenario,
    monkeypatch,
):
    from app.api import financial_operations as ops
    from types import SimpleNamespace

    s = scenario
    s.current.user = s.admin

    before = s.client.post(
        "/operations/financial/fixtures"
    ).json()

    assert s.client.post(
        "/operations/financial/fixtures"
    ).json() == before

    entry = s.store.entries[s.doc.document_id]

    meta = ops.company(s.admin).documents.setdefault(
        s.doc.document_id,
        ops.DocumentActivity(),
    )

    meta.comments.extend(
        {
            "id": str(uuid4()),
            "author": "Reviewer",
            "body": "Existing",
            "at": now(),
        }

        for _ in range(100)
    )

    view = ops.describe(
        s.admin,
        entry.document,
        meta,
    )

    endpoint = (
        f"/operations/documents/"
        f"{s.doc.document_id}/actions"
    )

    res = s.client.post(
        endpoint,
        json={
            "action": "comment",
            "revision": view["revision"],
            "reason": "One more comment",
        },
    )

    assert res.status_code == 409
    assert len(meta.comments) == 100

    monkeypatch.setattr(
        ops,
        "get_settings",
        lambda: SimpleNamespace(
            is_development=False,
            is_testing=False,
            AUTH_STORAGE="postgres",
        ),
    )

    with pytest.raises(AppException) as exc:
        ops.memory_only()

    assert exc.value.code == "NOT_AVAILABLE"


def test_recipient_pagination_and_completed_policy_defense(
    scenario,
):
    from app.api import financial_operations as ops

    s = scenario

    doc = s.store.entries[
        s.doc.document_id
    ].document.model_copy(
        update={"status": "REVIEWED"}
    )

    issues, duplicates = s.store.checks(
        s.admin.company_id,
        s.doc.document_id,
    )

    meta = ops.DocumentActivity(
        reviewer=s.reviewer.id,

        review_hash=ops.review_fingerprint(
            doc,
            issues,
            duplicates,
        ),
    )

    members = [
        s.reviewer,
        s.admin,
        s.second,
    ]

    s.service.repository.list_users_by_company = (
        lambda company, offset, size: (
            members[offset:offset + 1],
            len(members),
        )
    )

    assert ops.eligible_admins(
        s.service,
        s.reviewer,
        doc,
        meta,
    ) == [
        s.admin.id,
        s.second.id,
    ]

    # Defensive check if approval metadata already
    # has its full step count but a recovery/import
    # left the document status as REVIEWED.

    meta.approvals.append(s.admin.id)

    assert ops.describe(
        s.second,
        doc,
        meta,
    )["denial"] == "APPROVAL_COMPLETE"