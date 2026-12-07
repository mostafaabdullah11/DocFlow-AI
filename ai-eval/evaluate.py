"""Comprehensive, reproducible evaluation of DocFlow AI (AI-01 deliverable).

Runs the real pipeline on every document in ai-eval/documents that has a
ground-truth file, and reports:

* per-field metrics for every header field and every line-item cell, with
  the sample count behind each number;
* header accuracy / precision / recall, row precision / recall / F1, line-item
  field accuracy, and the complete-document success rate;
* the same summary split by format (PDF / PNG / JPG) and document type;
* every wrong or missing value attributed to OCR (the true value is not in
  the recognized text) or to extraction (it is, but was not picked);
* how often a wrong value was nevertheless an unflagged SUCCESS (safety);
* heuristic confidence against observed correctness.

Outputs (real predictions, never edited by hand):

    ai-eval/results/evaluation_<mode>.json      full report
    ai-eval/results/evaluation_<mode>.md        human-readable summary
    ai-eval/results/predictions/<mode>/<doc>.json   each ExtractionResult

Metric definitions are in docs/ai/evaluation.md. Ground truth is only read for
scoring; it is never an input to extraction.

Run from the project root:

    python ai-eval/evaluate.py                    # Rules only, offline, deterministic
    python ai-eval/evaluate.py --mode hybrid      # live Gemini: explicit opt-in, see README
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from ai.evaluation import HEADER_FIELDS, evaluate_header, load_ground_truth, value_in_text  # noqa: E402
from ai.line_items_evaluation import ITEM_FIELDS, evaluate_line_items  # noqa: E402
from ai.pipeline import failed_result, process_extracted_text  # noqa: E402
from ai.errors import DocumentError, OCRError  # noqa: E402
from ai.schemas import DocumentType, ExtractionMode, Header, LineItem  # noqa: E402
from ai.text_extraction import extract_document_text  # noqa: E402

DOCUMENTS_DIR = PROJECT_ROOT / "ai-eval" / "documents"
GROUND_TRUTH_DIR = PROJECT_ROOT / "ai-eval" / "ground_truth"
RESULTS_DIR = PROJECT_ROOT / "ai-eval" / "results"
SUPPORTED = {".pdf", ".png", ".jpg", ".jpeg"}
FORMATS = {".pdf": "PDF", ".png": "PNG", ".jpg": "JPG", ".jpeg": "JPG"}
CONFIDENCE_BUCKETS = ((0.0, 0.5), (0.5, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.01))
# The Backend's initial low-confidence threshold (validation_service,
# read-only reference). A wrong value scored at or above it is a
# "high-confidence error": nothing per-field would draw attention to it.
BACKEND_THRESHOLD = 0.80


def _ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def _f1(precision: float | None, recall: float | None) -> float | None:
    if precision is None or recall is None:
        return None
    return round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0


def _documents(only: list[str] | None) -> list[Path]:
    return [
        path for path in sorted(DOCUMENTS_DIR.iterdir())
        if path.suffix.lower() in SUPPORTED
        and (GROUND_TRUTH_DIR / f"{path.stem}.json").is_file()
        and (only is None or path.stem in only)
    ]


def _attribute(key: str, truth_value: str | None, text: str) -> str:
    """OCR_ERROR when the true value is not in the text, else EXTRACTION_ERROR."""

    return "EXTRACTION_ERROR" if value_in_text(key, truth_value, text) else "OCR_ERROR"


def evaluate_document(path: Path, mode: str, llm=None, *, truth_path: Path | None = None,
                      label: str | None = None) -> tuple[dict, dict]:
    """(per-document record, serialized prediction) for one document.

    ``truth_path`` defaults to the ground truth of the same stem; the stress
    evaluation passes the original's ground truth for a degraded copy.
    """

    truth = load_ground_truth(truth_path or GROUND_TRUTH_DIR / f"{path.stem}.json")
    document_type = DocumentType(truth["document_type"])
    expected_header = Header.model_validate(truth["header"])
    expected_items = [LineItem.model_validate(item) for item in truth["items"]]

    started = time.perf_counter()
    try:
        text_result = extract_document_text(path)
        text = text_result.text
        result = process_extracted_text(text_result, document_type, mode=mode, llm=llm)
        text_source = text_result.text_source
    except (DocumentError, OCRError) as exc:
        text, text_source = "", "NONE"
        result = failed_result(document_type, ExtractionMode(mode.upper()), exc.code)
    latency_ms = int((time.perf_counter() - started) * 1000)

    header = evaluate_header(result.header, expected_header)
    rows = evaluate_line_items(result.items, expected_items)

    errors = []
    for name, detail in header["details"].items():
        if detail["status"] in ("WRONG", "MISSING"):
            errors.append({
                "field": f"header.{name}", "status": detail["status"],
                "expected": detail["expected"], "predicted": detail["predicted"],
                "cause": _attribute(f"header.{name}", detail["expected"], text),
            })
        elif detail["status"] == "UNEXPECTED":
            errors.append({
                "field": f"header.{name}", "status": "UNEXPECTED",
                "expected": None, "predicted": detail["predicted"],
                "cause": "EXTRACTION_ERROR",
            })

    for row in rows["details"]:
        index = row["line_no"] - 1
        if row["status"] == "MISSING":
            truth_row = truth["items"][index]
            for name in ITEM_FIELDS:
                errors.append({
                    "field": f"items.{index}.{name}", "status": "MISSING",
                    "expected": truth_row[name], "predicted": None,
                    "cause": _attribute(f"items.{index}.{name}", truth_row[name], text),
                })
        for name, detail in row["fields"].items():
            if not detail["matches"]:
                status = "MISSING" if detail["predicted"] is None else "WRONG"
                errors.append({
                    "field": f"items.{index}.{name}", "status": status,
                    "expected": detail["expected"], "predicted": detail["predicted"],
                    "cause": _attribute(f"items.{index}.{name}", detail["expected"], text),
                })

    fully_correct = (
        header["wrong"] == header["missing"] == header["unexpected"] == 0
        and rows["correct_rows"] == rows["expected_rows"] == rows["predicted_rows"]
    )
    metadata = result.extraction
    confidence = _confidence_records(result, header, rows)

    record = {
        "name": label or path.stem,
        "file": path.name,
        "format": FORMATS[path.suffix.lower()],
        "document_type": document_type.value,
        "text_source": text_source,
        "outcome": result.outcome.value,
        "review_required": bool(metadata and metadata.review_required),
        "review_reasons": list(metadata.review_reasons) if metadata else [],
        "execution": metadata.execution.value if metadata else None,
        "latency_ms": latency_ms,
        "fully_correct": fully_correct,
        "unflagged_wrong_success": (
            not fully_correct
            and result.outcome.value == "SUCCESS"
            and not (metadata and metadata.review_required)
        ),
        "header": {key: header[key] for key in ("correct", "wrong", "missing", "unexpected", "both_absent")}
        | {"fields": header["details"]},
        "items": {key: rows[key] for key in (
            "expected_rows", "predicted_rows", "correct_rows", "wrong_rows",
            "missing_rows", "unexpected_rows", "field_correct", "field_total",
        )} | {"rows": rows["details"]},
        "errors": errors,
        "warnings": list(result.warnings),
        "high_confidence_errors": [
            {"field": key, "predicted": predicted, "score": score}
            for score, correct, key, predicted in confidence
            if not correct and score >= BACKEND_THRESHOLD
        ],
        "confidence": [(score, correct) for score, correct, _, _ in confidence],
    }

    return record, result.model_dump(mode="json")


def _confidence_records(result, header, rows) -> list[tuple[float, bool, str, str]]:
    """(score, value was correct, field, predicted) for every scored, evaluated value."""

    records = []
    for name, detail in header["details"].items():
        key = f"header.{name}"
        score = result.field_confidence.get(key)
        if score is not None and detail["predicted"] is not None:
            records.append((score, detail["status"] == "CORRECT", key, detail["predicted"]))
    for row in rows["details"]:
        for name, detail in row.get("fields", {}).items():
            key = f"items.{row['line_no'] - 1}.{name}"
            score = result.field_confidence.get(key)
            if score is not None and detail["predicted"] is not None:
                records.append((score, detail["matches"], key, detail["predicted"]))
    return records


def summarize(records: list[dict]) -> dict:
    """Aggregate metrics over a list of per-document records."""

    n = len(records)
    per_field = {}

    for name in HEADER_FIELDS:
        counts = Counter(record["header"]["fields"][name]["status"] for record in records)
        correct, wrong = counts["CORRECT"], counts["WRONG"]
        missing, unexpected, absent = counts["MISSING"], counts["UNEXPECTED"], counts["BOTH_ABSENT"]
        per_field[name] = {
            "documents": n,
            "expected": correct + wrong + missing,
            "correct": correct, "wrong": wrong, "missing": missing,
            "unexpected": unexpected, "both_absent": absent,
            "accuracy": _ratio(correct + absent, n),
            "accuracy_when_present": _ratio(correct, correct + wrong + missing),
            "precision": _ratio(correct, correct + wrong + unexpected),
        }

    item_fields = {}
    for name in ITEM_FIELDS:
        correct = total = 0
        for record in records:
            for row in record["items"]["rows"]:
                if row["status"] == "UNEXPECTED":
                    continue
                total += 1
                correct += bool(row["fields"]) and row["fields"][name]["matches"]
        item_fields[name] = {"expected_rows": total, "correct": correct,
                             "accuracy": _ratio(correct, total)}

    h = Counter()
    i = Counter()
    for record in records:
        h.update({k: record["header"][k] for k in ("correct", "wrong", "missing", "unexpected")})
        i.update({k: record["items"][k] for k in (
            "expected_rows", "predicted_rows", "correct_rows", "field_correct", "field_total")})

    header_expected = h["correct"] + h["wrong"] + h["missing"]
    header_predicted = h["correct"] + h["wrong"] + h["unexpected"]
    row_precision = _ratio(i["correct_rows"], i["predicted_rows"])
    row_recall = _ratio(i["correct_rows"], i["expected_rows"])
    errors = [error for record in records for error in record["errors"]]

    return {
        "documents": n,
        "documents_fully_correct": sum(record["fully_correct"] for record in records),
        "complete_document_success_rate": _ratio(
            sum(record["fully_correct"] for record in records), n),
        "outcomes": dict(Counter(record["outcome"] for record in records)),
        "review_required_documents": sum(record["review_required"] for record in records),
        "unflagged_wrong_successes": sum(record["unflagged_wrong_success"] for record in records),
        "high_confidence_errors": sum(
            len(record.get("high_confidence_errors", ())) for record in records),
        "header": {
            "expected_fields": header_expected,
            "correct": h["correct"], "wrong": h["wrong"],
            "missing": h["missing"], "unexpected": h["unexpected"],
            "accuracy": _ratio(h["correct"], header_expected),
            "precision": _ratio(h["correct"], header_predicted),
            "recall": _ratio(h["correct"], header_expected),
        },
        "line_items": {
            "expected_rows": i["expected_rows"],
            "predicted_rows": i["predicted_rows"],
            "correct_rows": i["correct_rows"],
            "row_precision": row_precision,
            "row_recall": row_recall,
            "row_f1": _f1(row_precision, row_recall),
            "field_correct": i["field_correct"],
            "field_total": i["field_total"],
            "field_accuracy": _ratio(i["field_correct"], i["field_total"]),
        },
        "per_field": per_field,
        "per_item_field": item_fields,
        "error_causes": dict(Counter(error["cause"] for error in errors)),
    }


def confidence_table(records: list[dict]) -> list[dict]:
    pairs = [pair for record in records for pair in record["confidence"]]
    table = []
    for low, high in CONFIDENCE_BUCKETS:
        bucket = [correct for score, correct in pairs if low <= score < high]
        table.append({
            "range": f"[{low:.2f}, {min(high, 1.0):.2f}{']' if high > 1 else ')'}",
            "values": len(bucket),
            "correct": sum(bucket),
            "observed_accuracy": _ratio(sum(bucket), len(bucket)),
        })
    return table


def run(mode: str = "rules_only", llm=None, only: list[str] | None = None,
        results_dir: Path = RESULTS_DIR) -> dict:
    if mode == "rules_only":
        os.environ["DOCFLOW_ENABLE_LLM"] = "0"

    predictions_dir = results_dir / "predictions" / mode
    predictions_dir.mkdir(parents=True, exist_ok=True)
    records = []

    for path in _documents(only):
        record, prediction = evaluate_document(path, mode, llm)
        records.append(record)
        (predictions_dir / f"{path.stem}.json").write_text(
            json.dumps(prediction, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    by_format = defaultdict(list)
    by_type = defaultdict(list)
    for record in records:
        by_format[record["format"]].append(record)
        by_type[record["document_type"]].append(record)

    report = {
        "dataset": "synthetic DocFlow AI evaluation fixtures (ai-eval/documents)",
        "mode": mode.upper(),
        "summary": summarize(records),
        "by_format": {key: summarize(value) for key, value in sorted(by_format.items())},
        "by_document_type": {key: summarize(value) for key, value in sorted(by_type.items())},
        "confidence_vs_correctness": confidence_table(records),
        "documents": [{k: v for k, v in record.items() if k != "confidence"} for record in records],
    }

    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / f"evaluation_{mode}.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (results_dir / f"evaluation_{mode}.md").write_text(render_markdown(report), encoding="utf-8")

    return report


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def render_markdown(report: dict) -> str:
    s = report["summary"]
    lines = [
        f"# DocFlow AI evaluation - {report['mode']}",
        "",
        "Generated by `python ai-eval/evaluate.py`; real predictions on synthetic fixtures.",
        "Definitions: docs/ai/evaluation.md. Scores are heuristic, not calibrated probabilities.",
        "",
        "## Summary",
        "",
        "| Metric | Value | Sample |",
        "|---|---:|---|",
        f"| Complete-document success rate | {_pct(s['complete_document_success_rate'])} "
        f"| {s['documents_fully_correct']}/{s['documents']} documents |",
        f"| Header accuracy (= recall) | {_pct(s['header']['accuracy'])} "
        f"| {s['header']['correct']}/{s['header']['expected_fields']} expected fields |",
        f"| Header precision | {_pct(s['header']['precision'])} "
        f"| {s['header']['correct']} correct of "
        f"{s['header']['correct'] + s['header']['wrong'] + s['header']['unexpected']} predicted |",
        f"| Row precision | {_pct(s['line_items']['row_precision'])} "
        f"| {s['line_items']['correct_rows']}/{s['line_items']['predicted_rows']} predicted rows |",
        f"| Row recall | {_pct(s['line_items']['row_recall'])} "
        f"| {s['line_items']['correct_rows']}/{s['line_items']['expected_rows']} expected rows |",
        f"| Row F1 | {_pct(s['line_items']['row_f1'])} | |",
        f"| Line-item field accuracy | {_pct(s['line_items']['field_accuracy'])} "
        f"| {s['line_items']['field_correct']}/{s['line_items']['field_total']} cells |",
        f"| Wrong results reported as unflagged SUCCESS | {s['unflagged_wrong_successes']} "
        f"| of {s['documents']} documents |",
        f"| Wrong values scored >= {BACKEND_THRESHOLD:.2f} (high-confidence errors) "
        f"| {s['high_confidence_errors']} | Backend low-confidence threshold |",
        "",
        f"Outcomes: {s['outcomes']}. Review required: {s['review_required_documents']} documents. "
        f"Error causes: {s['error_causes'] or 'none'}.",
        "",
        "## Per header field",
        "",
        "| Field | Accuracy (all docs) | Accuracy when present | Precision | Correct | Wrong | Missing | Unexpected | Absent (both) | Docs |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, m in s["per_field"].items():
        lines.append(
            f"| {name} | {_pct(m['accuracy'])} | {_pct(m['accuracy_when_present'])} | "
            f"{_pct(m['precision'])} | {m['correct']} | {m['wrong']} | {m['missing']} | "
            f"{m['unexpected']} | {m['both_absent']} | {m['documents']} |")
    lines += ["", "## Per line-item field", "",
              "| Field | Accuracy | Correct / expected rows |", "|---|---:|---|"]
    for name, m in s["per_item_field"].items():
        lines.append(f"| {name} | {_pct(m['accuracy'])} | {m['correct']}/{m['expected_rows']} |")

    lines += ["", "## By format", "",
              "| Format | Docs | Fully correct | Header accuracy | Row recall | Row precision |",
              "|---|---:|---:|---:|---:|---:|"]
    for key, m in report["by_format"].items():
        lines.append(
            f"| {key} | {m['documents']} | {m['documents_fully_correct']} | "
            f"{_pct(m['header']['accuracy'])} | {_pct(m['line_items']['row_recall'])} | "
            f"{_pct(m['line_items']['row_precision'])} |")

    lines += ["", "## By document type", "",
              "| Type | Docs | Fully correct | Header accuracy | Row F1 |", "|---|---:|---:|---:|---:|"]
    for key, m in report["by_document_type"].items():
        lines.append(f"| {key} | {m['documents']} | {m['documents_fully_correct']} | "
                     f"{_pct(m['header']['accuracy'])} | {_pct(m['line_items']['row_f1'])} |")

    lines += ["", "## Confidence against observed correctness", "",
              "Heuristic scores, not probabilities. Small samples.", "",
              "| Score range | Values | Correct | Observed accuracy |", "|---|---:|---:|---:|"]
    for row in report["confidence_vs_correctness"]:
        lines.append(f"| {row['range']} | {row['values']} | {row['correct']} | "
                     f"{_pct(row['observed_accuracy'])} |")

    lines += ["", "## Documents", "",
              "| Document | Format | Text | Outcome | Review | Fully correct | Errors (cause) |",
              "|---|---|---|---|---|---|---|"]
    for record in report["documents"]:
        causes = Counter(error["cause"] for error in record["errors"])
        lines.append(
            f"| {record['name']} | {record['format']} | {record['text_source']} | "
            f"{record['outcome']} | {'yes' if record['review_required'] else 'no'} | "
            f"{'yes' if record['fully_correct'] else 'no'} | "
            f"{', '.join(f'{k}={v}' for k, v in causes.items()) or '-'} |")

    confident = [(record["name"], error) for record in report["documents"]
                 for error in record.get("high_confidence_errors", ())]
    lines += ["", f"## Wrong values scored >= {BACKEND_THRESHOLD:.2f}", ""]
    if confident:
        lines += ["| Document | Field | Predicted | Score |", "|---|---|---|---:|"]
        lines += [f"| {name} | {error['field']} | {error['predicted']} | {error['score']:.2f} |"
                  for name, error in confident]
    else:
        lines.append("None.")

    wrong = [(record["name"], error) for record in report["documents"] for error in record["errors"]]
    if wrong:
        lines += ["", "## Every error", "", "| Document | Field | Expected | Predicted | Cause |",
                  "|---|---|---|---|---|"]
        for name, error in wrong:
            lines.append(f"| {name} | {error['field']} | {error['expected']} | "
                         f"{error['predicted']} | {error['cause']} |")

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--mode", choices=["rules_only", "gemini_only", "hybrid"],
                        default="rules_only")
    parser.add_argument("--only", nargs="+", metavar="NAME")
    parser.add_argument("--cache", metavar="PATH", help="Gemini replay cache (live modes)")
    parser.add_argument("--env-file", metavar="PATH", help="live modes: .env to read")
    parser.add_argument("--results-dir", default=str(RESULTS_DIR))
    args = parser.parse_args(argv)

    llm = None
    if args.mode != "rules_only":
        from ai.batch_evaluation import build_live_model
        llm = build_live_model(args.env_file, args.cache)

    report = run(args.mode, llm=llm, only=args.only, results_dir=Path(args.results_dir))
    s = report["summary"]
    print(f"DocFlow AI evaluation ({report['mode']}): {s['documents']} documents")
    print(f"  fully correct          {s['documents_fully_correct']}/{s['documents']}"
          f" ({_pct(s['complete_document_success_rate'])})")
    print(f"  header accuracy        {_pct(s['header']['accuracy'])}"
          f"  precision {_pct(s['header']['precision'])}")
    print(f"  rows P/R/F1            {_pct(s['line_items']['row_precision'])} / "
          f"{_pct(s['line_items']['row_recall'])} / {_pct(s['line_items']['row_f1'])}")
    print(f"  item field accuracy    {_pct(s['line_items']['field_accuracy'])}")
    print(f"  unflagged wrong SUCCESS {s['unflagged_wrong_successes']}")
    print(f"  wrong values >= {BACKEND_THRESHOLD:.2f}   {s['high_confidence_errors']}")
    print(f"  error causes           {s['error_causes'] or 'none'}")
    print(f"Results in {args.results_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
