"""Financial consistency rules shared by validation and conflict resolution.

The relationships are deliberately not "one universal formula":

* a total equal to ``base - discount + tax`` is consistent, and so is a
  tax-inclusive total equal to ``base - discount``;
* when no subtotal was extracted, the sum of the rows stands in for it.

Only values that were actually extracted are compared; nothing is guessed.
"""
from __future__ import annotations

from decimal import Decimal

from ai.schemas import LineItem

# Money is compared to the cent.
MONEY_TOLERANCE = Decimal("0.01")


def rows_sum(items: list[LineItem]) -> Decimal | None:
    """Sum of line totals, or None unless every row has a line total."""

    totals = [item.line_total for item in items]

    if not totals or None in totals:
        return None

    return sum(Decimal(total) for total in totals)


def total_is_consistent(
    base: Decimal,
    discount: str | None,
    tax: str | None,
    total: str,
) -> bool:
    """total == base - discount + tax, or a tax-inclusive base - discount."""

    net = base - Decimal(discount or "0")
    accepted = (net + Decimal(tax or "0"), net)

    return any(abs(Decimal(total) - value) <= MONEY_TOLERANCE for value in accepted)


def amount_mismatches(
    *,
    subtotal: str | None,
    tax: str | None,
    discount: str | None,
    total: str | None,
    items: list[LineItem],
) -> list[str]:
    """Warning codes for amounts that contradict each other.

    ITEMS_SUBTOTAL_MISMATCH: the rows do not add up to the subtotal.
    HEADER_TOTAL_MISMATCH: subtotal - discount + tax is not the total.
    ITEMS_TOTAL_MISMATCH: no subtotal, and rows - discount + tax is not the total.
    """

    warnings: list[str] = []
    summed = rows_sum(items)

    if subtotal is not None:
        if summed is not None and abs(summed - Decimal(subtotal)) > MONEY_TOLERANCE:
            warnings.append("ITEMS_SUBTOTAL_MISMATCH")

        if total is not None and not total_is_consistent(
            Decimal(subtotal), discount, tax, total
        ):
            warnings.append("HEADER_TOTAL_MISMATCH")

    elif (
        summed is not None
        and total is not None
        and not total_is_consistent(summed, discount, tax, total)
    ):
        warnings.append("ITEMS_TOTAL_MISMATCH")

    return warnings


def row_is_consistent(
    quantity: str | None,
    unit_price: str | None,
    line_total: str | None,
) -> bool:
    """quantity x unit_price == line_total (all three must be present)."""

    if quantity is None or unit_price is None or line_total is None:
        return False

    return abs(
        Decimal(quantity) * Decimal(unit_price) - Decimal(line_total)
    ) <= MONEY_TOLERANCE
