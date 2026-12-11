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
    if not history or not isinstance(history[-1].get("data"), dict):
        return []
    run = history[-1]
    baseline_data = dict(run.get("data") or {})
    if kind == "INVOICE" and baseline_data.get("po_reference") is None:
        metadata = run.get("extraction_v2") or {}
        detail = (metadata.get("fields") or {}).get("po_reference") or {}
        if detail.get("value") is not None:
            baseline_data["po_reference"] = detail["value"]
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


def record_field_corrections(session, company, document_id, user, raw, data, kind):
    new_data = data.model_dump(mode="json")
    rows = correction_rows(raw, new_data, kind)
    run_id = raw.get("db_extraction_run_id")
    fields = {}
    if run_id:
        fields = {
            row["field_name"]: row
            for row in session.execute(text("""
                SELECT field_name, value, confidence, method, evidence_count
                FROM extraction_field_results
                WHERE company_id = :company AND document_id = :document
                  AND run_id = :run
            """), {"company": company, "document": document_id,
                   "run": run_id}).mappings()
        }
    aliases = {"invoice_number": "number", "po_number": "number",
               "invoice_date": "date", "order_date": "date"}
    recorded = 0
    for row in rows:
        key = row["field_name"]
        canonical = key if key in fields else aliases.get(key, key)
        if canonical in fields:
            value = row["human_value"]
            recorded += session.execute(text("""
                SELECT ai_record_correction(:document, :field, :value, :user)
                       IS NOT NULL
            """), {"document": document_id, "field": canonical,
                   "value": None if value is None else str(value),
                   "user": user}).scalar_one()
            continue
        # Migration 138 does not store individual line-item fields in
        # extraction_field_results. Preserve snapshot-based corrections.
        params = {**row, "company": company, "document": document_id,
                  "user": user,
                  "ai_value": json.dumps(row["ai_value"], ensure_ascii=False, allow_nan=False),
                  "human_value": json.dumps(row["human_value"], ensure_ascii=False, allow_nan=False)}
        if run_id:
            session.execute(text("""
                INSERT INTO field_corrections (
                    company_id, document_id, field_name, ai_value,
                    ai_confidence, human_value, corrected_by, run_id,
                    document_revision
                ) SELECT :company, :document, :field_name, CAST(:ai_value AS JSONB),
                    :ai_confidence, CAST(:human_value AS JSONB), :user, :run,
                    d.revision
                FROM documents d WHERE d.company_id = :company AND d.id = :document
            """), {**params, "run": run_id})
        else:
            session.execute(text("""
                INSERT INTO field_corrections (
                    company_id, document_id, field_name, ai_value,
                    ai_confidence, human_value, corrected_by
                ) VALUES (
                    :company, :document, :field_name, CAST(:ai_value AS JSONB),
                    :ai_confidence, CAST(:human_value AS JSONB), :user
                )
            """), params)
        recorded += 1
    raw["last_human_data"] = new_data
    return recorded
