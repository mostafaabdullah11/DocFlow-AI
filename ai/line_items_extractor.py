
"""Rule-based line-item (table row) extraction for DocFlow AI.

Works on recognized text (PDF text layer or OCR); never calls Gemini.

How a table is read
-------------------
1. **Heading.** A line made mostly of column words (Description, Qty,
   Unit Price, Total, Amount, Item Code, ...) with a description column and at
   least two numeric columns starts a table. The ORDER of the columns is taken
   from the heading, so 'Qty Description Unit Price Total' and
   'Description Unit Price Qty Total' are read correctly.
2. **Rows.** Numbers are read from the end of a row (columns right of the
   description) and from its start (columns left of it). A row with fewer
   numbers than numeric columns is KEPT: the values are placed by position
   (the right-most value is the right-most column) and by format (an integer
   is a quantity, '12.50' is money); the missing cells stay ``None`` and the
   row is flagged. Explicit empty cells ('-', 'N/A') are honoured. Nothing is
   ever computed to fill a gap.
3. **Wrapped descriptions.** Text-only lines between rows are joined to the
   row they belong to. The table's alignment is detected (text above the first
   row or a row starting in lower case means the numbers sit on the LAST line
   of a cell; text after the last row means they sit on the FIRST line), and
   every joined row is flagged so the description can be reviewed.
4. **Breaks and end.** Page footers ('Page 1 of 2'), '(continued)' titles,
   label lines ('Invoice No: ...') and a repeated heading never become part of
   a description. The table ends at the first summary line (Subtotal, Tax,
   Total, ...).

Every row keeps its literal source lines as evidence, and flags
(``missing``, ``unreadable``, ``wrapped``, ``ambiguous``) that the pipeline
turns into warnings and lower confidence.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from ai.rules_extractor import canonical_money


ITEM_FIELDS = ("description", "quantity", "unit_price", "line_total")
_NUMERIC = ("quantity", "unit_price", "line_total")

# ----------------------------------------------------------------------
# Table heading
# ----------------------------------------------------------------------

# Column words. Alternatives are tried left to right at each position, so the
# longer phrases come first ('Line Total' before 'Line', 'Unit Price' before
# 'Price').
_HEADING_WORDS = re.compile(
    r"(?P<description>\b(?:item|product)\s+description\b|\bdescription(?:\s+of\s+goods)?\b"
    r"|\bparticulars\b|\bdetails\b|\bproduct(?:\s+name)?\b|\bservices?\b|\bgoods\b|\barticle\b)"
    r"|(?P<quantity>\bquantity\b|\bqty\b\.?|\bunits\b|\bpcs\b)"
    r"|(?P<unit_price>\bunit\s+(?:price|cost|rate)\b|\bprice\s+per\s+unit\b|\bprice\s*/\s*unit\b"
    r"|\brate\b|\bprice\b|\bcost\b)"
    r"|(?P<line_total>\bline\s+total\b|\btotal\s+(?:price|amount)\b|\bext(?:ended|\.)?\s+price\b"
    r"|\bnet\s+amount\b|\bamount\b|\btotal\b|\bvalue\b)"
    r"|(?P<code>\bitem\s+(?:code|no\b\.?|number\b|#)|\bpart\s+(?:no\b\.?|number\b|#)|\bsku\b"
    r"|\bcode\b|\bs/?n\b|\bsr\b\.?|\bline\b|\bno\b\.?|#)"
    r"|(?P<item>\bitems?\b)",
    re.IGNORECASE,
)

# Share of the heading's letters and digits that must be column words.
_HEADING_COVERAGE = 0.75


def parse_heading(line: str) -> tuple[str, ...] | None:
    """Column kinds of a table heading, left to right, or None.

    Kinds: description, quantity, unit_price, line_total, code (an identifier
    column that is not stored) and skip (a duplicate numeric column).
    """

    if re.search(r"\d", line):
        return None

    kinds: list[str] = []
    covered = 0
    # (start offset, kind) of recognized words, and short unrecognized words
    # that may be an OCR-damaged column name ('oty' for 'Qty').
    spans: list[tuple[int, int]] = []
    starts: list[int] = []

    for match in _HEADING_WORDS.finditer(line):
        kinds.append(match.lastgroup or "")
        starts.append(match.start())
        spans.append((match.start(), match.end()))
        covered += sum(char.isalnum() for char in match.group(0))

    letters = sum(char.isalnum() for char in line)

    if not letters or covered / letters < _HEADING_COVERAGE:
        return None

    unknown = [
        word for word in re.finditer(r"\S+", line)
        if not any(start <= word.start() < end for start, end in spans)
        and 1 <= sum(char.isalnum() for char in word.group(0)) <= 4
    ]
    missing = [kind for kind in _NUMERIC if kind not in kinds]

    if len(missing) == 1 and len(unknown) == 1:
        # Exactly one numeric column is missing and exactly one short word was
        # not recognized: that word is the damaged column name, in place.
        position = sum(start < unknown[0].start() for start in starts)
        kinds.insert(position, missing[0])

    # 'Item' is the description column unless a description column exists.
    if "description" in kinds:
        kinds = ["code" if kind == "item" else kind for kind in kinds]
    elif "item" in kinds:
        first = kinds.index("item")
        kinds = [
            "description" if index == first else ("code" if kind == "item" else kind)
            for index, kind in enumerate(kinds)
        ]

    # Exactly one description column; a numeric kind used twice keeps its
    # LAST occurrence ('Amount ... Total' -> the right-most is the line total).
    seen_description = False
    for index, kind in enumerate(kinds):
        if kind == "description":
            if seen_description:
                kinds[index] = "skip"
            seen_description = True

    for kind in _NUMERIC:
        positions = [i for i, k in enumerate(kinds) if k == kind]
        for position in positions[:-1]:
            kinds[position] = "skip"

    numeric = {kind for kind in kinds if kind in _NUMERIC}

    if not seen_description or len(numeric) < 2:
        return None

    return tuple(kinds)


# ----------------------------------------------------------------------
# Line classification
# ----------------------------------------------------------------------

# Labels indicating that the table has ended. A stray mark before the label
# (scan noise) is tolerated.
END_PATTERN = re.compile(
    r"^\s*[^\w\s]{0,3}\s*(?:subtotal|sub\s+total|tax|vat|"
    r"discount|grand\s+total|total\s+amount|"
    r"amount\s+due|balance\s+due|total)\s*[:\-]?(?:\s|$)",
    re.IGNORECASE,
)

# A description that is nothing but a summary label is a summary row.
_SUMMARY_DESCRIPTION = re.compile(
    r"(?:(?:invoice|order|net|gross|grand|page)\s+)?(?:sub\s*-?\s*total|total)"
    r"(?:\s+(?:amount|due|payable|qty|quantity|items?|(?:incl|excl)\.?(?:\s+\w+)*))?"
    r"|(?:sales\s+)?(?:tax|vat|gst)(?:\s+amount)?(?:\s*\(?\s*\d+(?:\.\d+)?\s*%\s*\)?)?"
    r"|(?:less\s+)?discount(?:\s+amount)?|(?:amount|balance|net)\s+(?:due|payable)|net\s+amount",
    re.IGNORECASE,
)

# A 'Label: value' line ('Invoice No: INV-1 (continued)', 'Notes:').
_LABEL_LINE = re.compile(r"^[ \t]*[A-Za-z][A-Za-z0-9 ./()&_\-#]{0,45}[ \t]*[:=](?:[ \t]|$)")

_PAGE_MARKER = re.compile(
    r"^\s*(?:page\s+\d+(?:\s*(?:of|/)\s*\d+)?|\d+\s*/\s*\d+)\s*$"
    r"|\b(?:continued|carried\s+forward|brought\s+forward|cont\.)",
    re.IGNORECASE,
)
_TITLE_LINE = re.compile(
    r"^\s*(?:tax\s+)?(?:invoice|purchase\s+order|order|quotation|receipt|statement"
    r"|delivery\s+note)\s*$",
    re.IGNORECASE,
)
_FOOTER_WORDS = re.compile(
    r"\b(?:thank\s+you|terms|conditions|notes?|remarks|payment|bank|iban|swift"
    r"|signature|signed|authori[sz]ed|please)\b",
    re.IGNORECASE,
)

# A text line starting like this continues the line above it.
_CONTINUATION_START = re.compile(r"^(?:[a-z(\[&+/,;-]|(?:and|with|for|incl\.?|including|plus)\b)")


def _structural(line: str) -> bool:
    """Lines that are page furniture or labels, never part of a description."""

    return bool(
        _LABEL_LINE.match(line)
        or _PAGE_MARKER.search(line)
        or _TITLE_LINE.match(line)
        or _FOOTER_WORDS.search(line)
    )


# ----------------------------------------------------------------------
# Cell values
# ----------------------------------------------------------------------

# Delimiter noise that sticks to the edges of a cell's text, e.g. 'Power
# Adapter,' or '"Power Adapter -'. Only the edges are touched, so punctuation
# inside a description ('USB-C Cable', 'Co. Ltd') is preserved.
_CELL_NOISE = " \t,;:.|_~'\"`‘’“”«»•·¦°-–—"

# Scan specks that OCR reads as punctuation. Inside a table row they are never
# content, whether they stand alone ('Adapter : 6') or touch a number
# ('15.00_', '4°', '75.00,').
_ROW_NOISE = ".,;:|_~'\"`‘’“”«»•·¦°©®"
_NOISY_NUMBER = re.compile(
    rf"^[{re.escape(_ROW_NOISE)}]*([$€£]?\d[\d.,]*?\d|[$€£]?\d)[{re.escape(_ROW_NOISE)}]*$"
)

# A numeric cell: US ('1,250.50'), European ('1.250,50') or plain notation,
# optionally behind a currency symbol. Interpretation is left to the parsers.
_NUMBER = re.compile(r"[$€£]?(?:\d{1,3}(?:[,.]\d{3})+|\d+)(?:[.,]\d{1,3})?")
_MONEY_2DP = re.compile(r"[$€£]?(?:\d{1,3}(?:[,.]\d{3})+|\d+)[.,]\d{2}")
_INTEGER = re.compile(r"\d+|\d{1,3}(?:,\d{3})+")
_PLACEHOLDERS = frozenset({"-", "--", "–", "—", "n/a", "na"})

# A one- or two-character token made only of letters OCR confuses with digits
# ('io' for '10', 'l' for '1'), or a lone lower-case letter ('a' for a blurred
# '2'), standing where a numeric cell is missing. No description ends in a
# lone lower-case letter, so the token is the unreadable cell, not text.
_MISREAD_DIGITS = re.compile(r"[oOiIlL|sSzZbBgq]{1,2}|[a-z]")


def _is_number(token: str) -> bool:
    return bool(_NUMBER.fullmatch(token))


def _is_placeholder(token: str) -> bool:
    return token.lower() in _PLACEHOLDERS


def _fit(token: str, kind: str) -> int:
    """How well a token's format suits a column (higher is better)."""

    if _is_placeholder(token) or kind == "skip":
        return 0

    if kind == "quantity":
        if _INTEGER.fullmatch(token):
            return 1
        return -1 if _MONEY_2DP.fullmatch(token) else 0

    return 1 if _MONEY_2DP.fullmatch(token) else 0


def _parse_quantity(token: str) -> Decimal | None:
    value = token.lstrip("$€£")

    if re.fullmatch(r"\d+,\d{1,2}", value):              # European decimal comma
        value = value.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d+", value):  # 1.234,5
        value = value.replace(".", "").replace(",", ".")
    else:
        value = value.replace(",", "")

    try:
        number = Decimal(value)
    except (InvalidOperation, ValueError):
        return None

    return number if number.is_finite() else None


def _parse_amount(value: str) -> Decimal | None:
    """Convert a US- or European-formatted monetary token into Decimal."""

    normalized = canonical_money(value)

    return None if normalized is None else Decimal(normalized)


def _parse_decimal(value: str) -> Decimal | None:
    """Convert numeric text into Decimal safely (kept for compatibility)."""

    return _parse_quantity(value)


def clean_description(value: str) -> str:
    """Strip delimiter noise from the edges of a description cell.

    Shared with the hybrid merge so every source is normalized identically:
    'Power Adapter,' -> 'Power Adapter'.
    """

    return value.strip(_CELL_NOISE)


def _clean_row(line: str) -> str:
    """Drop isolated noise tokens and strip noise glued to numeric tokens.

    'Power Adapter : 6 20.00 120.00' -> 'Power Adapter 6 20.00 120.00'
    'Carton Box 10 15.00_ 150.00'    -> 'Carton Box 10 15.00 150.00'
    """

    kept: list[str] = []
    # OCR sometimes puts a space after the decimal mark: '860, 00' -> '860,00'.
    line = re.sub(r"(?<![\w.,])(\d[\d.,]*[.,]) (\d{2})(?![\w.,])", r"\1\2", line)

    for token in line.split():
        if all(char in _ROW_NOISE for char in token):
            continue

        number = _NOISY_NUMBER.match(token)
        kept.append(number.group(1) if number else token)

    return " ".join(kept)


def _format_money(value: Decimal) -> str:
    """Normalize a monetary value to two decimals."""

    return f"{value:.2f}"


# ----------------------------------------------------------------------
# Results
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class LineItemCandidate:
    """A line item extracted from the document text.

    A value the document does not provide is None, never a guess.
    """

    description: str | None
    quantity: str | None
    unit_price: str | None
    line_total: str | None
    evidence: str
    calculation_matches: bool
    missing: tuple[str, ...] = ()      # fields without a value
    unreadable: tuple[str, ...] = ()   # cells present but not readable as numbers
    wrapped: bool = False              # description joined from several lines
    ambiguous: bool = False            # column of a value not uniquely determined
    # A table line next to this row could not be read as a row or as
    # description text (e.g. '500m)'): the description may be incomplete.
    adjacent_unread: bool = False


@dataclass
class LineItemsResult:
    items: list[LineItemCandidate] = field(default_factory=list)
    # Rows that were seen but not returned, e.g. 'LINE_ITEM_SKIPPED:NON_POSITIVE_QUANTITY'.
    warnings: list[str] = field(default_factory=list)


@dataclass
class _ParsedRow:
    values: dict[str, str | None]       # numeric kind -> raw token (None = empty)
    description: str | None
    line: str
    ambiguous: bool
    unreadable: tuple[str, ...]
    prefix: list[str] = field(default_factory=list)
    suffix: list[str] = field(default_factory=list)
    adjacent_unread: bool = False

    def complete(self, columns: tuple[str, ...]) -> bool:
        return all(
            self.values.get(kind) is not None
            for kind in columns if kind in _NUMERIC
        )


# ----------------------------------------------------------------------
# Row parsing
# ----------------------------------------------------------------------

def _assign(run: list[str], kinds: list[str]) -> tuple[dict[str, str], bool]:
    """Place k trailing tokens into m >= k numeric columns, order preserved.

    Returns (kind -> token, ambiguous).
    """

    if len(run) == len(kinds):
        return dict(zip(kinds, run)), False

    scored: list[tuple[int, tuple[int, ...]]] = []
    last = len(kinds) - 1

    for combo in itertools.combinations(range(len(kinds)), len(run)):
        score = sum(_fit(token, kinds[index]) for token, index in zip(run, combo))

        if combo and combo[-1] != last:
            score -= 2   # the right-most value normally sits in the right-most column

        scored.append((score, combo))

    best = max(score for score, _ in scored)
    winners = [combo for score, combo in scored if score == best]
    chosen = max(winners)   # on a tie, prefer the right-aligned placement

    return {kinds[index]: token for token, index in zip(run, chosen)}, len(winners) > 1


# A one- or two-digit token ('7', '7.') after the last money cell may be a
# scan speck that OCR read as a digit.
_SPECK_NUMBER = re.compile(r"\d{1,2}[.,]?")


def _row_consistent(row: _ParsedRow) -> bool:
    """quantity x unit price = line total, all three read."""

    quantity = _parse_quantity(row.values.get("quantity") or "")
    price = _parse_amount(row.values.get("unit_price") or "")
    total = _parse_amount(row.values.get("line_total") or "")

    return None not in (quantity, price, total) and (
        abs(quantity * price - total) <= Decimal("0.01")   # type: ignore[operator]
    )


def _parse_row(line: str, columns: tuple[str, ...]) -> _ParsedRow | None:
    """Read one table line; None when it holds no numeric cell."""

    tokens = _clean_row(line).split()

    # Scan specks after the last cell ('150.00 a'): one or two non-numeric
    # characters right of a number are never a cell.
    while (
        len(tokens) > 1
        and len(tokens[-1]) <= 2
        and not _is_number(tokens[-1])
        and not _is_placeholder(tokens[-1])
        and _is_number(tokens[-2])
    ):
        tokens.pop()

    row = _parse_tokens(tokens, line, columns)

    # 'Carton Box 10 15.00 150.00 7.': a speck read as a digit shifts every
    # cell one column left. Drop it only when the row is inconsistent with it
    # and consistent (quantity x unit price = line total) without it.
    if (
        row is not None
        and len(tokens) > 3
        and _SPECK_NUMBER.fullmatch(tokens[-1])
        and _MONEY_2DP.fullmatch(tokens[-2])
        and not _row_consistent(row)
    ):
        shorter = _parse_tokens(tokens[:-1], line, columns)

        if shorter is not None and _row_consistent(shorter):
            return shorter

    return row


def _parse_tokens(tokens: list[str], line: str, columns: tuple[str, ...]) -> _ParsedRow | None:
    split = columns.index("description")
    leading, trailing = columns[:split], columns[split + 1:]
    values: dict[str, str | None] = {}
    position = 0

    for kind in leading:
        if position >= len(tokens):
            break

        token = tokens[position]

        if kind in _NUMERIC or kind == "skip":
            if _is_number(token) or _is_placeholder(token):
                values[kind] = None if _is_placeholder(token) else token
                position += 1
        else:   # an identifier column left of the description
            position += 1

    rest = tokens[position:]
    numeric_kinds = [kind for kind in trailing if kind in _NUMERIC or kind == "skip"]
    code_columns = sum(kind == "code" for kind in trailing)

    run: list[str] = []
    end = len(rest)

    while end > 0 and len(run) < len(numeric_kinds) and (
        _is_number(rest[end - 1]) or _is_placeholder(rest[end - 1])
    ):
        run.insert(0, rest[end - 1])
        end -= 1

    description_tokens = rest[:end]

    for _ in range(code_columns):
        if len(description_tokens) > 1:
            description_tokens.pop()

    placed, ambiguous = _assign(run, numeric_kinds) if run else ({}, False)

    for kind, token in placed.items():
        values[kind] = None if _is_placeholder(token) else token

    numbers = [token for kind, token in values.items() if token is not None and kind != "skip"]

    if not numbers:
        return None

    missing = [kind for kind in columns if kind in _NUMERIC and values.get(kind) is None]
    unreadable: tuple[str, ...] = ()

    if missing and description_tokens and _MISREAD_DIGITS.fullmatch(
        description_tokens[-1].strip(_CELL_NOISE + "()[]") or "-"   # "i)" for "5"
    ):
        # A digit cell OCR could not read ('io' for '10'): not part of the text.
        description_tokens.pop()
        unreadable = tuple(missing)

    if missing and not any(_MONEY_2DP.fullmatch(token) for token in numbers):
        return None   # 'Bolt M8 x 40' is text, not a row with one value

    description = clean_description(" ".join(description_tokens)) or None

    if description is None and len(numbers) < 2:
        return None

    return _ParsedRow(
        values=values,
        description=description,
        line=line,
        ambiguous=ambiguous,
        unreadable=unreadable,
    )


def _is_summary(row: _ParsedRow) -> bool:
    # 'Net Amount:' / 'Less Discount:' - a trailing label colon does not make it an item.
    # Bilingual labels ('الإجمالي الفرعي / Sub Total', 'Less Discount / الخصم:') are a
    # summary row when one of their ' / '-separated halves is a summary label.
    description = row.description or ""
    parts = [description] + (description.split(" / ") if " / " in description else [])
    for part in parts:
        label = part.strip().strip(":-").strip()
        if label and _SUMMARY_DESCRIPTION.fullmatch(label):
            return True
    return False


# Arabic column names of a bilingual heading's second line ('الوصف  الكمية  سعر الوحدة  الإجمالي').
_AR_HEADING_WORDS = frozenset({
    "الوصف", "البيان", "الصنف",
    "البند", "الكمية", "العدد",
    "سعر", "السعر", "الوحدة",
    "الإجمالي", "الاجمالي",
    "المبلغ", "القيمة", "المجموع",
})


def _arabic_heading(line: str) -> bool:
    """An Arabic-only line of column names (the second line of a bilingual heading).
    At least two column names are required, so a wrapped Arabic description is
    never taken for one."""

    text = unicodedata.normalize("NFKC", line)
    if any(ch.isdigit() for ch in text) or any(ch.isascii() and ch.isalpha() for ch in text):
        return False
    return sum(word in _AR_HEADING_WORDS for word in text.split()) >= 2


def _bilingual_summary(line: str) -> bool:
    """A bilingual summary label line that is not a parsable row, e.g.
    'الإجمالي الفرعي:57,646.49 / Net Amount' where the amount is glued to the
    Arabic label. One of its '/'-separated parts, digits and punctuation removed,
    is a summary label, so the table has ended; it must never be joined to the
    last item as wrapped description text."""

    if "/" not in line:
        return False
    for part in line.split("/"):
        label = " ".join(re.sub(r"[\d.,:;()%\-]+", " ", part).split())
        if label and label.isascii() and _SUMMARY_DESCRIPTION.fullmatch(label):
            return True
    return False


def _fragment(line: str) -> bool:
    """A text-only line that may be part of a wrapped description."""

    return (
        sum(char.isalpha() for char in line) >= 2
        and len(line) <= 80
        and not _structural(line)
    )


def _starts_continuation(text: str | None) -> bool:
    return text is None or bool(_CONTINUATION_START.match(text.lstrip()))


# ----------------------------------------------------------------------
# Table assembly
# ----------------------------------------------------------------------

def _attach_fragments(events: list[tuple[str, object]]) -> list[_ParsedRow]:
    """Join text-only lines to the rows they belong to (see module docstring)."""

    rows = [payload for kind, payload in events if kind == "row"]

    if not rows:
        return []

    # Alignment evidence, judged per run of text lines between rows. A text
    # line that itself starts like a continuation ('with ...', lower case)
    # continues the row above; that is stronger evidence than a row starting
    # in lower case, which OCR also produces by misreading a capital.
    bottom = top = False
    previous_row: _ParsedRow | None = None
    run: list[str] = []

    for kind, payload in events:
        if kind == "text":
            run.append(str(payload))
            continue

        if run and previous_row is not None and _CONTINUATION_START.match(run[0]):
            top = True
        elif kind == "row" and run:
            row = payload   # type: ignore[assignment]
            if previous_row is None or _starts_continuation(row.description):
                bottom = True
        elif kind == "break" and run and previous_row is not None:
            top = True

        if kind == "row" and payload.description is None:   # type: ignore[union-attr]
            bottom = True

        previous_row = payload if kind == "row" else None   # type: ignore[assignment]
        run = []

    if run and previous_row is not None:
        top = True

    mode = "bottom" if bottom and not top else ("top" if top and not bottom else "auto")

    pending: list[str] = []
    previous: _ParsedRow | None = None

    for kind, payload in events:
        if kind == "text":
            pending.append(str(payload))
            continue

        if kind == "break":
            if pending and previous is not None and mode != "bottom":
                previous.suffix.extend(pending)
            pending, previous = [], None
            continue

        row = payload   # type: ignore[assignment]

        if pending:
            if mode == "bottom" or previous is None:
                to_next = True
            elif mode == "top" or _CONTINUATION_START.match(pending[0]):
                to_next = False
            else:
                to_next = _starts_continuation(row.description)

            if to_next:
                row.prefix.extend(pending)
            else:
                previous.suffix.extend(pending)

            pending = []

        previous = row

    if pending and previous is not None and mode != "bottom":
        previous.suffix.extend(pending)

    return rows   # type: ignore[return-value]


def _candidate(row: _ParsedRow, warnings: list[str]) -> LineItemCandidate | None:
    quantity_token = row.values.get("quantity")
    price_token = row.values.get("unit_price")
    total_token = row.values.get("line_total")

    quantity = _parse_quantity(quantity_token) if quantity_token else None
    unit_price = _parse_amount(price_token) if price_token else None
    line_total = _parse_amount(total_token) if total_token else None

    if quantity is not None and quantity <= 0:
        warnings.append("LINE_ITEM_SKIPPED:NON_POSITIVE_QUANTITY")
        return None

    if any(value is not None and value < 0 for value in (unit_price, line_total)):
        warnings.append("LINE_ITEM_SKIPPED:NEGATIVE_AMOUNT")
        return None

    parts = [clean_description(" ".join(_clean_row(text).split())) for text in row.prefix]
    parts.append(row.description or "")
    parts.extend(clean_description(" ".join(_clean_row(text).split())) for text in row.suffix)
    description = clean_description(" ".join(part for part in parts if part)) or None

    values = {
        "description": description,
        "quantity": str(quantity) if quantity is not None else None,
        "unit_price": _format_money(unit_price) if unit_price is not None else None,
        "line_total": _format_money(line_total) if line_total is not None else None,
    }
    missing = tuple(name for name in ITEM_FIELDS if values[name] is None)

    calculation_matches = (
        None not in (quantity, unit_price, line_total)
        and abs(quantity * unit_price - line_total) <= Decimal("0.01")   # type: ignore[operator]
    )

    return LineItemCandidate(
        description=values["description"],
        quantity=values["quantity"],
        unit_price=values["unit_price"],
        line_total=values["line_total"],
        evidence="\n".join([*row.prefix, row.line, *row.suffix]),
        calculation_matches=calculation_matches,
        missing=missing,
        unreadable=tuple(name for name in row.unreadable if values[name] is None),
        wrapped=bool(row.prefix or row.suffix),
        ambiguous=row.ambiguous and bool(missing),
        adjacent_unread=row.adjacent_unread,
    )


def extract_line_items_detailed(text: str) -> LineItemsResult:
    """Rows of the first item table in ``text`` plus warnings about rows not returned."""

    result = LineItemsResult()
    columns: tuple[str, ...] | None = None
    events: list[tuple[str, object]] = []
    last_row: _ParsedRow | None = None
    unread_pending = False

    for raw in text.splitlines():
        line = raw.strip()

        if not line:
            continue

        heading = parse_heading(line)

        if heading is not None:
            columns = heading
            events.append(("break", None))
            last_row, unread_pending = None, False
            continue

        if columns is None:
            continue

        if not events or events[-1][0] == "break":
            if _arabic_heading(line):
                continue   # bilingual heading, Arabic line: not an unreadable cell

        row = _parse_row(line, columns)

        if row is not None and _is_summary(row):
            break   # 'Total 10 1500.00', 'Invoice Total: 500.00'

        if row is not None and row.complete(columns):
            events.append(("row", row))
        elif END_PATTERN.match(line) or (row is None and _bilingual_summary(line)):
            break
        elif row is not None:
            events.append(("row", row))   # kept, flagged incomplete later
        elif _structural(line):
            events.append(("break", None))
            last_row, unread_pending = None, False
            continue
        elif _fragment(line):
            events.append(("text", line))
            continue
        elif any(char.isalnum() for char in line):
            # Neither a row nor description text, yet not pure scan noise:
            # a wrapped cell OCR could not read. Its neighbours are suspect.
            if last_row is not None:
                last_row.adjacent_unread = True
            unread_pending = True
            continue
        else:
            continue

        last_row = events[-1][1]   # type: ignore[assignment]
        if unread_pending:
            last_row.adjacent_unread = True
            unread_pending = False

    if columns is None:
        return result

    for row in _attach_fragments(events):
        candidate = _candidate(row, result.warnings)

        if candidate is not None:
            result.items.append(candidate)

    return result


def extract_line_items(text: str) -> list[LineItemCandidate]:
    """Rows of the first item table in ``text`` (see the module docstring).

    Each candidate carries its literal source line(s) as evidence and a
    quantity x unit price = line total check.
    """

    return extract_line_items_detailed(text).items
