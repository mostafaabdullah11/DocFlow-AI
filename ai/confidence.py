"""Heuristic confidence policy and review flags.

IMPORTANT: every score here is a heuristic RANKING signal. None is a
calibrated probability, and none has been validated against real-world error
rates. Higher means "more independent evidence agrees", nothing more.

Rules of the policy
-------------------
* Two sources agreeing is the strongest signal (0.90) - but both read the same
  text. When that text came from OCR, agreement cannot catch an OCR misread, so
  it is capped (OCR_AGREEMENT_CAP).
* A field involved in an amount that does not add up is capped at 0.40: the
  arithmetic shows something is wrong, not which value.
* A value built from OCR words the engine itself was unsure about is capped at
  0.40 and warned (OCR_UNCERTAIN). Without OCR word confidence nothing is
  inferred about OCR quality.
* Review is required on any unresolved conflict, contradictory amounts, missing
  essentials, low scores, OCR uncertainty, or a degraded Hybrid run.
"""
from __future__ import annotations

from ai.schemas import ExecutionStatus, Outcome

# Agreement between two readers of the same OCR text is not independent proof.
OCR_AGREEMENT_CAP = 0.80
CAP_CONTRADICTION = 0.40
CAP_OCR_UNCERTAIN = 0.40
LOW_CONFIDENCE = 0.50

# Tesseract word confidence (0-100) below which a word is treated as uncertain.
OCR_WORD_CONFIDENCE_THRESHOLD = 70.0

AMOUNT_WARNINGS = frozenset({
    "ITEMS_SUBTOTAL_MISMATCH",
    "ITEMS_TOTAL_MISMATCH",
    "HEADER_TOTAL_MISMATCH",
})

# Which scores an amount contradiction puts in doubt.
_MISMATCH_FIELDS = {
    "HEADER_TOTAL_MISMATCH": (
        "header.subtotal", "header.tax_amount",
        "header.discount_amount", "header.total_amount",
    ),
    "ITEMS_SUBTOTAL_MISMATCH": ("header.subtotal", "items.*.line_total"),
    "ITEMS_TOTAL_MISMATCH": ("header.total_amount", "items.*.line_total"),
}


def _matching_keys(scores: dict[str, float], pattern: str) -> list[str]:
    if pattern.startswith("items.*."):
        suffix = pattern[len("items.*"):]

        return [k for k in scores if k.startswith("items.") and k.endswith(suffix)]

    return [pattern] if pattern in scores else []


def cap_scores(scores: dict[str, float], keys: list[str], cap: float) -> None:
    for key in keys:
        scores[key] = min(scores[key], cap)


def apply_amount_caps(scores: dict[str, float], warnings: list[str]) -> None:
    """Cap the scores of fields involved in contradicting amounts."""

    for warning, patterns in _MISMATCH_FIELDS.items():
        if warning in warnings:
            for pattern in patterns:
                cap_scores(scores, _matching_keys(scores, pattern), CAP_CONTRADICTION)


def cap_ocr_agreement(scores: dict[str, float], agreed_keys: list[str]) -> None:
    """Agreement on OCR text is weaker evidence than on an embedded text layer."""

    cap_scores(scores, agreed_keys, OCR_AGREEMENT_CAP)


def review_reasons(
    *,
    outcome: Outcome,
    warnings: list[str],
    scores: dict[str, float],
    execution: ExecutionStatus | None = None,
) -> list[str]:
    """Why a human should look at this result (empty list = no flag raised)."""

    reasons: list[str] = []

    def add(reason: str) -> None:
        if reason not in reasons:
            reasons.append(reason)

    if execution == ExecutionStatus.HYBRID_DEGRADED:
        add("GEMINI_UNAVAILABLE")

    for warning in warnings:
        if warning.startswith("FIELD_CONFLICT:"):
            add("UNRESOLVED_CONFLICT")
        elif warning in AMOUNT_WARNINGS or warning.startswith("LINE_ITEM_CALCULATION_MISMATCH:"):
            add("AMOUNT_MISMATCH")
        elif warning.startswith("MISSING:header."):
            add("MISSING_CORE_FIELD")
        elif warning == "LINE_ITEMS_NOT_FOUND":
            add("NO_LINE_ITEMS")
        elif warning == "DOCUMENT_TYPE_MISMATCH":
            add("DOCUMENT_TYPE_MISMATCH")
        elif warning == "HEADER_VALIDATION_FAILED":
            add("HEADER_VALIDATION_FAILED")
        elif warning.startswith("OCR_UNCERTAIN:") or warning == "OCR_LOW_CONFIDENCE":
            add("OCR_UNCERTAIN")

    if any(score < LOW_CONFIDENCE for score in scores.values()):
        add("LOW_CONFIDENCE")

    if outcome == Outcome.FAILED:
        add("NO_USABLE_DATA")

    return reasons
