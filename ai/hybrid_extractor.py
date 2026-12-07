"""Hybrid extraction: rules (regex) + Gemini on the same document text.

Modes (ExtractionMode):
  RULES_ONLY   rules only; Gemini is never contacted. THE DEFAULT.
  GEMINI_ONLY  Gemini only; rule results are not used to fill Gemini fields.
  HYBRID       BOTH sources always run, even when the rules found every field.
               Results are merged field by field (ai.hybrid_merge).

Privacy and authorization
-------------------------
Document text leaves the machine only with explicit authorization:

* the deployment opts in with DOCFLOW_ENABLE_LLM=1 (an operator decision that
  the provider is approved for the documents being processed), or
* the caller injects a model object through ``llm=`` (code-level opt-in, used
  by tests with mocks and by the evaluation CLI).

Without either, a request for GEMINI_ONLY or HYBRID does not build a Gemini
client and sends nothing: the result says so (warning LLM_NOT_AUTHORIZED,
``gemini.executed = false``, execution HYBRID_DEGRADED or NOT_EXECUTED).
Importing this module reads no configuration file and opens no connection.

Mode selection, strongest first:
  1. the explicit ``mode`` argument;
  2. an injected ``llm`` object implies HYBRID;
  3. without DOCFLOW_ENABLE_LLM=1: RULES_ONLY;
  4. DOCFLOW_EXTRACTION_MODE (rules_only | gemini_only | hybrid);
  5. HYBRID (Gemini enabled, no mode configured).

If Gemini fails in HYBRID mode the rules result is still returned, but the
execution status is HYBRID_DEGRADED and review is required: a rules-only
fallback is never reported as a completed two-source extraction.

No DB access in this module.
"""
from __future__ import annotations

import os
import time

from pydantic import Field, ValidationError

from ai.confidence import review_reasons, rule_field_score
from ai.hybrid_merge import merge_header
from ai.llm_extractor import (
    HeaderModel,
    LLMHeader,
    LLMItem,
    default_header_model,
    error_label,
)
from ai.rules_extractor import extract_rule_fields
from ai.schemas import (
    DocumentType,
    ExecutionStatus,
    ExtractionMetadata,
    ExtractionMode,
    ExtractionResult,
    Header,
    Outcome,
    SourceStatus,
)

MONEY_FIELDS = {"subtotal", "tax_amount", "discount_amount", "total_amount"}
CORE_FIELDS = {"number", "supplier_name", "date", "currency", "total_amount"}

# process_text extracts header fields only; process_document adds the rows.
HEADER_ONLY_WARNING = "TEXT_HEADER_ONLY"
NOT_AUTHORIZED = "NOT_AUTHORIZED"


class HybridHeaderResult(ExtractionResult):
    """process_text result plus what the pipeline needs to finish the merge.

    The extra fields are excluded from serialization, so the public JSON is
    exactly an ExtractionResult.
    """

    llm_items: list[LLMItem] = Field(default_factory=list, exclude=True)
    # field -> competing values, the kept value first.
    pending_conflicts: dict[str, tuple[str, ...]] = Field(default_factory=dict, exclude=True)
    # field -> {value: "RULES" | "GEMINI"}
    conflict_origins: dict[str, dict[str, str]] = Field(default_factory=dict, exclude=True)
    # field -> literal evidence of the rules value (where in the text it was read)
    rule_evidence: dict[str, str] = Field(default_factory=dict, exclude=True)


def gemini_authorized() -> bool:
    """Whether the deployment opted in to sending document text to Gemini."""

    return os.getenv("DOCFLOW_ENABLE_LLM", "0").strip() == "1"


def resolve_mode(
    mode: ExtractionMode | str | None = None,
    llm: HeaderModel | None = None,
) -> ExtractionMode:
    """Decide which sources to run. See the module docstring for the order.

    Raises ValueError for an unknown mode name (a caller error).
    """

    if mode is not None:
        return ExtractionMode(str(getattr(mode, "value", mode)).upper().replace("-", "_"))

    if llm is not None:
        return ExtractionMode.HYBRID

    if not gemini_authorized():
        return ExtractionMode.RULES_ONLY

    configured = os.getenv("DOCFLOW_EXTRACTION_MODE", "").strip()

    if configured:
        return ExtractionMode(configured.upper().replace("-", "_"))

    return ExtractionMode.HYBRID


def _execution(mode: ExtractionMode, rules: SourceStatus, gemini: SourceStatus) -> ExecutionStatus:
    if mode == ExtractionMode.RULES_ONLY:
        return ExecutionStatus.RULES_ONLY

    if mode == ExtractionMode.GEMINI_ONLY:
        return ExecutionStatus.GEMINI_ONLY if gemini.executed else ExecutionStatus.NOT_EXECUTED

    both = rules.ok and gemini.ok

    return ExecutionStatus.HYBRID_COMPLETED if both else ExecutionStatus.HYBRID_DEGRADED


def _call_gemini(llm, text: str, document_type: DocumentType, warnings: list[str]):
    """One Gemini call per document. Never raises; failures become status."""

    status = SourceStatus(executed=True, model=getattr(llm, "model", None) or None)
    started = time.perf_counter()
    proposal = None

    try:
        call = getattr(llm, "extract_document", None) or llm.extract_header
        proposal = call(text, document_type)

        if not isinstance(proposal, LLMHeader):
            raise TypeError("model returned an unexpected result type")

        status.ok = True
    except Exception as exc:  # external model failures must not crash the pipeline
        warnings.append(f"LLM_FALLBACK:{type(exc).__name__}")
        status.error = error_label(exc)
        proposal = None

    info = getattr(llm, "last_call", None)
    status.latency_ms = getattr(info, "latency_ms", None) or int(
        (time.perf_counter() - started) * 1000
    )

    if info is not None:
        status.attempts = info.attempts
        status.cached = info.cached
        status.input_tokens = info.input_tokens
        status.output_tokens = info.output_tokens
        status.thought_tokens = info.thought_tokens
        status.model = info.model or status.model

    if proposal is not None:
        status.header_fields = sum(
            getattr(proposal, name).value is not None for name in Header.model_fields
        )
        status.items = len(getattr(proposal, "items", []) or [])

    return proposal, status


def process_text(
    text: str,
    document_type: str | DocumentType,
    llm: HeaderModel | None = None,
    mode: ExtractionMode | str | None = None,
) -> ExtractionResult:
    """Header extraction with the selected sources; line items are added by the pipeline."""

    doc_type = DocumentType(document_type)
    resolved = resolve_mode(mode, llm)
    warnings: list[str] = []

    # --- Branch 1: regex + rules -------------------------------------
    rule_fields = {}
    rules_status = SourceStatus()

    if resolved != ExtractionMode.GEMINI_ONLY:
        started = time.perf_counter()
        rule_fields = extract_rule_fields(text, doc_type)
        rules_status = SourceStatus(
            executed=True,
            ok=True,
            latency_ms=int((time.perf_counter() - started) * 1000),
            header_fields=len(rule_fields),
        )

    rules = {name: (field.value, field.evidence) for name, field in rule_fields.items()}
    rule_scores = {name: rule_field_score(field) for name, field in rule_fields.items()}

    # --- Branch 2: Gemini (only when authorized) -----------------------
    proposal = None
    gemini_status = SourceStatus()

    if resolved != ExtractionMode.RULES_ONLY:
        if llm is None and not gemini_authorized():
            # Never send document text without explicit authorization.
            warnings.append("LLM_NOT_AUTHORIZED")
            gemini_status = SourceStatus(executed=False, ok=False, error=NOT_AUTHORIZED)
        elif llm is None:
            try:
                llm = default_header_model()
            except (ValueError, RuntimeError) as exc:
                warnings.append(f"LLM_FALLBACK:{type(exc).__name__}")
                gemini_status = SourceStatus(
                    executed=True, ok=False, error=error_label(exc)
                )

        if llm is not None:
            if text.strip():
                proposal, gemini_status = _call_gemini(llm, text, doc_type, warnings)
            else:
                gemini_status = SourceStatus(executed=False, ok=False, error="EMPTY_INPUT")

    # --- Merge, validate -----------------------------------------------
    merged = merge_header(
        rules, proposal, text, doc_type,
        gemini_ok=gemini_status.ok,
        rule_fields=rule_fields,
        rule_scores=rule_scores,
    )
    warnings.extend(merged.warnings)
    chosen = merged.values
    scores = merged.scores

    try:
        header = Header.model_validate(chosen)
    except ValidationError as exc:
        # Defensive fallback; a bad field must not crash extraction.
        warnings.append("HEADER_VALIDATION_FAILED")
        bad_fields = {str(err['loc'][0]) for err in exc.errors() if err['loc']}
        header = Header.model_validate({k: v for k, v in chosen.items() if k not in bad_fields})
        for field in bad_fields:
            scores.pop(f"header.{field}", None)
    available = sum(getattr(header, k) is not None for k in CORE_FIELDS)
    if available == 0:
        outcome = Outcome.FAILED
    else:
        # A text-only header is not yet a complete document/line-item extraction.
        outcome = Outcome.PARTIAL
        for field in sorted(CORE_FIELDS):
            if getattr(header, field) is None:
                warnings.append(f"MISSING:header.{field}")
    if outcome == Outcome.PARTIAL:
        warnings.append(HEADER_ONLY_WARNING)

    execution = _execution(resolved, rules_status, gemini_status)
    reasons = review_reasons(
        outcome=outcome, warnings=warnings, scores=scores, execution=execution,
    )

    return HybridHeaderResult(
        document_type=doc_type,
        header=header,
        items=[],
        field_confidence=scores,
        ocr_text=text,
        outcome=outcome,
        warnings=warnings,
        extraction=ExtractionMetadata(
            mode=resolved,
            execution=execution,
            rules=rules_status,
            gemini=gemini_status,
            field_sources=merged.sources,
            review_required=bool(reasons),
            review_reasons=reasons,
        ),
        llm_items=list(getattr(proposal, "items", []) or []),
        pending_conflicts=merged.conflicts,
        conflict_origins=merged.conflict_origins,
        rule_evidence={name: evidence for name, (_, evidence) in rules.items()},
    )
