"""Heuristic confidence policy and review flags.

IMPORTANT: every score here is a heuristic RANKING signal; a score is not a
calibrated probability, and none has been validated against real-world error
rates. Higher means "more independent evidence supports this value", nothing
more. docs/ai/extraction-contract.md explains every number.

Evidence that raises a score
----------------------------
* two independent readers (rules and Gemini) agree on the value;
* a field-specific label ('Invoice Date', 'Grand Total') rather than a generic
  one ('Date', 'Total') or none at all;
* a money value that is confirmed by an amount relation (rows add up to the
  subtotal, subtotal - discount + tax = total): an OCR or parsing error would
  break the relation;
* a line item whose quantity x unit price equals its line total.

Evidence that lowers or caps a score
------------------------------------
* the value was read by OCR rather than from a PDF text layer (capped at
  0.80 unless an amount relation confirms it);
* the OCR engine itself was unsure about the words (capped at 0.40, warned);
  for free text (supplier, number, description), middling engine confidence
  (70-85 at the place the value was read) caps it at 0.70, warned;
* a table line next to a row could not be read (its description may be
  incomplete: capped at 0.70, warned);
* other candidates with a different value exist (0.60 when a validation
  settled it, 0.40 when nothing did);
* an amount relation fails (fields involved capped at 0.40);
* a row value whose column had to be inferred (0.60) or is ambiguous (0.50).

A value that was not found gets NO score: absence is reported with a
MISSING:<field> warning, never with a number.

Review
------
``review_reasons`` lists why a human should look at a result: unresolved
conflicts, contradictory amounts, missing essentials, incomplete rows, low
scores (below LOW_CONFIDENCE), OCR uncertainty, unreadable or partly
unreadable documents, or a degraded Hybrid run.
"""
from __future__ import annotations

from ai.schemas import ExecutionStatus, Outcome

# ----------------------------------------------------------------------
# Scores of the hybrid merge (rules + Gemini)
# ----------------------------------------------------------------------

CONF_AGREE = 0.90               # two sources read the same value
CONF_RULES_ALONE = 0.75         # legacy default when no rules evidence score is known
CONF_RULES_UNCONFIRMED = 0.70   # rules value that Gemini ran but did not return
CONF_GEMINI_ONLY = 0.65         # Gemini value that rules did not find (grounded)
CONF_RESOLVED = 0.60            # candidates differed; a validation settled it
CONF_CONFLICT = 0.40            # candidates differ and nothing settled it

# ----------------------------------------------------------------------
# Rules evidence scores (used when the rules value stands alone)
# ----------------------------------------------------------------------

RULES_STRONG_LABEL = 0.85       # field-specific label, valid normalized format
RULES_WEAK_LABEL = 0.70         # generic label ('Date:', 'Total:', 'From:')
RULES_NO_LABEL = 0.55           # no label at all (bare currency code in the text)

ARITHMETIC_FLOOR = 0.80         # a confirmed amount is at least this ...
ARITHMETIC_BONUS = 0.05         # ... plus this ...
MAX_SINGLE_SOURCE = 0.90        # ... but one source never exceeds two agreeing ones

ITEM_DESCRIPTION = 0.80         # description cell of a recognized table row
ITEM_DESCRIPTION_WRAPPED = 0.70 # description joined from several text lines
ITEM_NUMBERS_CONSISTENT = 0.85  # quantity x unit price = line total
ITEM_NUMBERS_INFERRED = 0.60    # row incomplete: column of a value was inferred
ITEM_NUMBERS_AMBIGUOUS = 0.50   # row incomplete: column assignment not unique

# ----------------------------------------------------------------------
# Caps and thresholds
# ----------------------------------------------------------------------

# Agreement between two readers of the same OCR text is not independent proof.
OCR_AGREEMENT_CAP = 0.80
OCR_TEXT_CAP = 0.80
CAP_CONTRADICTION = 0.40
CAP_OCR_UNCERTAIN = 0.40
CAP_OCR_WEAK = 0.70             # free text read with middling OCR confidence
CAP_UNREAD_NEIGHBOUR = 0.70     # description next to a table line that was not read
LOW_CONFIDENCE = 0.50

# Tesseract word confidence (0-100) below which a word is treated as uncertain.
OCR_WORD_CONFIDENCE_THRESHOLD = 70.0
# Free text (supplier, number, description) has no arithmetic or format check,
# so the engine's own confidence is its only evidence. Measured on the stress
# set (docs/ai/evaluation.md, "Confidence"): values whose weakest word, at the
# place it was read, scored 70-85 were right 81% of the time (13/16); 85 and
# above, 98% (474/483). Below this a free-text value is capped at CAP_OCR_WEAK.
OCR_WORD_CONFIDENT = 85.0

# Fields whose value is free text: nothing but OCR vouches for it.
FREE_TEXT_FIELDS = ("header.supplier_name", "header.number")

ITEM_FIELDS = ("description", "quantity", "unit_price", "line_total")
_NUMERIC_ITEM_FIELDS = ("quantity", "unit_price", "line_total")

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


# ----------------------------------------------------------------------
# Evidence scores
# ----------------------------------------------------------------------

def rule_field_score(field) -> float:
    """Score of a header value found by the rules alone (an ai.rules_extractor.RuleField)."""

    from ai.rules_extractor import FALLBACK, LABEL, STRONG, UNRESOLVED

    if field.resolution == UNRESOLVED:
        return CONF_CONFLICT

    if field.resolution == LABEL:
        return CONF_RESOLVED

    if field.strength == STRONG:
        return RULES_STRONG_LABEL

    if field.strength == FALLBACK:
        return RULES_NO_LABEL

    return RULES_WEAK_LABEL


def rule_item_scores(candidate) -> dict[str, float]:
    """Scores of one rules-extracted row (an ai.line_items_extractor.LineItemCandidate).

    Only fields that hold a value get a score.
    """

    scores: dict[str, float] = {}

    if candidate.description is not None:
        scores["description"] = (
            ITEM_DESCRIPTION_WRAPPED if getattr(candidate, "wrapped", False)
            else ITEM_DESCRIPTION
        )

    present = [
        name for name in _NUMERIC_ITEM_FIELDS
        if getattr(candidate, name) is not None
    ]

    if len(present) == len(_NUMERIC_ITEM_FIELDS):
        number_score = (
            ITEM_NUMBERS_CONSISTENT if candidate.calculation_matches
            else CAP_CONTRADICTION
        )
    elif getattr(candidate, "ambiguous", False):
        number_score = ITEM_NUMBERS_AMBIGUOUS
    else:
        number_score = ITEM_NUMBERS_INFERRED

    for name in present:
        scores[name] = number_score

    return scores


def confirm_amounts(
    scores: dict[str, float],
    verified_fields: set[str],
    eligible_keys: set[str],
) -> None:
    """Raise money fields that an amount relation confirms (see ai.arithmetic).

    Only ``eligible_keys`` are touched: values in a (resolved or unresolved)
    conflict keep their conflict score.
    """

    for name in verified_fields:
        key = f"header.{name}"

        if key in scores and key in eligible_keys:
            scores[key] = round(min(
                MAX_SINGLE_SOURCE,
                max(scores[key], ARITHMETIC_FLOOR) + ARITHMETIC_BONUS,
            ), 2)


# ----------------------------------------------------------------------
# Caps
# ----------------------------------------------------------------------

def _matching_keys(scores: dict[str, float], pattern: str) -> list[str]:
    if pattern.startswith("items.*."):
        suffix = pattern[len("items.*"):]

        return [k for k in scores if k.startswith("items.") and k.endswith(suffix)]

    return [pattern] if pattern in scores else []


def cap_scores(scores: dict[str, float], keys: list[str], cap: float) -> None:
    for key in keys:
        if key in scores:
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


# ----------------------------------------------------------------------
# Review
# ----------------------------------------------------------------------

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
        if warning.startswith("UNREADABLE_DOCUMENT:"):
            add("UNREADABLE_DOCUMENT")
        elif warning.startswith(("OCR_PAGE_FAILED:", "OCR_LANGUAGE_MISSING:")):
            add("INCOMPLETE_TEXT")
        elif warning.startswith("FIELD_CONFLICT:"):
            add("UNRESOLVED_CONFLICT")
        elif warning in AMOUNT_WARNINGS or warning.startswith("LINE_ITEM_CALCULATION_MISMATCH:"):
            add("AMOUNT_MISMATCH")
        elif warning.startswith("MISSING:header."):
            add("MISSING_CORE_FIELD")
        elif warning.startswith((
            "LINE_ITEM_INCOMPLETE:", "LINE_ITEM_UNREADABLE_CELL:",
            "LINE_ITEM_AMBIGUOUS_COLUMNS:", "LINE_ITEM_UNREAD_NEIGHBOUR:",
        )):
            add("INCOMPLETE_LINE_ITEM")
        elif warning.startswith("LINE_ITEM_SKIPPED:"):
            add("LINE_ITEM_SKIPPED")
        elif warning == "LINE_ITEMS_NOT_FOUND":
            add("NO_LINE_ITEMS")
        elif warning == "DOCUMENT_TYPE_MISMATCH":
            add("DOCUMENT_TYPE_MISMATCH")
        elif warning == "HEADER_VALIDATION_FAILED":
            add("HEADER_VALIDATION_FAILED")
        elif warning.startswith(("OCR_UNCERTAIN:", "OCR_WEAK:")) or warning == "OCR_LOW_CONFIDENCE":
            add("OCR_UNCERTAIN")

    if any(score < LOW_CONFIDENCE for score in scores.values()):
        add("LOW_CONFIDENCE")

    if outcome == Outcome.FAILED:
        add("NO_USABLE_DATA")

    return reasons
