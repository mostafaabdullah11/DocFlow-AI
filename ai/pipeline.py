
"""Main document-processing pipeline for DocFlow AI.

Text extraction / OCR -> hybrid header extraction (rules + Gemini) ->
line-item extraction and merge -> cross-source validation -> financial
validation -> field confidence -> final result.
"""

from __future__ import annotations

from pathlib import Path

from ai.arithmetic import amount_mismatches, row_is_consistent
from ai.confidence import (
    CAP_OCR_UNCERTAIN,
    OCR_WORD_CONFIDENCE_THRESHOLD,
    apply_amount_caps,
    cap_ocr_agreement,
    cap_scores,
    review_reasons,
)
from ai.hybrid_merge import (
    CONF_RESOLVED,
    MONEY_FIELDS,
    ItemsMerge,
    merge_items,
    resolve_by_ocr_confidence,
    resolve_financial_conflicts,
)
from ai.schemas import (
    DocumentType,
    ExtractionMode,
    ExtractionResult,
    FieldSource,
    Header,
    LineItem,
    Outcome,
)
from ai.text_extraction import extract_document_text
from ai.hybrid_extractor import process_text
from ai.line_items_extractor import extract_line_items


CORE_FIELDS = (
    "number",
    "supplier_name",
    "date",
    "currency",
    "total_amount",
)

# Warnings that mean extracted values contradict each other. They prevent
# SUCCESS. OCR_UNCERTAIN and DOCUMENT_TYPE_MISMATCH do not: they raise
# review_required instead, because the outcome describes completeness and
# internal consistency, and review is a separate question.
CONFLICT_WARNINGS = frozenset({
    "HEADER_VALIDATION_FAILED",
    "ITEMS_SUBTOTAL_MISMATCH",
    "ITEMS_TOTAL_MISMATCH",
    "HEADER_TOTAL_MISMATCH",
})

ITEM_FIELDS = ("description", "quantity", "unit_price", "line_total")


def _check_arithmetic(
    header: Header,
    items: list[LineItem],
) -> list[str]:
    """Cross-check extracted amounts against each other (see ai.arithmetic)."""

    return amount_mismatches(
        subtotal=header.subtotal,
        tax=header.tax_amount,
        discount=header.discount_amount,
        total=header.total_amount,
        items=items,
    )


def _determine_outcome(
    header: Header,
    items: list[LineItem],
    warnings: list[str],
) -> Outcome:
    """Determine the final extraction status.

    SUCCESS: All core header fields and items are present,
             with no known validation or consistency conflict.

    PARTIAL: Some useful data exists but is incomplete
             or contains a known conflict.

    FAILED: No core header fields and no line items.
    """

    available_fields = sum(
        getattr(header, field) is not None
        for field in CORE_FIELDS
    )

    if available_fields == 0 and not items:
        return Outcome.FAILED

    has_all_core_fields = (
        available_fields == len(CORE_FIELDS)
    )

    has_conflicts = any(
        warning.startswith("FIELD_CONFLICT:")
        or warning.startswith("LINE_ITEM_CALCULATION_MISMATCH:")
        or warning in CONFLICT_WARNINGS
        for warning in warnings
    )

    if has_all_core_fields and items and not has_conflicts:
        return Outcome.SUCCESS

    return Outcome.PARTIAL


def _rules_only_items(candidates) -> ItemsMerge:
    """Rule rows exactly as before the hybrid merge existed (RULES_ONLY, degraded)."""

    from ai.hybrid_merge import CONF_RULES_ALONE, MergedItem

    merged = ItemsMerge()

    for index, candidate in enumerate(candidates, start=1):
        merged.items.append(MergedItem(
            item=LineItem(
                line_no=index,
                description=candidate.description,
                quantity=candidate.quantity,
                unit_price=candidate.unit_price,
                line_total=candidate.line_total,
            ),
            source=FieldSource.RULES_ONLY,
            scores={name: CONF_RULES_ALONE for name in ITEM_FIELDS},
            position=-1,
        ))

    return merged


def process_document(
    file_path: str | Path,
    document_type: DocumentType | str,
    mode: ExtractionMode | str | None = None,
    llm=None,
) -> ExtractionResult:
    """Process a PDF or image and return validated extraction data.

    `mode` selects RULES_ONLY / GEMINI_ONLY / HYBRID (default: see
    ai.hybrid_extractor.resolve_mode). `llm` injects a model object, mainly
    for tests and the evaluation replay cache.
    """

    # Step 1: Normalize document type.
    if isinstance(document_type, str):
        document_type = DocumentType(document_type.upper())

    # Step 2: Read document using PDF reader or OCR.
    text_result = extract_document_text(file_path)

    # Step 3: Header extraction: rules and Gemini, merged field by field.
    if mode is None and llm is None:
        result = process_text(text_result.text, document_type)
    else:
        result = process_text(text_result.text, document_type, llm=llm, mode=mode)

    # Temporary compatibility for older mocked tests.
    if not isinstance(result, ExtractionResult):
        return result

    text = text_result.text
    metadata = result.extraction
    run_mode = metadata.mode if metadata else ExtractionMode.RULES_ONLY
    gemini_ok = bool(metadata and metadata.gemini.ok)
    llm_items = getattr(result, "llm_items", []) or []

    # Step 4: Line items. Rules rows and Gemini rows are merged when both ran.
    rule_candidates = (
        [] if run_mode == ExtractionMode.GEMINI_ONLY else extract_line_items(text)
    )

    if gemini_ok:
        merged_items = merge_items(
            rule_candidates, llm_items, text, gemini_ok=True
        )
    else:
        merged_items = _rules_only_items(rule_candidates)

    items = [entry.item for entry in merged_items.items]
    scores = dict(result.field_confidence)
    sources = dict(metadata.field_sources) if metadata else {}

    # Remove the outdated Phase 1 warning.
    warnings = [
        warning
        for warning in result.warnings
        if warning != "PHASE1_LINE_ITEMS_NOT_IMPLEMENTED"
    ]
    warnings.extend(merged_items.warnings)

    # Step 5: Score and validate each line item.
    for index, entry in enumerate(merged_items.items):
        item = entry.item
        sources[f"items.{index}"] = entry.source
        mismatch = (
            None not in (item.quantity, item.unit_price, item.line_total)
            and not row_is_consistent(item.quantity, item.unit_price, item.line_total)
        )

        for field_name in ITEM_FIELDS:
            score = entry.scores[field_name]
            scores[f"items.{index}.{field_name}"] = min(score, 0.40) if mismatch else score

        if mismatch:
            warnings.append(f"LINE_ITEM_CALCULATION_MISMATCH:{index + 1}")

    # Step 6: Add warning if no items were recognized.
    if not items:
        warnings.append("LINE_ITEMS_NOT_FOUND")

    # Step 7: Settle conflicts between the sources by validation evidence:
    # first amount consistency (money fields), then what the OCR engine itself
    # read confidently. Anything still undecided stays a visible FIELD_CONFLICT.
    header = result.header
    pending = dict(getattr(result, "pending_conflicts", {}) or {})
    updates: dict[str, str] = {}

    def settle(field_name: str, value: str, who: str, reason: str) -> None:
        key = f"header.{field_name}"

        if f"FIELD_CONFLICT:{key}" in warnings:
            warnings.remove(f"FIELD_CONFLICT:{key}")

        warnings.append(f"FIELD_CONFLICT_RESOLVED:{key}:{who}:{reason}")
        scores[key] = CONF_RESOLVED
        sources[key] = (
            FieldSource.CONFLICT_RESOLVED_GEMINI
            if who == "GEMINI" else FieldSource.CONFLICT_RESOLVED_RULES
        )
        updates[field_name] = value
        pending.pop(field_name, None)

    money = {name: pair for name, pair in pending.items() if name in MONEY_FIELDS}

    for field_name, value in resolve_financial_conflicts(header, items, money).items():
        who = "GEMINI" if value == money[field_name][1] else "RULES"
        settle(field_name, value, who, "ARITHMETIC")

    ocr_index = (
        getattr(text_result, "ocr_word_confidence", None)
        if getattr(text_result, "used_ocr", False) else None
    )

    if pending and ocr_index:
        from ai.ocr_engine import field_ocr_confidence

        for field_name, (rules_value, gemini_value) in list(pending.items()):
            who = resolve_by_ocr_confidence(
                rules_value,
                gemini_value,
                lambda value: field_ocr_confidence(value, ocr_index),
                OCR_WORD_CONFIDENCE_THRESHOLD,
            )

            if who is not None:
                settle(
                    field_name,
                    gemini_value if who == "GEMINI" else rules_value,
                    who,
                    "OCR_CONFIDENCE",
                )

    if updates:
        header = header.model_copy(update=updates)

    # Step 8: Cross-check extracted amounts so wrong-but-consistent rows cannot pass.
    warnings.extend(_check_arithmetic(header, items))

    # Step 9: Confidence policy (heuristic, see ai.confidence).
    apply_amount_caps(scores, warnings)

    if getattr(text_result, "used_ocr", False):
        agreed = [
            key for key, source in sources.items()
            if source == FieldSource.BOTH_AGREE
        ]
        header_keys = [key for key in agreed if key.startswith("header.")]
        item_keys = [
            f"{key}.{name}" for key in agreed
            if key.startswith("items.") for name in ITEM_FIELDS
        ]
        cap_ocr_agreement(scores, [k for k in header_keys + item_keys if k in scores])

        _flag_uncertain_ocr_words(text_result, header, items, scores, warnings)

    # Step 10: Calculate final document outcome.
    final_outcome = _determine_outcome(
        header=header,
        items=items,
        warnings=warnings,
    )

    # Step 11: Build and validate final result.
    data = result.model_dump()

    data["header"] = header.model_dump()
    data["items"] = [
        item.model_dump()
        for item in items
    ]
    data["field_confidence"] = scores
    data["warnings"] = warnings
    data["outcome"] = final_outcome

    if metadata is not None:
        reasons = review_reasons(
            outcome=final_outcome,
            warnings=warnings,
            scores=scores,
            execution=metadata.execution,
        )
        rules_status = metadata.rules.model_copy(update={
            "items": len(rule_candidates),
        })
        data["extraction"] = metadata.model_copy(update={
            "field_sources": sources,
            "review_required": bool(reasons),
            "review_reasons": reasons,
            "rules": rules_status,
        }).model_dump()

    return ExtractionResult.model_validate(data)


def _flag_uncertain_ocr_words(text_result, header, items, scores, warnings) -> None:
    """Cap fields built from OCR words the engine itself was unsure about.

    Needs per-word OCR confidence (text_result.ocr_word_confidence). Without it
    nothing is inferred about OCR quality.
    """

    words = getattr(text_result, "ocr_word_confidence", None)

    if not words:
        return

    from ai.ocr_engine import field_ocr_confidence

    def check(key: str, value: str | None) -> None:
        if value is None or key not in scores:
            return

        confidence = field_ocr_confidence(value, words)

        if confidence is not None and confidence < OCR_WORD_CONFIDENCE_THRESHOLD:
            cap_scores(scores, [key], CAP_OCR_UNCERTAIN)
            warnings.append(f"OCR_UNCERTAIN:{key}")

    for name in Header.model_fields:
        check(f"header.{name}", getattr(header, name))

    for index, item in enumerate(items):
        for name in ITEM_FIELDS:
            check(f"items.{index}.{name}", getattr(item, name))
