
"""First-pass rule-based line-item extraction for DocFlow AI.

Supports simple, text-based invoice/PO tables with columns:
Description | Quantity | Unit Price | Line Total

Does not use Gemini or perform OCR.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from ai.rules_extractor import canonical_money


# Match common line-item table headings.
HEADER_PATTERN = re.compile(
    r"\b(?:description|item|product)\b"
    r".*\b(?:qty|quantity)\b"
    r".*\b(?:unit\s*price|price)\b"
    r".*\b(?:total|amount)\b",
    re.IGNORECASE,
)

# One monetary token in US ('1,250.50'), European ('1.250,50', '250,00') or
# plain ('1250') notation. Interpretation is left to canonical_money().
_AMOUNT = r"(?:\d{1,3}(?:[,.]\d{3})+|\d+)(?:[.,]\d{1,2})?"

# Match a row ending in quantity, unit price, and line total.
ROW_PATTERN = re.compile(
    r"^\s*"
    r"(?P<description>.+?)"
    r"\s+"
    r"(?P<quantity>\d+(?:\.\d+)?)"
    r"\s+"
    rf"(?P<unit_price>{_AMOUNT})"
    r"\s+"
    rf"(?P<line_total>{_AMOUNT})"
    r"\s*$"
)

# Delimiter noise that sticks to the edges of a cell's text, e.g. 'Power
# Adapter,' or '"Power Adapter -'. Only the edges are touched, so punctuation
# inside a description ('USB-C Cable', 'Co. Ltd') is preserved.
_CELL_NOISE = " \t,;:.|_~'\"`‘’“”«»•·¦°-–—"

# Scan specks that OCR reads as punctuation. Inside a table row they are never
# content, whether they stand alone ('Adapter : 6') or touch a number
# ('15.00_', '4°', '75.00,').
_ROW_NOISE = ".,;:|_~'\"`‘’“”«»•·¦°©®"
_NOISY_NUMBER = re.compile(
    rf"^[{re.escape(_ROW_NOISE)}]*(\d[\d.,]*?\d|\d)[{re.escape(_ROW_NOISE)}]*$"
)

# Labels indicating that the table has ended. A stray mark before the label
# (scan noise) is tolerated.
END_PATTERN = re.compile(
    r"^\s*[^\w\s]{0,3}\s*(?:subtotal|sub\s+total|tax|vat|"
    r"discount|grand\s+total|total\s+amount|"
    r"amount\s+due|total)\s*[:\-]?\s",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class LineItemCandidate:
    """A line item extracted from the document text."""

    description: str
    quantity: str
    unit_price: str
    line_total: str
    evidence: str
    calculation_matches: bool


def _parse_amount(value: str) -> Decimal | None:
    """Convert a US- or European-formatted monetary token into Decimal."""

    normalized = canonical_money(value)

    return None if normalized is None else Decimal(normalized)


def _parse_decimal(value: str) -> Decimal | None:
    """Convert numeric text into Decimal safely."""

    try:
        number = Decimal(value.replace(",", ""))

        if not number.is_finite():
            return None

        return number

    except (InvalidOperation, ValueError):
        return None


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

    for token in line.split():
        if all(char in _ROW_NOISE for char in token):
            continue

        number = _NOISY_NUMBER.match(token)
        kept.append(number.group(1) if number else token)

    return " ".join(kept)


def _format_money(value: Decimal) -> str:
    """Normalize a monetary value to two decimals."""

    return f"{value:.2f}"


def extract_line_items(text: str) -> list[LineItemCandidate]:
    """Extract rows from a simple invoice or PO table.

    The table must have a recognizable header, followed by rows
    ending with quantity, unit price, and line total.

    The function returns candidates with source evidence and
    a basic arithmetic consistency check.
    """

    items: list[LineItemCandidate] = []
    inside_table = False

    for line in text.splitlines():
        line = line.strip()

        if not line:
            continue

        # Look for the beginning of the item table.
        if HEADER_PATTERN.search(line):
            inside_table = True
            continue

        if not inside_table:
            continue

        # Stop when summary totals begin.
        if END_PATTERN.match(line):
            break

        match = ROW_PATTERN.match(_clean_row(line))

        if not match:
            continue

        description = clean_description(match.group("description"))

        quantity = _parse_decimal(
            match.group("quantity")
        )
        unit_price = _parse_amount(
            match.group("unit_price")
        )
        line_total = _parse_amount(
            match.group("line_total")
        )

        if (
            not description
            or quantity is None
            or unit_price is None
            or line_total is None
        ):
            continue

        # Reject invalid or negative financial quantities.
        if quantity <= 0 or unit_price < 0 or line_total < 0:
            continue

        expected_total = quantity * unit_price

        calculation_matches = (
            abs(expected_total - line_total) <= Decimal("0.01")
        )

        items.append(
            LineItemCandidate(
                description=description,
                quantity=str(quantity),
                unit_price=_format_money(unit_price),
                line_total=_format_money(line_total),
                evidence=line,
                calculation_matches=calculation_matches,
            )
        )

    return items
