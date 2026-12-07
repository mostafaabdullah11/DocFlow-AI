"""Purchase-order events and credit-note references (AI-02-Q).

``classify_po_event(incoming, existing_pos, mail_class=None)`` decides what an
incoming purchase order means for the PO register:

* ``NEW``                 - no PO with this (normalized) number from this supplier;
* ``FORWARDED_DUPLICATE`` - same number, and no field differs (a re-send or a
                            forwarded copy); nothing to update;
* ``REVISED``             - same number and at least one field differs, or an
                            amendment marker ('Rev 2', 'Amendment', 'معدل',
                            'تعديل') / mail class PO_AMENDMENT;
* ``CANCELLED``           - cancellation wording ('cancelled', 'إلغاء') or mail
                            class PO_CANCELLATION.

A field-level diff (header fields and line items by line number) is returned
for REVISED. The register itself is M1/M3's: this only proposes the event.

Credit notes: ``is_credit_note`` needs explicit evidence (a credit-note title
or label, or mail class CREDIT_NOTE). A negative amount alone is NOT treated as
a credit note; it is flagged ``NEGATIVE_AMOUNT_NOT_CREDIT_NOTE`` for review.
``credit_note_references`` links a credit note to the invoice(s) it cites.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from ai.intelligence.normalize import matching_key, normalize_identifier
from ai.intelligence.suppliers import similarity as supplier_similarity

HEADER_FIELDS = ("supplier_name", "date", "currency", "subtotal", "tax_amount", "discount_amount", "total_amount",
                 "delivery_deadline", "payment_terms")
ITEM_FIELDS = ("description", "quantity", "unit_price", "line_total", "item_code", "uom")
AMENDMENT_MARKERS = ("revised", "revision", "amendment", "amended", "change order", "rev", "معدل", "تعديل", "مراجعة",
                     "نسخة معدلة")
CANCEL_MARKERS = ("cancelled", "canceled", "cancellation", "cancel", "void", "إلغاء", "الغاء", "ملغي", "ملغى")
CREDIT_MARKERS = ("credit note", "credit memo", "إشعار دائن", "اشعار دائن", "مذكرة دائنة", "إشعار خصم")
_INVOICE_REF = re.compile(r"(?:invoice|inv|فاتورة|الفاتورة)\s*(?:no\.?|number|#|رقم)?\s*[:#]?\s*([A-Z]{0,5}[-/]?\d[\w\-/]*)",
                          re.IGNORECASE)


def _has_marker(text: str, markers) -> list[str]:
    key = f" {matching_key(text or '')} "
    found = []
    for marker in markers:
        mk = matching_key(marker)
        if mk and f" {mk} " in key:
            found.append(marker)
    if markers is AMENDMENT_MARKERS and re.search(r"\brev(?:ision)?\.?\s*\d+\b", text or "", re.IGNORECASE):
        found.append("rev N")
    return found


def _same(a, b) -> bool:
    if a in (None, "") and b in (None, ""):
        return True
    try:
        return Decimal(str(a)) == Decimal(str(b))
    except (InvalidOperation, TypeError, ValueError):
        return matching_key(str(a or "")) == matching_key(str(b or ""))


def diff(old: dict, new: dict) -> list[dict]:
    changes = []
    for name in HEADER_FIELDS:
        if not _same(old.get(name), new.get(name)):
            changes.append({"field": name, "old": old.get(name), "new": new.get(name)})
    old_items = {int(i.get("line_no", n + 1)): i for n, i in enumerate(old.get("items") or [])}
    new_items = {int(i.get("line_no", n + 1)): i for n, i in enumerate(new.get("items") or [])}
    for line in sorted(set(old_items) | set(new_items)):
        a, b = old_items.get(line), new_items.get(line)
        if a is None:
            changes.append({"field": f"items.{line}", "old": None, "new": "ADDED"})
        elif b is None:
            changes.append({"field": f"items.{line}", "old": "REMOVED", "new": None})
        else:
            for name in ITEM_FIELDS:
                if not _same(a.get(name), b.get(name)):
                    changes.append({"field": f"items.{line}.{name}", "old": a.get(name), "new": b.get(name)})
    return changes


def classify_po_event(incoming: dict, existing_pos, mail_class: str | None = None, text: str | None = None) -> dict:
    number = normalize_identifier(incoming.get("number") or "")
    words = " ".join(filter(None, [text, incoming.get("title"), incoming.get("subject"), incoming.get("notes")]))
    cancel = _has_marker(words, CANCEL_MARKERS) or (["mail class"] if mail_class == "PO_CANCELLATION" else [])
    amend = _has_marker(words, AMENDMENT_MARKERS) or (["mail class"] if mail_class == "PO_AMENDMENT" else [])
    match = None
    for po in existing_pos or []:
        if number and normalize_identifier(po.get("number") or "") == number and (
                supplier_similarity(incoming.get("supplier_name"), po.get("supplier_name")) >= 0.90
                or not incoming.get("supplier_name") or not po.get("supplier_name")):
            match = po
            break
    if cancel:
        return {"event": "CANCELLED", "po_id": match.get("id") if match else None, "markers": cancel, "changes": [],
                "requires_review": True}
    if match is None:
        return {"event": "NEW", "po_id": None, "markers": amend, "changes": [], "requires_review": bool(amend)}
    changes = diff(match, incoming)
    if changes or amend:
        return {"event": "REVISED", "po_id": match.get("id"), "markers": amend, "changes": changes,
                "requires_review": True}
    return {"event": "FORWARDED_DUPLICATE", "po_id": match.get("id"), "markers": [], "changes": [],
            "requires_review": False}


def is_credit_note(document: dict, text: str | None = None, mail_class: str | None = None) -> dict:
    evidence = _has_marker(" ".join(filter(None, [text, document.get("title")])), CREDIT_MARKERS)
    if mail_class == "CREDIT_NOTE":
        evidence.append("mail class CREDIT_NOTE")
    if (document.get("document_type") or "").upper() == "CREDIT_NOTE":
        evidence.append("document type")
    flags = []
    try:
        negative = Decimal(str(document.get("total_amount"))) < 0
    except (InvalidOperation, TypeError, ValueError):
        negative = False
    if negative and not evidence:
        flags.append("NEGATIVE_AMOUNT_NOT_CREDIT_NOTE")
    return {"is_credit_note": bool(evidence), "evidence": evidence, "flags": flags}


def credit_note_references(text: str, invoices: list[dict]) -> list[dict]:
    """Invoices a credit note refers to (by printed invoice number)."""

    cited = {normalize_identifier(m.group(1)) for m in _INVOICE_REF.finditer(text or "")}
    cited.discard("")
    out = []
    for invoice in invoices or []:
        if normalize_identifier(invoice.get("number") or "") in cited:
            out.append({"invoice_id": invoice.get("id"), "number": invoice.get("number"), "basis": "PRINTED_REFERENCE"})
    return out
