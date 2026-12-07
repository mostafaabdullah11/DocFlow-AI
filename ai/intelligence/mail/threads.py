"""Thread relations: forwarded duplicate vs revised document (AI-02-N / AI-02-Q).

``relation(message, earlier)`` compares a message with earlier messages of
the same thread (same normalized subject or In-Reply-To/References chain):

* ``FORWARDED_DUPLICATE`` - forwarded / re-sent and every attachment hash was
  already seen in the thread, or the document number and total are unchanged;
* ``REVISED``             - same document number but a different total or
  attachment, or revision wording ('revised', 'Rev 2', 'معدل', 'تعديل');
* ``NEW``                 - nothing in the thread to relate it to.
"""
from __future__ import annotations

import re

from ai.intelligence.mail.parser import Message, normalize_subject
from ai.intelligence.normalize import normalize_identifier
from ai.intelligence.po_events import AMENDMENT_MARKERS, _has_marker

_NUMBER = re.compile(r"\b((?:PO|INV|CN|QT|DN)[-/ ]?\d[\w\-/]*)\b", re.IGNORECASE)
_TOTAL = re.compile(r"(?:total|amount|الإجمالي|المبلغ)\D{0,12}(\d[\d,]*\.\d{2})", re.IGNORECASE)


def same_thread(a: Message, b: Message) -> bool:
    if a.in_reply_to and b.message_id and a.in_reply_to == b.message_id:
        return True
    if b.message_id and b.message_id in a.references:
        return True
    return bool(a.thread_subject) and a.thread_subject == b.thread_subject


def _facts(msg: Message) -> tuple[set[str], set[str], set[str]]:
    numbers = {normalize_identifier(m.group(1)) for m in _NUMBER.finditer(msg.text)}
    totals = {t.replace(",", "") for t in _TOTAL.findall(msg.text)}
    hashes = {a.sha256 for a in msg.attachments}
    return numbers, totals, hashes


def relation(message: Message, earlier: list[Message]) -> dict:
    thread = [m for m in earlier if same_thread(message, m)]
    if not thread:
        return {"relation": "NEW", "related": [], "reasons": []}
    numbers, totals, hashes = _facts(message)
    markers = _has_marker(f"{message.subject} {message.body}", AMENDMENT_MARKERS)
    for other in reversed(thread):
        o_numbers, o_totals, o_hashes = _facts(other)
        shared_number = numbers & o_numbers
        if markers and (shared_number or not numbers):
            return {"relation": "REVISED", "related": [other.message_id], "reasons": ["REVISION_WORDING"] + markers}
        if hashes and hashes <= o_hashes:
            return {"relation": "FORWARDED_DUPLICATE", "related": [other.message_id], "reasons": ["SAME_ATTACHMENT_HASH"]}
        if shared_number and totals and o_totals and totals != o_totals:
            return {"relation": "REVISED", "related": [other.message_id], "reasons": ["SAME_NUMBER_DIFFERENT_TOTAL"]}
        if shared_number and (not totals or totals == o_totals) and message.forwarded:
            return {"relation": "FORWARDED_DUPLICATE", "related": [other.message_id], "reasons": ["SAME_NUMBER_SAME_TOTAL"]}
        if hashes and o_hashes and not (hashes & o_hashes) and shared_number:
            return {"relation": "REVISED", "related": [other.message_id], "reasons": ["SAME_NUMBER_NEW_ATTACHMENT"]}
    return {"relation": "NEW", "related": [], "reasons": ["SAME_THREAD_NO_RELATION"]}


__all__ = ["relation", "same_thread", "normalize_subject"]
