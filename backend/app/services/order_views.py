
"""Read models over the same synthetic ledger; no independent monetary store."""

from collections import defaultdict
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timezone
from decimal import Decimal
from hashlib import sha256

from app.services.financial_ledger import OrderVersion, fail, positive


D = Decimal
ZERO = D(0)


def order_key(line):
    identity = (
        (
            line.tax_identity,
            line.number,
            line.currency,
            line.supplier,
        )
        if line.tax_identity
        else (line.id,)
    )

    return sha256(
        repr(identity).encode()
    ).hexdigest()


def grouped_orders(ledger):
    groups = defaultdict(list)

    for line in ledger.orders.values():
        groups[order_key(line)].append(
            ledger.balance(line.id)
        )

    result = []

    for key, lines in sorted(groups.items()):
        lines.sort(
            key=lambda line: (
                line["line_no"],
                line["id"],
            )
        )

        active = [
            line
            for line in lines
            if line["order_status"] == "ACTIVE"
        ]

        first = lines[0]

        total = sum(
            (line["gross"] for line in active),
            ZERO,
        )

        invoiced = sum(
            (line["invoiced"] for line in active),
            ZERO,
        )

        remaining = total - invoiced

        linked = {
            payment["invoice"]: payment
            for line in active
            for payment in line["linked_invoice_payment"]
        }

        payments = [
            linked[invoice_id]
            for invoice_id in sorted(linked)
        ]

        execution = "NOT_VERIFIED"

        if any(
            line["verified_delivered_quantity"] > 0
            for line in active
        ):
            execution = (
                "DELIVERED"
                if all(
                    line["execution_status"] == "DELIVERED"
                    for line in active
                )
                else "PARTIALLY_DELIVERED"
            )

        payment = "NOT_VERIFIED"

        if any(p["verified"] for p in payments):
            payment = (
                "OVERPAID_REVIEW"
                if any(
                    p["outstanding"] < 0
                    for p in payments
                )
                else "LINKED_INVOICES_PAID"
                if all(
                    p["outstanding"] == 0
                    for p in payments
                )
                else "LINKED_INVOICES_PARTIALLY_PAID"
            )

        line_ids = {
            line["id"]
            for line in lines
        }

        invoice_ids = {
            posting["invoice"]
            for line in lines
            for posting in line["postings"]
        }

        invoice_sources = tuple(
            (
                invoice_id,
                tuple(
                    ledger.sources.get(
                        invoice_id,
                        (),
                    )
                ),
            )
            for invoice_id in sorted(invoice_ids)
        )

        revision = sha256(
            repr(
                (
                    [
                        (
                            line["id"],
                            line["revision"],
                            line["source_references"],
                        )
                        for line in lines
                    ],
                    invoice_sources,
                    payments,
                )
            ).encode()
        ).hexdigest()

        references = {
            ref
            for line in lines
            for ref in (
                line["provenance"]
                + line["source_references"]
            )
        }

        references.update(
            ref
            for _, sources in invoice_sources
            for ref in sources
        )

        timeline = []

        for line in lines:
            timeline.extend(
                dict(
                    version,
                    event="VERSION",
                    line_id=line["id"],
                )
                for version in line["history"]
            )

            timeline.extend(
                dict(
                    posting,
                    event=posting["kind"],
                    line_id=line["id"],
                )
                for posting in line["postings"]
            )

        timeline.extend(
            dict(
                source,
                event="SOURCE",
                line_id=source["line"],
            )
            for source in ledger.source_reviews
            if source["line"] in line_ids
            or source["line"] in invoice_ids
        )

        timeline.extend(
            dict(
                verification,
                event=verification["kind"],
            )
            for verification in ledger.verifications.values()
            if verification["target"] in line_ids
            or verification["target"] in invoice_ids
        )

        timeline.extend(
            dict(
                decision,
                event="MATCH_DECISION",
                reference=key_,
            )
            for key_, decision
            in ledger.matching_decisions.items()
            if decision["order"] in line_ids
        )

        timeline.sort(
            key=lambda event: str(
                event.get("at") or ""
            )
        )

        result.append(
            {
                "id": key,
                "number": first["number"],
                "supplier": first["supplier"],
                "currency": first["currency"],
                "tax_identity": first["tax_identity"],
                "revision": revision,

                "order_status": (
                    "ACTIVE"
                    if active
                    else "CANCELLED"
                ),

                "gross": total,
                "invoiced": invoiced,
                "remaining": remaining,

                "progress": (
                    (invoiced * 100 / total).quantize(
                        D(".01")
                    )
                    if total
                    else None
                ),

                "invoicing_status": (
                    "CANCELLED"
                    if not active
                    else "OVER_INVOICED"
                    if remaining < 0
                    else "NOT_INVOICED"
                    if not invoiced
                    else "FULLY_INVOICED"
                    if not remaining
                    else "PARTIALLY_INVOICED"
                ),

                "execution_status": execution,
                "payment_status": payment,

                "document_status": (
                    "SYNTHETIC_EVIDENCE_PRESENT"
                    if active and all(
                        line["document_status"]
                        == "SYNTHETIC_EVIDENCE_PRESENT"
                        for line in active
                    )
                    else "FIXTURE_EVIDENCE_INCOMPLETE"
                ),

                "lines": lines,
                "linked_invoices": payments,
                "timeline": timeline,
                "references": sorted(references),
                "source": "SYNTHETIC_LEDGER",
            }
        )

    return result


def group_for(ledger, key):
    for group in grouped_orders(ledger):
        if group["id"] == key:
            return group

    fail(
        "NOT_FOUND",
        "Purchase order not found.",
        404,
    )


@dataclass(frozen=True)
class ComponentVersion(OrderVersion):
    net: Decimal | None = None
    tax: Decimal = ZERO
    discount: Decimal = ZERO


def component_history(history, current):
    """
    Preserve existing component-aware historical versions.

    Legacy versions may change gross only on taxless lines.
    Existing component-aware versions retain their original
    financial values.
    """

    return tuple(
        version
        if isinstance(
            version,
            ComponentVersion,
        )
        else ComponentVersion(
            **asdict(version),
            net=version.gross - current.tax,
            tax=current.tax,
            discount=current.discount,
        )
        for version in history
    )


def change_group(
    ledger,
    key,
    revision,
    changes,
    cancel,
    actor,
    reason,
):
    """
    Validate changes on a private ledger copy.

    The caller commits the result only while holding
    the workspace transaction lock.
    """

    before = group_for(ledger, key)

    if revision != before["revision"]:
        fail(
            "CONFLICT",
            "Order changed. Preview again.",
        )

    if before["order_status"] == "CANCELLED":
        fail(
            "ORDER_CANCELLED",
            "Order is cancelled.",
        )

    if not 10 <= len(reason.strip()) <= 500:
        fail(
            "REASON_REQUIRED",
            "Enter a review reason.",
            422,
        )

    active = {
        line["id"]: line
        for line in before["lines"]
        if line["order_status"] == "ACTIVE"
    }

    if (
        cancel and changes
        or not cancel and (
            not changes
            or not set(changes) <= set(active)
        )
    ):
        fail(
            "INVALID_CHANGE",
            "Select active order lines, "
            "or cancel without new amounts.",
            422,
        )

    trial = deepcopy(ledger)

    for line_id in active if cancel else changes:
        old = active[line_id]

        if cancel:
            trial.change_order(
                line_id,
                old["revision"],
                "CANCEL",
                None,
                None,
                actor,
                reason,
            )

            current = trial.orders[line_id]

            trial.versions[line_id] = (
                component_history(
                    trial.history(line_id),
                    current,
                )
            )

            continue

        update = changes[line_id]

        current = trial.orders[line_id]

        gross = update["gross"]
        quantity = update["quantity"]

        positive(gross)
        positive(quantity, "0.001")

        candidate = replace(
            current,
            gross=gross,
            quantity=quantity,
            net=update["net"],
            tax=update["tax"],
            discount=update["discount"],
        )

        components = candidate.validate_components()

        if candidate == current:
            fail(
                "NO_CHANGE",
                "The proposed line is unchanged.",
            )

        if (
            quantity < max(
                old["invoiced_quantity"],
                old["verified_delivered_quantity"],
            )
            or gross < old["invoiced"]
            or any(
                value < old[field]
                for value, field in zip(
                    components,
                    (
                        "invoiced_net",
                        "invoiced_tax",
                        "invoiced_discount",
                    ),
                )
            )
        ):
            fail(
                "ALLOCATION_REVIEW_REQUIRED",
                "Proposed line is below posted or "
                "delivered balances. "
                "Review linked postings first.",
            )

        history = trial.history(line_id)

        previous = component_history(
            history,
            current,
        )

        trial.orders[line_id] = candidate

        trial.versions[line_id] = previous + (
            ComponentVersion(
                len(history) + 1,
                "AMEND",
                gross,
                quantity,
                actor,
                reason.strip(),
                datetime.now(
                    timezone.utc
                ).isoformat(),
                *components,
            ),
        )

    return trial, {
        "before": before,
        "after": group_for(trial, key),
        "applied": False,
    }


def exception_rows(ledger, today: date):
    rows = []

    for group in grouped_orders(ledger):
        if group["order_status"] == "CANCELLED":
            continue

        codes = []

        if group["remaining"] < ZERO:
            codes.append("OVER_INVOICED")

        if (
            group["document_status"]
            == "FIXTURE_EVIDENCE_INCOMPLETE"
        ):
            codes.append("MISSING_DOCUMENTS")

        if (
            group["execution_status"] == "DELIVERED"
            and group["remaining"] > ZERO
        ):
            codes.append(
                "DELIVERED_NOT_FULLY_INVOICED"
            )

        for code in codes:
            rows.append(
                {
                    "code": code,
                    "order": group["id"],
                    "number": group["number"],
                    "currency": group["currency"],
                    "references": group["references"],
                }
            )

    for invoice in ledger.invoices.values():
        if invoice.kind != "INVOICE":
            continue

        balance = ledger.invoice_outstanding(
            invoice.id
        )

        codes = []

        if not any(
            event.invoice == invoice.id
            and event.kind == "INVOICE"
            and ledger.active(event)
            for event in ledger.events.values()
        ):
            codes.append("UNLINKED_INVOICE")

        if (
            balance["outstanding"] > ZERO
            and invoice.due_date
            and date.fromisoformat(
                invoice.due_date
            ) < today
        ):
            codes.append("OVERDUE_INVOICE")

        if (
            balance["paid"] > ZERO
            and balance["outstanding"] > ZERO
        ):
            codes.append("PARTIALLY_PAID")

        if balance["outstanding"] < ZERO:
            codes.append("OVERPAID_REVIEW")

        for code in codes:
            rows.append(
                dict(
                    balance,
                    code=code,
                    references=[invoice.id],
                )
            )

    for key, decision in (
        ledger.matching_decisions.items()
    ):
        if (
            decision["action"] == "CONFIRM"
            and not any(
                event.decision_id == key
                for event in ledger.events.values()
            )
            and decision["revision"]
            != ledger.matching_revision(
                decision["invoice"],
                decision["order"],
            )
        ):
            rows.append(
                {
                    "code": "STALE_MATCH",
                    "invoice": decision["invoice"],
                    "order_line": decision["order"],
                    "references": [key],
                }
            )

    return rows


def order_metrics(ledger):
    groups = grouped_orders(ledger)

    totals = defaultdict(
        lambda: {
            "orders": 0,
            "active": 0,
            "cancelled": 0,
            "completed_delivery": 0,
            "not_invoiced": 0,
            "partially_invoiced": 0,
            "fully_invoiced": 0,
            "over_invoiced": 0,
            "gross": ZERO,
            "invoiced": ZERO,
            "remaining": ZERO,
        }
    )

    for group in groups:
        row = totals[group["currency"]]

        row["orders"] += 1

        row[
            group["order_status"].lower()
        ] += 1

        if group["order_status"] == "ACTIVE":
            row[
                group["invoicing_status"].lower()
            ] += 1

            row["completed_delivery"] += int(
                group["execution_status"] == "DELIVERED"
            )

            for field in (
                "gross",
                "invoiced",
                "remaining",
            ):
                row[field] += group[field]

    return dict(totals)
