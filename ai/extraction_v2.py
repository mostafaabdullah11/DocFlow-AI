"""Contract v2 extensions of the extraction pipeline (AI-02-B/C/D/E).

Two hooks called by ``ai.pipeline.process_extracted_text``:

``improve(...)``  - after the rules (and Gemini) header and line items:
    * reads the page layout (word boxes, no extra OCR);
    * fills missing line items with the column-header table reader
      (Arabic / bilingual tables);
    * runs the layout candidate ranker and applies the conservative policy:
      a missing header value is filled when p >= FILL_THRESHOLD, a rules
      value is replaced only when the ranker prefers another printed value
      by at least the margin tuned on the development split and the rules
      value is not confirmed by arithmetic. Fields in an open rules/Gemini
      conflict are left to the existing conflict resolution.

``describe(...)`` - at the end: builds ``extraction.fields`` (value,
    calibrated confidence, raw confidence, method, reason codes, evidence)
    and ``extraction.line_evidence``.

Ablation profiles (``DOCFLOW_EXTRACTION_PROFILE``, default the full one):
``rules`` (v1 behaviour, no layout), ``rules+layout`` (evidence and table
reader), ``rules+ranker`` (plus ranker), ``rules+ranker+calibration``
(plus calibrated confidences). Values never depend on calibration.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from ai import ranker
from ai.arithmetic import verified_amounts
from ai.calibration import CALIBRATION_VERSION, calibrate, load_curves
from ai.confidence import AMOUNT_WARNINGS
from ai.intelligence.normalize import detect_language
from ai.layout import Evidence, locate, locate_row, page_layouts
from ai.schemas import CONTRACT_VERSION, FieldSource, LineItem

PROFILES = ("rules", "rules+layout", "rules+ranker", "rules+ranker+calibration")
DEFAULT_PROFILE = "rules+ranker+calibration"
HEADER_FIELDS = ("number", "supplier_name", "date", "currency", "subtotal", "tax_amount",
                 "discount_amount", "total_amount")
V2_FIELDS = HEADER_FIELDS + ("po_reference",)
# Fields whose printed text depends on the script: not filled by the ranker
# from a page whose OCR language model is missing (e.g. Arabic without 'ara').
SCRIPT_DEPENDENT = ("supplier_name",)
CONF_RANKER_CAP = 0.75          # v1 score of a ranker-filled value (single source, unverified)
CONF_TABLE_ROW = 0.70           # v1 score of a table-reader cell
CONF_TABLE_ROW_CONSISTENT = 0.80


def active_profile() -> str:
    profile = (os.getenv("DOCFLOW_EXTRACTION_PROFILE") or DEFAULT_PROFILE).strip().lower()
    return profile if profile in PROFILES else DEFAULT_PROFILE


@dataclass
class V2State:
    profile: str
    layouts: list = field(default_factory=list)
    ranked: dict = field(default_factory=dict)
    actions: dict = field(default_factory=dict)      # field -> 'RANKER_FILLED' | 'RANKER_OVERRIDE' | 'RULE_AGREEMENT' | 'RANKER_DISAGREES'
    table_rows: list = field(default_factory=list)
    margin: float = ranker.DEFAULT_MARGIN
    document_type: str | None = None


_PO_IDENTIFIER = re.compile(r"^(?:L?PO|P\.O\.?)[\s\-/#.:]*\d", re.IGNORECASE)


def po_reference_allowed(best, document_type: str | None) -> bool:
    """A PO reference is reported only on non-PO documents and only with
    evidence that it is one: a PO label ('PO No', 'رقم أمر الشراء', ...) before
    or above the value, or the value itself is a PO identifier ('PO-2026-17',
    'LPO 553'). A purchase order's own number is not a reference, and an
    unlabelled token such as 'Poster A2' is not evidence of one."""

    if best is None or best.probability < ranker.FILL_THRESHOLD:
        return False
    if (document_type or "").upper() in ("PO", "PURCHASE_ORDER"):
        return False
    features = best.features or {}
    return bool(features.get("label_before") or features.get("label_above")
                or _PO_IDENTIFIER.match(best.value or ""))


def _rows_total(items) -> str | None:
    totals = [getattr(item, "line_total", None) for item in items]
    if not totals or any(t is None for t in totals):
        return None
    from decimal import Decimal
    return f"{sum(Decimal(t) for t in totals):.2f}"


def improve(text_result, header, items: list[LineItem], scores: dict, sources: dict,
            warnings: list[str], document_type: str, pending_fields=(), gemini_ok: bool = False):
    """Returns (header, items, state). Never raises on document content."""

    profile = active_profile()
    state = V2State(profile=profile, document_type=document_type)
    for code in sorted({p.missing_language for p in (getattr(text_result, "pages", None) or [])
                        if getattr(p, "missing_language", None)}):
        if f"OCR_LANGUAGE_MISSING:{code}" not in warnings:
            warnings.append(f"OCR_LANGUAGE_MISSING:{code}")      # blocking (pipeline.BLOCKING_PREFIXES): the OCR model is not installed
    if profile == "rules":
        return header, items, state
    try:
        state.layouts = page_layouts(text_result)
    except Exception:            # evidence is best-effort
        state.layouts = []
    if not state.layouts:
        return header, items, state

    # Line items the rules could not read: column-header table reader.
    if not items and not gemini_ok:
        from ai.table_items import extract_rows

        rows = extract_rows(state.layouts)
        if rows:
            state.table_rows = rows
            items = [LineItem(line_no=i + 1, description=r.description, quantity=r.quantity,
                              unit_price=r.unit_price, line_total=r.line_total) for i, r in enumerate(rows)]
            from ai.arithmetic import row_is_consistent

            for index, item in enumerate(items):
                sources[f"items.{index}"] = FieldSource.TABLE_LAYOUT
                consistent = None not in (item.quantity, item.unit_price, item.line_total) and row_is_consistent(
                    item.quantity, item.unit_price, item.line_total)
                for name in ("description", "quantity", "unit_price", "line_total"):
                    if getattr(item, name) is not None:
                        scores[f"items.{index}.{name}"] = CONF_TABLE_ROW_CONSISTENT if consistent else CONF_TABLE_ROW
                missing = [n for n in ("description", "quantity", "unit_price", "line_total") if getattr(item, n) is None]
                if None not in (item.quantity, item.unit_price, item.line_total) and not consistent:
                    warnings.append(f"LINE_ITEM_CALCULATION_MISMATCH:{index + 1}")
                if missing:
                    warnings.append(f"LINE_ITEM_INCOMPLETE:{index + 1}")
                    warnings.extend(f"MISSING:items.{index}.{n}" for n in missing)
            if "LINE_ITEMS_NOT_FOUND" in warnings:
                warnings.remove("LINE_ITEMS_NOT_FOUND")
            warnings.append("LINE_ITEMS_FROM_TABLE_LAYOUT")

    if not profile.startswith("rules+ranker"):
        return header, items, state

    models = ranker.load_models()
    if not models:
        return header, items, state
    state.margin = float(ranker.model_metadata().get("margin", ranker.DEFAULT_MARGIN))
    rules_values = {name: getattr(header, name) for name in HEADER_FIELDS}
    try:
        state.ranked = ranker.rank(state.layouts, rules_values, _rows_total(items), document_type, models)
    except Exception:
        state.ranked = {}
        return header, items, state

    verified = verified_amounts(subtotal=header.subtotal, tax=header.tax_amount, discount=header.discount_amount,
                                total=header.total_amount, items=items)
    missing_ocr = any(getattr(p, "missing_language", None) for p in (getattr(text_result, "pages", None) or []))
    updates = {}
    for name in HEADER_FIELDS:
        best = state.ranked.get(name)
        if best is None or name in pending_fields:
            continue
        current = rules_values[name]
        key = f"header.{name}"
        if current is None:
            if name in SCRIPT_DEPENDENT and missing_ocr:
                # Arabic text read by an English-only OCR model is noise: report MISSING, never a guess.
                state.actions[name] = "OCR_LANGUAGE_MISSING"
                continue
            if best.probability >= ranker.FILL_THRESHOLD and _valid(name, best.value):
                updates[name] = best.value
                scores[key] = min(best.probability, CONF_RANKER_CAP)
                sources[key] = FieldSource.RANKER
                state.actions[name] = "RANKER_FILLED"
                if f"MISSING:{key}" in warnings:
                    warnings.remove(f"MISSING:{key}")
            continue
        if ranker.same_value(name, best.value, current):
            state.actions[name] = "RULE_AGREEMENT"
            continue
        confirmed = name in verified
        rule_p = best.rule_probability or 0.0
        if (not confirmed and best.probability - rule_p >= state.margin
                and sources.get(key) in (FieldSource.RULES_ONLY, None) and _valid(name, best.value)):
            updates[name] = best.value
            scores[key] = min(best.probability, CONF_RANKER_CAP)
            sources[key] = FieldSource.RANKER_OVERRIDE
            state.actions[name] = "RANKER_OVERRIDE"
            warnings.append(f"RANKER_OVERRIDE:{key}")
        else:
            state.actions[name] = "RANKER_DISAGREES"
    if updates:
        header = header.model_copy(update=updates)
    return header, items, state


def _valid(name: str, value: str) -> bool:
    from ai.schemas import Header

    try:
        Header(**{name: value})
        return True
    except Exception:
        return False


def _evidence_list(evidence: Evidence | None) -> list[dict]:
    return [evidence.as_dict()] if evidence is not None else []


def describe(text_result, header, items, scores: dict, sources: dict, warnings: list[str],
             state: V2State | None) -> dict:
    """The v2 keys to merge into ``extraction`` (all optional for v1 readers)."""

    state = state or V2State(profile=active_profile())
    calibrate_on = state.profile == "rules+ranker+calibration"
    curves = load_curves() if calibrate_on else {}
    text = getattr(text_result, "text", "") or ""
    pages = getattr(text_result, "pages", None) or []
    ocr_languages = sorted({p.ocr_language for p in pages if getattr(p, "ocr_language", None)})
    missing = sorted({p.missing_language for p in pages if getattr(p, "missing_language", None)})
    layouts = state.layouts

    ocr_used = any(getattr(p, "source", "") == "ocr" for p in pages)
    fields: dict[str, dict] = {}
    for name in V2_FIELDS:
        key = f"header.{name}"
        best = state.ranked.get(name)
        if name == "po_reference":
            value = best.value if po_reference_allowed(best, state.document_type) else None
            raw = best.probability if value is not None else None
            source = FieldSource.RANKER if value is not None else FieldSource.MISSING
        else:
            value = getattr(header, name)
            raw = scores.get(key)
            source = sources.get(key, FieldSource.MISSING if value is None else FieldSource.RULES_ONLY)
        reasons: list[str] = []
        evidence = None
        if value is not None:
            if best is not None and ranker.same_value(name, best.value, value):
                evidence = best.evidence
                reasons.extend(ranker.reasons_from(best))
            elif layouts:
                evidence = locate(value, layouts, name)
        reasons = _source_reasons(source, state.actions.get(name)) + reasons
        if value is not None and any(w in (f"OCR_UNCERTAIN:{key}", f"OCR_WEAK:{key}") for w in warnings):
            reasons.append("OCR_WORD_CONF_LOW")
            if "OCR_WORD_CONF_HIGH" in reasons:
                reasons.remove("OCR_WORD_CONF_HIGH")
        if value is not None and name in ("subtotal", "tax_amount", "discount_amount", "total_amount"):
            if any(w in AMOUNT_WARNINGS for w in warnings):
                reasons.append("ARITHMETIC_MISMATCH")
            elif name in verified_amounts(subtotal=header.subtotal, tax=header.tax_amount,
                                          discount=header.discount_amount, total=header.total_amount, items=items):
                reasons.append("ARITHMETIC_CONSISTENT")
        if evidence is not None and any(ch in evidence.text for ch in ARABIC_DIGITS):
            reasons.append("VALUE_NORMALIZED_DIGITS")
        if value is not None and evidence is None:
            reasons.append("NO_EVIDENCE")
        if value is None:
            reasons = ["MISSING"]
        confidence = raw
        if value is not None and raw is not None and calibrate_on:
            confidence, applied = calibrate(key, raw, curves)
            if applied:
                reasons.append("CALIBRATED")
            # Contradiction caps survive calibration: the family curve maps a score, not the
            # evidence against this particular value. A value with a failed amount relation,
            # an unsure OCR read, an open conflict, or OCR on a page whose language model is
            # missing never gets a calibrated confidence above its raw score.
            from_ocr = ocr_used and _from_ocr(evidence, pages)
            contradicted = (
                "ARITHMETIC_MISMATCH" in reasons or "OCR_WORD_CONF_LOW" in reasons
                or f"FIELD_CONFLICT:{key}" in warnings or (missing and (from_ocr or evidence is None))
            )
            if contradicted and confidence > raw:
                confidence = raw
        fields[name] = {
            "value": value,
            "confidence": None if confidence is None else round(float(confidence), 4),
            "raw_confidence": None if raw is None else round(float(raw), 4),
            "method": _method(source, ocr_used and _from_ocr(evidence, pages)),
            "reasons": list(dict.fromkeys(reasons)),
            "evidence": _evidence_list(evidence),
        }

    line_evidence = []
    for index, item in enumerate(items):
        evidence = None
        reasons = []
        if index < len(state.table_rows):
            row = state.table_rows[index]
            evidence = Evidence(page=row.page, bbox=row.bbox, text=item.description or "")
            reasons.append("TABLE_COLUMNS")
        elif layouts:
            evidence = locate_row(item, layouts)
        if None not in (item.quantity, item.unit_price, item.line_total):
            from ai.arithmetic import row_is_consistent

            reasons.append("ROW_ARITHMETIC_OK" if row_is_consistent(item.quantity, item.unit_price, item.line_total)
                           else "ROW_ARITHMETIC_MISMATCH")
        if evidence is None:
            reasons.append("NO_EVIDENCE")
        line_evidence.append({"line_no": item.line_no, "evidence": _evidence_list(evidence), "reasons": reasons})

    versions = {}
    if state.profile.startswith("rules+ranker") and ranker.load_models():
        versions["ranker"] = ranker.RANKER_VERSION
    if calibrate_on and curves:
        versions["calibration"] = CALIBRATION_VERSION
    engine = None
    if ocr_languages or ocr_used:
        engine = {"name": "tesseract", "languages": "+".join(ocr_languages) or "eng",
                  "model": os.getenv("DOCFLOW_TESSDATA_MODEL", "tessdata")}
    return {
        "contract_version": CONTRACT_VERSION,
        "language": detect_language(text) if text.strip() else None,
        "ocr_languages": ocr_languages,
        "missing_ocr_languages": missing,
        "ocr_engine": engine,
        "extraction_profile": state.profile,
        "model_versions": versions,
        "fields": fields,
        "line_evidence": line_evidence,
    }


ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹"


def _from_ocr(evidence: Evidence | None, pages) -> bool:
    if evidence is None:
        return all(getattr(p, "source", "") == "ocr" for p in pages)
    for page in pages:
        if page.page_number == evidence.page:
            return page.source == "ocr"
    return False


def _method(source, ocr: bool) -> str:
    """PDF_TEXT_RULE | PDF_TEXT_RANKER | OCR_RULE | OCR_RANKER | LLM (contract 6.7),
    plus *_TABLE for rows of the table reader and MISSING."""

    try:
        source = FieldSource(source)
    except ValueError:
        source = FieldSource.RULES_ONLY
    if source == FieldSource.MISSING:
        return "MISSING"
    if source in (FieldSource.GEMINI_ONLY, FieldSource.CONFLICT_RESOLVED_GEMINI):
        return "LLM"
    prefix = "OCR" if ocr else "PDF_TEXT"
    if source in (FieldSource.RANKER, FieldSource.RANKER_OVERRIDE):
        return f"{prefix}_RANKER"
    if source == FieldSource.TABLE_LAYOUT:
        return f"{prefix}_TABLE"
    return f"{prefix}_RULE"


def _source_reasons(source, action: str | None) -> list[str]:
    out = []
    try:
        source = FieldSource(source)
    except ValueError:
        source = None
    if source == FieldSource.BOTH_AGREE:
        out += ["RULE_SELECTED", "SOURCES_AGREE"]
    elif source == FieldSource.RULES_ONLY:
        out.append("RULE_SELECTED")
    elif source == FieldSource.GEMINI_ONLY:
        out.append("LLM_SUGGESTED")
    elif source == FieldSource.CONFLICT_RULES_KEPT:
        out += ["RULE_SELECTED", "FIELD_CONFLICT"]
    elif source == FieldSource.CONFLICT_RESOLVED_RULES:
        out += ["RULE_SELECTED", "CONFLICT_RESOLVED"]
    elif source == FieldSource.CONFLICT_RESOLVED_GEMINI:
        out += ["LLM_SUGGESTED", "CONFLICT_RESOLVED"]
    elif source in (FieldSource.RANKER, FieldSource.RANKER_OVERRIDE):
        out.append("RANKER_SELECTED")
    if action == "RANKER_OVERRIDE":
        out.append("RANKER_OVERRIDE")
    elif action == "RULE_AGREEMENT":
        out.append("RULE_RANKER_AGREE")
    elif action == "RANKER_DISAGREES":
        out.append("RANKER_DISAGREES")
    return out


def to_contract_v2(result) -> dict:
    """The flat contract-v2 JSON of section 6.7 for API consumers (M3/M4).

    The stored ``ExtractionResult`` keeps every v1 key unchanged and carries
    the v2 data under ``extraction``; this view lifts it to the top level:
    ``contract_version``, ``language``, ``ocr_engine``, ``fields`` and
    ``line_items`` (v1 items + ``evidence``), next to all v1 keys.
    """

    payload = result.model_dump(mode="json")
    meta = payload.get("extraction") or {}
    evidence_by_line = {entry["line_no"]: entry for entry in meta.get("line_evidence", [])}
    payload["contract_version"] = meta.get("contract_version") or CONTRACT_VERSION
    payload["language"] = meta.get("language")
    payload["ocr_engine"] = meta.get("ocr_engine")
    payload["fields"] = meta.get("fields", {})
    payload["line_items"] = [
        {**item, "evidence": evidence_by_line.get(item["line_no"], {}).get("evidence", []),
         "reasons": evidence_by_line.get(item["line_no"], {}).get("reasons", [])}
        for item in payload.get("items", [])
    ]
    return payload
