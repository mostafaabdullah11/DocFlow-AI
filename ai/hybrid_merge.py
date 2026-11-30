"""Field-by-field merge of rules (regex) and Gemini results. No I/O.

Decision rules (see docs/ai/extraction-contract.md):

 A. both agree                    -> value kept, BOTH_AGREE
 B. rules only                    -> rules value kept, RULES_ONLY (not confirmed)
 C. Gemini only                   -> accepted only if grounded in the source
                                     text and not taken from a distractor label,
                                     GEMINI_ONLY
 D. both differ                   -> never silently preferring Gemini:
                                     1. a value whose evidence carries a
                                        disqualifying label loses;
                                     2. money fields are settled later by
                                        financial consistency (pipeline);
                                     3. rows are settled by quantity x price;
                                     4. otherwise the rules value is kept and
                                        FIELD_CONFLICT requires review.
 E. both missing                  -> MISSING
 F. the rules found several different values for one field (ai.rules_extractor
    UNRESOLVED): a grounded Gemini value equal to one of them settles it;
    otherwise every candidate stays open for the arithmetic check and, if
    nothing settles it, FIELD_CONFLICT requires review.

Confidence numbers are HEURISTIC ranking scores, not calibrated probabilities
(see ai.confidence for the policy).
"""
from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Callable, Iterable

from ai.arithmetic import amount_mismatches, row_is_consistent
from ai.confidence import (  # re-exported: the merge's score vocabulary
    CONF_AGREE,
    CONF_CONFLICT,
    CONF_GEMINI_ONLY,
    CONF_RESOLVED,
    CONF_RULES_ALONE,
    CONF_RULES_UNCONFIRMED,
    rule_item_scores,
)
from ai.line_items_extractor import clean_description
from ai.llm_extractor import LLMItem
from ai.rules_extractor import LABEL, canonical_date, canonical_money
from ai.schemas import DocumentType, FieldSource, Header, LineItem

__all__ = [
    "CONF_AGREE", "CONF_CONFLICT", "CONF_GEMINI_ONLY", "CONF_RESOLVED",
    "CONF_RULES_ALONE", "CONF_RULES_UNCONFIRMED", "MONEY_FIELDS",
    "HeaderMerge", "ItemsMerge", "MergedItem", "merge_header", "merge_items",
    "resolve_by_ocr_confidence", "resolve_financial_conflicts",
]

MONEY_FIELDS = frozenset({"subtotal", "tax_amount", "discount_amount", "total_amount"})

RULES = "RULES"
GEMINI = "GEMINI"


# ----------------------------------------------------------------------
# Normalization and grounding
# ----------------------------------------------------------------------

def squash(text: str) -> str:
    """Case-insensitive, whitespace-collapsed form used for evidence checks."""

    return " ".join(text.casefold().split())


# A space can be a thousands separator ('1 234,50') or just a column gap
# ('3 100.00' is quantity 3 and price 100.00). Both readings are tried.
_AMOUNT_TOKEN = re.compile(
    r"(?<![\w.,])(?:\d{1,3}(?:[ ,. ]\d{3})+|\d+)(?:[.,]\d{1,2})?(?![\w])"
)
_AMOUNT_TOKEN_NO_SPACE = re.compile(
    r"(?<![\w.,])(?:\d{1,3}(?:[,. ]\d{3})+|\d+)(?:[.,]\d{1,2})?(?![\w])"
)


def amount_values(text: str) -> set[str]:
    """Every canonical amount that can be read from `text`."""

    return {
        canonical
        for pattern in (_AMOUNT_TOKEN, _AMOUNT_TOKEN_NO_SPACE)
        for token in pattern.findall(text)
        if (canonical := canonical_money(token)) is not None
    }
_DATE_TOKEN = re.compile(
    r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
    r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"
    r"|\d{1,2}[ \t]+[A-Za-z]{3,9},?[ \t]+\d{4}"
    r"|[A-Za-z]{3,9}[ \t]+\d{1,2},?[ \t]+\d{4}"
)
_QUANTITY_TOKEN = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)?(?![\w])")


def normalize_value(field_name: str, value: str) -> str | None:
    """Canonical form of a value proposed by Gemini, or None if unusable."""

    value = value.strip()

    if not value:
        return None

    if field_name in MONEY_FIELDS:
        return canonical_money(value)

    if field_name == "date":
        return canonical_date(value)

    if field_name == "currency":
        code = value.upper()

        return code if len(code) == 3 and code.isascii() and code.isalpha() else None

    return value


def is_grounded(field_name: str, value: str, evidence: str | None, text: str) -> bool:
    """The evidence is verbatim in the text and supports the value.

    A source-evidence check, not a proof that the value is correct.
    """

    if not evidence or squash(evidence) not in squash(text):
        return False

    if field_name in MONEY_FIELDS:
        return value in amount_values(evidence)

    if field_name == "date":
        return any(
            canonical_date(token) == value
            for token in _DATE_TOKEN.findall(evidence)
        )

    return squash(value) in squash(evidence)


# A label that makes a value the wrong kind of field, e.g. a due date offered
# as the invoice date. Checked against the evidence span only; evidence that
# is just the bare value carries no label and is never disqualified.
_COMMON_ID_WORDS = (
    r"customer|cust\.?|shipping|shipment|tracking|account|acct|vat|tax\s+id|"
    r"quote|contract|delivery"
)
_WRONG_LABELS: dict[str, re.Pattern[str]] = {
    "date": re.compile(
        r"\b(?:due|delivery|deliver|ship(?:ping|ment)?|expir\w*|payment|valid(?:ity)?)\b",
        re.IGNORECASE,
    ),
    "supplier_name": re.compile(
        r"\b(?:bill(?:ed)?\s+to|ship\s+to|sold\s+to|deliver(?:y)?\s+to|"
        r"customer|buyer|client|consignee)\b",
        re.IGNORECASE,
    ),
    "total_amount": re.compile(
        r"\b(?:sub[\s-]*total|total\s+(?:quantity|qty|items?|weight|pages))\b",
        re.IGNORECASE,
    ),
    "subtotal": re.compile(
        r"\b(?:grand\s+total|total\s+(?:amount|due)|amount\s+due|balance\s+due)\b",
        re.IGNORECASE,
    ),
    "tax_amount": re.compile(
        r"\b(?:tax\s+id|vat\s+(?:no|number|id|reg\w*)|tax\s+registration)\b",
        re.IGNORECASE,
    ),
}
_WRONG_NUMBER_LABELS = {
    DocumentType.INVOICE: re.compile(
        rf"\b(?:{_COMMON_ID_WORDS}|purchase\s+order|p\.?o\.?|order)\b", re.IGNORECASE
    ),
    DocumentType.PO: re.compile(
        rf"\b(?:{_COMMON_ID_WORDS}|invoice)\b", re.IGNORECASE
    ),
}


def has_wrong_label(
    field_name: str,
    evidence: str | None,
    document_type: DocumentType,
    value: str | None = None,
) -> bool:
    """Whether the label in front of a value marks it as the wrong field.

    The value itself is removed first, so 'INV-ORDER-77' or a supplier called
    'Customer Care Supplies' is never disqualified by its own text.
    """

    if not evidence:
        return False

    if value:
        evidence = re.sub(re.escape(value), " ", evidence, flags=re.IGNORECASE)

    if field_name == "number":
        pattern = _WRONG_NUMBER_LABELS[document_type]
    else:
        pattern = _WRONG_LABELS.get(field_name)

    return bool(pattern and pattern.search(evidence))


# ----------------------------------------------------------------------
# Header merge
# ----------------------------------------------------------------------

@dataclass
class HeaderMerge:
    values: dict[str, str] = field(default_factory=dict)
    scores: dict[str, float] = field(default_factory=dict)
    sources: dict[str, FieldSource] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    # Unresolved conflicts, settled later by validation: field -> candidate
    # values, the kept (provisional) value first. For a rules-vs-Gemini
    # conflict this is (rules value, Gemini value).
    conflicts: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # field -> {candidate value: "RULES" | "GEMINI"}
    conflict_origins: dict[str, dict[str, str]] = field(default_factory=dict)
    gemini_values: dict[str, str] = field(default_factory=dict)


def merge_header(
    rules: dict[str, tuple[str, str]],
    proposal,
    text: str,
    document_type: DocumentType,
    *,
    gemini_ok: bool,
    rule_fields: dict | None = None,
    rule_scores: dict[str, float] | None = None,
) -> HeaderMerge:
    """Merge rule candidates with an (untrusted) Gemini header proposal.

    `rules` maps field -> (value, evidence); pass {} when rules did not run.
    `proposal` is an LLMHeader/LLMDocument, or None when Gemini did not run.
    `rule_fields` (ai.rules_extractor.RuleField per field) exposes candidate
    conflicts inside the rules; `rule_scores` holds the rules evidence score
    of each field (ai.confidence.rule_field_score). Both are optional for
    callers that only have (value, evidence) pairs.
    """

    merged = HeaderMerge()
    rule_fields = rule_fields or {}
    rule_scores = rule_scores or {}

    for name in Header.model_fields:
        key = f"header.{name}"
        rule = rules.get(name)
        decision = rule_fields.get(name)
        options = decision.options if decision is not None and decision.conflicting else ()
        rule_score = rule_scores.get(name, CONF_RULES_ALONE)
        gemini = None

        candidate = getattr(proposal, name, None) if proposal is not None else None

        if candidate is not None and candidate.value is not None:
            normalized = normalize_value(name, candidate.value)

            if normalized is None or not is_grounded(
                name, normalized, candidate.evidence, text
            ):
                merged.warnings.append(f"LLM_UNGROUNDED:{key}")
            elif has_wrong_label(name, candidate.evidence, document_type, candidate.value):
                merged.warnings.append(f"LLM_WRONG_LABEL:{key}")
            else:
                gemini = (normalized, candidate.evidence)
                merged.gemini_values[name] = normalized

        if rule and options:
            # The rules themselves found different values (rule F).
            if gemini and gemini[0] in options:
                merged.values[name] = gemini[0]
                merged.scores[key] = CONF_RESOLVED
                merged.sources[key] = FieldSource.CONFLICT_RESOLVED_GEMINI
                merged.warnings.append(
                    f"FIELD_CONFLICT_RESOLVED:{key}:GEMINI:CANDIDATE_MATCH"
                )
            else:
                extra = (gemini[0],) if gemini and gemini[0] not in options else ()
                merged.values[name] = rule[0]
                merged.scores[key] = CONF_CONFLICT
                merged.sources[key] = FieldSource.CONFLICT_RULES_KEPT
                merged.warnings.append(f"FIELD_CONFLICT:{key}")
                merged.conflicts[name] = tuple(options) + extra
                merged.conflict_origins[name] = {
                    **{value: RULES for value in options},
                    **{value: GEMINI for value in extra},
                }
        elif rule and gemini:
            if rule[0] == gemini[0]:
                merged.values[name] = rule[0]
                merged.scores[key] = CONF_AGREE
                merged.sources[key] = FieldSource.BOTH_AGREE
            elif has_wrong_label(name, rule[1], document_type, rule[0]):
                merged.values[name] = gemini[0]
                merged.scores[key] = CONF_RESOLVED
                merged.sources[key] = FieldSource.CONFLICT_RESOLVED_GEMINI
                merged.warnings.append(
                    f"FIELD_CONFLICT_RESOLVED:{key}:GEMINI:WRONG_LABEL"
                )
            else:
                # Keep the anchored rule value for review; never silently replace.
                merged.values[name] = rule[0]
                merged.scores[key] = CONF_CONFLICT
                merged.sources[key] = FieldSource.CONFLICT_RULES_KEPT
                merged.warnings.append(f"FIELD_CONFLICT:{key}")
                merged.conflicts[name] = (rule[0], gemini[0])
                merged.conflict_origins[name] = {rule[0]: RULES, gemini[0]: GEMINI}
        elif rule:
            merged.values[name] = rule[0]
            merged.scores[key] = (
                min(rule_score, CONF_RULES_UNCONFIRMED) if gemini_ok else rule_score
            )
            merged.sources[key] = (
                FieldSource.CONFLICT_RESOLVED_RULES
                if decision is not None and decision.resolution == LABEL
                else FieldSource.RULES_ONLY
            )
        elif gemini:
            merged.values[name] = gemini[0]
            merged.scores[key] = CONF_GEMINI_ONLY
            merged.sources[key] = FieldSource.GEMINI_ONLY
        else:
            merged.sources[key] = FieldSource.MISSING

        if (
            decision is not None
            and decision.resolution == LABEL
            and merged.values.get(name) == decision.value
        ):
            # Candidates differed; the most specific label settled it.
            merged.warnings.append(f"FIELD_CONFLICT_RESOLVED:{key}:RULES:LABEL_SPECIFICITY")

    declared = getattr(proposal, "document_type", None)

    if declared and declared.strip().upper() in {"INVOICE", "PO"}:
        if declared.strip().upper() != document_type.value:
            merged.warnings.append("DOCUMENT_TYPE_MISMATCH")

    return merged


def resolve_by_ocr_confidence(
    rules_value: str,
    gemini_value: str,
    confidence_of: Callable[[str], float | None],
    threshold: float,
) -> str | None:
    """Pick the candidate the OCR engine itself read confidently.

    Returns "RULES", "GEMINI" or None. A choice is made only when BOTH values
    can be located in the OCR output and exactly one of them is entirely made of
    words at or above `threshold`. Equal footing, or a value that cannot be
    located, settles nothing: no value is preferred on trust.
    """

    rules_conf = confidence_of(rules_value)
    gemini_conf = confidence_of(gemini_value)

    if rules_conf is None or gemini_conf is None:
        return None

    rules_sure, gemini_sure = rules_conf >= threshold, gemini_conf >= threshold

    if rules_sure == gemini_sure:
        return None

    return "RULES" if rules_sure else "GEMINI"


def resolve_financial_conflicts(
    header: Header,
    items: list[LineItem],
    conflicts: dict[str, tuple[str, ...]],
) -> dict[str, str]:
    """Settle unresolved money conflicts by amount consistency.

    `conflicts` maps a money field to its competing values (two or more).
    Tries every combination of the competing values and keeps the one with the
    fewest amount mismatches, but only if it is the unique best AND clean.
    Returns {field: chosen_value} for the fields that were settled. If the
    amounts cannot decide (nothing to compare against, or a tie) it returns {}.
    """

    names = sorted(conflicts)

    if not names:
        return {}

    # Combinations grow multiplicatively; a document with this many competing
    # amounts is left for review rather than searched exhaustively.
    if sum(len(conflicts[name]) for name in names) > 16:
        return {}

    def mismatches(choice: dict[str, str]) -> int:
        values = {
            "subtotal": header.subtotal,
            "tax_amount": header.tax_amount,
            "discount_amount": header.discount_amount,
            "total_amount": header.total_amount,
            **choice,
        }

        return len(amount_mismatches(
            subtotal=values["subtotal"],
            tax=values["tax_amount"],
            discount=values["discount_amount"],
            total=values["total_amount"],
            items=items,
        ))

    scored: list[tuple[int, dict[str, str]]] = []

    for values in itertools.product(*(tuple(dict.fromkeys(conflicts[name])) for name in names)):
        choice = dict(zip(names, values))
        scored.append((mismatches(choice), choice))

    best = min(count for count, _ in scored)
    winners = [choice for count, choice in scored if count == best]

    if best != 0 or len(winners) != 1:
        return {}

    return winners[0]


# ----------------------------------------------------------------------
# Line-item merge
# ----------------------------------------------------------------------

@dataclass
class MergedItem:
    item: LineItem
    source: FieldSource
    scores: dict[str, float]   # field -> heuristic score
    position: int
    notes: list[str] = field(default_factory=list)   # warnings; '{i}' = final index
    rule: object | None = None   # the rules LineItemCandidate this row came from


def rules_alone_scores(candidate, *, gemini_ok: bool) -> dict[str, float]:
    """Evidence score of an unconfirmed rules row (capped when Gemini ran but missed it)."""

    scores = rule_item_scores(candidate)

    if gemini_ok:
        scores = {name: min(score, CONF_RULES_UNCONFIRMED) for name, score in scores.items()}

    return scores


def rules_only_items(candidates) -> ItemsMerge:
    """Rule rows in document order, scored on their own evidence (no Gemini)."""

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
            scores=rules_alone_scores(candidate, gemini_ok=False),
            position=-1,
            rule=candidate,
        ))

    return merged


@dataclass
class ItemsMerge:
    items: list[MergedItem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


_ITEM_FIELDS = ("description", "quantity", "unit_price", "line_total")


def _quantity(value: str | None) -> str | None:
    if value is None:
        return None

    cleaned = value.strip().replace(" ", "")

    if not re.fullmatch(r"\d+(?:[.,]\d+)?", cleaned):
        return None

    try:
        number = Decimal(cleaned.replace(",", "."))
    except InvalidOperation:
        return None

    return str(int(number)) if number == number.to_integral() else format(number.normalize(), "f")


def _money(value: str | None) -> str | None:
    return None if value is None else canonical_money(value)


def _same(field_name: str, a: str | None, b: str | None) -> bool:
    if a is None or b is None:
        return a is None and b is None

    if field_name == "description":
        return squash(a) == squash(b)

    try:
        return Decimal(a) == Decimal(b)
    except InvalidOperation:
        return a == b


def _position(text_squashed: str, evidence: str | None) -> int:
    if not evidence:
        return -1

    return text_squashed.find(squash(evidence))


def _gemini_item_grounded(item: LLMItem, text: str) -> bool:
    evidence = item.evidence

    if not evidence or squash(evidence) not in squash(text):
        return False

    if not item.description or squash(item.description) not in squash(evidence):
        return False

    amounts = amount_values(evidence)

    for value in (item.unit_price, item.line_total):
        if value is not None:
            normalized = _money(value)

            if normalized is None or normalized not in amounts:
                return False

    if item.quantity is not None:
        quantity = _quantity(item.quantity)

        if quantity is None or not any(
            _quantity(token) == quantity for token in _QUANTITY_TOKEN.findall(evidence)
        ):
            return False

    return True


@dataclass
class _Row:
    description: str | None
    quantity: str | None
    unit_price: str | None
    line_total: str | None
    evidence: str

    def values(self) -> dict[str, str | None]:
        return {name: getattr(self, name) for name in _ITEM_FIELDS}

    def consistent(self) -> bool:
        return row_is_consistent(self.quantity, self.unit_price, self.line_total)


def merge_items(
    rule_candidates: Iterable,
    llm_items: list[LLMItem] | None,
    text: str,
    *,
    gemini_ok: bool,
) -> ItemsMerge:
    """Merge rule-extracted rows with Gemini rows without duplicating any row."""

    merged = ItemsMerge()
    squashed = squash(text)
    rule_candidates = list(rule_candidates)

    rule_rows = [
        _Row(
            description=candidate.description,
            quantity=candidate.quantity,
            unit_price=candidate.unit_price,
            line_total=candidate.line_total,
            evidence=candidate.evidence,
        )
        for candidate in rule_candidates
    ]

    gemini_rows: list[tuple[int, _Row]] = []

    for index, raw in enumerate(llm_items or []):
        if not _gemini_item_grounded(raw, text):
            merged.warnings.append(f"LLM_UNGROUNDED:llm_items.{index}")
            continue

        gemini_rows.append((index, _Row(
            description=(clean_description(raw.description) or None)
            if raw.description else None,
            quantity=_quantity(raw.quantity),
            unit_price=_money(raw.unit_price),
            line_total=_money(raw.line_total),
            evidence=raw.evidence or "",
        )))

    used: set[int] = set()
    entries: list[tuple[int, int, MergedItem]] = []   # (position, order, item)

    def match(rule: _Row) -> int | None:
        for slot, (_, row) in enumerate(gemini_rows):
            if slot in used:
                continue

            overlap = squash(rule.evidence) in squash(row.evidence) or (
                squash(row.evidence) in squash(rule.evidence)
            )
            same_numbers = all(
                _same(name, getattr(rule, name), getattr(row, name))
                for name in ("quantity", "unit_price", "line_total")
            )
            same_text = (
                rule.description is not None
                and row.description is not None
                and squash(rule.description) == squash(row.description)
            )

            if overlap or same_text or (same_numbers and rule.line_total is not None):
                return slot

        return None

    for order, rule in enumerate(rule_rows):
        slot = match(rule)
        position = _position(squashed, rule.evidence)
        candidate = rule_candidates[order]

        if slot is None:
            built = _build(
                rule, FieldSource.RULES_ONLY,
                rules_alone_scores(candidate, gemini_ok=gemini_ok), position,
            )
            built.rule = candidate
            entries.append((position, order, built))
            continue

        used.add(slot)
        gemini_index, gemini = gemini_rows[slot]
        paired = _merge_pair(rule, gemini, position)
        paired.rule = candidate
        entries.append((position, order, paired))

    base = len(rule_rows)

    for slot, (gemini_index, gemini) in enumerate(gemini_rows):
        if slot in used:
            continue

        position = _position(squashed, gemini.evidence)
        duplicate = any(
            entry.position == position
            and position >= 0
            and all(
                _same(name, getattr(entry.item, name), gemini.values()[name])
                for name in _ITEM_FIELDS
            )
            for _, _, entry in entries
        )

        if duplicate or not gemini.description:
            merged.warnings.append(f"LLM_ITEM_REJECTED:llm_items.{gemini_index}")
            continue

        entries.append((position, base + slot, _build(
            gemini, FieldSource.GEMINI_ONLY,
            {n: CONF_GEMINI_ONLY for n in _ITEM_FIELDS}, position,
        )))

    # Document order: by where each row sits in the text, ties by source order.
    entries.sort(key=lambda entry: (entry[0] if entry[0] >= 0 else 1 << 60, entry[1]))

    for number, (_, _, entry) in enumerate(entries, start=1):
        entry.item = entry.item.model_copy(update={"line_no": number})
        merged.items.append(entry)
        merged.warnings.extend(
            note.replace("{i}", str(number - 1)) for note in entry.notes
        )

    return merged


def _build(
    chosen: _Row,
    source: FieldSource,
    scores: dict[str, float],
    position: int,
    notes: list[str] | None = None,
) -> MergedItem:
    return MergedItem(
        item=LineItem(
            line_no=1,
            description=chosen.description,
            quantity=chosen.quantity,
            unit_price=chosen.unit_price,
            line_total=chosen.line_total,
        ),
        source=source,
        scores=scores,
        position=position,
        notes=notes or [],
    )


def _merge_pair(
    rule: _Row,
    gemini: _Row,
    position: int,
) -> MergedItem:
    """Compare one rules row with its Gemini counterpart, field by field."""

    differing = [
        name for name in _ITEM_FIELDS
        if not _same(name, getattr(rule, name), getattr(gemini, name))
    ]
    label = "items.{i}"

    if not differing:
        return _build(rule, FieldSource.BOTH_AGREE,
                      {n: CONF_AGREE for n in _ITEM_FIELDS}, position)

    rule_ok, gemini_ok = rule.consistent(), gemini.consistent()
    numbers_differ = any(name != "description" for name in differing)

    if numbers_differ and rule_ok != gemini_ok:
        winner, source, who = (
            (rule, FieldSource.CONFLICT_RESOLVED_RULES, "RULES")
            if rule_ok
            else (gemini, FieldSource.CONFLICT_RESOLVED_GEMINI, "GEMINI")
        )

        return _build(winner, source, {
            n: CONF_RESOLVED if n in differing else CONF_AGREE for n in _ITEM_FIELDS
        }, position, [f"FIELD_CONFLICT_RESOLVED:{label}:{who}:ARITHMETIC"])

    # Unresolved: keep the anchored rules row and require review.
    return _build(rule, FieldSource.CONFLICT_RULES_KEPT, {
        n: CONF_CONFLICT if n in differing else CONF_AGREE for n in _ITEM_FIELDS
    }, position, [f"FIELD_CONFLICT:{label}.{name}" for name in differing])
