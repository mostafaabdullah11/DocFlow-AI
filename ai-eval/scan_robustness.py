"""Measure how the pipeline copes with scans that are NOT in the dataset.

The two scanned fixtures use one fixed noise pattern each, so passing them says
little about other scans. This script re-renders their layouts with different
tilt angles, noise seeds and noise levels, runs the real pipeline (OCR
included) and reports, per extraction mode:

  * how often the extraction is fully correct;
  * how often a wrong extraction was still marked SUCCESS (``silent`` = also
    not flagged for review, the dangerous case);
  * how often a wrong extraction was caught (outcome not SUCCESS, or
    review_required);
  * how often a correct extraction was flagged anyway (false alarms).

Nothing is written to ai-eval/documents. Run from the project root:

    python ai-eval/scan_robustness.py                      # rules only, offline
    python ai-eval/scan_robustness.py --seeds 201 --angles -2 0 2 --levels mild

    # live Gemini: one API call per variant (shared by hybrid and gemini_only)
    python ai-eval/scan_robustness.py --modes rules_only hybrid gemini_only ^
        --levels mild --seeds 101 102 --angles -2 0 2 ^
        --cache ai-eval/reports/gemini_replay_cache.json ^
        --usage-log ai-eval/reports/gemini_usage_ledger.jsonl --call-budget 40

Gemini receives the same OCR text as the rules, so it cannot repair a character
the OCR misread; it can only help where the text is right but the layout is not.
The variants are synthetic. The numbers describe this noise model only and are
not evidence of real-world accuracy.
"""
from __future__ import annotations

import argparse
import dataclasses
import importlib.util
import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.environ.setdefault("DOCFLOW_ENABLE_LLM", "0")   # offline unless a live mode is requested

from ai.evaluation import evaluate_header  # noqa: E402
from ai.line_items_evaluation import evaluate_line_items  # noqa: E402
from ai.pipeline import process_document  # noqa: E402
from ai.schemas import ExtractionMode, Header, LineItem  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "generate_dataset", PROJECT_ROOT / "ai-eval" / "generate_dataset.py"
)
gen = importlib.util.module_from_spec(_spec)
sys.modules["generate_dataset"] = gen
_spec.loader.exec_module(gen)

SCANNED = ("invoice_scanned_rotated_07", "po_scanned_05")
LEVELS = {"mild": (1.0, 1), "heavy": (1.6, 3)}  # (noise sigma x, specks x)
MODE_ORDER = ("rules_only", "hybrid", "gemini_only")   # hybrid first: it makes the live call


def evaluate_variant(fixture, workdir: Path, mode: str, llm) -> dict:
    document = gen.render(fixture)
    path = workdir / "variant.pdf"

    try:
        document.save(str(path))
    finally:
        document.close()

    result = process_document(path, fixture.document_type, mode=mode, llm=llm)
    truth = gen.ground_truth(fixture)
    header = evaluate_header(result.header, Header.model_validate(truth["header"]))
    items = evaluate_line_items(
        result.items, [LineItem.model_validate(i) for i in truth["items"]]
    )

    correct = (
        header["wrong"] == 0
        and header["missing"] == 0
        and header["unexpected"] == 0
        and items["correct_rows"] == items["expected_rows"] == items["predicted_rows"]
    )
    flagged = result.outcome.value != "SUCCESS" or bool(
        result.extraction and result.extraction.review_required
    )

    return {
        "correct": correct,
        "outcome": result.outcome.value,
        "flagged": flagged,
        "execution": result.extraction.execution.value if result.extraction else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--seeds", type=int, nargs="+", default=[101, 102, 103, 104])
    parser.add_argument("--angles", type=float, nargs="+",
                        default=[-2.0, -1.0, 0.0, 1.0, 2.0])
    parser.add_argument("--levels", nargs="+", choices=sorted(LEVELS), default=sorted(LEVELS))
    parser.add_argument("--modes", nargs="+", choices=MODE_ORDER, default=["rules_only"])
    parser.add_argument("--cache", help="Gemini replay cache (needed for live modes)")
    parser.add_argument("--usage-log", help="JSONL ledger of every API attempt")
    parser.add_argument("--call-budget", type=int, help="stop after N API attempts")
    parser.add_argument("--report", help="write the tallies as JSON")
    args = parser.parse_args(argv)

    modes = [m for m in MODE_ORDER if m in args.modes]
    llm = None

    if args.usage_log:
        os.environ["DOCFLOW_LLM_USAGE_LOG"] = args.usage_log

    if args.call_budget is not None:
        os.environ["DOCFLOW_LLM_CALL_BUDGET"] = str(args.call_budget)

    if any(m != "rules_only" for m in modes):
        from ai.llm_cache import ReplayCachedModel
        from ai.llm_extractor import default_header_model

        llm = default_header_model()

        if args.cache:
            llm = ReplayCachedModel(llm, args.cache)

    base = {f.stem: f for f in gen.FIXTURES}
    tally = {(mode, level): Counter() for mode in modes for level in args.levels}

    with tempfile.TemporaryDirectory() as folder:
        workdir = Path(folder)

        for stem in SCANNED:
            profile = base[stem].scan

            for level in args.levels:
                sigma_x, specks_x = LEVELS[level]

                for angle in args.angles:
                    for seed in args.seeds:
                        variant = dataclasses.replace(
                            base[stem],
                            scan=dataclasses.replace(
                                profile,
                                seed=seed,
                                angle=angle,
                                noise_sigma=profile.noise_sigma * sigma_x,
                                specks=profile.specks * specks_x,
                            ),
                        )

                        for mode in modes:
                            run = evaluate_variant(variant, workdir, mode, llm)
                            counts = tally[(mode, level)]
                            counts["variants"] += 1
                            counts["fully_correct"] += run["correct"]
                            counts["wrong_silent"] += (not run["correct"]) and not run["flagged"]
                            counts["wrong_flagged"] += (not run["correct"]) and run["flagged"]
                            counts["correct_flagged"] += run["correct"] and run["flagged"]
                            counts["degraded"] += run["execution"] == "HYBRID_DEGRADED"

    print("SCAN ROBUSTNESS (synthetic variants outside the dataset)")
    print("=" * 78)

    for (mode, level), counts in tally.items():
        total = counts["variants"]
        print(
            f"{mode:>11} {level:>5}: {counts['fully_correct']:>2}/{total} fully correct"
            f" | wrong & SILENT: {counts['wrong_silent']}"
            f" | wrong & flagged: {counts['wrong_flagged']}"
            f" | correct but flagged: {counts['correct_flagged']}"
            + (f" | gemini degraded: {counts['degraded']}" if counts["degraded"] else "")
        )

    if args.report:
        path = Path(args.report)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(
            {f"{mode}/{level}": dict(counts) for (mode, level), counts in tally.items()},
            indent=2,
        ) + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
