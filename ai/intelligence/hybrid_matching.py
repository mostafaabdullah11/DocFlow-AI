"""Hybrid rules + semantic invoice-to-PO matching with a safety gate (AI-02-P).

Extends ``matching`` (AI-02-H): the same weighted rule components, but line
alignment uses the local semantic similarity (``semantic``), so an Arabic
invoice line can align with an English PO line. Every candidate becomes a
``MatchingCandidate``::

    {invoice_id, po_id, candidate_score, calibrated_confidence, reasons[],
     conflicts[], evidence[], ambiguity_margin, matching_model_version,
     proposed_line_links[]}

Decision policy (``decide``):

* ``AUTO_ASSOCIATE`` only if there is no hard conflict, calibrated
  confidence >= 0.95, at least two NON-semantic anchors agree (PO reference,
  supplier/tax id, amount, date) and the lead over the next candidate is
  >= 0.15. Auto-association links documents for review convenience only.
* ``REVIEW_REQUIRED`` for 0.75 <= confidence < 0.95, or when the auto gate
  fails for any other reason.
* ``UNMATCHED`` below 0.75.

This module never posts, pays, approves or changes amounts: it returns
proposals. Reviewer decisions are appended to a feedback log
(``FeedbackLog``) for later re-calibration.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ai.intelligence import matching
from ai.intelligence.normalize import normalize_identifier
from ai.intelligence.semantic import load_embedder
from ai.intelligence.suppliers import similarity as supplier_similarity

MODEL_VERSION = "hybrid-matching-v1"
CALIBRATION_PATH = Path(__file__).resolve().parent.parent / "models" / "matching_calibration_v1.json"
AUTO_CONFIDENCE = 0.95
REVIEW_CONFIDENCE = 0.75
AUTO_LEAD = 0.15
MIN_ANCHORS = 2
AMOUNT_ANCHOR_TOLERANCE = 0.01      # relative
OVER_INVOICE_TOLERANCE = 0.05       # invoice total may exceed the PO's remaining amount by 5%
SEMANTIC_WEIGHTS = {"po_reference": 0.40, "supplier": 0.20, "amount": 0.15, "date": 0.05, "lines": 0.20}


def _d(v) -> Decimal | None:
    try:
        return Decimal(str(v)) if v not in (None, "") else None
    except InvalidOperation:
        return None


def _date(v) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


@dataclass
class MatchingCandidate:
    invoice_id: object
    po_id: object
    candidate_score: float
    calibrated_confidence: float
    reasons: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    ambiguity_margin: float = 0.0
    matching_model_version: str = MODEL_VERSION
    proposed_line_links: list[dict] = field(default_factory=list)
    anchors: list[str] = field(default_factory=list)
    breakdown: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


def _calibration() -> dict:
    if CALIBRATION_PATH.is_file():
        return json.loads(CALIBRATION_PATH.read_text(encoding="utf-8"))
    return {"a": 1.0, "b": 0.0, "method": "identity (no calibration file)"}


def calibrate(score: float, params: dict | None = None) -> float:
    """Platt scaling p = 1 / (1 + exp(-(a*score + b))) fitted on the D10 dev split."""

    params = params or _calibration()
    if params.get("method", "").startswith("identity"):
        return round(score, 4)
    z = params["a"] * score + params["b"]
    return round(1.0 / (1.0 + math.exp(-max(-35.0, min(35.0, z)))), 4)


def hard_conflicts(invoice: dict, po: dict) -> list[str]:
    out = []
    ci, cp = (invoice.get("currency") or "").upper(), (po.get("currency") or "").upper()
    if ci and cp and ci != cp:
        out.append("CURRENCY_MISMATCH")
    status = (po.get("status") or "").upper()
    if status in ("CANCELLED", "CLOSED", "REJECTED"):
        out.append(f"PO_{status}")
    ti, tp = normalize_identifier(invoice.get("supplier_tax_id") or ""), normalize_identifier(po.get("supplier_tax_id") or "")
    if ti and tp and ti != tp:
        out.append("SUPPLIER_TAX_ID_MISMATCH")
    di, dp = _date(invoice.get("date")), _date(po.get("date"))
    if di and dp and di < dp:
        out.append("INVOICE_BEFORE_PO")
    total, remaining = _d(invoice.get("total_amount")), _d(po.get("remaining_amount", po.get("total_amount")))
    if total is not None and remaining is not None and remaining >= 0 and total > remaining * Decimal(1 + OVER_INVOICE_TOLERANCE):
        out.append("EXCEEDS_PO_REMAINING")
    return out


def anchors(invoice: dict, po: dict) -> list[str]:
    out = []
    ref = normalize_identifier(invoice.get("po_reference") or "")
    if ref and ref == normalize_identifier(po.get("number") or ""):
        out.append("PO_REFERENCE")
    ti, tp = normalize_identifier(invoice.get("supplier_tax_id") or ""), normalize_identifier(po.get("supplier_tax_id") or "")
    if (ti and ti == tp) or supplier_similarity(invoice.get("supplier_name"), po.get("supplier_name")) >= 0.90:
        out.append("SUPPLIER")
    a, b = _d(invoice.get("total_amount")), _d(po.get("total_amount"))
    if a is not None and b and abs(a - b) / b <= Decimal(str(AMOUNT_ANCHOR_TOLERANCE)):
        out.append("AMOUNT")
    di, dp = _date(invoice.get("date")), _date(po.get("date"))
    if di and dp and 0 <= (di - dp).days <= matching.DATE_WINDOW_DAYS:
        out.append("DATE")
    return out


def propose_line_links(invoice_items: list[dict], po_items: list[dict], similarity_fn) -> list[dict]:
    """Per invoice line: the PO line(s) it draws on. When the invoiced quantity
    exceeds the remaining quantity of the best PO line, the rest is proposed
    against the next most similar PO lines (split proposal)."""

    remaining = [(_d(p.get("remaining_quantity", p.get("quantity"))) or Decimal(0)) for p in po_items]
    links = []
    for i, inv in enumerate(invoice_items or []):
        qty = _d(inv.get("quantity")) or Decimal(0)
        scored = sorted(((matching.line_pair_score(inv, po, similarity_fn), j) for j, po in enumerate(po_items)),
                        key=lambda t: (-t[0], t[1]))
        allocations, need = [], qty
        for score, j in scored:
            if score < matching.LINE_MATCH_THRESHOLD or need <= 0:
                break
            take = min(need, remaining[j]) if remaining[j] > 0 else Decimal(0)
            if take <= 0:
                continue
            allocations.append({"po_line": j, "quantity": str(take), "similarity": round(score, 4)})
            remaining[j] -= take
            need -= take
        links.append({"invoice_line": i, "allocations": allocations, "unallocated_quantity": str(max(need, Decimal(0))),
                      "split": len(allocations) > 1})
    return links


def rank(invoice: dict, purchase_orders: list[dict], top: int = 3, embedder=None) -> list[MatchingCandidate]:
    embedder = embedder or load_embedder()
    sim = embedder.similarity
    out = []
    for po in purchase_orders or []:
        lines = matching.align_lines(invoice.get("items") or [], po.get("items") or [], description_fn=sim)
        ref_i = normalize_identifier(invoice.get("po_reference") or "")
        parts = {
            "po_reference": 1.0 if ref_i and ref_i == normalize_identifier(po.get("number") or "") else 0.0,
            "supplier": supplier_similarity(invoice.get("supplier_name"), po.get("supplier_name")),
            "amount": matching._closeness(_d(invoice.get("total_amount")), _d(po.get("total_amount"))),
            "date": 1.0 if "DATE" in anchors(invoice, po) else 0.0,
            "lines": lines["share"],
        }
        if invoice.get("supplier_tax_id") and invoice.get("supplier_tax_id") == po.get("supplier_tax_id"):
            parts["supplier"] = 1.0
        score = round(sum(SEMANTIC_WEIGHTS[k] * v for k, v in parts.items()), 4)
        conflicts = hard_conflicts(invoice, po)
        found = anchors(invoice, po)
        reasons = [f"ANCHOR_{a}" for a in found]
        if lines["aligned"]:
            reasons.append("SEMANTIC_LINE_ALIGNMENT")
        evidence = [{"field": k, "invoice": invoice.get(f), "po": po.get(g)} for k, f, g in (
            ("po_reference", "po_reference", "number"), ("supplier", "supplier_name", "supplier_name"),
            ("total", "total_amount", "total_amount"), ("date", "date", "date"))]
        evidence += [{"line": a, "invoice_description": (invoice.get("items") or [])[a["invoice_line"]].get("description"),
                      "po_description": (po.get("items") or [])[a["po_line"]].get("description")} for a in lines["aligned"]]
        out.append(MatchingCandidate(
            invoice_id=invoice.get("id"), po_id=po.get("id"), candidate_score=score,
            calibrated_confidence=calibrate(score), reasons=reasons, conflicts=conflicts, evidence=evidence,
            proposed_line_links=propose_line_links(invoice.get("items") or [], po.get("items") or [], sim),
            anchors=found, breakdown={k: round(v, 4) for k, v in parts.items()},
        ))
    out.sort(key=lambda c: (-c.calibrated_confidence, -c.candidate_score, str(c.po_id)))
    for i, c in enumerate(out):
        nxt = out[i + 1].calibrated_confidence if i + 1 < len(out) else 0.0
        c.ambiguity_margin = round(c.calibrated_confidence - nxt, 4)
    return out[:top]


def decide(candidates: list[MatchingCandidate]) -> dict:
    """AUTO_ASSOCIATE / REVIEW_REQUIRED / UNMATCHED for the best candidate."""

    if not candidates:
        return {"decision": "UNMATCHED", "po_id": None, "why": ["NO_CANDIDATES"]}
    best = candidates[0]
    non_semantic = [a for a in best.anchors if a in ("PO_REFERENCE", "SUPPLIER", "AMOUNT", "DATE")]
    why = []
    if best.calibrated_confidence < REVIEW_CONFIDENCE:
        return {"decision": "UNMATCHED", "po_id": None, "why": ["LOW_CONFIDENCE"], "confidence": best.calibrated_confidence}
    if best.conflicts:
        why.append("HARD_CONFLICT:" + ",".join(best.conflicts))
    if best.calibrated_confidence < AUTO_CONFIDENCE:
        why.append("CONFIDENCE_BELOW_AUTO")
    if len(non_semantic) < MIN_ANCHORS:
        why.append("TOO_FEW_ANCHORS")
    if best.ambiguity_margin < AUTO_LEAD:
        why.append("AMBIGUOUS")
    decision = "REVIEW_REQUIRED" if why else "AUTO_ASSOCIATE"
    return {"decision": decision, "po_id": best.po_id, "why": why or ["ALL_GATES_PASSED"],
            "confidence": best.calibrated_confidence, "anchors": non_semantic}


class FeedbackLog:
    """Append-only JSON-lines log of reviewer decisions (no amounts are changed)."""

    DECISIONS = ("CONFIRMED", "REJECTED", "REASSIGNED")

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def record(self, invoice_id, po_id, decision: str, reviewer: str, candidate: MatchingCandidate | None = None,
               note: str | None = None, when: datetime | None = None) -> dict:
        if decision not in self.DECISIONS:
            raise ValueError(f"decision must be one of {self.DECISIONS}")
        entry = {
            "time": (when or datetime.now(timezone.utc)).isoformat(),
            "invoice_id": invoice_id, "po_id": po_id, "decision": decision, "reviewer": reviewer, "note": note,
            "candidate_score": candidate.candidate_score if candidate else None,
            "calibrated_confidence": candidate.calibrated_confidence if candidate else None,
            "matching_model_version": MODEL_VERSION,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        return entry

    def read(self) -> list[dict]:
        if not self.path.is_file():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
