"""Fraud and anomaly signals A1-A8 with a risk score (AI-02-G, F-05, RQ4).

Pure function of plain inputs; the backend supplies the history. Signals,
rules and severities follow section 6.9 of the task assignment:

| code | signal                  | default rule                                                    | severity |
|------|-------------------------|-----------------------------------------------------------------|----------|
| A1   | AMOUNT_OUTLIER          | robust z = abs(x-median)/max(1.4826*MAD, 10% median) > 3.5, >= 5 prior | HIGH     |
| A2   | PRICE_INCREASE          | unit price >= 20% above last approved price (same supplier+item) or above the matched PO price | MEDIUM |
| A3   | SPLIT_INVOICE           | >= 2 invoices, same supplier, within 7 days, each below the approver limit, together above it | HIGH |
| A4   | ROUND_AMOUNT            | total is a multiple of 1,000 and the invoice has no line items   | LOW      |
| A5   | DATE_ANOMALY            | date in the future, > 365 days before upload, or before its PO date | MEDIUM |
| A6   | NEW_SUPPLIER_HIGH_VALUE | no prior documents from the supplier and total > company p90     | MEDIUM   |
| A7   | TAX_RATE_CHANGE         | effective tax rate differs > 1 pp from the supplier's most common rate | LOW |
| A8   | HIGH_CONFIDENCE_OVERRIDE| a human edited a field whose calibrated confidence was >= 0.95 and had evidence | MEDIUM |

Risk score = min(100, 40*HIGH + 20*MEDIUM + 10*LOW) over unresolved signals;
levels: 0-24 LOW, 25-59 MEDIUM, >= 60 HIGH. Every signal carries an English
explanation and the values used. A signal is a reason to look, not proof.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from statistics import median

import numpy as np

from ai.intelligence.normalize import matching_key
from ai.intelligence.suppliers import supplier_key

SEVERITY_POINTS = {"HIGH": 40, "MEDIUM": 20, "LOW": 10}
DEFAULTS = {
    "z_threshold": 3.5, "min_history": 5, "price_increase": 0.20, "split_window_days": 7,
    "round_unit": 1000, "max_age_days": 365, "new_supplier_percentile": 90, "tax_rate_pp": 1.0,
    "override_confidence": 0.95,
}
CODES = {
    "A1": ("AMOUNT_OUTLIER", "HIGH"), "A2": ("PRICE_INCREASE", "MEDIUM"), "A3": ("SPLIT_INVOICE", "HIGH"),
    "A4": ("ROUND_AMOUNT", "LOW"), "A5": ("DATE_ANOMALY", "MEDIUM"), "A6": ("NEW_SUPPLIER_HIGH_VALUE", "MEDIUM"),
    "A7": ("TAX_RATE_CHANGE", "LOW"), "A8": ("HIGH_CONFIDENCE_OVERRIDE", "MEDIUM"),
}


@dataclass
class Signal:
    code: str          # A1..A8
    name: str
    severity: str
    explanation: str
    values: dict = field(default_factory=dict)
    resolved: bool = False

    def as_dict(self) -> dict:
        return {"code": self.code, "name": self.name, "severity": self.severity,
                "explanation": self.explanation, "values": self.values, "resolved": self.resolved}


def _d(value) -> Decimal | None:
    try:
        return Decimal(str(value)) if value not in (None, "") else None
    except InvalidOperation:
        return None


def _date(value) -> date | None:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _signal(code: str, explanation: str, **values) -> Signal:
    name, severity = CODES[code]
    return Signal(code, name, severity, explanation, {k: (str(v) if isinstance(v, (Decimal, date)) else v)
                                                       for k, v in values.items()})


SCALE_FLOOR = 0.10   # robust z scale >= 10% of the median


def robust_z(value: float, history: list[float]) -> float | None:
    if len(history) < 1:
        return None
    med = median(history)
    scale = 1.4826 * median(abs(h - med) for h in history)
    if scale == 0:                       # >= half the history identical: mean absolute deviation (Iglewicz-Hoaglin)
        scale = 1.253314 * sum(abs(h - med) for h in history) / len(history)
    # floor: a constant history must not turn every small deviation into an outlier
    scale = max(scale, SCALE_FLOOR * abs(med))
    if scale == 0:
        return 0.0 if value == med else float("inf")
    return abs(value - med) / scale


def risk(signals: list[Signal | dict]) -> tuple[int, str]:
    score = 0
    for s in signals:
        resolved = s.get("resolved") if isinstance(s, dict) else s.resolved
        severity = s.get("severity") if isinstance(s, dict) else s.severity
        if not resolved:
            score += SEVERITY_POINTS[severity]
    score = min(100, score)
    return score, ("HIGH" if score >= 60 else "MEDIUM" if score >= 25 else "LOW")


def detect(document: dict, context: dict | None = None, params: dict | None = None) -> dict:
    """Signals for one document.

    ``document``: {id, supplier_name, number, date, total_amount, subtotal, tax_amount,
    items: [{description, unit_price, quantity, line_total, item_code?}], po_date?,
    uploaded_at?, corrections?: [{field, old_value, new_value, confidence, has_evidence}]}

    ``context`` (supplied by the backend, all optional):
      supplier_totals: prior approved totals of this supplier
      supplier_document_count: prior documents of this supplier (any status)
      company_totals: approved invoice totals of the company (for p90)
      last_prices: {item_key: last approved unit price from this supplier}
      po_prices: {item_key: unit price on the matched PO}
      recent_invoices: [{id, supplier_name, date, total_amount}] (same company)
      approver_limit: approval limit of the expected approver
      supplier_tax_rates: effective tax rates of the supplier's prior invoices
      today: ISO date (default: today)
    """

    p = {**DEFAULTS, **(params or {})}
    ctx = context or {}
    signals: list[Signal] = []
    total = _d(document.get("total_amount"))
    today = _date(ctx.get("today")) or date.today()

    # A1 amount outlier
    history = [float(v) for v in (ctx.get("supplier_totals") or []) if _d(v) is not None]
    if total is not None and len(history) >= p["min_history"]:
        z = robust_z(float(total), history)
        if z is not None and z > p["z_threshold"]:
            signals.append(_signal("A1", f"Total {total} is unusual for this supplier (robust z-score "
                                         f"{'inf' if z == float('inf') else round(z, 2)} > {p['z_threshold']}, "
                                         f"median of {len(history)} prior invoices {median(history):.2f}).",
                                   total=total, robust_z=None if z == float("inf") else round(z, 3),
                                   median=round(median(history), 2), history=len(history)))

    # A2 price increase (per item, against last approved price or PO price)
    last_prices = {k: _d(v) for k, v in (ctx.get("last_prices") or {}).items()}
    po_prices = {k: _d(v) for k, v in (ctx.get("po_prices") or {}).items()}
    for item in document.get("items") or []:
        key = item_key(item)
        price = _d(item.get("unit_price"))
        if price is None:
            continue
        reference, source = last_prices.get(key), "last approved price"
        if reference is None and key in po_prices:
            reference, source = po_prices[key], "matched PO price"
        if reference and price >= reference * Decimal(1 + p["price_increase"]):
            change = float((price - reference) / reference)
            signals.append(_signal("A2", f"Unit price of '{item.get('description')}' rose {change:.0%} "
                                         f"({reference} -> {price}) compared with the {source}.",
                                   item=item.get("description"), previous=reference, current=price,
                                   change=round(change, 4), reference=source))

    # A3 split invoice
    limit = _d(ctx.get("approver_limit"))
    doc_date = _date(document.get("date"))
    if limit is not None and total is not None and total < limit and doc_date is not None:
        key = supplier_key(document.get("supplier_name"))
        group = [document]
        for other in ctx.get("recent_invoices") or []:
            od, ot = _date(other.get("date")), _d(other.get("total_amount"))
            if (other.get("id") != document.get("id") and od and ot is not None and ot < limit
                    and supplier_key(other.get("supplier_name")) == key
                    and abs((od - doc_date).days) <= p["split_window_days"]):
                group.append(other)
        combined = sum((_d(g.get("total_amount")) or Decimal(0)) for g in group)
        if len(group) >= 2 and combined > limit:
            signals.append(_signal("A3", f"{len(group)} invoices from this supplier within {p['split_window_days']} days "
                                         f"are each below the approval limit {limit} but total {combined}.",
                                   invoices=[g.get("id") for g in group], combined_total=combined, limit=limit))

    # A4 round amount
    if total is not None and total > 0 and total % p["round_unit"] == 0 and not document.get("items"):
        signals.append(_signal("A4", f"Total {total} is a multiple of {p['round_unit']} and the invoice has no line items.",
                               total=total))

    # A5 date anomaly
    if doc_date is not None:
        uploaded = _date(document.get("uploaded_at")) or today
        po_date = _date(document.get("po_date"))
        reason = None
        if doc_date > today:
            reason = f"Invoice date {doc_date} is in the future."
        elif (uploaded - doc_date).days > p["max_age_days"]:
            reason = f"Invoice date {doc_date} is more than {p['max_age_days']} days before upload ({uploaded})."
        elif po_date is not None and doc_date < po_date:
            reason = f"Invoice date {doc_date} is before its purchase order date {po_date}."
        if reason:
            signals.append(_signal("A5", reason, date=doc_date, uploaded=uploaded, po_date=po_date))

    # A6 new supplier, high value
    company = [float(v) for v in (ctx.get("company_totals") or []) if _d(v) is not None]
    if (total is not None and ctx.get("supplier_document_count", None) == 0 and len(company) >= 5):
        p90 = float(np.percentile(company, p["new_supplier_percentile"]))
        if float(total) > p90:
            signals.append(_signal("A6", f"First document from this supplier and its total {total} is above the company's "
                                         f"{p['new_supplier_percentile']}th percentile ({p90:.2f}).",
                                   total=total, percentile_value=round(p90, 2)))

    # A7 tax rate change
    subtotal, tax = _d(document.get("subtotal")), _d(document.get("tax_amount"))
    rates = [round(float(r), 4) for r in (ctx.get("supplier_tax_rates") or [])]
    if subtotal and tax is not None and rates:
        discount = _d(document.get("discount_amount")) or Decimal(0)
        base = subtotal - discount if subtotal - discount > 0 else subtotal
        rate = float(tax / base)
        common = Counter(round(r, 3) for r in rates).most_common(1)[0][0]
        if abs(rate - common) * 100 > p["tax_rate_pp"]:
            signals.append(_signal("A7", f"Effective tax rate {rate:.2%} differs from this supplier's usual {common:.2%}.",
                                   rate=round(rate, 4), usual=common))

    # A8 high-confidence override
    for correction in document.get("corrections") or []:
        conf = correction.get("confidence")
        if conf is not None and conf >= p["override_confidence"] and correction.get("has_evidence"):
            signals.append(_signal("A8", f"Field '{correction.get('field')}' was changed from "
                                         f"'{correction.get('old_value')}' to '{correction.get('new_value')}' although "
                                         f"the AI was {conf:.0%} confident and showed evidence.",
                                   field=correction.get("field"), old=correction.get("old_value"),
                                   new=correction.get("new_value"), confidence=conf))

    score, level = risk(signals)
    return {"signals": [s.as_dict() for s in signals], "risk_score": score, "risk_level": level}


def item_key(item: dict) -> str:
    """Item identity for price history: item code if present, else the description key."""

    code = item.get("item_code")
    return f"code:{code}" if code else f"desc:{matching_key(item.get('description') or '')}"


def recent_window(documents: list[dict], end: date, days: int) -> list[dict]:
    start = end - timedelta(days=days)
    return [d for d in documents if (dd := _date(d.get("date"))) and start <= dd <= end]
