"""Invoice -> purchase-order matching suggestions (AI-02-H, F-08, RQ6).

Score of a candidate PO for an invoice (weights sum to 1):

| component     | weight | value                                                          |
|---------------|--------|----------------------------------------------------------------|
| po_reference  | 0.50   | 1 when the invoice's PO reference equals the PO number (normalized) |
| supplier      | 0.20   | supplier-name similarity (``suppliers.similarity``)            |
| amount        | 0.15   | 1 - relative difference of totals (0 at >= 100%)              |
| date          | 0.05   | 1 when PO date <= invoice date <= PO date + 180 days           |
| lines         | 0.10   | share of invoice rows aligned to a PO row                       |

Line alignment is a greedy optimal assignment on description similarity,
unit price and quantity. The top 3 candidates are returned with the score
breakdown; a suggestion is labelled ``strong`` when its score is >= 0.90 and
at least 0.15 ahead of the next one. A human confirms every match.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from ai.intelligence.normalize import matching_key, normalize_identifier
from ai.intelligence.similarity import token_set_ratio
from ai.intelligence.suppliers import similarity as supplier_similarity

WEIGHTS = {"po_reference": 0.50, "supplier": 0.20, "amount": 0.15, "date": 0.05, "lines": 0.10}
STRONG_SCORE = 0.90
STRONG_GAP = 0.15
DATE_WINDOW_DAYS = 180
LINE_MATCH_THRESHOLD = 0.55


def _d(value) -> Decimal | None:
    try:
        return Decimal(str(value)) if value not in (None, "") else None
    except InvalidOperation:
        return None


def _date(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def description_similarity(a: str | None, b: str | None) -> float:
    ka, kb = matching_key(a or ""), matching_key(b or "")
    if not ka or not kb:
        return 0.0
    return token_set_ratio(ka, kb)


def _closeness(a: Decimal | None, b: Decimal | None) -> float:
    if a is None or b is None:
        return 0.0
    if a == b:
        return 1.0
    scale = max(abs(a), abs(b))
    return max(0.0, 1.0 - float(abs(a - b) / scale)) if scale else 1.0


def line_pair_score(inv: dict, po: dict, description_fn=description_similarity) -> float:
    desc = description_fn(inv.get("description"), po.get("description"))
    price = _closeness(_d(inv.get("unit_price")), _d(po.get("unit_price")))
    qty_i, qty_p = _d(inv.get("quantity")), _d(po.get("quantity"))
    qty = 1.0 if qty_i is not None and qty_p is not None and qty_i <= qty_p else _closeness(qty_i, qty_p)
    return 0.6 * desc + 0.3 * price + 0.1 * qty


def align_lines(invoice_items: list[dict], po_items: list[dict], threshold: float = LINE_MATCH_THRESHOLD,
                description_fn=description_similarity) -> dict:
    """Greedy optimal assignment: best-scoring pairs first, each row used once."""

    pairs = []
    for i, inv in enumerate(invoice_items or []):
        for j, po in enumerate(po_items or []):
            pairs.append((line_pair_score(inv, po, description_fn), i, j))
    pairs.sort(key=lambda t: (-t[0], t[1], t[2]))
    used_i, used_j, aligned = set(), set(), []
    for score, i, j in pairs:
        if score < threshold or i in used_i or j in used_j:
            continue
        used_i.add(i)
        used_j.add(j)
        aligned.append({"invoice_line": i, "po_line": j, "score": round(score, 4)})
    aligned.sort(key=lambda a: a["invoice_line"])
    return {
        "aligned": aligned,
        "unmatched_invoice_lines": [i for i in range(len(invoice_items or [])) if i not in used_i],
        "unmatched_po_lines": [j for j in range(len(po_items or [])) if j not in used_j],
        "share": (len(aligned) / len(invoice_items)) if invoice_items else 0.0,
    }


def score_candidate(invoice: dict, po: dict) -> dict:
    ref_i = normalize_identifier(invoice.get("po_reference") or "")
    ref_p = normalize_identifier(po.get("number") or "")
    inv_date, po_date = _date(invoice.get("date")), _date(po.get("date"))
    lines = align_lines(invoice.get("items") or [], po.get("items") or [])
    parts = {
        "po_reference": 1.0 if ref_i and ref_i == ref_p else 0.0,
        "supplier": supplier_similarity(invoice.get("supplier_name"), po.get("supplier_name")),
        "amount": _closeness(_d(invoice.get("total_amount")), _d(po.get("total_amount"))),
        "date": 1.0 if inv_date and po_date and 0 <= (inv_date - po_date).days <= DATE_WINDOW_DAYS else 0.0,
        "lines": lines["share"],
    }
    score = sum(WEIGHTS[k] * v for k, v in parts.items())
    return {"po_id": po.get("id"), "po_number": po.get("number"), "score": round(score, 4),
            "breakdown": {k: round(v, 4) for k, v in parts.items()}, "lines": lines}


def suggest(invoice: dict, purchase_orders: list[dict], top: int = 3) -> list[dict]:
    """Top candidates, best first; the first is marked strong when it clearly wins."""

    scored = sorted((score_candidate(invoice, po) for po in purchase_orders or []),
                    key=lambda s: (-s["score"], str(s["po_id"])))[:top]
    for index, s in enumerate(scored):
        gap = s["score"] - (scored[index + 1]["score"] if index + 1 < len(scored) else 0.0)
        s["strong"] = index == 0 and s["score"] >= STRONG_SCORE and gap >= STRONG_GAP
        s["gap_to_next"] = round(gap, 4)
    return scored


@dataclass
class PriceChange:
    item: str
    previous: str
    current: str
    change: float
    source: str = "history"
    extra: dict = field(default_factory=dict)


def price_changes(items: list[dict], reference_prices: dict[str, str], threshold: float = 0.20,
                  key_fn=None) -> list[dict]:
    """Rows whose unit price changed by at least ``threshold`` against a reference
    price (last approved price or PO price), keyed by ``anomalies.item_key``."""

    from ai.intelligence.anomalies import item_key

    key_fn = key_fn or item_key
    out = []
    for item in items or []:
        price, ref = _d(item.get("unit_price")), _d(reference_prices.get(key_fn(item)))
        if price is None or not ref:
            continue
        change = float((price - ref) / ref)
        if abs(change) >= threshold:
            out.append({"item": item.get("description"), "previous": str(ref), "current": str(price),
                        "change": round(change, 4), "direction": "UP" if change > 0 else "DOWN"})
    return out
