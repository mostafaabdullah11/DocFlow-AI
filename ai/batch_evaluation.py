
"""Batch evaluation for DocFlow AI.

Evaluates documents against matching ground-truth JSON files.

Run:
    python -m ai.batch_evaluation                      # rules only (offline)
    python -m ai.batch_evaluation --report ai-eval/reports/final_15.json
    python -m ai.batch_evaluation --mode hybrid        # live Gemini, see ai-eval/README.md
    python -m ai.batch_evaluation --mode gemini_only

Rules Only is the default and never contacts Gemini. The other modes use the
live API, count every API attempt in a ledger (--usage-log), stop at
--call-budget attempts, and share one Gemini response per document through a
replay cache (--cache) so a document is sent to the API once.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

from ai.llm_extractor import reset_usage, usage_snapshot
from ai.pipeline import process_document
from ai.evaluation import load_ground_truth, evaluate_header
from ai.line_items_evaluation import evaluate_line_items
from ai.schemas import DocumentType, ExtractionMode, Header, LineItem


PROJECT_ROOT = Path(__file__).resolve().parent.parent

DOCUMENTS_DIR = PROJECT_ROOT / "ai-eval" / "documents"
GROUND_TRUTH_DIR = PROJECT_ROOT / "ai-eval" / "ground_truth"

SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}


def percentage(numerator: int, denominator: int) -> str:
    """Format a percentage, handling an empty denominator."""

    if denominator == 0:
        return "N/A"

    return f"{numerator / denominator:.2%}"


def calculate_f1(
    precision: float | None,
    recall: float | None,
) -> float | None:
    """Calculate the harmonic mean of precision and recall."""

    if precision is None or recall is None:
        return None

    if precision + recall == 0:
        return 0.0

    return 2 * precision * recall / (precision + recall)


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _round(value: float | None) -> float | None:
    return round(value, 6) if value is not None else None


def evaluate_dataset(
    documents_dir: Path = DOCUMENTS_DIR,
    ground_truth_dir: Path = GROUND_TRUTH_DIR,
    *,
    mode: ExtractionMode | str = ExtractionMode.RULES_ONLY,
    llm=None,
    only: list[str] | None = None,
) -> dict:
    """Evaluate every supported document with matching ground truth.

    Returns {"summary": {...}, "documents": [...]} with aggregate metrics
    and per-document details. The default Rules Only mode is reproducible and
    never contacts an external service. `llm` injects a Gemini model object
    (for example the replay-cached live model); `only` restricts the run to
    the named documents. Ground truth is used only for scoring, never as an
    input to extraction.
    """

    mode = ExtractionMode(str(getattr(mode, "value", mode)).upper())

    if mode == ExtractionMode.RULES_ONLY:
        # Use a reproducible rules-only baseline.
        os.environ["DOCFLOW_ENABLE_LLM"] = "0"

    reset_usage()

    if not documents_dir.is_dir():
        raise FileNotFoundError(
            f"Evaluation documents folder not found: {documents_dir}"
        )

    header_totals = {
        "correct": 0,
        "wrong": 0,
        "missing": 0,
        "unexpected": 0,
        "both_absent": 0,
    }

    item_totals = {
        "expected_rows": 0,
        "predicted_rows": 0,
        "correct_rows": 0,
        "wrong_rows": 0,
        "missing_rows": 0,
        "unexpected_rows": 0,
        "field_correct": 0,
        "field_total": 0,
    }

    evaluated = 0
    skipped = 0
    failed = 0
    seen_names = set()
    by_type = {"INVOICE": 0, "PO": 0}
    records: list[dict] = []

    documents = sorted(
        path
        for path in documents_dir.iterdir()
        if path.is_file()
        and path.suffix.lower() in SUPPORTED_EXTENSIONS
        and (only is None or path.stem in only)
    )

    for document_path in documents:
        name = document_path.stem

        # Prevent two formats with the same filename
        # from being evaluated as one ground-truth sample.
        if name in seen_names:
            skipped += 1
            records.append({
                "name": name,
                "status": "SKIPPED",
                "reason": "duplicate document name",
            })
            continue

        seen_names.add(name)

        truth_path = ground_truth_dir / f"{name}.json"

        if not truth_path.is_file():
            skipped += 1
            records.append({
                "name": name,
                "status": "SKIPPED",
                "reason": "no ground truth",
            })
            continue

        try:
            truth = load_ground_truth(truth_path)

            document_type = DocumentType(
                truth["document_type"]
            )

            expected_header = Header.model_validate(
                truth["header"]
            )

            expected_items = [
                LineItem.model_validate(item)
                for item in truth["items"]
            ]

            started = time.perf_counter()
            result = process_document(
                document_path,
                document_type,
                mode=mode,
                llm=llm,
            )
            latency_ms = int((time.perf_counter() - started) * 1000)

            header_metrics = evaluate_header(
                predicted=result.header,
                expected=expected_header,
            )

            item_metrics = evaluate_line_items(
                predicted=result.items,
                expected=expected_items,
            )

        except Exception as error:
            failed += 1
            records.append({
                "name": name,
                "status": "FAILED",
                "error": f"{type(error).__name__}: {error}",
            })
            continue

        evaluated += 1
        by_type[document_type.value] += 1

        # Aggregate header counts across documents.
        for key in header_totals:
            header_totals[key] += header_metrics[key]

        # Aggregate line-item counts across documents.
        for key in item_totals:
            item_totals[key] += item_metrics[key]

        records.append({
            "name": name,
            "status": "EVALUATED",
            "document_type": document_type.value,
            "outcome": result.outcome.value,
            "latency_ms": latency_ms,
            "extraction": (
                result.extraction.model_dump(mode="json")
                if result.extraction else None
            ),
            "warnings": list(result.warnings),
            "header": {
                "correct": header_metrics["correct"],
                "wrong": header_metrics["wrong"],
                "missing": header_metrics["missing"],
                "unexpected": header_metrics["unexpected"],
                "accuracy": _round(header_metrics["accuracy"]),
                "fields": header_metrics["details"],
            },
            "items": {
                key: item_metrics[key]
                for key in (
                    "expected_rows",
                    "predicted_rows",
                    "correct_rows",
                    "wrong_rows",
                    "missing_rows",
                    "unexpected_rows",
                    "field_correct",
                    "field_total",
                )
            } | {"rows": item_metrics["details"]},
        })

    header_expected = (
        header_totals["correct"]
        + header_totals["wrong"]
        + header_totals["missing"]
    )

    header_predicted = (
        header_totals["correct"]
        + header_totals["wrong"]
        + header_totals["unexpected"]
    )

    correct_rows = item_totals["correct_rows"]
    predicted_rows = item_totals["predicted_rows"]
    expected_rows = item_totals["expected_rows"]

    row_precision = _ratio(correct_rows, predicted_rows)
    row_recall = _ratio(correct_rows, expected_rows)

    summary = {
        "mode": mode.value,
        "documents_evaluated": evaluated,
        "documents_skipped": skipped,
        "documents_failed": failed,
        "documents_by_type": by_type,
        "documents_fully_correct": sum(
            1
            for record in records
            if record["status"] == "EVALUATED"
            and record["header"]["wrong"] == 0
            and record["header"]["missing"] == 0
            and record["header"]["unexpected"] == 0
            and record["items"]["correct_rows"]
            == record["items"]["expected_rows"]
            == record["items"]["predicted_rows"]
        ),
        "outcomes": {
            outcome: sum(
                1
                for record in records
                if record.get("outcome") == outcome
            )
            for outcome in ("SUCCESS", "PARTIAL", "FAILED")
        },
        "execution": _execution_summary(records),
        "header": {
            "correct": header_totals["correct"],
            "wrong": header_totals["wrong"],
            "missing": header_totals["missing"],
            "unexpected": header_totals["unexpected"],
            "expected_fields": header_expected,
            "accuracy": _round(_ratio(header_totals["correct"], header_expected)),
            "precision": _round(_ratio(header_totals["correct"], header_predicted)),
            "recall": _round(_ratio(header_totals["correct"], header_expected)),
        },
        "line_items": {
            "expected_rows": expected_rows,
            "predicted_rows": predicted_rows,
            "correct_rows": correct_rows,
            "wrong_rows": item_totals["wrong_rows"],
            "missing_rows": item_totals["missing_rows"],
            "unexpected_rows": item_totals["unexpected_rows"],
            "row_precision": _round(row_precision),
            "row_recall": _round(row_recall),
            "row_f1": _round(calculate_f1(row_precision, row_recall)),
            "field_correct": item_totals["field_correct"],
            "field_total": item_totals["field_total"],
            "field_accuracy": _round(
                _ratio(item_totals["field_correct"], item_totals["field_total"])
            ),
        },
    }

    return {
        "dataset": f"synthetic evaluation data ({mode.value} extraction)",
        "summary": summary,
        "documents": records,
    }


def _execution_summary(records: list[dict]) -> dict:
    """Latency, execution status, review flags and Gemini usage of a run."""

    done = [r for r in records if r["status"] == "EVALUATED"]
    extraction = [r["extraction"] for r in done if r.get("extraction")]
    gemini = [e["gemini"] for e in extraction if e["gemini"]["executed"]]
    live = usage_snapshot()

    def average(values):
        values = [v for v in values if v is not None]

        return round(sum(values) / len(values)) if values else None

    def total(key, entries):
        return sum(entry.get(key) or 0 for entry in entries)

    replayed = [g for g in gemini if g["cached"]]

    return {
        "average_document_latency_ms": average(r["latency_ms"] for r in done),
        "average_gemini_latency_ms": average(g["latency_ms"] for g in gemini if g["ok"]),
        "execution_status": {
            status: sum(1 for e in extraction if e["execution"] == status)
            for status in ("RULES_ONLY", "GEMINI_ONLY", "HYBRID_COMPLETED", "HYBRID_DEGRADED")
        },
        "rules_executed": sum(1 for e in extraction if e["rules"]["executed"]),
        "gemini_executed": len(gemini),
        "gemini_ok": sum(1 for g in gemini if g["ok"]),
        "gemini_failed_documents": sum(1 for g in gemini if not g["ok"]),
        "gemini_documents_replayed_from_cache": len(replayed),
        "review_required_documents": sum(1 for e in extraction if e["review_required"]),
        # Live API usage of THIS run: attempts include retries; documents
        # replayed from the cache cost nothing here.
        "api_attempts": live["attempts"],
        "api_attempt_failures": live["failures"],
        "input_tokens": live["input_tokens"],
        "output_tokens": live["output_tokens"],
        "thought_tokens": live["thought_tokens"],
        "replayed_input_tokens": total("input_tokens", replayed),
        "replayed_output_tokens": total("output_tokens", replayed),
        "replayed_thought_tokens": total("thought_tokens", replayed),
    }


def estimate_cost_usd(
    execution: dict,
    price_input_per_million: float | None,
    price_output_per_million: float | None,
) -> float | None:
    """Cost of the LIVE tokens of a run from caller-supplied list prices.

    Thinking tokens are billed as output tokens. Returns None when no prices
    were supplied: the code never guesses a price. This is an estimate from
    token counts, not the billed amount.
    """

    if price_input_per_million is None or price_output_per_million is None:
        return None

    output = execution["output_tokens"] + execution["thought_tokens"]

    return (
        execution["input_tokens"] * price_input_per_million
        + output * price_output_per_million
    ) / 1_000_000


def _print_document(record: dict) -> None:
    """Print one document, including every field that is not correct."""

    name = record["name"]

    if record["status"] == "SKIPPED":
        print(f"\nSKIPPED: {name} — {record['reason']}")
        return

    if record["status"] == "FAILED":
        print(f"\nERROR: {name} — {record['error']}")
        return

    header = record["header"]
    items = record["items"]

    print(f"\nDOCUMENT: {name}")
    print("TYPE:", record["document_type"])
    print("OUTCOME:", record["outcome"])
    print(
        "HEADER ACCURACY:",
        percentage(
            header["correct"],
            header["correct"] + header["wrong"] + header["missing"],
        ),
    )
    print(
        "CORRECT ROWS:",
        items["correct_rows"],
        "/",
        items["expected_rows"],
    )

    for field, detail in header["fields"].items():
        if detail["status"] in ("CORRECT", "BOTH_ABSENT"):
            continue

        print(
            f"  HEADER {detail['status']}: {field}"
            f" | expected={detail['expected']!r}"
            f" | predicted={detail['predicted']!r}"
        )

    for row in items["rows"]:
        if row["status"] == "CORRECT":
            continue

        print(f"  ROW {row['line_no']}: {row['status']}")

        for field, detail in row["fields"].items():
            if not detail["matches"]:
                print(
                    f"    {field}: expected={detail['expected']!r}"
                    f" | predicted={detail['predicted']!r}"
                )

    if items["predicted_rows"] != items["expected_rows"]:
        print(
            f"  ROW COUNT: expected {items['expected_rows']},"
            f" predicted {items['predicted_rows']}"
        )


def run_batch_evaluation(
    report_path: str | Path | None = None,
    *,
    mode: ExtractionMode | str = ExtractionMode.RULES_ONLY,
    llm=None,
    only: list[str] | None = None,
    prices: tuple[float | None, float | None] = (None, None),
) -> dict:
    """Run the evaluation, print the report and optionally save it as JSON."""

    print("\nDOCFLOW AI — BATCH EVALUATION")
    print("=" * 60)

    report = evaluate_dataset(mode=mode, llm=llm, only=only)
    summary = report["summary"]

    for record in report["documents"]:
        _print_document(record)

    print("\n" + "=" * 60)
    print("FINAL BATCH REPORT")
    print("=" * 60)

    print("DOCUMENTS EVALUATED:", summary["documents_evaluated"])
    print("DOCUMENTS SKIPPED:", summary["documents_skipped"])
    print("DOCUMENTS FAILED:", summary["documents_failed"])
    print(
        "INVOICES:", summary["documents_by_type"]["INVOICE"],
        "| PURCHASE ORDERS:", summary["documents_by_type"]["PO"],
    )
    print(
        "DOCUMENTS FULLY CORRECT:",
        summary["documents_fully_correct"],
        "/",
        summary["documents_evaluated"],
    )
    print(
        "OUTCOMES:",
        ", ".join(
            f"{name}={count}"
            for name, count in summary["outcomes"].items()
        ),
    )

    header = summary["header"]
    items = summary["line_items"]

    header_predicted = (
        header["correct"] + header["wrong"] + header["unexpected"]
    )

    print("\nHEADER METRICS")
    print(
        "Accuracy:",
        percentage(header["correct"], header["expected_fields"]),
    )
    print(
        "Precision:",
        percentage(header["correct"], header_predicted),
    )
    print(
        "Recall:",
        percentage(header["correct"], header["expected_fields"]),
    )

    print("\nLINE ITEMS METRICS")
    print("Expected Rows:", items["expected_rows"])
    print("Predicted Rows:", items["predicted_rows"])
    print("Correct Rows:", items["correct_rows"])
    print(
        "Row Precision:",
        percentage(items["correct_rows"], items["predicted_rows"]),
    )
    print(
        "Row Recall:",
        percentage(items["correct_rows"], items["expected_rows"]),
    )
    print(
        "Row F1:",
        f"{items['row_f1']:.2%}" if items["row_f1"] is not None else "N/A",
    )
    print(
        "Field Accuracy:",
        percentage(items["field_correct"], items["field_total"]),
    )

    execution = summary["execution"]

    print(f"\nEXECUTION ({summary['mode']})")
    print("Execution status:", execution["execution_status"])
    print(
        "Rules executed:", execution["rules_executed"],
        "| Gemini executed:", execution["gemini_executed"],
        "| Gemini ok:", execution["gemini_ok"],
        "| Gemini failed:", execution["gemini_failed_documents"],
        "| replayed from cache:", execution["gemini_documents_replayed_from_cache"],
    )
    print("Review required:", execution["review_required_documents"], "documents")
    print("Average document latency (ms):", execution["average_document_latency_ms"])
    print("Average Gemini latency (ms):", execution["average_gemini_latency_ms"])
    print(
        "Live API attempts (incl. retries):", execution["api_attempts"],
        "| failed attempts:", execution["api_attempt_failures"],
    )
    print(
        "Live tokens in/out/thinking:", execution["input_tokens"],
        "/", execution["output_tokens"], "/", execution["thought_tokens"],
    )

    cost = estimate_cost_usd(execution, *prices)
    execution["estimated_cost_usd"] = cost
    print(
        "Estimated cost (from supplied list prices, not billed):",
        "not computed (no prices supplied)" if cost is None else f"${cost:.6f}",
    )

    if summary["documents_evaluated"] == 0:
        print("\nWARNING: No documents were evaluated.")

    if report_path is not None:
        path = Path(report_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"\nReport written to: {path}")

    print("\nBatch evaluation completed.")

    return report


def build_live_model(env_file: str | None = None, cache: str | None = None):
    """The Gemini model for a live evaluation run (CLI use only).

    Choosing a live mode on the command line is the explicit opt-in: only now
    is a local .env read, and the model object built here is injected into
    the pipeline (an injected model is an authorization to use it).
    """

    from ai.llm_extractor import default_header_model, load_local_env_file

    path = Path(env_file) if env_file else PROJECT_ROOT / ".env"

    if load_local_env_file(path):
        print(f"Gemini settings read from {path} (values not shown)")

    llm = default_header_model()

    if cache:
        from ai.llm_cache import ReplayCachedModel

        llm = ReplayCachedModel(llm, cache)

    return llm


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate DocFlow AI on the document/ground-truth pairs."
    )
    parser.add_argument(
        "--report",
        metavar="PATH",
        help="also write the full result as JSON to PATH",
    )
    parser.add_argument(
        "--mode",
        choices=[m.value.lower() for m in ExtractionMode],
        default="rules_only",
        help="rules_only (default, offline), gemini_only or hybrid (live API)",
    )
    parser.add_argument(
        "--only",
        metavar="NAME",
        nargs="+",
        help="evaluate only these documents (file names without extension)",
    )
    parser.add_argument(
        "--cache",
        metavar="PATH",
        help="replay cache: send each document to Gemini once, reuse the response",
    )
    parser.add_argument(
        "--usage-log",
        metavar="PATH",
        help="JSONL ledger of every API attempt (shared across runs)",
    )
    parser.add_argument(
        "--call-budget",
        type=int,
        metavar="N",
        help="refuse further API attempts once the ledger holds N attempts",
    )
    parser.add_argument(
        "--price-input-per-million",
        type=float,
        help="USD per 1M input tokens, from the provider's price list",
    )
    parser.add_argument(
        "--price-output-per-million",
        type=float,
        help="USD per 1M output (incl. thinking) tokens, from the price list",
    )
    parser.add_argument(
        "--env-file",
        metavar="PATH",
        help=(
            "live modes only: read GEMINI_API_KEY / DOCFLOW_LLM_MODEL from this "
            ".env file (default: <project>/.env). Never read in rules_only mode."
        ),
    )
    args = parser.parse_args(argv)

    if args.usage_log:
        os.environ["DOCFLOW_LLM_USAGE_LOG"] = args.usage_log

    if args.call_budget is not None:
        os.environ["DOCFLOW_LLM_CALL_BUDGET"] = str(args.call_budget)

    llm = None

    if args.mode != "rules_only":
        llm = build_live_model(args.env_file, args.cache)

    run_batch_evaluation(
        args.report,
        mode=args.mode,
        llm=llm,
        only=args.only,
        prices=(args.price_input_per_million, args.price_output_per_million),
    )


if __name__ == "__main__":
    main()
