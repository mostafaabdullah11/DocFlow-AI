"""Supplier normalization and resolution (AI-02-H, F-08).

``supplier_key(name)``: comparison key of a supplier name - normalized
(Arabic and Latin), legal suffixes and company-form words removed
('Co.', 'LLC', 'Ltd', 'ش.م.م', 'شركة', ...).

``resolve_supplier(name, existing)``: the id of an existing supplier whose key
is at least ``threshold`` (default 0.92) similar, else None (a new supplier).
Ties are broken by the higher similarity, then by the smaller id, so the
result is deterministic. Never touches a database: the backend passes the
company's suppliers in.

Arabic and English names of the same company are linked only through an
alias the user confirmed (``aliases`` in ``existing``); transliteration is
not guessed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ai.intelligence.normalize import matching_key
from ai.intelligence.similarity import token_set_ratio

RESOLVE_THRESHOLD = 0.92

_SUFFIXES = (
    "co", "company", "corp", "corporation", "inc", "incorporated", "llc", "ltd", "limited", "plc", "sae",
    "s a e", "gmbh", "est", "establishment", "group", "trading", "the",
    "شركه", "مؤسسه", "ش م م", "ش م ع", "ش ذ م م", "ذ م م", "المحدوده", "للتجاره", "ش م", "مجموعه",
)
_SUFFIX_KEYS = sorted({matching_key(s) for s in _SUFFIXES if matching_key(s)}, key=len, reverse=True)


def supplier_key(name: str | None) -> str:
    """'Nile Valley Trading Co.' -> 'nile valley'; 'شركة النيل للتوريدات ش.م.م' -> 'النيل للتوريدات'."""

    if not name:
        return ""
    key = f" {matching_key(name.replace('.', ' '))} "
    changed = True
    while changed:
        changed = False
        for suffix in _SUFFIX_KEYS:
            pattern = f" {suffix} "
            if pattern in key and key.strip() != suffix:
                key = key.replace(pattern, " ")
                changed = True
    key = re.sub(r"\s+", " ", key).strip()
    return key or matching_key(name)


def similarity(a: str | None, b: str | None) -> float:
    ka, kb = supplier_key(a), supplier_key(b)
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 1.0
    return round(token_set_ratio(ka, kb), 4)


@dataclass(frozen=True)
class Resolution:
    supplier_id: object | None
    similarity: float
    matched_name: str | None
    is_new: bool


def resolve_supplier(name: str, existing, threshold: float = RESOLVE_THRESHOLD) -> Resolution:
    """``existing``: iterable of dicts ``{id, name, aliases?: [..]}`` (or (id, name) pairs)."""

    best = (0.0, None, None)
    for entry in existing or []:
        if isinstance(entry, dict):
            sid, names = entry.get("id"), [entry.get("name")] + list(entry.get("aliases") or [])
        else:
            sid, names = entry[0], [entry[1]]
        for candidate in names:
            if not candidate:
                continue
            score = similarity(name, candidate)
            if score > best[0] or (score == best[0] and best[1] is not None and str(sid) < str(best[1])):
                best = (score, sid, candidate)
    score, sid, matched = best
    if sid is not None and score >= threshold:
        return Resolution(sid, score, matched, False)
    return Resolution(None, score, matched, True)
