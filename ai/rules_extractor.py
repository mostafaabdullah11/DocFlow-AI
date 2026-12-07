"""Rule-based invoice / purchase-order header extraction.

``extract_rule_fields`` returns, per field, EVERY labelled candidate found in
the text and a decision about them:

* SINGLE      one candidate;
* AGREE       several candidates, all with the same normalized value
              (a header repeated on page 2) - no warning;
* LABEL       candidates differ, but exactly one value carries the most
              specific label ('Grand Total' beats 'Total', 'Invoice Date'
              beats 'Date') - resolved, reported as a resolved conflict;
* UNRESOLVED  candidates with equally specific labels differ - the first one
              is kept provisionally and the conflict must be reported (money
              fields may still be settled by arithmetic in ai.pipeline).

``extract_rule_candidates`` keeps the original contract
{field_name: (normalized_value, literal_source_evidence)}.

Rules are deliberately conservative: ambiguous information is left for the
hybrid extractor rather than guessed. Numeric dates are day-first by policy.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Iterator

from ai.schemas import DocumentType

# Label specificity of a candidate, strongest first.
STRONG = "STRONG"      # a field-specific label: 'Invoice Date', 'Grand Total'
WEAK = "WEAK"          # a generic label: 'Date', 'Total', 'From'
FALLBACK = "FALLBACK"  # no label at all, e.g. a bare currency code in the text
_RANK = {STRONG: 3, WEAK: 2, FALLBACK: 1}

# Decisions over the candidates of one field.
SINGLE = "SINGLE"
AGREE = "AGREE"
LABEL = "LABEL"
UNRESOLVED = "UNRESOLVED"


# A label can be followed by ':', '-', '=', '#', or whitespace.
# Use horizontal whitespace only: never accidentally consume another line.
_SEPARATOR = r"[ \t]*(?:[:=#\-][ \t]*|[ \t]+)"
_TEXT = r"(?P<value>[^\r\n]+)"

# Common amount formats: 1250.00, 1,250.00, 1.250,00, EGP 1,250.00,
# $1,250.00, (125.00). Currency symbols are NOT used to guess currency.
_NUMBER_TOKEN = r"(?:\d{1,3}(?:[ ,.\u00a0]\d{3})+|\d+)(?:[.,]\d{1,2})?"
_MONEY = (
    r"(?P<value>\(?[ \t]*-?[ \t]*"
    r"(?:[A-Z]{3}[ \t]*|[$€£][ \t]*)?"
    + _NUMBER_TOKEN
    + r"(?:[ \t]*(?:[A-Z]{3}|[$€£]))?[ \t]*\)?)"
    r"(?![\d.,%])"
)

_FIELD_ALIASES: dict[str, str] = {
    "supplier_name": (
        r"supplier[ \t]+(?:company[ \t]+)?name"
        r"|vendor[ \t]+name"
        r"|seller[ \t]+name"
        r"|company[ \t]+name"
        r"|supplied[ \t]+by"
        r"|issued[ \t]+by"
        r"|sold[ \t]+by"
        r"|bill[ \t]+from"
        r"|supplier"
        r"|vendor"
        r"|seller"
        r"|from"
    ),
    "date": (
        r"purchase[ \t]+order[ \t]+date"
        r"|invoice[ \t]+date"
        r"|order[ \t]+date"
        r"|p\.?[ \t]*o\.?[ \t]+date"
        r"|date[ \t]+of[ \t]+(?:issue|invoice|order)"
        r"|document[ \t]+date"
        r"|issue[ \t]+date"
        r"|issued[ \t]+(?:on|date)"
        r"|date[ \t]+issued"
        r"|billing[ \t]+date"
        r"|bill[ \t]+date"
        r"|created[ \t]+on"
        r"|dated"
        r"|date"
    ),
    "subtotal": (
        r"subtotal[ \t]+amount"
        r"|sub[ \t-]*total"
        r"|amount[ \t]+before[ \t]+tax"
        r"|net[ \t]+amount[ \t]+before[ \t]+tax"
    ),
    "tax_amount": (
        r"(?:tax[ \t]+amount"
        r"|vat[ \t]+amount"
        r"|gst[ \t]+amount"
        r"|sales[ \t]+tax"
        r"|total[ \t]+tax"
        r"|tax"
        r"|vat"
        r"|gst)"
        r"(?:[ \t]*\([ \t]*\d+(?:\.\d+)?%[ \t]*\))?"
    ),
    "discount_amount": (
        r"total[ \t]+discount(?:[ \t]+amount)?"
        r"|less[ \t]+discount(?:[ \t]+amount)?"
        r"|discount[ \t]+amount"
        r"|discount"
    ),
    "total_amount": (
        r"grand[ \t]+total"
        r"|invoice[ \t]+total"
        r"|order[ \t]+total"
        r"|gross[ \t]+total"
        r"|total[ \t]+amount"
        r"|total[ \t]+(?:due|payable)"
        r"|amount[ \t]+(?:due|payable)"
        r"|balance[ \t]+due"
        r"|net[ \t]+payable"
        r"|total[ \t]*\([ \t]*(?:incl\.?|including)[ \t]+(?:vat|tax)[ \t]*\)"
        r"|total"
    ),
    "currency": (
        r"iso[ \t]+currency[ \t]+code"
        r"|currency[ \t]+code"
        r"|currency[ \t]+type"
        r"|curr\.?[ \t]+code"
        r"|currency"
    ),
}

# Generic labels: a value behind one of these is plausible but not specific.
# Matched against the whole label text (case-insensitive, spaces collapsed).
_WEAK_LABELS: dict[str, re.Pattern[str]] = {
    "supplier_name": re.compile(r"from", re.IGNORECASE),
    "date": re.compile(r"date|dated|created on", re.IGNORECASE),
    "total_amount": re.compile(r"total", re.IGNORECASE),
    "number": re.compile(r"invoice|purchase order|p\.? ?o\.?", re.IGNORECASE),
}

_NUMBER_ALIASES: dict[DocumentType, str] = {
    DocumentType.INVOICE: (
        r"tax[ \t]+invoice[ \t]*(?:number|no\.?|num\.?|#|ref(?:erence)?\.?|id)"
        r"|invoice[ \t]*(?:number|no\.?|num\.?|#|ref(?:erence)?\.?|id)"
        r"|inv\.?[ \t]*(?:number|no\.?|num\.?|#|ref(?:erence)?\.?|id)"
        r"|bill[ \t]*(?:number|no\.?|#|ref(?:erence)?\.?|id)"
        r"|invoice(?=[ \t]*[:=#])"
    ),
    DocumentType.PO: (
        r"purchase[ \t]+order[ \t]*(?:number|no\.?|#|ref(?:erence)?\.?|id)"
        r"|p\.?[ \t]*o\.?[ \t]*(?:number|no\.?|#|ref(?:erence)?\.?|id)"
        r"|order[ \t]*(?:number|no\.?|#|ref(?:erence)?\.?|id)"
        r"|purchase[ \t]+order(?=[ \t]*[:=#])"
        r"|p\.?[ \t]*o\.?(?=[ \t]*[:=#])"
    ),
}

# Detect two-column rows in text extracted from PDFs. Split only where wide
# spacing precedes another apparent 'Label: value' (not inside company names).
# Also handle selected labels without colons, e.g. 'Order Date 28/10/2026'.
_COLUMN_SPLIT = re.compile(
    r"[ \t]{4,}(?=(?:[A-Za-z][A-Za-z0-9 ./()&_\-]{0,45}[ \t]*[:=]"
    r"|(?:invoice[ \t]+date|order[ \t]+date|delivery[ \t]+date|"
    r"due[ \t]+date|currency|vendor|supplier)[ \t]+\S))",
    re.IGNORECASE,
)

_DATE_PREFIX = re.compile(
    r"^\s*(?:on[ \t]+)?("
    r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
    r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"
    r"|\d{1,2}[ \t]+[A-Za-z]{3,9},?[ \t]+\d{4}"
    r"|[A-Za-z]{3,9}[ \t]+\d{1,2},?[ \t]+\d{4}"
    r")(?![\w/.-])",
    re.IGNORECASE,
)

_DATE_FORMATS = (
    "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d",
    "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
    "%d/%m/%y", "%d-%m-%y", "%d.%m.%y",
    "%m/%d/%Y", "%m-%d-%Y",  # only after day-first fails
    "%d %b %Y", "%d %B %Y", "%d %b, %Y", "%d %B, %Y",
    "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y",
)

_KNOWN_CURRENCIES = frozenset({
    "EGP", "USD", "EUR", "GBP", "AED", "SAR", "KWD", "QAR",
    "BHD", "OMR", "JOD", "CAD", "AUD", "JPY", "CHF", "INR",
    "CNY", "TRY", "MAD", "TND", "NGN", "ZAR",
})
# Unlabelled fallback: an UPPERCASE ISO code anywhere in the text. Case
# matters here: lower-case words such as 'try' or 'mad' in prose are not codes.
_CURRENCY_RE = re.compile(
    r"\b(" + "|".join(sorted(_KNOWN_CURRENCIES)) + r")\b",
)


# A line that is only a label ("Vendor:"), with its value on a following line.
_LABEL_ONLY_SEPARATOR = r"[ \t]*[:=][ \t]*$"

# A following line that is itself a label ("Currency: USD", "Issued On:") or a
# table heading must never be consumed as the value of the previous label.
_LABEL_LINE = re.compile(r"^[ \t]*[A-Za-z][A-Za-z0-9 ./()&_\-#]{0,45}[ \t]*[:=](?:[ \t]|$)")
_TABLE_HEADING = re.compile(
    r"\b(?:description|item|product)\b.*\b(?:qty|quantity|price|total|amount)\b",
    re.IGNORECASE,
)

# At most one blank line may separate a label from its value.
_MAX_BLANK_LINES_BEFORE_VALUE = 1


# Scan noise can leave a stray mark or a one/two-character fragment in front of
# a label: '"Subtotal: 250.00', '7 Total: 285.00', 'i. PO No: PO-1'. Real
# labels never start that way, so up to that much junk is skipped. Three or
# more letters before a label ('Due Date', 'Ship Date') are never skipped.
_LEADING_JUNK = r"(?:[^A-Za-z0-9\s]{1,3}[ \t]*|[A-Za-z0-9]{1,2}[^A-Za-z0-9\s]?[ \t]+)?"


def _pattern(aliases: str, content: str) -> re.Pattern[str]:
    return re.compile(
        rf"^[ \t]*{_LEADING_JUNK}(?P<label>{aliases}){_SEPARATOR}{content}",
        re.IGNORECASE,
    )


def _label_only_pattern(aliases: str) -> re.Pattern[str]:
    return re.compile(
        rf"^[ \t]*{_LEADING_JUNK}(?P<label>{aliases}){_LABEL_ONLY_SEPARATOR}",
        re.IGNORECASE,
    )


def _label_strength(field_name: str, label: str) -> str:
    weak = _WEAK_LABELS.get(field_name)
    label = " ".join(label.split())

    return WEAK if weak is not None and weak.fullmatch(label) else STRONG


def _following_value_segment(segments: list[str], label_index: int) -> str | None:
    """Return the line holding the value of a label-only line, if there is one."""
    blank_lines = 0
    for segment in segments[label_index + 1:]:
        if not segment.strip():
            blank_lines += 1
            if blank_lines > _MAX_BLANK_LINES_BEFORE_VALUE:
                return None
            continue
        if _LABEL_LINE.match(segment) or _TABLE_HEADING.search(segment):
            return None
        return segment
    return None


# OCR collapses the gap between two columns to one space, so
# 'Supplier: Acme Parts    Due Date: 01/02/2026' arrives as
# 'Supplier: Acme Parts Due Date: 01/02/2026' and the supplier would swallow
# the date. A KNOWN header label followed by ':' or '=' that comes after a
# complete 'label: value' pair therefore starts a new segment. Unknown words
# never split ('Supplier: Total Supplies Ltd' has no separator after 'Total').
_EXTRA_LABELS = (
    r"due[ \t]+date|delivery[ \t]+date|ship(?:ping)?[ \t]+date|payment[ \t]+terms|terms"
)
_KNOWN_LABEL = "|".join(
    [*_FIELD_ALIASES.values(), *_NUMBER_ALIASES.values(), _EXTRA_LABELS]
)
# Anchored at the start of a whitespace run: the same matches as without the
# look-behind (no label starts with whitespace), without retrying the label
# look-ahead from every position inside the long space runs of PDF text.
_INLINE_LABEL_SPLIT = re.compile(
    rf"(?<![ \t])[ \t]+(?=(?:{_KNOWN_LABEL})[ \t]*[:=](?:[ \t]|$))",
    re.IGNORECASE,
)
# A segment holds a complete pair once a separator is followed by a value.
_PAIR_SO_FAR = re.compile(r"[:=][ \t]*\S")


def _split_inline_labels(segment: str) -> Iterator[str]:
    start = 0
    for boundary in _INLINE_LABEL_SPLIT.finditer(segment):
        if boundary.start() <= start or not _PAIR_SO_FAR.search(segment, start, boundary.start()):
            continue
        yield segment[start:boundary.start()]
        start = boundary.end()
    yield segment[start:]


def _iter_layout_segments(text: str) -> Iterator[str]:
    """Yield exact substrings of source lines, separating adjacent columns.

    Since no characters inside each segment are modified, evidence is a
    literal substring of the original OCR/PDF text.
    """
    for line in text.splitlines():
        start = 0
        for boundary in _COLUMN_SPLIT.finditer(line):
            yield from _split_inline_labels(line[start:boundary.start()])
            start = boundary.end()
        yield from _split_inline_labels(line[start:])


def _normalize_multicolumn_text(text: str) -> str:
    """Human-readable split of visually separate labelled columns."""
    return "\n".join(_iter_layout_segments(text))


def canonical_money(value: str) -> str | None:
    """Normalize common international monetary formats to two decimals.

    Handles US ('1,250.00'), European ('1.250,00', '250,00') and plain
    ('1250') notation. A single separator followed by exactly three digits is
    read as a thousands separator ('1,500' and '1.500' are both 1500.00).
    """
    s = value.strip().replace("\u00a0", "").replace(" ", "")
    negative = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    s = re.sub(r"^(?:[A-Za-z]{3}|[$€£])", "", s)
    s = re.sub(r"(?:[A-Za-z]{3}|[$€£])$", "", s)
    if s.startswith("-"):
        negative = True
        s = s[1:]
    if not re.fullmatch(r"[\d,.]+", s):
        return None

    if "," in s and "." in s:
        # The last separator is the decimal mark; the other is grouping.
        decimal_sep = "," if s.rfind(",") > s.rfind(".") else "."
        group_sep = "." if decimal_sep == "," else ","
        s = s.replace(group_sep, "").replace(decimal_sep, ".")
    elif "," in s:
        parts = s.split(",")
        s = ("".join(parts) if len(parts[-1]) == 3 else
             "".join(parts[:-1]) + "." + parts[-1])
    elif s.count(".") > 1:
        parts = s.split(".")
        s = ("".join(parts) if len(parts[-1]) == 3 else
             "".join(parts[:-1]) + "." + parts[-1])
    elif "." in s and len(s.split(".")[-1]) == 3:
        s = s.replace(".", "")

    try:
        amount = Decimal(s)
        if not amount.is_finite():
            return None
        return f"{(-amount if negative else amount):.2f}"
    except (InvalidOperation, ValueError):
        return None


def _canonical_date(value: str) -> str | None:
    """Parse a date without mixing it up with a due/delivery date."""
    match = _DATE_PREFIX.match(value)
    if not match:
        return None
    raw = match.group(1)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    return None


# Public name, used to normalize values proposed by other sources.
canonical_date = _canonical_date


def _canonical_currency(value: str) -> str | None:
    first = re.match(r"\s*([A-Za-z]{3})\b", value)
    if first:
        code = first.group(1).upper()
        if code in _KNOWN_CURRENCIES:
            return code
    return None


@dataclass(frozen=True)
class RuleCandidate:
    """One labelled value found in the text."""

    value: str          # normalized
    evidence: str       # literal substring(s) of the text
    label: str          # the label text as printed ('' for FALLBACK)
    strength: str       # STRONG | WEAK | FALLBACK
    position: int       # layout-segment index, i.e. document order


@dataclass(frozen=True)
class RuleField:
    """All candidates of one field and the decision taken over them."""

    value: str                          # chosen (or, if UNRESOLVED, provisional) value
    evidence: str
    strength: str
    resolution: str                     # SINGLE | AGREE | LABEL | UNRESOLVED
    options: tuple[str, ...]            # distinct values, chosen value first
    candidates: tuple[RuleCandidate, ...]

    @property
    def conflicting(self) -> bool:
        return self.resolution == UNRESOLVED


def _same_key(field_name: str, value: str) -> str:
    """Values that differ only in case or spacing are the same printed value."""

    if field_name in ("supplier_name", "number"):
        return " ".join(value.casefold().split())

    return value


def _decide(field_name: str, candidates: list[RuleCandidate]) -> RuleField:
    keys: dict[str, str] = {}

    for candidate in candidates:
        keys.setdefault(_same_key(field_name, candidate.value), candidate.value)

    best_rank = max(_RANK[c.strength] for c in candidates)
    top = [c for c in candidates if _RANK[c.strength] == best_rank]
    chosen = top[0]
    top_keys = {_same_key(field_name, c.value) for c in top}

    if len(keys) == 1:
        resolution = SINGLE if len(candidates) == 1 else AGREE
    elif len(top_keys) == 1:
        resolution = LABEL
    else:
        resolution = UNRESOLVED

    chosen_key = _same_key(field_name, chosen.value)
    options = (keys[chosen_key],) + tuple(
        value for key, value in keys.items() if key != chosen_key
    )

    return RuleField(
        value=chosen.value,
        evidence=chosen.evidence,
        strength=chosen.strength,
        resolution=resolution,
        options=options,
        candidates=tuple(candidates),
    )


_CONTINUED_SUFFIX = re.compile(r"[ \t]*\((?:continued|cont\.?)\)[ \t]*$", re.IGNORECASE)


def extract_rule_candidates(
    text: str,
    document_type: DocumentType,
) -> dict[str, tuple[str, str]]:
    """{field: (value, evidence)} - the decided value of every field found.

    For a field with UNRESOLVED candidates this is the provisional value; use
    ``extract_rule_fields`` to see the conflict.
    """

    return {
        name: (field.value, field.evidence)
        for name, field in extract_rule_fields(text, document_type).items()
    }


def extract_rule_fields(
    text: str,
    document_type: DocumentType,
) -> dict[str, RuleField]:
    """Every labelled candidate of every header field, and the decision taken.

    Does not invent missing values: a field without any valid candidate is
    absent from the result.
    """
    found: dict[str, list[RuleCandidate]] = {}
    money_fields = {"subtotal", "tax_amount", "discount_amount", "total_amount"}
    aliases = dict(_FIELD_ALIASES)
    aliases["number"] = _NUMBER_ALIASES[document_type]
    contents = {
        field: _MONEY if field in money_fields else _TEXT
        for field in _FIELD_ALIASES
    }
    contents["number"] = r"(?P<value>[A-Za-z0-9][A-Za-z0-9_./\-]*)"

    patterns = {
        field: _pattern(alias, contents[field]) for field, alias in aliases.items()
    }
    label_only = {field: _label_only_pattern(alias) for field, alias in aliases.items()}
    value_patterns = {
        field: re.compile(rf"^[ \t]*{content}", re.IGNORECASE)
        for field, content in contents.items()
    }

    def normalize(field_name: str, raw: str) -> str | None:
        if field_name == "date":
            return _canonical_date(raw)
        if field_name in money_fields:
            return canonical_money(raw)
        if field_name == "currency":
            return _canonical_currency(raw)
        if field_name == "supplier_name":
            # Only trim obvious punctuation, not meaningful name words; drop a
            # '(continued)' marker repeated on later pages.
            raw = _CONTINUED_SUFFIX.sub("", raw)
            return raw.strip(" \t,;").lstrip("-–—_|~'\"‘’“”«»•·:=") or None
        if field_name == "number":
            return raw.rstrip(".,;_") or None
        return raw

    segments = list(_iter_layout_segments(text))
    for field_name, pattern in patterns.items():
        for index, segment in enumerate(segments):
            match = pattern.search(segment)
            if match is not None:
                label = match.group("label")
                evidence = segment[match.start():match.end()].strip()
            else:
                label_match = label_only[field_name].search(segment)
                if label_match is None:
                    continue
                # A label on one line with its value on the next.
                label = label_match.group("label")
                value_segment = _following_value_segment(segments, index)
                if value_segment is None:
                    continue
                match = value_patterns[field_name].search(value_segment)
                if match is None:
                    continue
                if field_name == "number" and value_segment.strip() != match.group("value"):
                    continue  # an identifier stands alone on its line
                evidence = value_segment[match.start():match.end()].strip()
                adjacent = f"{segment.strip()}\n{evidence}"
                if adjacent in text:
                    evidence = adjacent

            value = normalize(field_name, match.group("value").strip())
            if value is not None:
                found.setdefault(field_name, []).append(RuleCandidate(
                    value=value,
                    evidence=evidence,
                    label=" ".join(label.split()),
                    strength=_label_strength(field_name, label),
                    position=index,
                ))

    if "currency" not in found:
        for position, fallback in enumerate(_CURRENCY_RE.finditer(text)):
            found.setdefault("currency", []).append(RuleCandidate(
                value=fallback.group(1),
                evidence=fallback.group(0),
                label="",
                strength=FALLBACK,
                position=position,
            ))

    return {name: _decide(name, candidates) for name, candidates in found.items()}
