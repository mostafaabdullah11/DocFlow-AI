"""Advanced duplicate detection (AI-02-F, F-06, RQ5).

``find_duplicates(document, candidates, ...)`` compares a new document with
candidate documents the backend selected (same company). Each document is a
plain dict::

    {"id", "sha256", "supplier_name", "number", "date" (YYYY-MM-DD),
     "total_amount", "currency", "text" (OCR/text layer), "dhash" (int, page 1)}

Bases (strongest first; one result per candidate, the strongest basis wins):

| basis                     | rule                                                         |
|---------------------------|--------------------------------------------------------------|
| SAME_FILE                 | identical SHA-256                                            |
| SAME_SUPPLIER_AND_NUMBER  | supplier similarity >= 0.90 and normalized numbers equal     |
| SAME_CONTENT              | dHash Hamming <= 6 (page 1) or 5-gram shingle Jaccard >= 0.90 |
| PROBABLE_DUPLICATE        | same supplier key, total within 0.01, dates within the window, different numbers |

Every result has a ``similarity_score`` (0-1) and an explanation listing which
fields matched and how. Missing inputs never match (a document without a
hash is simply not compared on that basis).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from ai.intelligence.normalize import normalize_identifier
from ai.intelligence.similarity import hamming, jaccard, shingles
from ai.intelligence.suppliers import similarity as supplier_similarity
from ai.intelligence.suppliers import supplier_key

SUPPLIER_THRESHOLD = 0.90
DHASH_MAX_DISTANCE = 6
SHINGLE_THRESHOLD = 0.90
DEFAULT_WINDOW_DAYS = 30
AMOUNT_TOLERANCE = Decimal("0.01")
BASES = ("SAME_FILE", "SAME_SUPPLIER_AND_NUMBER", "SAME_CONTENT", "PROBABLE_DUPLICATE")


@dataclass
class DuplicateMatch:
    candidate_id: object
    basis: str
    similarity_score: float
    explanation: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"candidate_id": self.candidate_id, "basis": self.basis,
                "similarity_score": round(self.similarity_score, 3), "explanation": self.explanation}


def _amount(value) -> Decimal | None:
    try:
        return Decimal(str(value)) if value not in (None, "") else None
    except InvalidOperation:
        return None


def _date(value) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None


def compare(new: dict, other: dict, window_days: int = DEFAULT_WINDOW_DAYS,
            supplier_threshold: float = SUPPLIER_THRESHOLD, dhash_max: int = DHASH_MAX_DISTANCE,
            shingle_threshold: float = SHINGLE_THRESHOLD) -> DuplicateMatch | None:
    cid = other.get("id")
    if new.get("sha256") and new.get("sha256") == other.get("sha256"):
        return DuplicateMatch(cid, "SAME_FILE", 1.0, {"sha256": "identical"})

    sup = supplier_similarity(new.get("supplier_name"), other.get("supplier_name"))
    n1, n2 = normalize_identifier(new.get("number") or ""), normalize_identifier(other.get("number") or "")
    if sup >= supplier_threshold and n1 and n1 == n2:
        return DuplicateMatch(cid, "SAME_SUPPLIER_AND_NUMBER", round(0.5 + 0.5 * sup, 4), {
            "supplier_similarity": sup, "number": f"normalized numbers equal ({n1})"})

    content = {}
    score = 0.0
    if new.get("dhash") is not None and other.get("dhash") is not None:
        distance = hamming(int(new["dhash"]), int(other["dhash"]))
        content["dhash_distance"] = distance
        if distance <= dhash_max:
            score = max(score, 1 - distance / 64)
    if new.get("text") and other.get("text"):
        jac = round(jaccard(shingles(new["text"]), shingles(other["text"])), 4)
        content["shingle_jaccard"] = jac
        if jac >= shingle_threshold:
            score = max(score, jac)
    if score:
        return DuplicateMatch(cid, "SAME_CONTENT", round(score, 4), content)

    a1, a2 = _amount(new.get("total_amount")), _amount(other.get("total_amount"))
    d1, d2 = _date(new.get("date")), _date(other.get("date"))
    same_key = bool(supplier_key(new.get("supplier_name"))) and (
        supplier_key(new.get("supplier_name")) == supplier_key(other.get("supplier_name")))
    if (same_key and a1 is not None and a2 is not None and abs(a1 - a2) <= AMOUNT_TOLERANCE
            and d1 and d2 and abs((d1 - d2).days) <= window_days and n1 != n2):
        days = abs((d1 - d2).days)
        return DuplicateMatch(cid, "PROBABLE_DUPLICATE", round(0.6 + 0.3 * (1 - days / max(window_days, 1)), 4), {
            "supplier_key": supplier_key(new.get("supplier_name")), "total": f"{a1} vs {a2}",
            "days_apart": days, "numbers": f"different ({new.get('number')} vs {other.get('number')})"})
    return None


def find_duplicates(document: dict, candidates, **thresholds) -> list[dict]:
    """All candidates that match on some basis, strongest basis first, then score."""

    found = [m for m in (compare(document, c, **thresholds) for c in candidates or [])
             if m is not None and m.candidate_id != document.get("id")]
    found.sort(key=lambda m: (BASES.index(m.basis), -m.similarity_score, str(m.candidate_id)))
    return [m.as_dict() for m in found]
