"""Record human corrections against the latest immutable AI snapshot."""

import json
from decimal import Decimal

from sqlalchemy import text


HEADER_FIELDS = (
    "number", "supplier_name", "business_date", "currency", "subtotal",
    "tax_amount", "discount_amount", "total_amount", "po_reference",
)
ITEM_FIELDS = ("description", "quantity", "unit_price", "line_total")
NUMERIC_FIELDS = {"subtotal", "tax_amount", "discount_amount", "total_amount",
                  "quantity", "unit_price", "line_total"}


def flatten_data(data, kind):
    aliases = {
        "number": "invoice_number" if kind == "INVOICE" else "po_number",
        "business_date": "invoice_date" if kind == "INVOICE" else "order_date",
    }
    fields = HEADER_FIELDS if kind == "INVOICE" else (
        "number", "supplier_name", "business_date", "currency", "total_amount",
    )
    result = {aliases.get(key, key): data.get(key) for key in fields}
    for index, item in enumerate(data.get("items") or [], 1):
        for key in ITEM_FIELDS:
            result[f"items[{index}].{key}"] = item.get(key)
    return result


def equivalent(key, left, right):
    if left is None or right is None:
        return left is right
    if key.rsplit(".", 1)[-1] in NUMERIC_FIELDS:
        return Decimal(str(left)) == Decimal(str(right))
    return left == right


def correction_rows(raw, new_data, kind):
    history = raw.get("extraction_history") or []
    if not history or "data" not in history[-1]:
        return []
    run = history[-1]
    baseline_data = dict(run.get("data") or {})
    if kind == "INVOICE" and "po_reference" not in baseline_data:
        metadata = run.get("extraction_v2") or {}
        detail = (metadata.get("fields") or {}).get("po_reference") or {}
        baseline_data["po_reference"] = detail.get("value")
    baseline = flatten_data(baseline_data, kind)
    previous_data = {**baseline_data, **(raw.get("last_human_data") or {})}
    previous = flatten_data(previous_data, kind)
    incoming = flatten_data(new_data, kind)
    scores = run.get("confidences") or {}
    changes = []
    for key in sorted(previous.keys() | incoming.keys()):
        old, new = previous.get(key), incoming.get(key)
        if equivalent(key, old, new):
            continue
        changes.append({"field_name": key, "ai_value": baseline.get(key),
                        "ai_confidence": scores.get(key), "human_value": new})
    return changes


def record_field_corrections(
    session, company, document_id, user, raw, data, kind, *, exclude_fields=(),
):
    new_data = data.model_dump(mode="json")
    rows = [
        row for row in correction_rows(raw, new_data, kind)
        if row["field_name"] not in exclude_fields
    ]
    for row in rows:
        session.execute(text("""
            INSERT INTO field_corrections (
                company_id, document_id, field_name, ai_value,
                ai_confidence, human_value, corrected_by
            ) VALUES (
                :company, :document, :field_name, CAST(:ai_value AS JSONB),
                :ai_confidence, CAST(:human_value AS JSONB), :user
            )
        """), {
            **row,
            "company": company,
            "document": document_id,
            "user": user,
            "ai_value": json.dumps(row["ai_value"], ensure_ascii=False, allow_nan=False),
            "human_value": json.dumps(row["human_value"], ensure_ascii=False, allow_nan=False),
        })
    raw["last_human_data"] = new_data
    return len(rows)
