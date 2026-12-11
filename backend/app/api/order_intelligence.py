"""Local business intelligence and PO-version endpoints; no live posting."""

from dataclasses import asdict
from datetime import timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import json
import sys
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from app.api import financial_operations as ops
from app.api.workspace import CurrentUser
from app.core.exceptions import AppException
from app.services.financial_ledger import fail
from app.services.validation_service import get_extracted_data
from app.services.workspace_service import now


router = APIRouter(
    prefix="/operations",
    tags=["Order intelligence"],
    dependencies=[Depends(ops.memory_only)],
)


# Development repository.
# Each review is bound to a specific evidence hash.
reviews: dict[tuple[UUID, UUID], list[dict]] = {}


def ai_modules():
    root = str(
        Path(__file__).resolve().parents[3]
    )

    if root not in sys.path:
        sys.path.insert(0, root)

    try:
        from ai.intelligence import (
            anomalies,
            duplicates,
            hybrid_matching,
            suppliers,
        )

        from ai.intelligence.semantic import (
            embedder_status,
        )

    except ImportError:
        fail(
            "AI_UNAVAILABLE",
            "Install the project AI requirements.",
            503,
        )

    return (
        anomalies,
        duplicates,
        hybrid_matching,
        suppliers,
        embedder_status,
    )


def digest(value):
    return sha256(
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        ).encode()
    ).hexdigest()


def canonical(entry):
    doc = entry.document
    extracted = get_extracted_data(doc)

    if extracted is None:
        return None

    raw = extracted.model_dump(mode="json")

    # Refuse unsafe numerical inputs rather than
    # letting the AI fabricate results.

    def number(value):
        if value is None:
            return None

        amount = Decimal(str(value))

        if (
            not amount.is_finite()
            or not 0 <= amount <= Decimal("999999999999")
            or amount != amount.quantize(
                Decimal("0.000001")
            )
        ):
            fail(
                "INVALID_EVIDENCE",
                "Correct invalid numeric document fields.",
                422,
            )

        return str(amount)

    items = raw.get("line_items", [])

    if len(items) > 40:
        fail(
            "ANALYSIS_LIMIT",
            "Local analysis supports up to 40 lines per document.",
            422,
        )

    return {
        "id": str(doc.document_id),
        "name": doc.file_name,
        "kind": doc.document_type,
        "status": doc.status,
        "fixture": doc.is_fixture,
        "sha256": entry.digest,

        "number": (
            raw.get("invoice_number")
            or raw.get("po_number")
        ),

        "date": (
            raw.get("invoice_date")
            or raw.get("order_date")
        ),

        "uploaded_at": doc.created_at.isoformat(),
        "updated_at": doc.updated_at.isoformat(),

        "supplier_name": raw.get("supplier_name"),
        "currency": raw.get("currency"),

        **{
            key: number(raw.get(key))
            for key in (
                "total_amount",
                "subtotal",
                "tax_amount",
                "discount_amount",
            )
        },

        "items": [
            {
                "description": row.get("description"),

                **{
                    key: number(row.get(key))
                    for key in (
                        "quantity",
                        "unit_price",
                        "line_total",
                    )
                },
            }

            for row in items
        ],
    }


def report(user, document_id):
    entry = ops.workspace._entry(
        user.company_id,
        document_id,
    )

    (
        anomalies,
        duplicates,
        matching,
        suppliers,
        embedder_status,
    ) = ai_modules()

    current = canonical(entry)

    if (
        current is None
        or current["kind"] != "INVOICE"
    ):
        fail(
            "INVALID_DOCUMENT",
            "Select an invoice with extracted data.",
            422,
        )

    if current["status"] in (
        "UPLOADED",
        "PROCESSING",
        "FAILED",
    ):
        fail(
            "INVALID_DOCUMENT",
            "The invoice is not ready for analysis.",
            409,
        )

    today = now().date()
    cutoff = today - timedelta(days=365)

    other = []
    skipped = 0

    for candidate in ops.workspace._company(
        user.company_id
    ):
        doc = candidate.document

        if (
            doc.document_id == document_id
            or doc.is_fixture != current["fixture"]
            or doc.created_at.date() < cutoff
            or doc.status in (
                "UPLOADED",
                "PROCESSING",
                "FAILED",
            )
        ):
            continue

        try:
            data = canonical(candidate)

        except AppException as exc:
            if exc.code not in (
                "ANALYSIS_LIMIT",
                "INVALID_EVIDENCE",
            ):
                raise

            skipped += 1
            continue

        if data is not None:
            other.append(data)

    other.sort(
        key=lambda x: (
            x["date"] or "",
            x["uploaded_at"],
            x["id"],
        )
    )

    inv = [
        x
        for x in other
        if x["kind"] == "INVOICE"
    ]

    prior = [
        x
        for x in inv

        if x["date"]
        and current["date"]

        and (
            x["date"],
            x["uploaded_at"],
        ) < (
            current["date"],
            current["uploaded_at"],
        )
    ]

    key = suppliers.supplier_key(
        current["supplier_name"]
    )

    same = [
        x
        for x in prior
        if key

        and suppliers.supplier_key(
            x["supplier_name"]
        ) == key
    ]

    approved = [
        x
        for x in prior
        if x["status"] == "APPROVED"
        and current["currency"]
        and x["currency"] == current["currency"]
    ]

    own = [
        x
        for x in approved
        if x in same
    ]

    prices = {}
    tax_rates = []

    for x in own:
        for item in x["items"]:
            if item["unit_price"] is not None:
                prices[
                    anomalies.item_key(item)
                ] = item["unit_price"]

        subtotal = x["subtotal"]
        tax = x["tax_amount"]

        if (
            subtotal
            and tax is not None
            and Decimal(subtotal) > 0
        ):
            base = (
                Decimal(subtotal)
                - Decimal(x["discount_amount"] or "0")
            )

            tax_rates.append(
                float(
                    Decimal(tax)
                    / (
                        base
                        if base > 0
                        else Decimal(subtotal)
                    )
                )
            )

    known = sorted({
        x["supplier_name"]
        for x in other
        if x["supplier_name"]
    })

    supplier = asdict(
        suppliers.resolve_supplier(
            current["supplier_name"] or "",

            [
                {
                    "id": name,
                    "name": name,
                }
                for name in known
            ],
        )
    )

    risk = anomalies.detect(
        current,
        {
            "supplier_totals": [
                x["total_amount"]
                for x in own
                if x["total_amount"] is not None
            ],

            "company_totals": [
                x["total_amount"]
                for x in approved
                if x["total_amount"] is not None
            ],

            "supplier_document_count": len(same),
            "last_prices": prices,
            "supplier_tax_rates": tax_rates,
            "today": today.isoformat(),
        },
    )

    flags = duplicates.find_duplicates(
        current,
        inv,
    )

    pos = [
        x
        for x in other
        if x["kind"] == "PO"
    ]

    pos.sort(
        key=lambda x: (
            -suppliers.similarity(
                current["supplier_name"],
                x["supplier_name"],
            ),
            x["id"],
        )
    )

    candidates = (
        matching.rank(
            current,
            pos[:20],
            top=20,
        )
        if pos
        else []
    )

    signals = [
        {
            **item,
            "key": digest([index, item]),
        }

        for index, item in enumerate(
            risk["signals"]
        )
    ]

    base = {
        "invoice": current,
        "supplier": supplier,
        "signals": signals,
        "duplicates": flags,

        "candidates": [
            x.as_dict()
            for x in candidates
        ],

        "recommendation": matching.decide(
            candidates
        ),

        "model": embedder_status(),

        "skipped_invalid_documents": skipped,

        "candidate_count": len(pos),

        "analysed_count": min(
            len(pos),
            20,
        ),

        "mode": "MEMORY",

        "as_of": today.isoformat(),

        "limitations": [
            "No approved supplier master; supplier identity is a suggestion.",

            "No OCR text, perceptual hash, PO reference, correction evidence or approval-limit context in this adapter.",

            "Candidate PO total is not a verified remaining balance. No automatic posting.",

            "Only valid same-company, same-fixture-class documents uploaded in the last 365 days; up to 20 POs.",
        ],
    }

    evidence = digest({
        k: v
        for k, v in base.items()
        if k != "as_of"
    })

    records = reviews.get(
        (
            user.company_id,
            document_id,
        ),
        [],
    )

    active = [
        x
        for x in records
        if x["evidence"] == evidence
    ]

    resolved = {
        x["target"]
        for x in active
        if x["kind"] == "signal"
    }

    remaining = [
        {
            **x,
            "resolved": x["key"] in resolved,
        }
        for x in signals
    ]

    score, level = anomalies.risk(
        remaining
    )

    return {
        **base,

        "signals": remaining,

        "risk_score": score,
        "risk_level": level,

        "evidence": evidence,

        "revision": digest(
            [evidence, active]
        ),

        "decisions": active,
        "history": records,
    }


class Decision(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    revision: str = Field(
        min_length=64,
        max_length=64,
    )

    kind: Literal[
        "signal",
        "duplicate",
        "candidate",
    ]

    target: str = Field(
        min_length=1,
        max_length=128,
    )

    action: Literal[
        "RESOLVE",
        "DISMISS",
        "ACCEPT",
    ]

    reason: str = Field(
        min_length=10,
        max_length=500,
    )


class OrderChange(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    revision: str = Field(
        min_length=64,
        max_length=64,
    )

    action: Literal[
        "AMEND",
        "CANCEL",
    ]

    gross: Decimal | None = None

    quantity: Decimal | None = None

    reason: str = Field(
        min_length=10,
        max_length=500,
    )


@router.get("/intelligence/documents")
def invoices(
    user: CurrentUser,
    response: Response,
):
    ops.admin(user)

    response.headers[
        "Cache-Control"
    ] = "private, no-store"

    with ops.workspace.lock:
        return [
            {
                "id": e.document.document_id,

                "name": e.document.file_name,

                "fixture": e.document.is_fixture,
            }

            for e in ops.workspace._company(
                user.company_id
            )

            if e.document.document_type == "INVOICE"

            and e.document.extraction

            and e.document.status not in (
                "UPLOADED",
                "PROCESSING",
                "FAILED",
            )
        ]


@router.get(
    "/intelligence/documents/{document_id}"
)
def inspect_invoice(
    document_id: UUID,
    user: CurrentUser,
    response: Response,
):
    ops.admin(user)

    response.headers[
        "Cache-Control"
    ] = "private, no-store"

    with ops.workspace.lock:
        return report(
            user,
            document_id,
        )


@router.post(
    "/intelligence/documents/{document_id}/decisions"
)
def decide(
    document_id: UUID,
    body: Decision,
    user: CurrentUser,
):
    ops.admin(user)

    with ops.workspace.lock:
        view = report(
            user,
            document_id,
        )

        if body.revision != view["revision"]:
            fail(
                "CONFLICT",
                "Analysis changed. Refresh and review again.",
            )

        if any(
            d["kind"] == body.kind
            and d["target"] == body.target
            for d in view["decisions"]
        ):
            fail(
                "ALREADY_DECIDED",
                "This evidence has already been reviewed.",
            )

        if body.kind == "signal":
            valid = (
                body.action in (
                    "RESOLVE",
                    "DISMISS",
                )

                and any(
                    x["key"] == body.target
                    for x in view["signals"]
                )
            )

        elif body.kind == "duplicate":
            valid = (
                body.action in (
                    "RESOLVE",
                    "DISMISS",
                )

                and any(
                    x["candidate_id"] == body.target
                    for x in view["duplicates"]
                )
            )

        else:
            candidate = next(
                (
                    x
                    for x in view["candidates"]
                    if x["po_id"] == body.target
                ),
                None,
            )

            valid = (
                candidate is not None

                and body.action in (
                    "ACCEPT",
                    "DISMISS",
                )
            )

            if (
                body.action == "ACCEPT"
                and candidate is not None
            ):
                valid = (
                    valid

                    and not candidate["conflicts"]

                    and not any(
                        d["kind"] == "candidate"
                        and d["action"] == "ACCEPT"
                        for d in view["decisions"]
                    )
                )

        if not valid:
            fail(
                "INVALID_DECISION",
                "The requested decision is not permitted.",
                422,
            )

        key = (
            user.company_id,
            document_id,
        )

        history = reviews.setdefault(
            key,
            [],
        )

        if len(history) >= 200:
            fail(
                "REVIEW_LIMIT",
                "Local review history limit reached.",
            )

        anomalies, *_ = ai_modules()

        history.append({
            **body.model_dump(
                exclude={"revision"}
            ),

            "evidence": view["evidence"],

            "actor": str(user.id),

            "at": now().isoformat(),
        })

        # Build the response from the checked snapshot;
        # never re-run AI after committing.

        active = [
            *view["decisions"],
            history[-1],
        ]

        signals = [
            {
                **x,

                "resolved": (
                    x["resolved"]

                    or (
                        body.kind == "signal"
                        and x["key"] == body.target
                    )
                ),
            }

            for x in view["signals"]
        ]

        # The original risk scoring module
        # is the source of truth.

        score, level = anomalies.risk(
            signals
        )

        return {
            **view,

            "signals": signals,

            "risk_score": score,

            "risk_level": level,

            "decisions": active,

            "history": history,

            "revision": digest([
                view["evidence"],
                active,
            ]),
        }


@router.get("/order-history")
def orders(
    user: CurrentUser,
    response: Response,
):
    ops.admin(user)

    response.headers[
        "Cache-Control"
    ] = "private, no-store"

    with ops.workspace.lock:
        ledger = ops.company(user).ledger

        return ops.encode({
            "orders": (
                []
                if ledger is None
                else ledger.snapshot()["orders"]
            ),

            "loaded": ledger is not None,

            "mode": "SYNTHETIC",
        })


@router.post(
    "/order-history/{order_id}/preview"
)
def preview(
    order_id: str,
    body: OrderChange,
    user: CurrentUser,
):
    with ops.workspace.lock:
        return ops.encode(
            ops.ledger_for(user).change_order(
                order_id,
                body.revision,
                body.action,
                body.gross,
                body.quantity,
                str(user.id),
                body.reason,
                preview=True,
            )
        )


@router.post(
    "/order-history/{order_id}/apply"
)
def apply(
    order_id: str,
    body: OrderChange,
    user: CurrentUser,
):
    with ops.workspace.lock:
        return ops.encode(
            ops.ledger_for(user).change_order(
                order_id,
                body.revision,
                body.action,
                body.gross,
                body.quantity,
                str(user.id),
                body.reason,
            )
        )