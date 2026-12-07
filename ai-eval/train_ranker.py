"""Train the layout candidate ranker and the confidence calibration (AI-02-B/D).

    python ai-eval/train_ranker.py            # train + tune + calibrate, write ai/models/*.json
    python ai-eval/train_ranker.py --quick    # smaller pools (smoke run)

Data (synthetic, never the evaluation datasets):
* train pool - templates 0-4, seeds 100000+ (``build_datasets.pool_specs``);
* dev pool   - templates 5-6, seeds 200000+: tunes the replacement margin
  and fits the isotonic calibration curves.
Templates 7-9 (the test split of D1/D2) are never seen here.

Rules values for the ``rule_agrees`` feature come from the pipeline run with
``DOCFLOW_EXTRACTION_PROFILE=rules`` so the ranker never sees its own output.
Extracted pools are cached in ai-eval/cache/ (git-ignorable; rebuildable).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from build_datasets import FROZEN_RENDER_PROFILE, pool_specs  # noqa: E402
from render import SUFFIX, render_document  # noqa: E402

CACHE = HERE / "cache"
MODELS = ROOT / "ai" / "models"


def _truth_value(truth: dict, name: str):
    if name == "po_reference":
        return truth["extra"].get("po_reference")
    return truth["header"].get(name)


def extract_pool(kind: str, count: int, seed0: int) -> list[dict]:
    """Render, read and featurize a pool; cached as JSON per document."""

    from ai import ranker
    from ai.layout import page_layouts
    from ai.pipeline import process_extracted_text
    from ai.text_extraction import extract_document_text

    CACHE.mkdir(exist_ok=True)
    out = []
    for spec, fmt in pool_specs(kind, count, seed0):
        cache_file = CACHE / f"{spec['stem']}_{fmt}.json"
        if cache_file.is_file():
            out.append(json.loads(cache_file.read_text(encoding="utf-8")))
            continue
        data, truth = render_document(spec, fmt)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / f"doc{SUFFIX[fmt]}"
            path.write_bytes(data)
            text_result = extract_document_text(path)
        os.environ["DOCFLOW_EXTRACTION_PROFILE"] = "rules"
        try:
            rules = process_extracted_text(text_result, truth["document_type"])
        finally:
            os.environ.pop("DOCFLOW_EXTRACTION_PROFILE", None)
        layouts = page_layouts(text_result)
        rules_values = rules.header.model_dump()
        rows_total = None
        if rules.items and all(i.line_total for i in rules.items):
            from decimal import Decimal
            rows_total = f"{sum(Decimal(i.line_total) for i in rules.items):.2f}"
        candidates = ranker.candidates_with_features(layouts, rules_values, rows_total, truth["document_type"])
        record = {
            "id": spec["stem"], "format": fmt, "language": truth["language"], "template": spec["template"],
            "document_type": truth["document_type"],
            "truth": {name: _truth_value(truth, name) for name in ranker.FIELDS},
            "rules": {name: rules_values.get(name) for name in ranker.FIELDS},
            "candidates": {
                name: [{"value": c.value, "x": ranker.vector(c)} for c in items]
                for name, items in candidates.items()
            },
        }
        cache_file.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        out.append(record)
    return out


def matrix(records: list[dict], name: str):
    from ai import ranker

    X, y = [], []
    for record in records:
        truth = record["truth"][name]
        for c in record["candidates"][name]:
            X.append(c["x"])
            y.append(1.0 if truth is not None and ranker.same_value(name, c["value"], truth) else 0.0)
    return np.asarray(X, dtype=float), np.asarray(y, dtype=float)


def decide(record: dict, name: str, model, margin: float, use_rules: bool = True):
    """Policy of ai.extraction_v2.improve on cached candidates: (value, p, action)."""

    from ai import ranker

    candidates = record["candidates"][name]
    rule = record["rules"].get(name) if use_rules else None
    if not candidates:
        return rule, None, "NO_CANDIDATE"
    p = model.predict_proba(np.asarray([c["x"] for c in candidates]))
    best = {}
    for prob, c in zip(p, candidates):
        if c["value"] not in best or prob > best[c["value"]]:
            best[c["value"]] = float(prob)
    value, top = max(best.items(), key=lambda kv: kv[1])
    if rule is None:
        return (value, top, "FILLED") if top >= ranker.FILL_THRESHOLD else (None, top, "LOW")
    if ranker.same_value(name, value, rule):
        return rule, top, "AGREE"
    rule_p = max((pp for v, pp in best.items() if ranker.same_value(name, v, rule)), default=0.0)
    if top - rule_p >= margin:
        return value, top, "OVERRIDE"
    return rule, top, "KEEP"


def main() -> int:
    from ai import ranker
    from ai.mlcore import LogisticModel, expected_calibration_error, isotonic_fit, save_json

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    n_train, n_dev = (60, 24) if args.quick else (240, 96)
    os.environ["DOCFLOW_RENDER_PROFILE"] = FROZEN_RENDER_PROFILE   # the committed weights were trained on it

    started = time.time()
    train = extract_pool("train", n_train, 100_000)
    dev = extract_pool("dev", n_dev, 200_000)
    print(f"pools: train {len(train)} docs, dev {len(dev)} docs ({time.time() - started:.0f}s)")

    models, stats = {}, {}
    for name in ranker.FIELDS:
        X, y = matrix(train, name)
        if len(X) == 0 or y.sum() == 0:
            print(f"{name}: no positive training candidates, skipped")
            continue
        model = LogisticModel(list(ranker.FEATURES)).fit(X, y, l2=0.01, iterations=800, learning_rate=0.5)
        models[name] = model
        stats[name] = {"train_candidates": int(len(y)), "train_positives": int(y.sum())}

    # Margin: the smallest margin with the best dev accuracy (ties -> larger margin, more conservative).
    margins = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.01]
    scores = {}
    for margin in margins:
        correct = total = 0
        for record in dev:
            for name, model in models.items():
                truth = record["truth"][name]
                value, _, _ = decide(record, name, model, margin)
                total += 1
                correct += ranker.same_value(name, value, truth) if truth is not None else value is None
        scores[margin] = correct / max(total, 1)
    best_acc = max(scores.values())
    margin = max(m for m, acc in scores.items() if acc >= best_acc - 1e-9)
    print("dev accuracy by margin:", {m: round(a, 4) for m, a in scores.items()}, "->", margin)

    manifest = hashlib.sha256(json.dumps(sorted(r["id"] for r in train + dev)).encode()).hexdigest()
    for name, model in models.items():
        model.meta = stats[name]
    save_json({
        "schema_version": 1, "model": ranker.RANKER_VERSION, "type": "per-field logistic regression",
        "features": list(ranker.FEATURES), "margin": margin, "fill_threshold": ranker.FILL_THRESHOLD,
        "training": {"train_documents": len(train), "dev_documents": len(dev), "train_templates": [0, 1, 2, 3, 4],
                     "dev_templates": [5, 6], "pool_manifest_sha256": manifest, "generator": "render-1"},
        "dev_accuracy_by_margin": {str(m): round(a, 4) for m, a in scores.items()},
        "fields": {name: model.to_dict() for name, model in models.items()},
    }, MODELS / "ranker_v1.json")
    ranker.load_models.cache_clear()
    print(f"wrote {MODELS / 'ranker_v1.json'}")

    # Calibration on the dev pool: full pipeline (rules + ranker) raw scores vs correctness.
    from ai.calibration import family_of
    from ai.pipeline import process_extracted_text
    from ai.text_extraction import extract_document_text

    os.environ["DOCFLOW_EXTRACTION_PROFILE"] = "rules+ranker"
    pairs = defaultdict(lambda: ([], []))
    try:
        for spec, fmt in pool_specs("dev", n_dev, 200_000):
            data, truth = render_document(spec, fmt)
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / f"doc{SUFFIX[fmt]}"
                path.write_bytes(data)
                result = process_extracted_text(extract_document_text(path), truth["document_type"])
            fields = result.extraction.fields
            for name, detail in fields.items():
                if detail.value is None or detail.raw_confidence is None:
                    continue
                gold = _truth_value(truth, name)
                ok = ranker.same_value(name, detail.value, gold) if gold is not None else False
                s, l = pairs[family_of(name)]
                s.append(detail.raw_confidence)
                l.append(1.0 if ok else 0.0)
            for index, item in enumerate(result.items):
                gold = truth["items"][index] if index < len(truth["items"]) else None
                for col in ("description", "quantity", "unit_price", "line_total"):
                    raw = result.field_confidence.get(f"items.{index}.{col}")
                    value = getattr(item, col)
                    if raw is None or value is None:
                        continue
                    ok = gold is not None and _cell_ok(col, value, gold.get(col))
                    s, l = pairs[family_of(col)]
                    s.append(raw)
                    l.append(1.0 if ok else 0.0)
    finally:
        os.environ.pop("DOCFLOW_EXTRACTION_PROFILE", None)

    families, report = {}, {}
    for family, (s, l) in sorted(pairs.items()):
        curve = isotonic_fit(s, l)
        families[family] = curve
        from ai.mlcore import isotonic_apply
        calibrated = [isotonic_apply(curve, v) for v in s]
        report[family] = {"n": len(s), "accuracy": round(float(np.mean(l)), 4),
                          "ece_raw": round(expected_calibration_error(s, l), 4),
                          "ece_calibrated_in_sample": round(expected_calibration_error(calibrated, l), 4)}
    save_json({"schema_version": 1, "model": "calibration_v1", "method": "isotonic (PAV) per field family",
               "fitted_on": "dev pool (templates 5-6)", "pool_manifest_sha256": manifest,
               "families": families, "fit_report": report}, MODELS / "calibration_v1.json")
    print("calibration:", json.dumps(report, indent=1))
    print(f"done in {time.time() - started:.0f}s")
    return 0


def _cell_ok(col: str, value, gold) -> bool:
    from ai.intelligence.normalize import matching_key, parse_amount

    if gold is None:
        return False
    if col == "description":
        return matching_key(value) == matching_key(gold)
    return parse_amount(value) == parse_amount(gold)


if __name__ == "__main__":
    raise SystemExit(main())
