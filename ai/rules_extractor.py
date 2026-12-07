"""Rule-based invoice / purchase-order header extraction.

Returns {field_name: (normalized_value, literal_source_evidence)}.

Rules are deliberately conservative: ambiguous information is left for the
hybrid extractor rather than guessed. Numeric dates are day-first by policy.
"""
from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Iterator

from ai.schemas import DocumentType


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
_CURRENCY_RE = re.compile(
    r"\b(" + "|".join(sorted(_KNOWN_CURRENCIES)) + r")\b",
    re.IGNORECASE,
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
        rf"^[ \t]*{_LEADING_JUNK}(?:{aliases}){_SEPARATOR}{content}",
        re.IGNORECASE,
    )


def _label_only_pattern(aliases: str) -> re.Pattern[str]:
    return re.compile(
        rf"^[ \t]*{_LEADING_JUNK}(?:{aliases}){_LABEL_ONLY_SEPARATOR}",
        re.IGNORECASE,
    )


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


def _iter_layout_segments(text: str) -> Iterator[str]:
    """Yield exact substrings of source lines, separating adjacent columns.

    Since no characters inside each segment are modified, evidence is a
    literal substring of the original OCR/PDF text.
    """
    for line in text.splitlines():
        start = 0
        for boundary in _COLUMN_SPLIT.finditer(line):
            yield line[start:boundary.start()]
            start = boundary.end()
        yield line[start:]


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


def extract_rule_candidates(
    text: str,
    document_type: DocumentType,
) -> dict[str, tuple[str, str]]:
    """Extract the first valid value for each field, with literal evidence.

    Does not invent missing values. Other fields/line-items belong to later
    stages of the hybrid extraction pipeline.
    """
    result: dict[str, tuple[str, str]] = {}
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
            # Only trim obvious punctuation, not meaningful name words.
            return raw.strip(" \t,;").lstrip("-–—_|~'\"‘’“”«»•·:=") or None
        if field_name == "number":
            return raw.rstrip(".,;_") or None
        return raw

    segments = list(_iter_layout_segments(text))
    for field_name, pattern in patterns.items():
        for index, segment in enumerate(segments):
            match = pattern.search(segment)
            if match is not None:
                evidence = segment[match.start():match.end()].strip()
            elif label_only[field_name].search(segment):
                # A label on one line with its value on the next.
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
            else:
                continue

            value = normalize(field_name, match.group("value").strip())
            if value is not None:
                result[field_name] = (value, evidence)
                break

    if "currency" not in result:
        fallback = _CURRENCY_RE.search(text)
        if fallback:
            result["currency"] = (fallback.group(1).upper(), fallback.group(0))

    return result
