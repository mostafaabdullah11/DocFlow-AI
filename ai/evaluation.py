
"""Evaluate DocFlow AI extraction against human-verified ground truth.

Run from the project root:
    python -m ai.evaluation
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from ai.pipeline import process_document
from ai.schemas import DocumentType, Header, LineItem
from ai.line_items_evaluation import evaluate_line_items


HEADER_FIELDS = (
    "number",
    "supplier_name",
    "date",
    "currency",
    "subtotal",
    "tax_amount",
    "discount_amount",
    "total_amount",
)


def load_ground_truth(file_path: str | Path) -> dict:
    """Load and validate ground truth data."""

    path = Path(file_path)

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError("Ground truth must be a JSON object")

    required = {"document_type", "header", "items"}

    if not required.issubset(data):
        raise ValueError(
            "Ground truth must contain document_type, header and items"
        )

    # Validate the document type.
    DocumentType(data["document_type"])

    # Validate expected header fields.
    Header.model_validate(data["header"])

    # Validate every expected line item.
    if not isinstance(data["items"], list):
        raise ValueError("Ground truth items must be a list")

    for item in data["items"]:
        LineItem.model_validate(item)

    return data


def evaluate_header(
    predicted: Header,
    expected: Header,
) -> dict:
    """Compare predicted header values against ground truth."""

    correct = 0
    wrong = 0
    missing = 0
    unexpected = 0
    both_absent = 0

    details = {}

    for field in HEADER_FIELDS:
        actual = getattr(predicted, field)
        truth = getattr(expected, field)

        if actual is None and truth is None:
            status = "BOTH_ABSENT"
            both_absent += 1

        elif actual is None:
            status = "MISSING"
            missing += 1

        elif truth is None:
            status = "UNEXPECTED"
            unexpected += 1

        elif actual == truth:
            status = "CORRECT"
            correct += 1

        else:
            status = "WRONG"
            wrong += 1

        details[field] = {
            "expected": truth,
            "predicted": actual,
            "status": status,
        }

    expected_count = correct + wrong + missing
    predicted_count = correct + wrong + unexpected

    accuracy = (
        correct / expected_count
        if expected_count else None
    )

    precision = (
        correct / predicted_count
        if predicted_count else None
    )

    recall = (
        correct / expected_count
        if expected_count else None
    )

    return {
        "correct": correct,
        "wrong": wrong,
        "missing": missing,
        "unexpected": unexpected,
        "both_absent": both_absent,
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "details": details,
    }


def value_in_text(field: str, value: str | None, text: str) -> bool:
    """Whether a ground-truth value can be read from the recognized text at all.

    Used to attribute an error: when the true value is not in the text, the
    OCR lost or misread it (an OCR error); when it is, the extraction failed
    to pick it (an extraction error). Amounts and dates are compared in
    canonical form, so '1.234,50' matches '1234.50' and '17.10.2026' matches
    '2026-10-17'. A heuristic, not proof: a value present elsewhere in the
    text (e.g. a line total equal to the subtotal) also counts as present.
    """

    from ai.hybrid_merge import _DATE_TOKEN, amount_values, squash
    from ai.rules_extractor import canonical_date

    if value is None:
        return True

    base = field.rsplit(".", 1)[-1]

    if base in {"subtotal", "tax_amount", "discount_amount", "total_amount",
                "unit_price", "line_total"}:
        return value in amount_values(text)

    if base == "date":
        return any(canonical_date(token) == value for token in _DATE_TOKEN.findall(text))

    if base == "quantity":
        return re.search(rf"(?<![\w.,]){re.escape(value)}(?![\w]|[.,]\d)", text) is not None

    return squash(value) in squash(text)


def format_percentage(value: float | None) -> str:
    """Format evaluation metrics for display."""

    if value is None:
        return "N/A"

    return f"{value:.2%}"


def main() -> None:
    """Evaluate header and line items for a sample document."""

    # Use Rules Only to keep this baseline offline.
    os.environ["DOCFLOW_ENABLE_LLM"] = "0"

    document_path = Path("sample_invoice.pdf")
    truth_path = Path(
        "ai-eval/ground_truth/sample_invoice.json"
    )

    # Step 1: Load human-verified ground truth.
    ground_truth = load_ground_truth(truth_path)

    document_type = DocumentType(
        ground_truth["document_type"]
    )

    expected_header = Header.model_validate(
        ground_truth["header"]
    )

    expected_items = [
        LineItem.model_validate(item)
        for item in ground_truth["items"]
    ]

    # Step 2: Run the actual extraction pipeline.
    result = process_document(
        document_path,
        document_type,
    )

    # Step 3: Evaluate header.
    header_metrics = evaluate_header(
        predicted=result.header,
        expected=expected_header,
    )

    # Step 4: Evaluate line items.
    item_metrics = evaluate_line_items(
        predicted=result.items,
        expected=expected_items,
    )

    # Step 5: Print header report.
    print("\nDOCFLOW AI EVALUATION REPORT")
    print("=" * 55)

    print("\n[1] HEADER EVALUATION")
    print("-" * 55)

    for field, detail in header_metrics["details"].items():
        print(
            f"{field}: {detail['status']}"
            f" | Expected={detail['expected']}"
            f" | Predicted={detail['predicted']}"
        )

    print("\nHeader Correct:", header_metrics["correct"])
    print("Header Wrong:", header_metrics["wrong"])
    print("Header Missing:", header_metrics["missing"])
    print("Header Unexpected:", header_metrics["unexpected"])

    print(
        "Header Accuracy:",
        format_percentage(header_metrics["accuracy"]),
    )

    print(
        "Header Precision:",
        format_percentage(header_metrics["precision"]),
    )

    print(
        "Header Recall:",
        format_percentage(header_metrics["recall"]),
    )

    # Step 6: Print line-item report.
    print("\n[2] LINE ITEMS EVALUATION")
    print("-" * 55)

    print("Expected Rows:", item_metrics["expected_rows"])
    print("Predicted Rows:", item_metrics["predicted_rows"])
    print("Correct Rows:", item_metrics["correct_rows"])
    print("Wrong Rows:", item_metrics["wrong_rows"])
    print("Missing Rows:", item_metrics["missing_rows"])
    print("Unexpected Rows:", item_metrics["unexpected_rows"])

    print(
        "Row Precision:",
        format_percentage(item_metrics["precision"]),
    )

    print(
        "Row Recall:",
        format_percentage(item_metrics["recall"]),
    )

    print(
        "Row F1:",
        format_percentage(item_metrics["f1"]),
    )

    print(
        "Item Field Accuracy:",
        format_percentage(item_metrics["field_accuracy"]),
    )

    for row in item_metrics["details"]:
        print(
            f"Row {row['line_no']}: {row['status']}"
        )

    print("\n" + "=" * 55)
    print("Document Outcome:", result.outcome.value)
    print("Evaluation completed.")


if __name__ == "__main__":
    main()
