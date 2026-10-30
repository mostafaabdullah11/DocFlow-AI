
"""Evaluate extracted line items against human-verified ground truth.

Phase 2 evaluation baseline:
- Match rows by line_no.
- Compare description, quantity, unit_price and line_total.
- Report exact-row precision, recall, F1 and field accuracy.
"""

from __future__ import annotations

from ai.schemas import LineItem


ITEM_FIELDS = (
    "description",
    "quantity",
    "unit_price",
    "line_total",
)


def _index_items(items: list[LineItem]) -> dict[int, LineItem]:
    """Index rows by line number and reject duplicates."""

    result = {}

    for item in items:
        if item.line_no in result:
            raise ValueError(
                f"Duplicate line number: {item.line_no}"
            )

        result[item.line_no] = item

    return result


def _safe_ratio(
    numerator: int,
    denominator: int,
) -> float | None:
    """Return a ratio or None when it cannot be calculated."""

    if denominator == 0:
        return None

    return numerator / denominator


def evaluate_line_items(
    predicted: list[LineItem],
    expected: list[LineItem],
) -> dict:
    """Compare extracted rows against expected rows.

    Rows are aligned by line_no in this first evaluation.

    A correct row requires all four item fields to match.
    Missing expected rows and incorrect values reduce recall.
    Extra predicted rows reduce precision.
    """

    predicted_by_no = _index_items(predicted)
    expected_by_no = _index_items(expected)

    correct_rows = 0
    wrong_rows = 0
    missing_rows = 0
    unexpected_rows = 0

    field_correct = 0
    field_total = 0

    details = []

    # Compare every expected row.
    for line_no, truth in sorted(expected_by_no.items()):
        actual = predicted_by_no.get(line_no)

        if actual is None:
            missing_rows += 1

            # Every populated expected field was missed.
            field_total += sum(
                getattr(truth, field) is not None
                for field in ITEM_FIELDS
            )

            details.append({
                "line_no": line_no,
                "status": "MISSING",
                "fields": {},
            })

            continue

        field_details = {}
        row_matches = True

        for field in ITEM_FIELDS:
            expected_value = getattr(truth, field)
            predicted_value = getattr(actual, field)

            matches = predicted_value == expected_value

            if expected_value is not None:
                field_total += 1

                if matches:
                    field_correct += 1

            # Extra values are also a row mismatch.
            if not matches:
                row_matches = False

            field_details[field] = {
                "expected": expected_value,
                "predicted": predicted_value,
                "matches": matches,
            }

        if row_matches:
            correct_rows += 1
            row_status = "CORRECT"
        else:
            wrong_rows += 1
            row_status = "WRONG"

        details.append({
            "line_no": line_no,
            "status": row_status,
            "fields": field_details,
        })

    # Detect predicted rows absent from ground truth.
    for line_no in sorted(predicted_by_no):
        if line_no not in expected_by_no:
            unexpected_rows += 1

            details.append({
                "line_no": line_no,
                "status": "UNEXPECTED",
                "fields": {},
            })

    # Exact-row metrics.
    precision = _safe_ratio(
        correct_rows,
        len(predicted),
    )

    recall = _safe_ratio(
        correct_rows,
        len(expected),
    )

    if precision is None or recall is None:
        f1 = None
    elif precision + recall == 0:
        f1 = 0.0
    else:
        f1 = (
            2 * precision * recall
            / (precision + recall)
        )

    field_accuracy = _safe_ratio(
        field_correct,
        field_total,
    )

    return {
        "expected_rows": len(expected),
        "predicted_rows": len(predicted),
        "correct_rows": correct_rows,
        "wrong_rows": wrong_rows,
        "missing_rows": missing_rows,
        "unexpected_rows": unexpected_rows,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "field_correct": field_correct,
        "field_total": field_total,
        "field_accuracy": field_accuracy,
        "details": details,
    }
