"""Exact, company-local ledger for synthetic development scenarios.

All mutations are serialized by the calling workspace repository lock.
"""

from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256

from app.core.exceptions import AppException


D = Decimal
ZERO = D("0")


def fail(code: str, message: str, status: int = 409):
    raise AppException(
        code=code,
        message=message,
        status_code=status,
    )


def positive(value: Decimal, quantum: str = "0.01"):
    if (
        not value.is_finite()
        or value <= ZERO
        or value > D("999999999999")
        or value != value.quantize(D(quantum))
    ):
        fail(
            "INVALID_AMOUNT",
            "Enter a positive amount with valid precision.",
            422,
        )

    return value


@dataclass(frozen=True)
class Line:
    id: str
    number: str
    quantity: Decimal
    gross: Decimal

    supplier: str = "Demo Supplies"
    currency: str = "EGP"
    uom: str = "EA"
    kind: str = "INVOICE"
    net: Decimal | None = None
    tax: Decimal = ZERO
    discount: Decimal = ZERO
    tax_identity: str = ""
    line_no: int = 1
    due_date: str | None = None

    def components(self):
        return (self.gross - self.tax if self.net is None else self.net, self.tax, self.discount)

    def validate_components(self):
        net, tax, discount = self.components()
        if any(not v.is_finite() or v < 0 or v > D("999999999999") or v != v.quantize(D("0.01")) for v in (net, tax, discount)) or net + tax != self.gross:
            fail("INVALID_COMPONENTS", "Gross must equal net after discount plus tax, with exact cents.", 422)
        return net, tax, discount


@dataclass(frozen=True)
class Posting:
    key: str
    actor: str
    invoice: str
    order: str
    quantity: Decimal
    gross: Decimal
    kind: str

    target: str | None = None
    reason: str = ""
    net: Decimal | None = None
    tax: Decimal = ZERO
    discount: Decimal = ZERO
    decision_id: str | None = None

    def components(self):
        return (self.gross - self.tax if self.net is None else self.net, self.tax, self.discount)

    at: str = field(
        default_factory=lambda: datetime.now(
            timezone.utc
        ).isoformat(),
        compare=False,
    )


@dataclass(frozen=True)
class OrderVersion:
    version: int
    action: str
    gross: Decimal
    quantity: Decimal
    actor: str
    reason: str

    at: str | None = None


@dataclass
class Ledger:
    orders: dict[str, Line] = field(
        default_factory=dict
    )

    invoices: dict[str, Line] = field(
        default_factory=dict
    )

    events: dict[str, Posting] = field(
        default_factory=dict
    )

    versions: dict[
        str,
        tuple[OrderVersion, ...],
    ] = field(default_factory=dict)

    sources: dict[str, tuple[str, ...]] = field(default_factory=dict)
    verifications: dict[str, dict] = field(default_factory=dict)
    source_reviews: list[dict] = field(default_factory=list)
    matching_decisions: dict[str, dict] = field(default_factory=dict)

    def register_line(self, line: Line, source: str, actor: str = "fixture", reason: str = "Synthetic identity reviewed"):
        """Synthetic canonical adapter: a reviewed issuer identity is required."""
        if not line.tax_identity or not source or not line.number or line.line_no < 1:
            fail("IDENTITY_REQUIRED", "Reviewed tax identity, number, line and source are required.", 422)

        positive(line.gross)
        positive(line.quantity, "0.001")
        line.validate_components()

        if line.kind not in ("PO", "INVOICE", "CREDIT"):
            fail("INVALID_KIND", "Unknown line kind.", 422)

        target = self.orders if line.kind == "PO" else self.invoices
        identity = (line.tax_identity, line.number, line.kind, line.line_no)

        existing_lines = [*self.orders.values(), *self.invoices.values()]

        # Validate source ownership across every canonical line before mutating.
        for current in existing_lines:
            current_identity = (
                current.tax_identity,
                current.number,
                current.kind,
                current.line_no,
            )

            if (
                source in self.sources.get(current.id, ())
                and identity != current_identity
            ):
                fail(
                    "SOURCE_CONFLICT",
                    "The source already belongs to a different canonical line.",
                )

        for current in existing_lines:
            same_identity = identity == (
                current.tax_identity,
                current.number,
                current.kind,
                current.line_no,
            )

            if same_identity:
                if replace(line, id=current.id) != current:
                    fail("IDENTITY_CONFLICT", "Conflicting source amounts or metadata require review.")

                if source not in self.sources.get(current.id, ()):
                    self.sources[current.id] = (*self.sources.get(current.id, ()), source)

                    self.source_reviews.append({
                        "line": current.id,
                        "source": source,
                        "actor": actor,
                        "reason": reason,
                        "at": datetime.now(timezone.utc).isoformat(),
                    })

                return current.id

        if line.id in self.orders or line.id in self.invoices:
            fail("IDENTITY_CONFLICT", "This line ID already exists.")

        target[line.id] = line
        self.sources[line.id] = (source,)

        self.source_reviews.append({
            "line": line.id,
            "source": source,
            "actor": actor,
            "reason": reason,
            "at": datetime.now(timezone.utc).isoformat(),
        })

        return line.id

    def matching_revision(self, invoice_id, order_id):
        invoice = self.invoices.get(invoice_id)

        if invoice is None:
            fail("NOT_FOUND", "Invoice line not found.", 404)

        events = tuple(
            e for e in self.events.values()
            if e.invoice == invoice_id
        )

        return sha256(repr((
            invoice,
            events,
            self.balance(order_id)["revision"],
            self.sources.get(invoice_id),
            self.sources.get(order_id),
        )).encode()).hexdigest()

    def preview_allocation(self, actor, invoice, order, quantity, gross, reason, target=None):
        revision = self.matching_revision(invoice, order)
        trial = deepcopy(self)
        key = "preview:" + revision

        trial.matching_decisions[key] = {
            "action": "CONFIRM",
            "actor": actor,
            "invoice": invoice,
            "order": order,
            "quantity": quantity,
            "gross": gross,
            "target": target,
            "revision": revision,
            "reason": reason,
        }

        event = trial.post(
            actor, key, invoice, order,
            quantity, gross, reason, target, key
        )

        return {
            "revision": revision,
            "before": self.balance(order),
            "after": trial.balance(order),
            "allocation": asdict(event),
            "applied": False,
        }

    def review_match(self, key, action, actor, invoice, order, quantity, gross, reason, revision, target=None):
        if action not in ("CONFIRM", "REJECT") or len(reason.strip()) < 10:
            fail("INVALID_DECISION", "Choose a decision and provide a review reason.", 422)

        decision = {
            "action": action,
            "actor": actor,
            "invoice": invoice,
            "order": order,
            "quantity": quantity,
            "gross": gross,
            "target": target,
            "revision": revision,
            "reason": reason,
        }

        old = self.matching_decisions.get(key)

        if old is not None:
            if old != decision:
                fail("IDEMPOTENCY_CONFLICT", "Decision key already used.")

            return old

        if revision != self.matching_revision(invoice, order):
            fail("CONFLICT", "Source or allocations changed. Preview again.")

        if action == "CONFIRM":
            self.preview_allocation(
                actor, invoice, order,
                quantity, gross, reason, target
            )

        self.matching_decisions[key] = decision

        return decision

    def verified_quantity(self, order_id):
        return sum(
            (
                D(e["amount"])
                for e in self.verifications.values()
                if e["kind"] == "DELIVERY"
                and e["target"] == order_id
            ),
            ZERO,
        )

    def invoice_outstanding(self, invoice_id):
        invoice = self.invoices.get(invoice_id)

        if invoice is None or invoice.kind != "INVOICE":
            fail("NOT_FOUND", "Invoice line not found.", 404)

        credits = sum(
            (
                -e.gross
                for e in self.events.values()
                if e.kind == "CREDIT"
                and self.active(e)
                and self.events[e.target].invoice == invoice_id
            ),
            ZERO,
        )

        paid = sum(
            (
                D(e["amount"])
                for e in self.verifications.values()
                if e["kind"] == "PAYMENT"
                and e["target"] == invoice_id
            ),
            ZERO,
        )

        return {
            "invoice": invoice_id,
            "currency": invoice.currency,
            "gross": invoice.gross,
            "credits": credits,
            "paid": paid,
            "outstanding": invoice.gross - credits - paid,
            "due_date": invoice.due_date,
            "verified": any(
                e["kind"] == "PAYMENT"
                and e["target"] == invoice_id
                for e in self.verifications.values()
            ),
        }

    def verify(self, key, kind, target, amount, evidence, actor, reason):
        """Explicit human confirmation of a synthetic evidence contract, never a live provider event."""
        if kind not in ("PAYMENT", "DELIVERY") or not evidence or len(reason.strip()) < 10:
            fail("INVALID_EVIDENCE", "Choose evidence and provide a review reason.", 422)

        positive(amount, "0.001" if kind == "DELIVERY" else "0.01")

        event = {
            "key": key,
            "kind": kind,
            "target": target,
            "amount": str(amount.normalize()),
            "evidence": evidence,
            "actor": actor,
            "reason": reason.strip(),
            "source": "SYNTHETIC_HUMAN_ATTESTATION",
        }

        old = self.verifications.get(key)

        if old is not None:
            if old != event:
                fail("IDEMPOTENCY_CONFLICT", "This verification key is already in use.")

            return old

        if any(e["evidence"] == evidence for e in self.verifications.values()):
            fail("EVIDENCE_REPLAY", "This evidence has already been recorded.")

        if kind == "DELIVERY":
            order = self.balance(target)

            if order["order_status"] == "CANCELLED" or self.verified_quantity(target) + amount > order["quantity"]:
                fail("DELIVERY_LIMIT", "Delivery exceeds the active order quantity.")

        elif amount > self.invoice_outstanding(target)["outstanding"]:
            fail("PAYMENT_LIMIT", "Payment exceeds outstanding invoice balance.")

        self.verifications[key] = event

        return event

    def history(self, order_id: str):
        order = self.orders.get(order_id)

        if order is None:
            fail(
                "NOT_FOUND",
                "Order not found.",
                404,
            )

        return self.versions.get(
            order_id,
            (
                OrderVersion(
                    1,
                    "ORIGINAL",
                    order.gross,
                    order.quantity,
                    "fixture",
                    "Original order",
                ),
            ),
        )

    def change_order(
        self,
        order_id: str,
        revision: str,
        action: str,
        gross: Decimal | None,
        quantity: Decimal | None,
        actor: str,
        reason: str,
        *,
        preview: bool = False,
    ):
        current = self.balance(order_id)

        if current["revision"] != revision:
            fail(
                "CONFLICT",
                "Order or allocations changed. Refresh and review again.",
            )

        if current["order_status"] == "CANCELLED":
            fail(
                "ORDER_CANCELLED",
                "Cancelled orders cannot be changed.",
            )

        if action not in ("AMEND", "CANCEL"):
            fail(
                "INVALID_ACTION",
                "Unknown order action.",
                422,
            )

        if not 10 <= len(reason.strip()) <= 500:
            fail(
                "REASON_REQUIRED",
                "Enter a reason of 10 to 500 characters.",
                422,
            )

        if action == "CANCEL":
            if gross is not None or quantity is not None:
                fail(
                    "INVALID_AMOUNT",
                    "Cancellation must not include new amounts.",
                    422,
                )

            if self.verified_quantity(order_id) > ZERO or any(
                event.order == order_id
                and event.kind != "REVERSAL"
                and self.active(event)
                for event in self.events.values()
            ):
                fail(
                    "ACTIVE_POSTINGS",
                    "Reverse active postings before cancelling.",
                )

            gross = current["gross"]
            quantity = current["quantity"]

        else:
            if gross is None or quantity is None:
                fail(
                    "INVALID_AMOUNT",
                    "Gross and quantity are required.",
                    422,
                )

            positive(gross)
            positive(quantity, "0.001")

            if (
                gross < current["invoiced"]
                or quantity < current["invoiced_quantity"]
                or quantity < self.verified_quantity(order_id)
            ):
                fail(
                    "PO_OVER_ALLOCATION",
                    "Proposed order is below posted balances.",
                )

            if (self.orders[order_id].net is not None or self.orders[order_id].tax or self.orders[order_id].discount) and gross != current["gross"]:
                fail("COMPONENTS_REQUIRED", "A tax-bearing amendment requires a reviewed component contract.", 422)

            if (
                gross == current["gross"]
                and quantity == current["quantity"]
            ):
                fail(
                    "NO_CHANGE",
                    "The proposed order is unchanged.",
                )

        result = {
            "action": action,
            "revision": revision,
            "previous_gross": current["gross"],
            "previous_quantity": current["quantity"],
            "proposed_gross": gross,
            "proposed_quantity": quantity,
            "remaining": (
                ZERO
                if action == "CANCEL"
                else gross - current["invoiced"]
            ),
            "remaining_quantity": (
                ZERO
                if action == "CANCEL"
                else quantity - current["invoiced_quantity"]
            ),
            "applied": False,
        }

        if preview:
            return result

        history = self.history(order_id)

        version = OrderVersion(
            len(history) + 1,
            action,
            gross,
            quantity,
            actor,
            reason.strip(),
            datetime.now(timezone.utc).isoformat(),
        )

        self.orders[order_id] = replace(
            self.orders[order_id],
            gross=gross,
            quantity=quantity,
        )

        self.versions[order_id] = (
            *history,
            version,
        )

        return {
            **result,
            "applied": True,
            "order": self.balance(order_id),
        }

    def replay(self, event: Posting):
        existing = self.events.get(event.key)

        if existing is not None and existing != event:
            fail(
                "IDEMPOTENCY_CONFLICT",
                "This operation key is already in use.",
            )

        return existing

    def active(self, event: Posting):
        return not any(
            item.kind == "REVERSAL"
            and item.target == event.key
            for item in self.events.values()
        )

    def balance(self, order_id: str):
        history = self.history(order_id)

        order = self.orders[order_id]

        entries = [
            event
            for event in self.events.values()
            if event.order == order_id
        ]

        gross = sum(
            (event.gross for event in entries),
            ZERO,
        )

        quantity = sum(
            (event.quantity for event in entries),
            ZERO,
        )

        cancelled = (
            history[-1].action == "CANCEL"
        )

        remaining = (
            ZERO
            if cancelled
            else order.gross - gross
        )

        revision = sha256(
            repr(
                (
                    history[-1],
                    tuple(entries),
                    tuple(
                        e for e in self.verifications.values()
                        if e["target"] == order_id
                        or any(p.invoice == e["target"] for p in entries)
                    ),
                )
            ).encode()
        ).hexdigest()

        net, tax, discount = order.validate_components()

        posted_components = tuple(
            sum((e.components()[i] for e in entries), ZERO)
            for i in range(3)
        )

        delivered = self.verified_quantity(order_id)

        linked = {
            e.invoice
            for e in entries
            if e.kind == "INVOICE" and self.active(e)
        }

        payment = [
            self.invoice_outstanding(i)
            for i in sorted(linked)
        ]

        return {
            **asdict(order),
            "net": net,
            "tax": tax,
            "discount": discount,
            "invoiced_net": posted_components[0],
            "invoiced_tax": posted_components[1],
            "invoiced_discount": posted_components[2],
            "remaining_net": ZERO if cancelled else net - posted_components[0],
            "remaining_tax": ZERO if cancelled else tax - posted_components[1],
            "remaining_discount": ZERO if cancelled else discount - posted_components[2],
            "verified_delivered_quantity": delivered,
            "linked_invoice_payment": payment,
            "source_references": list(self.sources.get(order_id, ())),

            "order_status": (
                "CANCELLED"
                if cancelled
                else "ACTIVE"
            ),

            "version": history[-1].version,

            "revision": revision,

            "history": [
                asdict(item)
                for item in history
            ],

            "invoiced": gross,
            "remaining": remaining,
            "invoiced_quantity": quantity,

            "remaining_quantity": (
                ZERO
                if cancelled
                else order.quantity - quantity
            ),

            "progress": (
                (gross * 100 / order.gross)
                .quantize(D("0.01"))
                if order.gross and not cancelled
                else None
            ),

            "invoicing_status": (
                "CANCELLED"
                if cancelled
                else "OVER_INVOICED"
                if remaining < 0
                else "NOT_INVOICED"
                if gross == 0
                else "FULLY_INVOICED"
                if remaining == 0
                else "PARTIALLY_INVOICED"
            ),

            "execution_status": "NOT_VERIFIED" if delivered == ZERO else "DELIVERED" if delivered == order.quantity else "PARTIALLY_DELIVERED",

            "payment_status": "NOT_VERIFIED" if not payment or not any(p["verified"] for p in payment) else
                "OVERPAID_REVIEW" if any(p["outstanding"] < ZERO for p in payment) else
                "LINKED_INVOICES_PAID" if all(p["outstanding"] == ZERO for p in payment) else "LINKED_INVOICES_PARTIALLY_PAID",

            "document_status": "SYNTHETIC_EVIDENCE_PRESENT" if linked and delivered else "FIXTURE_EVIDENCE_INCOMPLETE",

            "provenance": [
                event.key
                for event in entries
            ],

            "postings": [
                asdict(event)
                for event in entries
            ],
        }

    def post(
        self,
        actor: str,
        key: str,
        invoice_id: str,
        order_id: str,
        quantity: Decimal,
        gross: Decimal,
        reason: str,
        target: str | None = None,
        decision_id: str | None = None,
    ):
        invoice = self.invoices.get(invoice_id)
        order = self.orders.get(order_id)

        if invoice is None or order is None:
            fail(
                "NOT_FOUND",
                "Invoice or order not found.",
                404,
            )

        positive(quantity, "0.001")
        positive(gross)

        if invoice.tax_identity != order.tax_identity:
            fail("INCOMPATIBLE_LINES", "Reviewed tax identities do not match.")

        if (
            invoice.supplier,
            invoice.currency,
            invoice.uom,
        ) != (
            order.supplier,
            order.currency,
            order.uom,
        ):
            fail(
                "INCOMPATIBLE_LINES",
                "Supplier, currency or unit does not match.",
            )

        if (
            quantity * invoice.gross
            != gross * invoice.quantity
        ):
            fail(
                "AMOUNT_MISMATCH",
                "Amount must match the fixture invoice unit price.",
                422,
            )

        credit = invoice.kind == "CREDIT"

        invoice_components = invoice.validate_components()
        order_components = order.validate_components()

        net, tax, discount = (
            (value * quantity / invoice.quantity).quantize(D("0.01"))
            for value in invoice_components
        )

        if net + tax != gross:
            fail("COMPONENT_ROUNDING_CONFLICT", "Allocation components do not reconcile to gross.", 422)

        sign = -1 if credit else 1

        event = Posting(
            key,
            actor,
            invoice_id,
            order_id,
            -quantity if credit else quantity,
            -gross if credit else gross,
            "CREDIT" if credit else "INVOICE",
            target,
            reason,
            net * sign, tax * sign, discount * sign, decision_id,
        )

        if old := self.replay(event):
            return old

        if decision_id is None and (invoice.tax_identity or order.tax_identity):
            fail("DECISION_REQUIRED", "Confirm a revision-bound match before posting a canonical line.")

        if decision_id is not None:
            decision = self.matching_decisions.get(decision_id)

            if decision is None or decision["action"] != "CONFIRM" or (
                decision["actor"],
                decision["invoice"],
                decision["order"],
                decision["quantity"],
                decision["gross"],
                decision["target"],
            ) != (
                actor,
                invoice_id,
                order_id,
                quantity,
                gross,
                target,
            ):
                fail("INVALID_DECISION", "Posting does not match the authorized decision.", 403)

            if any(e.decision_id == decision_id for e in self.events.values()):
                fail("DECISION_ALREADY_POSTED", "The decision has already posted an allocation.")

            if decision["revision"] != self.matching_revision(invoice_id, order_id):
                fail("CONFLICT", "The confirmed match is stale. Preview again.")

        if self.history(order_id)[-1].action == "CANCEL":
            fail(
                "ORDER_CANCELLED",
                "Cancelled orders cannot receive allocations.",
            )

        used = [
            item
            for item in self.events.values()
            if item.invoice == invoice_id
            and item.kind != "REVERSAL"
            and self.active(item)
        ]

        if (
            sum(
                (abs(item.quantity) for item in used),
                ZERO,
            ) + quantity > invoice.quantity

            or sum(
                (abs(item.gross) for item in used),
                ZERO,
            ) + gross > invoice.gross
        ):
            fail(
                "INVOICE_OVER_ALLOCATION",
                "Invoice line is already allocated.",
            )

        if any(
            sum((abs(item.components()[i]) for item in used), ZERO) + value > invoice_components[i]
            for i, value in enumerate((net, tax, discount))
        ):
            fail("INVOICE_OVER_ALLOCATION", "Invoice component balance exceeded.")

        current = self.balance(order_id)

        if credit:
            prior = self.events.get(target or "")

            if (
                prior is None
                or prior.kind != "INVOICE"
                or prior.order != order_id
                or not self.active(prior)
            ):
                fail(
                    "INVALID_CREDIT_TARGET",
                    "Select an active invoice posting on this order.",
                )

            credits = [
                item
                for item in self.events.values()
                if item.kind == "CREDIT"
                and item.target == target
                and self.active(item)
            ]

            if (
                sum(
                    (-item.quantity for item in credits),
                    ZERO,
                ) + quantity > prior.quantity

                or sum(
                    (-item.gross for item in credits),
                    ZERO,
                ) + gross > prior.gross
            ):
                fail(
                    "CREDIT_OVER_ALLOCATION",
                    "Credit exceeds original posting.",
                )

            if any(
                sum((-item.components()[i] for item in credits), ZERO) + value > prior.components()[i]
                for i, value in enumerate((net, tax, discount))
            ):
                fail("CREDIT_OVER_ALLOCATION", "Credit exceeds original posting components.")

        else:
            if target is not None:
                fail(
                    "INVALID_TARGET",
                    "Invoice postings must not have a credit target.",
                    422,
                )

            if (
                any(
                    value > order_components[i] - current[field]
                    for i, (value, field) in enumerate(
                        zip(
                            (net, tax, discount),
                            ("invoiced_net", "invoiced_tax", "invoiced_discount"),
                        )
                    )
                )
                or quantity > current["remaining_quantity"]
                or gross > current["remaining"]
            ):
                fail(
                    "PO_OVER_ALLOCATION",
                    "Allocation exceeds remaining order balance.",
                )

        self.events[key] = event

        return event

    def reverse(
        self,
        actor: str,
        key: str,
        target: str,
        reason: str,
    ):
        prior = self.events.get(target)

        if prior is None:
            fail(
                "NOT_FOUND",
                "Posting not found.",
                404,
            )

        event = Posting(
            key,
            actor,
            prior.invoice,
            prior.order,
            -prior.quantity,
            -prior.gross,
            "REVERSAL",
            target,
            reason,
            *(-component for component in prior.components()),
        )

        if old := self.replay(event):
            return old

        if (
            prior.kind == "REVERSAL"
            or not self.active(prior)
        ):
            fail(
                "ALREADY_REVERSED",
                "Posting is not reversible.",
            )

        if any(
            item.kind == "CREDIT"
            and item.target == target
            and self.active(item)
            for item in self.events.values()
        ):
            fail(
                "REVERSE_CREDIT_FIRST",
                "Reverse dependent credits first.",
            )

        current = self.balance(prior.order)

        if (
            any(
                value > current[field]
                for value, field in zip(
                    event.components(),
                    ("remaining_net", "remaining_tax", "remaining_discount"),
                )
            )
            or event.gross > current["remaining"]
            or event.quantity > current["remaining_quantity"]
        ):
            fail(
                "PO_OVER_ALLOCATION",
                "Reversal would exceed the order balance.",
            )

        self.events[key] = event

        return event

    def snapshot(self):
        orders = [
            self.balance(order_id)
            for order_id in self.orders
        ]

        totals = {}

        for order in orders:
            if order["order_status"] == "CANCELLED":
                continue

            group = totals.setdefault(
                order["currency"],
                {
                    "total": ZERO,
                    "invoiced": ZERO,
                    "remaining": ZERO,
                },
            )

            group["total"] += order["gross"]
            group["invoiced"] += order["invoiced"]
            group["remaining"] += order["remaining"]

        return {
            "orders": orders,

            "invoices": [
                asdict(invoice)
                for invoice in self.invoices.values()
            ],

            "events": [
                asdict(event)
                for event in self.events.values()
            ],

            "analytics": totals,

            "sources": self.sources,

            "source_reviews": self.source_reviews,

            "matching_decisions": self.matching_decisions,

            "verifications": list(self.verifications.values()),

            "outstanding": [
                self.invoice_outstanding(i.id)
                for i in self.invoices.values()
                if i.kind == "INVOICE"
            ],
        }


def sample_ledger():
    def line(id_, quantity, gross, kind="INVOICE"):
        return Line(
            id_,
            id_,
            D(quantity),
            D(gross),
            kind=kind,
        )

    ledger = Ledger(
        orders={
            item.id: item
            for item in [
                line("PO-001", "50", "500000", "PO"),
                line("PO-002", "10", "100000", "PO"),
            ]
        },

        invoices={
            item.id: item
            for item in [
                line("INV-001", "20", "200000"),
                line("INV-002", "15", "150000"),
                line("INV-003", "10", "100000"),
                line("CN-001", "2", "20000", "CREDIT"),
            ]
        },
    )

    ledger.post(
        "fixture",
        "seed-1",
        "INV-001",
        "PO-001",
        D("20"),
        D("200000"),
        "Synthetic scenario",
    )

    ledger.post(
        "fixture",
        "seed-2",
        "INV-002",
        "PO-001",
        D("15"),
        D("150000"),
        "Synthetic scenario",
    )

    return ledger