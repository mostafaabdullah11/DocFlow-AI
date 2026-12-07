
"""Main document-processing pipeline for DocFlow AI.

    file -> content validation -> PDF text layer / OCR
         -> header extraction (rules; Gemini only when authorized)
         -> line items (rules rows, merged with Gemini rows when both ran)
         -> conflict resolution (arithmetic, then OCR word confidence)
         -> amount validation -> heuristic confidence -> outcome -> JSON

Public entry point: ``process_document(file_path, document_type)``.

Failure contract
----------------
* A problem with the DOCUMENT never raises. Missing, empty, damaged,
  mismatched (a PNG named .pdf), encrypted or oversized files, OCR that is
  unavailable or times out, and documents without any text all return a
  schema-valid ``ExtractionResult`` with ``outcome = FAILED``, empty header
  and items, the warning ``UNREADABLE_DOCUMENT:<CODE>``, and the code in
  ``extraction.document.error``. Codes: see ai.errors.
* A problem with the CALL raises: an unknown ``document_type`` or ``mode``
  is a ``ValueError``; a non-path ``file_path`` a ``TypeError``. A bug in the
  extraction code itself is not hidden either.
* OCR failing on some pages of a PDF while others have text returns the
  partial result with ``OCR_PAGE_FAILED:<page>:<CODE>``; it cannot be SUCCESS.
"""

from __future__ import annotations

from pathlib import Path

from ai.arithmetic import amount_mismatches, row_is_consistent, verified_amounts
from ai.confidence import (
    CAP_CONTRADICTION,
    CAP_OCR_UNCERTAIN,
    CAP_OCR_WEAK,
    CAP_UNREAD_NEIGHBOUR,
    FREE_TEXT_FIELDS,
    OCR_TEXT_CAP,
    OCR_WORD_CONFIDENCE_THRESHOLD,
    OCR_WORD_CONFIDENT,
    apply_amount_caps,
    cap_scores,
    confirm_amounts,
    review_reasons,
)
from ai.errors import (
    FILE_NOT_FOUND,
    NO_TEXT_FOUND,
    READ_ERROR,
    DocumentError,
    OCRError,
)
from ai.hybrid_merge import (
    CONF_RESOLVED,
    MONEY_FIELDS,
    ItemsMerge,
    merge_items,
    resolve_financial_conflicts,
    rules_only_items,
    squash,
)
from ai.schemas import (
    DocumentInfo,
    DocumentType,
    ExecutionStatus,
    ExtractionMetadata,
    ExtractionMode,
    ExtractionResult,
    FieldSource,
    Header,
    LineItem,
    Outcome,
    TextSource,
)
from ai.text_extraction import extract_document_text
from ai import extraction_v2
from ai.hybrid_extractor import HEADER_ONLY_WARNING, process_text, resolve_mode
from ai.line_items_extractor import LineItemsResult, extract_line_items_detailed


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

# Warning prefixes that make a result incomplete or inconsistent (no SUCCESS).
BLOCKING_PREFIXES = (
    "FIELD_CONFLICT:",
    "LINE_ITEM_CALCULATION_MISMATCH:",
    "LINE_ITEM_INCOMPLETE:",
    "LINE_ITEM_UNREADABLE_CELL:",
    "LINE_ITEM_AMBIGUOUS_COLUMNS:",
    "LINE_ITEM_SKIPPED:",
    "OCR_PAGE_FAILED:",
    "OCR_LANGUAGE_MISSING:",       # a page needed an OCR model that is not installed (e.g. 'ara')
)

# Header-only markers of process_text; meaningless once rows were extracted.
_HEADER_ONLY_WARNINGS = frozenset({HEADER_ONLY_WARNING, "PHASE1_LINE_ITEMS_NOT_IMPLEMENTED"})

ITEM_FIELDS = ("description", "quantity", "unit_price", "line_total")

_CONFLICT_SOURCES = frozenset({
    FieldSource.CONFLICT_RULES_KEPT,
    FieldSource.CONFLICT_RESOLVED_RULES,
    FieldSource.CONFLICT_RESOLVED_GEMINI,
})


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

    SUCCESS: All core header fields and items are present and complete,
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
        warning.startswith(BLOCKING_PREFIXES)
        or warning in CONFLICT_WARNINGS
        for warning in warnings
    )

    if has_all_core_fields and items and not has_conflicts:
        return Outcome.SUCCESS

    return Outcome.PARTIAL


def _rules_only_items(candidates) -> ItemsMerge:
    """Rule rows scored on their own evidence (RULES_ONLY, or Hybrid degraded)."""

    return rules_only_items(candidates)


def _document_type(value: DocumentType | str) -> DocumentType:
    """INVOICE or PO (case-insensitive). Anything else is a caller error."""

    if isinstance(value, DocumentType):
        return value

    if isinstance(value, str):
        return DocumentType(value.strip().upper())

    raise ValueError(f"document_type must be 'INVOICE' or 'PO', not {value!r}")


def _document_info(text_result) -> DocumentInfo | None:
    """What was read and how; None for stand-in objects without page data."""

    pages = getattr(text_result, "pages", None)

    if pages is None:
        return None

    return DocumentInfo(
        format=getattr(text_result, "format", None),
        pages=len(pages),
        embedded_text_pages=sum(page.source == "embedded" and bool(page.text) for page in pages),
        ocr_pages=sum(page.source == "ocr" for page in pages),
        empty_pages=sum(not page.text for page in pages),
        failed_pages=[page.page_number for page in pages if getattr(page, "error", None)],
        text_source=TextSource(getattr(text_result, "text_source", "NONE")),
    )


def failed_result(
    document_type: DocumentType,
    mode: ExtractionMode,
    code: str,
    document: DocumentInfo | None = None,
) -> ExtractionResult:
    """The schema-valid FAILED result for a document that could not be read."""

    warnings = [f"UNREADABLE_DOCUMENT:{code}"]
    reasons = review_reasons(
        outcome=Outcome.FAILED,
        warnings=warnings,
        scores={},
        execution=ExecutionStatus.NOT_EXECUTED,
    )

    return ExtractionResult(
        document_type=document_type,
        header=Header(),
        items=[],
        field_confidence={},
        ocr_text="",
        outcome=Outcome.FAILED,
        warnings=warnings,
        extraction=ExtractionMetadata(
            mode=mode,
            execution=ExecutionStatus.NOT_EXECUTED,
            review_required=True,
            review_reasons=reasons,
            document=(document or DocumentInfo()).model_copy(update={"error": code}),
        ),
    )


def _ocr_pick(options, confidence_of, threshold: float) -> str | None:
    """The one candidate the OCR engine read confidently, if exactly one.

    Every candidate must be locatable in the OCR output; equal footing settles
    nothing (generalizes ai.hybrid_merge.resolve_by_ocr_confidence).
    """

    readings = [confidence_of(value) for value in options]

    if any(reading is None for reading in readings):
        return None

    sure = [value for value, reading in zip(options, readings) if reading >= threshold]

    return sure[0] if len(sure) == 1 else None


def process_document(
    file_path: str | Path,
    document_type: DocumentType | str,
    mode: ExtractionMode | str | None = None,
    llm=None,
) -> ExtractionResult:
    """Process a PDF or image and return validated extraction data.

    `document_type` is "INVOICE" or "PO" (case-insensitive). `mode` selects
    RULES_ONLY (default) / GEMINI_ONLY / HYBRID; Gemini is used only when
    authorized (see ai.hybrid_extractor). `llm` injects a model object, mainly
    for tests and the evaluation replay cache; injecting one is an explicit
    authorization to use it. See the module docstring for the failure contract.
    """

    # Step 1: Validate the call (caller errors raise).
    document_type = _document_type(document_type)
    requested_mode = resolve_mode(mode, llm)

    # Step 2: Read the document (document errors become a FAILED result).
    try:
        text_result = extract_document_text(file_path)
    except (DocumentError, OCRError) as exc:
        return failed_result(document_type, requested_mode, exc.code)
    except FileNotFoundError:
        return failed_result(document_type, requested_mode, FILE_NOT_FOUND)
    except PermissionError:
        return failed_result(document_type, requested_mode, READ_ERROR)

    return process_extracted_text(text_result, document_type, mode=mode, llm=llm)


def process_extracted_text(
    text_result,
    document_type: DocumentType | str,
    mode: ExtractionMode | str | None = None,
    llm=None,
) -> ExtractionResult:
    """Steps 3-11 of process_document on text that was already read.

    ``text_result`` is an ai.text_extraction.TextExtractionResult. Used by the
    evaluation tools to attribute errors to OCR or to extraction on exactly
    the same text; the Backend should call process_document.
    """

    document_type = _document_type(document_type)
    requested_mode = resolve_mode(mode, llm)
    document_info = _document_info(text_result)
    text = text_result.text
    failed_pages = list(getattr(text_result, "failed_pages", []) or [])

    if not text.strip():
        code = failed_pages[0].error if failed_pages else NO_TEXT_FOUND
        return failed_result(document_type, requested_mode, code, document_info)

    # Step 3: Header extraction: rules (and Gemini when authorized), merged.
    if mode is None and llm is None:
        result = process_text(text, document_type)
    else:
        result = process_text(text, document_type, llm=llm, mode=mode)

    # Temporary compatibility for older mocked tests.
    if not isinstance(result, ExtractionResult):
        return result

    metadata = result.extraction
    run_mode = metadata.mode if metadata else ExtractionMode.RULES_ONLY
    gemini_ok = bool(metadata and metadata.gemini.ok)
    llm_items = getattr(result, "llm_items", []) or []

    # Step 4: Line items. Rules rows and Gemini rows are merged when both ran.
    line_result = (
        LineItemsResult() if run_mode == ExtractionMode.GEMINI_ONLY
        else extract_line_items_detailed(text)
    )
    rule_candidates = line_result.items

    if gemini_ok:
        merged_items = merge_items(
            rule_candidates, llm_items, text, gemini_ok=True
        )
    else:
        merged_items = _rules_only_items(rule_candidates)

    items = [entry.item for entry in merged_items.items]
    scores = dict(result.field_confidence)
    sources = dict(metadata.field_sources) if metadata else {}

    warnings = [
        warning
        for warning in result.warnings
        if warning not in _HEADER_ONLY_WARNINGS
    ]
    warnings.extend(
        f"OCR_PAGE_FAILED:{page.page_number}:{page.error}" for page in failed_pages
    )
    warnings.extend(line_result.warnings)
    warnings.extend(merged_items.warnings)

    # Step 5: Score, validate and flag each line item.
    for index, entry in enumerate(merged_items.items):
        _score_item(index, entry, scores, sources, warnings)

    # Step 6: Add warning if no items were recognized.
    if not items:
        warnings.append("LINE_ITEMS_NOT_FOUND")

    # Step 6b (contract v2): page layout, table reader for unread tables and
    # the layout candidate ranker (conservative; see ai.extraction_v2).
    header = result.header
    pending_names = set((getattr(result, "pending_conflicts", {}) or {}).keys())
    header, items, v2_state = extraction_v2.improve(
        text_result, header, items, scores, sources, warnings, document_type.value,
        pending_fields=pending_names, gemini_ok=gemini_ok,
    )

    # Step 7: Settle conflicts by validation evidence: first amount
    # consistency (money fields), then what the OCR engine itself read
    # confidently. Anything still undecided stays a visible FIELD_CONFLICT.
    pending = {
        name: tuple(options)
        for name, options in (getattr(result, "pending_conflicts", {}) or {}).items()
    }
    origins = dict(getattr(result, "conflict_origins", {}) or {})
    updates: dict[str, str] = {}

    def settle(field_name: str, value: str, reason: str) -> None:
        key = f"header.{field_name}"
        who = origins.get(field_name, {}).get(value, "RULES")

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

    money = {name: options for name, options in pending.items() if name in MONEY_FIELDS}

    for field_name, value in resolve_financial_conflicts(header, items, money).items():
        settle(field_name, value, "ARITHMETIC")

    used_ocr = bool(getattr(text_result, "used_ocr", False))
    ocr_index = getattr(text_result, "ocr_word_confidence", None) if used_ocr else None

    if pending and ocr_index:
        from ai.ocr_engine import field_ocr_confidence

        for field_name, options in list(pending.items()):
            value = _ocr_pick(
                options,
                lambda candidate: field_ocr_confidence(candidate, ocr_index),
                OCR_WORD_CONFIDENCE_THRESHOLD,
            )

            if value is not None:
                settle(field_name, value, "OCR_CONFIDENCE")

    if updates:
        header = header.model_copy(update=updates)

    # Step 8: Cross-check extracted amounts so wrong-but-consistent rows cannot pass.
    warnings.extend(_check_arithmetic(header, items))

    # Step 9: Confidence policy (heuristic, see ai.confidence).
    if used_ocr:
        _cap_ocr_sourced(text_result, result, scores, sources)

    eligible = {
        f"header.{name}" for name in MONEY_FIELDS
        if sources.get(f"header.{name}") not in _CONFLICT_SOURCES
    }
    confirm_amounts(
        scores,
        verified_amounts(
            subtotal=header.subtotal,
            tax=header.tax_amount,
            discount=header.discount_amount,
            total=header.total_amount,
            items=items,
        ),
        eligible,
    )
    apply_amount_caps(scores, warnings)

    if used_ocr:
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
            "document": document_info,
        }).model_dump()
        data["extraction"].update(
            extraction_v2.describe(text_result, header, items, scores, sources, warnings, v2_state)
        )

    return ExtractionResult.model_validate(data)


def _score_item(index: int, entry, scores: dict, sources: dict, warnings: list[str]) -> None:
    """Scores and warnings of one final row (see ai.confidence)."""

    item = entry.item
    number = index + 1
    sources[f"items.{index}"] = entry.source
    mismatch = (
        None not in (item.quantity, item.unit_price, item.line_total)
        and not row_is_consistent(item.quantity, item.unit_price, item.line_total)
    )

    for field_name in ITEM_FIELDS:
        score = entry.scores.get(field_name)

        if getattr(item, field_name) is None or score is None:
            continue   # a missing value gets no score

        scores[f"items.{index}.{field_name}"] = (
            min(score, CAP_CONTRADICTION) if mismatch else score
        )

    if mismatch:
        warnings.append(f"LINE_ITEM_CALCULATION_MISMATCH:{number}")

    missing = [name for name in ITEM_FIELDS if getattr(item, name) is None]

    if missing:
        warnings.append(f"LINE_ITEM_INCOMPLETE:{number}")
        warnings.extend(f"MISSING:items.{index}.{name}" for name in missing)

    rule = getattr(entry, "rule", None)

    if rule is None:
        return

    for name in getattr(rule, "unreadable", ()):
        if getattr(item, name) is None:
            warnings.append(f"LINE_ITEM_UNREADABLE_CELL:{number}:{name}")

    if getattr(rule, "wrapped", False) and item.description == rule.description:
        warnings.append(f"LINE_ITEM_WRAPPED_DESCRIPTION:{number}")

    if getattr(rule, "adjacent_unread", False) and item.description == rule.description:
        cap_scores(scores, [f"items.{index}.description"], CAP_UNREAD_NEIGHBOUR)
        warnings.append(f"LINE_ITEM_UNREAD_NEIGHBOUR:{number}")

    if (
        getattr(rule, "ambiguous", False)
        and missing
        and entry.source in (FieldSource.RULES_ONLY, FieldSource.CONFLICT_RULES_KEPT)
    ):
        warnings.append(f"LINE_ITEM_AMBIGUOUS_COLUMNS:{number}")


def _cap_ocr_sourced(text_result, result, scores: dict, sources: dict) -> None:
    """Values read from OCR text are capped at OCR_TEXT_CAP.

    Two readers agreeing on OCR text cannot catch an OCR misread, and a single
    reader certainly cannot. Amounts confirmed by arithmetic are raised again
    afterwards (ai.confidence.confirm_amounts). Rows whose numbers check out
    (quantity x unit price = line total) keep their score: the relation is
    evidence that the digits were read correctly.
    """

    whole_text_is_ocr = getattr(text_result, "text_source", "OCR") == "OCR"
    ocr_text = squash(getattr(text_result, "ocr_text", "") or "")
    evidence = getattr(result, "rule_evidence", {}) or {}
    keys: list[str] = []

    for key, source in sources.items():
        if key.startswith("header."):
            name = key[len("header."):]
            proof = evidence.get(name)
            from_ocr = (
                whole_text_is_ocr
                or proof is None                       # Gemini-only value: assume OCR
                or squash(proof) in ocr_text
            )

            if from_ocr:
                keys.append(key)

        elif key.startswith("items.") and source == FieldSource.BOTH_AGREE:
            keys.extend(f"{key}.{name}" for name in ITEM_FIELDS)

        elif key.startswith("items."):
            keys.append(f"{key}.description")

    cap_scores(scores, [key for key in keys if key in scores], OCR_TEXT_CAP)


def _flag_uncertain_ocr_words(text_result, header, items, scores, warnings) -> None:
    """Cap fields built from OCR words the engine itself was unsure about.

    Needs per-word OCR confidence (text_result.ocr_word_confidence). Without it
    nothing is inferred about OCR quality.

    * Any field whose weakest word is below OCR_WORD_CONFIDENCE_THRESHOLD:
      capped at CAP_OCR_UNCERTAIN, warned OCR_UNCERTAIN.
    * Free text (supplier, number, description) below OCR_WORD_CONFIDENT:
      capped at CAP_OCR_WEAK, warned OCR_WEAK. Free text is judged where it
      was read (the run of words in reading order), so a word read well
      elsewhere on the page cannot vouch for a misread here.
    """

    words = getattr(text_result, "ocr_word_confidence", None)

    if not words:
        return

    from ai.ocr_engine import field_ocr_confidence, sequence_ocr_confidence

    sequence = getattr(text_result, "ocr_words", None) or ()

    def check(key: str, value: str | None) -> None:
        if value is None or key not in scores:
            return

        free_text = key in FREE_TEXT_FIELDS or key.endswith(".description")
        confidence = sequence_ocr_confidence(value, sequence) if free_text and sequence else None

        if confidence is None:
            confidence = field_ocr_confidence(value, words)

        if confidence is None:
            return

        if confidence < OCR_WORD_CONFIDENCE_THRESHOLD:
            cap_scores(scores, [key], CAP_OCR_UNCERTAIN)
            warnings.append(f"OCR_UNCERTAIN:{key}")
        elif free_text and confidence < OCR_WORD_CONFIDENT:
            cap_scores(scores, [key], CAP_OCR_WEAK)
            warnings.append(f"OCR_WEAK:{key}")

    for name in Header.model_fields:
        check(f"header.{name}", getattr(header, name))

    for index, item in enumerate(items):
        for name in ITEM_FIELDS:
            check(f"items.{index}.{name}", getattr(item, name))
