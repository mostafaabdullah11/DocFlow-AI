"""Order lifecycle signals and status helpers (AI-02-R).

Signals only: a delivery or payment *signal* is evidence found in a mail or
document that something probably happened. Every signal has
``requires_human_verification = True``; nothing here marks an order as
delivered or an invoice as paid.

Pure helpers used by the copilot lifecycle intents (``order_status``,
``remaining_to_invoice``, ``overdue_invoices``, ``unlinked_invoices``,
``missing_documents``, ``amendment_history``, ``payment_outstanding``). The
backend passes plain records; no database access.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from ai.intelligence.normalize import matching_key

DELIVERY_MARKERS = ("delivered", "delivery note", "goods received", "received in full", "partial delivery",
                    "shipped", "dispatched", "تم التسليم", "تم التوريد", "اذن استلام", "إذن استلام", "مذكرة تسليم",
                    "تم الشحن", "استلام")
PAYMENT_MARKERS = ("payment confirmation", "payment sent", "paid", "remittance", "transfer completed", "swift",
                   "تم الدفع", "تم السداد", "تحويل بنكي", "إشعار دفع", "اشعار دفع", "سداد")
_AMOUNT = re.compile(r"(\d[\d,]*\.\d{2})")


def _d(v) -> Decimal:
    try:
        return Decimal(str(v)) if v not in (None, "") else Decimal(0)
    except InvalidOperation:
        return Decimal(0)


def _date(v) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def _markers(text: str, markers) -> list[str]:
    key = f" {matching_key(text or '')} "
    return [m for m in markers if f" {matching_key(m)} " in key]


def signals_from_text(text: str, source_id=None, mail_class: str | None = None) -> list[dict]:
    out = []
    delivery = _markers(text, DELIVERY_MARKERS) + (["mail class DELIVERY_NOTE"] if mail_class == "DELIVERY_NOTE" else [])
    payment = _markers(text, PAYMENT_MARKERS) + (["mail class PAYMENT_CONFIRMATION"] if mail_class == "PAYMENT_CONFIRMATION" else [])
    amounts = [a.replace(",", "") for a in _AMOUNT.findall(text or "")]
    if delivery:
        partial = any(m in delivery for m in ("partial delivery",)) or "جزئي" in (text or "")
        out.append({"signal": "DELIVERY_PARTIAL" if partial else "DELIVERY_REPORTED", "source_id": source_id,
                    "evidence": delivery, "requires_human_verification": True})
    if payment:
        out.append({"signal": "PAYMENT_REPORTED", "source_id": source_id, "evidence": payment,
                    "amounts_mentioned": amounts[:5], "requires_human_verification": True})
    return out


def remaining_to_invoice(po: dict, invoices: list[dict]) -> dict:
    """PO total minus the totals of invoices linked to it (credit notes subtract)."""

    invoiced = sum((_d(i.get("total_amount")) * (-1 if i.get("is_credit_note") else 1)
                    for i in invoices if i.get("po_id") == po.get("id")), Decimal(0))
    total = _d(po.get("total_amount"))
    return {"po_id": po.get("id"), "po_total": str(total), "invoiced": str(invoiced), "remaining": str(total - invoiced),
            "over_invoiced": invoiced > total}


def order_status(po: dict, invoices: list[dict], signals: list[dict] | None = None) -> dict:
    rem = remaining_to_invoice(po, invoices)
    status = (po.get("status") or "OPEN").upper()
    if status not in ("CANCELLED", "CLOSED"):
        remaining = Decimal(rem["remaining"])
        status = "FULLY_INVOICED" if remaining <= 0 else "PARTIALLY_INVOICED" if Decimal(rem["invoiced"]) > 0 else "OPEN"
    sig = [s for s in (signals or []) if s.get("po_id") in (None, po.get("id"))]
    return {"po_id": po.get("id"), "status": status, **rem,
            "delivery_signals": [s for s in sig if s["signal"].startswith("DELIVERY")],
            "payment_signals": [s for s in sig if s["signal"] == "PAYMENT_REPORTED"],
            "note": "Delivery and payment signals are unverified until a user confirms them."}


def overdue_invoices(invoices: list[dict], today: date | None = None, default_terms_days: int = 30) -> list[dict]:
    today = today or date.today()
    out = []
    for inv in invoices:
        if inv.get("paid") or inv.get("is_credit_note"):
            continue
        due = _date(inv.get("due_date"))
        if due is None and _date(inv.get("date")):
            due = _date(inv.get("date")) + timedelta(days=int(inv.get("payment_terms_days") or default_terms_days))
        if due and due < today:
            out.append({"invoice_id": inv.get("id"), "due_date": due.isoformat(), "days_overdue": (today - due).days,
                        "total_amount": inv.get("total_amount")})
    return sorted(out, key=lambda r: (-r["days_overdue"], str(r["invoice_id"])))


def unlinked_invoices(invoices: list[dict]) -> list[dict]:
    return [{"invoice_id": i.get("id"), "number": i.get("number"), "po_reference": i.get("po_reference")}
            for i in invoices if not i.get("po_id") and not i.get("is_credit_note")]


def missing_documents(po: dict, documents: list[dict]) -> list[str]:
    """Which expected documents of an order have not been received yet."""

    kinds = {d.get("type") for d in documents if d.get("po_id") == po.get("id")}
    expected = ["INVOICE"] + (["DELIVERY_NOTE"] if po.get("requires_delivery_note", True) else [])
    return [k for k in expected if k not in kinds]


def amendment_history(events: list[dict], po_id) -> list[dict]:
    return [e for e in sorted(events, key=lambda e: str(e.get("time") or "")) if e.get("po_id") == po_id
            and e.get("event") in ("REVISED", "CANCELLED", "NEW")]


def payment_outstanding(invoices: list[dict]) -> dict:
    open_items = [i for i in invoices if not i.get("paid") and not i.get("is_credit_note")]
    credits = sum((_d(i.get("total_amount")) for i in invoices if i.get("is_credit_note") and not i.get("applied")),
                  Decimal(0))
    total = sum((_d(i.get("total_amount")) for i in open_items), Decimal(0))
    return {"open_invoices": len(open_items), "outstanding": str(total - credits), "unapplied_credits": str(credits)}
