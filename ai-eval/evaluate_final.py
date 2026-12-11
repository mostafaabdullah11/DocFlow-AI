"""Final AI evaluation: RQ1-RQ8, RQ10, RQ11 with one command (AI-02-L / AI-02-S).

    python ai-eval/evaluate_final.py            # everything (about 10-15 minutes, OCR included)
    python ai-eval/evaluate_final.py --skip-documents   # intelligence RQs only (seconds)

Writes ai-eval/results/final/<rq>.json, summary.md and figures/*.png. All
numbers are computed here from frozen datasets (manifests verified first);
nothing is typed in by hand. Deterministic parts reproduce exactly.

| RQ  | question                                                        | data |
|-----|-----------------------------------------------------------------|------|
| RQ1 | extraction accuracy, ablation rules / +layout / +ranker / +calibration, per language | D0, D1, D2 |
| RQ2 | calibration (ECE before/after, reliability)                    | D0, D1, D2 test templates |
| RQ3 | evidence localization (IoU >= 0.5)                              | D1, D2 |
| RQ4 | anomaly signals A1-A8                                          | D4 test |
| RQ5 | duplicate detection                                            | D5 |
| RQ6 | rule-based PO matching                                         | D6 |
| RQ7 | forecasting vs baselines                                       | D7 |
| RQ8 | copilot intent understanding                                   | D8 internal held-out |
| RQ10| mail/thread classification vs keyword baseline                 | D9 test |
| RQ11| hybrid semantic matching with safety gate                       | D10 test |
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

OUT = HERE / "results" / "final"
FIG = OUT / "figures"
DATA = HERE / "datasets"
PROFILES = ("rules", "rules+layout", "rules+ranker", "rules+ranker+calibration")
HEADER = ("number", "supplier_name", "date", "currency", "subtotal", "tax_amount", "discount_amount", "total_amount")
PALETTE = [(37, 99, 235), (234, 88, 12), (22, 163, 74), (147, 51, 234), (220, 38, 38), (100, 116, 139)]


# ---------------------------------------------------------------------------
# Figures (Pillow only)
# ---------------------------------------------------------------------------

def _font(size=14):
    for name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def bar_chart(path: Path, title: str, labels: list[str], series: dict[str, list[float]], ylabel: str, ymax: float = 1.0):
    W, H, L, B, T = 1000, 560, 80, 120, 60
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.text((L, 18), title, fill="black", font=_font(18))
    plot_w, plot_h = W - L - 30, H - B - T
    for k in range(6):
        y = T + plot_h - plot_h * k / 5
        d.line([(L, y), (W - 30, y)], fill=(229, 231, 235))
        d.text((10, y - 8), f"{ymax * k / 5:.2f}", fill=(75, 85, 99), font=_font(12))
    d.text((10, T - 30), ylabel, fill=(75, 85, 99), font=_font(12))
    n, m = len(labels), len(series)
    group_w = plot_w / max(n, 1)
    bar_w = group_w * 0.8 / max(m, 1)
    for i, label in enumerate(labels):
        for j, (name, values) in enumerate(series.items()):
            v = values[i] if i < len(values) and values[i] is not None else 0
            x0 = L + i * group_w + group_w * 0.1 + j * bar_w
            y0 = T + plot_h - plot_h * min(v, ymax) / ymax
            d.rectangle([x0, y0, x0 + bar_w - 2, T + plot_h], fill=PALETTE[j % len(PALETTE)])
        d.text((L + i * group_w + 4, T + plot_h + 8), label[:18], fill="black", font=_font(12))
    for j, name in enumerate(series):
        d.rectangle([L + j * 230, H - 40, L + j * 230 + 14, H - 26], fill=PALETTE[j % len(PALETTE)])
        d.text((L + j * 230 + 20, H - 42), name, fill="black", font=_font(13))
    img.save(path)


def line_chart(path: Path, title: str, xs: list[str], series: dict[str, list[float]], ylabel: str):
    W, H, L, B, T = 1000, 520, 90, 90, 60
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.text((L, 18), title, fill="black", font=_font(18))
    values = [v for s in series.values() for v in s if v is not None]
    lo, hi = (min(values), max(values)) if values else (0, 1)
    hi = hi if hi > lo else lo + 1
    plot_w, plot_h = W - L - 30, H - B - T
    for k in range(5):
        y = T + plot_h - plot_h * k / 4
        d.line([(L, y), (W - 30, y)], fill=(229, 231, 235))
        d.text((5, y - 8), f"{lo + (hi - lo) * k / 4:,.0f}", fill=(75, 85, 99), font=_font(11))
    n = max(len(xs), 2)
    for j, (name, vals) in enumerate(series.items()):
        pts = [(L + plot_w * i / (n - 1), T + plot_h - plot_h * (v - lo) / (hi - lo)) for i, v in enumerate(vals) if v is not None]
        if len(pts) > 1:
            d.line(pts, fill=PALETTE[j % len(PALETTE)], width=3)
        d.rectangle([L + j * 230, H - 36, L + j * 230 + 14, H - 22], fill=PALETTE[j % len(PALETTE)])
        d.text((L + j * 230 + 20, H - 38), name, fill="black", font=_font(13))
    for i in range(0, len(xs), max(1, len(xs) // 8)):
        d.text((L + plot_w * i / (n - 1) - 20, T + plot_h + 6), xs[i], fill="black", font=_font(11))
    d.text((L, T - 22), ylabel, fill=(75, 85, 99), font=_font(12))
    img.save(path)


def reliability_png(path: Path, title: str, curves: dict[str, list[dict]]):
    W = H = 620
    L, T, S = 70, 60, 500
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.text((L, 18), title, fill="black", font=_font(17))
    d.rectangle([L, T, L + S, T + S], outline=(156, 163, 175))
    d.line([(L, T + S), (L + S, T)], fill=(156, 163, 175), width=1)
    for k in range(6):
        d.text((L + S * k / 5 - 10, T + S + 6), f"{k / 5:.1f}", fill="black", font=_font(11))
        d.text((L - 35, T + S - S * k / 5 - 7), f"{k / 5:.1f}", fill="black", font=_font(11))
    d.text((L + S / 2 - 60, T + S + 28), "predicted confidence", fill="black", font=_font(12))
    d.text((5, T - 25), "observed accuracy", fill="black", font=_font(12))
    for j, (name, bins) in enumerate(curves.items()):
        pts = [(L + S * b["mean_score"], T + S - S * b["accuracy"]) for b in bins if b["count"]]
        if len(pts) > 1:
            d.line(pts, fill=PALETTE[j], width=3)
        for x, y in pts:
            d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=PALETTE[j])
        d.rectangle([L + 10, T + 10 + j * 22, L + 24, T + 24 + j * 22], fill=PALETTE[j])
        d.text((L + 30, T + 8 + j * 22), name, fill="black", font=_font(13))
    img.save(path)


def confusion_png(path: Path, title: str, matrix: list[list[int]], rows: list[str], cols: list[str]):
    cell = 46
    L, T = 230, 190
    W, H = L + cell * len(cols) + 20, T + cell * len(rows) + 30
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.text((10, 10), title, fill="black", font=_font(16))
    top = max((max(r) for r in matrix if r), default=1) or 1
    for i, r in enumerate(rows):
        d.text((10, T + i * cell + 14), r[:26], fill="black", font=_font(11))
        for j, v in enumerate(matrix[i]):
            shade = int(255 - 200 * v / top)
            d.rectangle([L + j * cell, T + i * cell, L + (j + 1) * cell - 2, T + (i + 1) * cell - 2], fill=(shade, shade, 255))
            d.text((L + j * cell + 12, T + i * cell + 14), str(v), fill="black" if shade > 120 else "white", font=_font(12))
    for j, c in enumerate(cols):
        txt = Image.new("RGBA", (170, 20), (255, 255, 255, 0))
        ImageDraw.Draw(txt).text((0, 0), c[:24], fill="black", font=_font(11))
        img.paste(txt.rotate(60, expand=True), (L + j * cell - 10, 30), txt.rotate(60, expand=True))
    img.save(path)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def save(name: str, data: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")


def ocr_environment() -> dict:
    """Which Tesseract build and language models produced the document results.

    Recorded with every run so a result can be traced to the exact OCR models
    (e.g. a run with the Arabic ``ara`` model versus the default ``eng``-only image).
    """
    import hashlib

    from ai import ocr_engine

    try:
        ocr_engine._configure_tesseract()
        version = str(ocr_engine.pytesseract.get_tesseract_version())
        languages = sorted(ocr_engine.installed_languages())
    except (OSError, RuntimeError) as exc:   # Tesseract missing (TesseractNotFoundError is an OSError)
        return {"tesseract": None, "error": type(exc).__name__, "languages": []}
    prefix = os.environ.get("TESSDATA_PREFIX")
    models = {}
    if prefix:
        for lang in languages:
            path = Path(prefix) / f"{lang}.traineddata"
            if path.is_file():
                models[lang] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"tesseract": version, "languages": languages,
            "tessdata_prefix_set": bool(prefix), "model_sha256": models}


def pct(x) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:.1f}%"


def ci(values) -> list[float]:
    from ai.mlcore import bootstrap_ci

    if not values:
        return [float("nan"), float("nan")]
    lo, hi = bootstrap_ci(values, 1000, seed=2026)
    return [round(lo, 4), round(hi, 4)]


def load_d0() -> list[dict]:
    out = []
    for gt_path in sorted((HERE / "ground_truth").glob("*.json")):
        gt = json.loads(gt_path.read_text(encoding="utf-8"))
        doc = next((p for p in (HERE / "documents").glob(gt_path.stem + ".*")), None)
        if doc is None:
            continue
        out.append({"id": gt_path.stem, "path": doc, "dataset": "D0", "language": "en", "split": "test",
                    "format": doc.suffix.lstrip("."), "truth": {
                        "document_type": gt.get("document_type", "PO" if gt_path.stem.startswith("po") else "INVOICE"),
                        "header": gt["header"], "items": gt.get("items", []), "extra": {"po_reference": None},
                        "boxes": {}, "rows": []}})
    return out


def load_docs() -> list[dict]:
    from build_datasets import check, load_dataset

    # D3 (team-made documents, docs/research/independent-evaluation-protocol.md) is evaluated when its
    # manifest exists; it is never used for training, margins or calibration.
    names = ["D1", "D2"] + (["D3"] if (DATA / "D3" / "manifest.json").is_file() else [])
    problems = [p for name in names for p in check(name)]
    if problems:
        raise SystemExit("frozen datasets changed: " + "; ".join(problems))
    docs = load_d0()
    for name in names:
        for e in load_dataset(name):
            docs.append({"id": e["id"], "path": e["path"], "dataset": name, "language": e["truth"]["language"],
                         "split": e["split"], "format": e["format"], "truth": e["truth"]})
    return docs


def same(field: str, a, b) -> bool:
    from ai import ranker

    if a is None or b is None:
        return a is None and b is None
    return ranker.same_value(field, str(a), str(b))


def row_match(pred: list, truth: list) -> tuple[int, int, int]:
    from ai.intelligence.normalize import matching_key, parse_amount
    from ai.intelligence.similarity import token_set_ratio

    used, tp = set(), 0
    for p in pred:
        for j, t in enumerate(truth):
            if j in used:
                continue
            if parse_amount(str(p.get("line_total"))) == parse_amount(str(t.get("line_total"))) and \
                    token_set_ratio(matching_key(p.get("description") or ""), matching_key(t.get("description") or "")) >= 0.8:
                used.add(j)
                tp += 1
                break
    return tp, len(pred), len(truth)


# ---------------------------------------------------------------------------
# RQ1-RQ3 + performance
# ---------------------------------------------------------------------------

def run_documents() -> dict:
    from ai.calibration import family_of
    from ai.layout import iou
    from ai.mlcore import expected_calibration_error, mcnemar, reliability_bins
    from ai.pipeline import process_extracted_text
    from ai.text_extraction import extract_document_text

    docs = load_docs()
    per_doc = []
    timings = defaultdict(list)
    calib = defaultdict(list)          # profile -> [(raw, calibrated, correct, family, split)]
    evidence = {"header": [], "rows": []}
    errors = []
    for doc in docs:
        t0 = time.perf_counter()
        text_result = extract_document_text(doc["path"])
        t_read = time.perf_counter() - t0
        kind = "scan" if doc["format"] in ("scan_pdf", "png", "jpg") else "pdf"
        timings[f"read_{kind}"].append(t_read)
        truth = doc["truth"]
        record = {"id": doc["id"], "dataset": doc["dataset"], "language": doc["language"], "format": doc["format"],
                  "split": doc["split"], "profiles": {}}
        for profile in PROFILES:
            os.environ["DOCFLOW_EXTRACTION_PROFILE"] = profile
            t1 = time.perf_counter()
            result = process_extracted_text(text_result, truth["document_type"])
            timings[f"extract_{profile}"].append(time.perf_counter() - t1)
            fields = {}
            for name in HEADER:
                gold = truth["header"].get(name)
                pred = getattr(result.header, name)
                fields[name] = {"gold": gold, "pred": pred, "ok": same(name, pred, gold)}
            v2 = result.extraction.fields if result.extraction else {}
            gold_po = truth["extra"].get("po_reference")
            pred_po = v2.get("po_reference").value if v2.get("po_reference") else None
            fields["po_reference"] = {"gold": gold_po, "pred": pred_po, "ok": same("po_reference", pred_po, gold_po)}
            tp, n_pred, n_true = row_match([i.model_dump() for i in result.items], truth["items"])
            record["profiles"][profile] = {"fields": fields, "rows": [tp, n_pred, n_true], "outcome": result.outcome.value}
            if profile == "rules+ranker+calibration":
                for name, detail in v2.items():
                    if detail.value is None or detail.raw_confidence is None or name not in fields:
                        continue
                    calib[profile].append((detail.raw_confidence, detail.confidence, fields[name]["ok"],
                                           family_of(name), doc["split"], doc["dataset"]))
                    box = truth.get("boxes", {}).get(name)
                    if box and fields[name]["ok"]:
                        ev = detail.evidence[0] if detail.evidence else None
                        evidence["header"].append({"doc": doc["id"], "field": name, "format": doc["format"],
                                                   "iou": round(iou(tuple(ev.bbox), tuple(box["bbox"])), 4) if ev else 0.0,
                                                   "has_evidence": ev is not None})
                for le, row in zip(result.extraction.line_evidence if result.extraction else [], truth.get("rows", [])):
                    ev = le.evidence[0] if le.evidence else None
                    evidence["rows"].append({"doc": doc["id"], "iou": round(iou(tuple(ev.bbox), tuple(row["bbox"])), 4) if ev else 0.0})
                for name, f in fields.items():
                    if not f["ok"] and (f["gold"] is not None or f["pred"] is not None):
                        method = v2.get(name).method if v2.get(name) else None
                        in_text = f["gold"] is not None and _in_text(name, f["gold"], text_result.text)
                        cause = ("OCR_LANGUAGE_MISSING" if "ara" in (result.extraction.missing_ocr_languages or []) else
                                 "VALUE_NOT_IN_TEXT (OCR)" if f["gold"] is not None and not in_text else
                                 "SPURIOUS_VALUE" if f["gold"] is None else
                                 "MISSED" if f["pred"] is None else
                                 "WRONG_CANDIDATE_RANKER" if method and "RANKER" in method else "WRONG_RULE_VALUE")
                        errors.append({"doc": doc["id"], "dataset": doc["dataset"], "language": doc["language"],
                                       "format": doc["format"], "field": name, "expected": f["gold"], "predicted": f["pred"],
                                       "method": method, "cause": cause})
        os.environ.pop("DOCFLOW_EXTRACTION_PROFILE", None)
        per_doc.append(record)
        print(f"  {doc['id']}: read {t_read:.1f}s", flush=True)

    # ---- RQ1 aggregates
    def aggregate(selection, profile, fields=HEADER):
        correct = total = spurious = 0
        doc_acc, tp = [], [0, 0, 0]
        for r in selection:
            p = r["profiles"][profile]
            c = t = 0
            for name in fields:
                f = p["fields"][name]
                if f["gold"] is not None:
                    t += 1
                    c += f["ok"]
                elif f["pred"] is not None:
                    spurious += 1
            correct += c
            total += t
            if t:
                doc_acc.append(c / t)
            for k in range(3):
                tp[k] += p["rows"][k]
        prec = tp[0] / tp[1] if tp[1] else 0.0
        rec = tp[0] / tp[2] if tp[2] else 0.0
        return {"documents": len(selection), "fields": total, "accuracy": round(correct / total, 4) if total else None,
                "accuracy_ci95": ci(doc_acc), "spurious_values": spurious,
                "rows_precision": round(prec, 4), "rows_recall": round(rec, 4),
                "rows_f1": round(2 * prec * rec / (prec + rec), 4) if prec + rec else 0.0,
                "success": sum(r["profiles"][profile]["outcome"] == "SUCCESS" for r in selection)}

    groups = {
        "D0": [r for r in per_doc if r["dataset"] == "D0"],
        "D1": [r for r in per_doc if r["dataset"] == "D1"],
        "D2": [r for r in per_doc if r["dataset"] == "D2"],
        "D2_text_pdf": [r for r in per_doc if r["dataset"] == "D2" and r["format"] == "pdf"],
        "D2_raster": [r for r in per_doc if r["dataset"] == "D2" and r["format"] != "pdf"],
        "D1_D2_test_templates": [r for r in per_doc if r["dataset"] in ("D1", "D2") and r["split"] == "test"],
        "lang_en": [r for r in per_doc if r["language"] == "en"],
        "lang_ar": [r for r in per_doc if r["language"] == "ar"],
        "lang_mixed": [r for r in per_doc if r["language"] == "mixed"],
        # held-out = unseen templates 7-9 (the RQ1 acceptance gates)
        "heldout_en": [r for r in per_doc if r["dataset"] == "D1" and r["split"] == "test"],
        "heldout_ar": [r for r in per_doc if r["dataset"] == "D2" and r["split"] == "test" and r["language"] == "ar"],
        "heldout_ar_text_pdf": [r for r in per_doc if r["dataset"] == "D2" and r["split"] == "test"
                                and r["language"] == "ar" and r["format"] == "pdf"],
        "heldout_mixed": [r for r in per_doc if r["dataset"] == "D2" and r["split"] == "test" and r["language"] == "mixed"],
    }
    if any(r["dataset"] == "D3" for r in per_doc):
        groups["D3_independent"] = [r for r in per_doc if r["dataset"] == "D3"]
    rq1 = {"groups": {g: {p: aggregate(sel, p) for p in PROFILES} for g, sel in groups.items()},
           "po_reference": {p: aggregate([r for r in per_doc if r["dataset"] != "D0"], p, ("po_reference",))
                            for p in PROFILES}}
    pairs = [(r["profiles"]["rules"]["fields"][n]["ok"], r["profiles"]["rules+ranker"]["fields"][n]["ok"])
             for r in per_doc for n in HEADER if r["profiles"]["rules"]["fields"][n]["gold"] is not None]
    rq1["mcnemar_rules_vs_ranker"] = mcnemar([a for a, _ in pairs], [b for _, b in pairs])
    rq1["errors"] = errors
    rq1["error_causes"] = dict(Counter(e["cause"] for e in errors))
    save("rq1_extraction", rq1)
    save("rq1_per_document", {"documents": per_doc})

    labels = ["D0", "D1", "D2 text", "D2 raster", "EN", "AR", "mixed"]
    keys = ["D0", "D1", "D2_text_pdf", "D2_raster", "lang_en", "lang_ar", "lang_mixed"]
    bar_chart(FIG / "rq1_ablation.png", "RQ1 header-field accuracy by profile", labels,
              {p: [rq1["groups"][k][p]["accuracy"] or 0 for k in keys] for p in PROFILES}, "accuracy")

    # ---- RQ2 calibration
    rows = calib["rules+ranker+calibration"]
    test_rows = [r for r in rows if r[4] == "test"]
    rq2 = {"scope": "fields of D0 + D1/D2 test-template documents (calibration fitted on the dev pool, templates 5-6)",
           "n": len(test_rows),
           "ece_raw": round(expected_calibration_error([r[0] for r in test_rows], [r[2] for r in test_rows]), 4),
           "ece_calibrated": round(expected_calibration_error([r[1] for r in test_rows], [r[2] for r in test_rows]), 4),
           "accuracy": round(float(np.mean([r[2] for r in test_rows])), 4) if test_rows else None,
           "by_family": {}}
    for fam in sorted({r[3] for r in test_rows}):
        sel = [r for r in test_rows if r[3] == fam]
        rq2["by_family"][fam] = {"n": len(sel), "accuracy": round(float(np.mean([r[2] for r in sel])), 4),
                                 "ece_raw": round(expected_calibration_error([r[0] for r in sel], [r[2] for r in sel]), 4),
                                 "ece_calibrated": round(expected_calibration_error([r[1] for r in sel], [r[2] for r in sel]), 4)}
    high = [r for r in test_rows if r[1] >= 0.80]
    rq2["calibrated_ge_0.80"] = {"n": len(high), "accuracy": round(float(np.mean([r[2] for r in high])), 4) if high else None}
    rq2["reliability_raw"] = reliability_bins([r[0] for r in test_rows], [r[2] for r in test_rows])
    rq2["reliability_calibrated"] = reliability_bins([r[1] for r in test_rows], [r[2] for r in test_rows])
    save("rq2_calibration", rq2)
    reliability_png(FIG / "rq2_reliability.png", "RQ2 reliability (test templates)",
                    {"raw": rq2["reliability_raw"], "calibrated": rq2["reliability_calibrated"]})

    # ---- RQ3 evidence
    h = evidence["header"]
    rq3 = {"header_fields_with_box": len(h),
           "with_evidence": round(np.mean([e["has_evidence"] for e in h]), 4) if h else None,
           "iou_ge_0.5": round(np.mean([e["iou"] >= 0.5 for e in h]), 4) if h else None,
           "iou_ge_0.5_ci95": ci([float(e["iou"] >= 0.5) for e in h]),
           "mean_iou": round(np.mean([e["iou"] for e in h]), 4) if h else None,
           "by_format": {fmt: round(np.mean([e["iou"] >= 0.5 for e in h if e["format"] == fmt]), 4)
                         for fmt in sorted({e["format"] for e in h})},
           "rows": len(evidence["rows"]),
           "rows_iou_ge_0.5": round(np.mean([e["iou"] >= 0.5 for e in evidence["rows"]]), 4) if evidence["rows"] else None}
    save("rq3_evidence", rq3)

    perf = {k: {"n": len(v), "p50_s": round(statistics.median(v), 3), "p95_s": round(float(np.percentile(v, 95)), 3)}
            for k, v in timings.items() if v}
    save("performance", perf)
    return {"rq1": rq1, "rq2": rq2, "rq3": rq3, "performance": perf}


def _in_text(field: str, value, text: str) -> bool:
    from ai.intelligence.normalize import matching_key, normalize_identifier, normalize_text

    norm = normalize_text(text)
    if field in ("number", "po_reference"):
        return normalize_identifier(str(value)) in normalize_identifier(norm)
    if field == "supplier_name":
        return matching_key(str(value)) in matching_key(norm)
    if field in ("subtotal", "tax_amount", "discount_amount", "total_amount"):
        whole = str(value).split(".")[0]
        return whole in norm.replace(",", "").replace(".", "")
    return True


# ---------------------------------------------------------------------------
# Intelligence RQs
# ---------------------------------------------------------------------------

def load(name: str) -> list[dict]:
    return json.loads((DATA / name / f"{name.lower()}.json").read_text(encoding="utf-8"))


def rq4() -> dict:
    from ai.intelligence.anomalies import detect

    data = [r for r in load("D4") if r["split"] == "test"]
    codes = [f"A{i}" for i in range(1, 9)]
    tp, fp, fn = Counter(), Counter(), Counter()
    matrix = {k: Counter() for k in codes + ["NONE"]}
    exact = 0
    near_miss_fp = 0
    levels = Counter()
    for r in data:
        out = detect(r["document"], r["context"])
        found = {s["code"] for s in out["signals"]}
        levels[out["risk_level"]] += 1
        expected = set(r["expected"])
        exact += found == expected
        for c in codes:
            tp[c] += c in found and c in expected
            fp[c] += c in found and c not in expected
            fn[c] += c not in found and c in expected
        for c in found or {"NONE"}:
            matrix[r["kind"]][c] += 1
        near_miss_fp += bool(r["near_miss"] and found)
    per = {c: {"precision": round(tp[c] / (tp[c] + fp[c]), 4) if tp[c] + fp[c] else None,
               "recall": round(tp[c] / (tp[c] + fn[c]), 4) if tp[c] + fn[c] else None, "support": tp[c] + fn[c]} for c in codes}
    near = sum(r["near_miss"] for r in data)
    result = {"scenarios": len(data), "exact_match": round(exact / len(data), 4), "per_signal": per,
              "near_miss_scenarios": near, "near_miss_false_alarms": near_miss_fp, "risk_levels": dict(levels),
              "confusion": {k: dict(v) for k, v in matrix.items()}}
    save("rq4_anomalies", result)
    cols = codes + ["NONE"]
    confusion_png(FIG / "rq4_anomaly_confusion.png", "RQ4 injected scenario (rows) vs detected signals",
                  [[matrix[k][c] for c in cols] for k in cols], cols, cols)
    return result


def _wilson(k: int, n: int, z: float = 1.96) -> list[float]:
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / (1 + z * z / n)
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


def _prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p and r else (0.0 if p is not None and r is not None else None)
    return {"precision": None if p is None else round(p, 4), "recall": None if r is None else round(r, 4),
            "f1": None if f is None else round(f, 4), "tp": tp, "fp": fp, "fn": fn}


def rq4_history() -> dict:
    """RQ4 on the D4 company histories (3 companies x 18 months). Test = companies C2 + C3 (C1 = dev).
    Gate (UGRF RQ4): overall F1 >= 0.80 and false-positive rate on clean invoices <= 5%."""

    from ai.intelligence.anomalies import detect

    path = DATA / "D4" / "d4_history.json"
    if not path.is_file():
        return {"status": "NOT RUN", "reason": "ai-eval/datasets/D4/d4_history.json missing"}
    records = json.loads(path.read_text(encoding="utf-8"))
    codes = [f"A{i}" for i in range(1, 9)]
    out = {}
    for split in ("dev", "test"):
        data = [r for r in records if r["split"] == split]
        tp, fp, fn = Counter(), Counter(), Counter()
        inv = Counter()
        clean_n = clean_alarm = near_n = near_alarm = 0
        clean_fp_codes, near_fp_codes = Counter(), Counter()
        for r in data:
            found = {s["code"] for s in detect(r["document"], r["context"])["signals"]}
            expected = set(r["expected"])
            for c in codes:
                tp[c] += c in found and c in expected
                fp[c] += c in found and c not in expected
                fn[c] += c not in found and c in expected
            inv["tp"] += bool(found) and bool(expected)
            inv["fp"] += bool(found) and not expected
            inv["fn"] += not found and bool(expected)
            if r["kind"] == "NONE":
                clean_n += 1
                clean_alarm += bool(found)
                clean_fp_codes.update(found)
            elif r["near_miss"]:
                near_n += 1
                near_alarm += bool(found - expected)
                near_fp_codes.update(found - expected)
        per = {c: {**_prf(tp[c], fp[c], fn[c]), "support": tp[c] + fn[c]} for c in codes}
        micro = _prf(sum(tp.values()), sum(fp.values()), sum(fn.values()))
        f1s = [per[c]["f1"] for c in codes if per[c]["f1"] is not None]
        fpr = clean_alarm / clean_n if clean_n else None
        out[split] = {
            "records": len(data), "clean_invoices": clean_n,
            "labelled_anomalies": sum(bool(r["expected"]) for r in data),
            "per_signal": per, "overall_micro": micro, "macro_f1": round(sum(f1s) / len(f1s), 4) if f1s else None,
            "invoice_level": _prf(inv["tp"], inv["fp"], inv["fn"]),
            "clean_fpr": None if fpr is None else round(fpr, 4), "clean_fpr_ci95": _wilson(clean_alarm, clean_n),
            "clean_alarms": clean_alarm, "clean_alarm_signals": dict(clean_fp_codes),
            "near_misses": near_n, "near_miss_false_alarms": near_alarm, "near_miss_alarm_signals": dict(near_fp_codes),
        }
    test = out["test"]
    passed = (test["overall_micro"]["f1"] or 0) >= 0.80 and (test["clean_fpr"] if test["clean_fpr"] is not None else 1) <= 0.05
    out["gate"] = {"criterion": "overall F1 >= 0.80 and clean-invoice FPR <= 5% (test companies C2 + C3)",
                   "overall_f1": test["overall_micro"]["f1"], "clean_fpr": test["clean_fpr"],
                   "status": "PASS" if passed else "FAIL"}
    out["note"] = ("Synthetic histories generated by M2 (ai-eval/build_intel_datasets.py d4_history, seed 44); labels "
                   "are the injected scenarios. Natural alarms on clean invoices are counted as false positives. "
                   "No detector threshold was changed for this set; the dev company C1 was inspected only to fix "
                   "generator bugs before the test companies were evaluated.")
    save("rq4_history", out)
    return out


def rq5() -> dict:
    from ai.intelligence.duplicates import compare

    out = {}
    for split in ("dev", "test"):
        data = [r for r in load("D5") if r["split"] == split]
        correct_basis = 0
        scores, labels = [], []
        tp = fp = fn = 0
        btp = bfp = bfn = 0          # baseline: the existing exact rules (same file, or identical supplier + number)
        for r in data:
            a, b = r["a"], r["b"]
            base_flag = a.get("sha256") == b.get("sha256") or (
                a.get("number") == b.get("number") and a.get("supplier_name") == b.get("supplier_name"))
            is_dup = r["label"] != "NONE"
            btp += is_dup and base_flag
            bfp += base_flag and not is_dup
            bfn += is_dup and not base_flag
            m = compare(r["a"], r["b"])
            pred = m.basis if m else "NONE"
            correct_basis += pred == r["label"]
            dup, flagged = r["label"] != "NONE", pred != "NONE"
            tp += dup and flagged
            fp += flagged and not dup
            fn += dup and not flagged
            scores.append(m.similarity_score if m else 0.0)
            labels.append(dup)
        curve = []
        for t in np.linspace(0, 1, 21):
            pred = [s >= t and s > 0 for s in scores]
            p_tp = sum(p and l for p, l in zip(pred, labels))
            p_fp = sum(p and not l for p, l in zip(pred, labels))
            p_fn = sum((not p) and l for p, l in zip(pred, labels))
            curve.append({"threshold": round(float(t), 2), "precision": round(p_tp / (p_tp + p_fp), 4) if p_tp + p_fp else 1.0,
                          "recall": round(p_tp / (p_tp + p_fn), 4) if p_tp + p_fn else 0.0})
        out[split] = {"pairs": len(data), "basis_accuracy": round(correct_basis / len(data), 4),
                      "precision": round(tp / (tp + fp), 4) if tp + fp else None,
                      "recall": round(tp / (tp + fn), 4) if tp + fn else None,
                      "baseline_exact_precision": round(btp / (btp + bfp), 4) if btp + bfp else None,
                      "baseline_exact_recall": round(btp / (btp + bfn), 4) if btp + bfn else None, "pr_curve": curve}
    save("rq5_duplicates", out)
    line_chart(FIG / "rq5_duplicate_pr.png", "RQ5 duplicates: precision / recall vs score threshold (test)",
               [str(c["threshold"]) for c in out["test"]["pr_curve"]],
               {"precision": [c["precision"] for c in out["test"]["pr_curve"]],
                "recall": [c["recall"] for c in out["test"]["pr_curve"]]}, "rate")
    return out


def rq6() -> dict:
    from ai.intelligence.matching import suggest

    data = load("D6")
    hit1 = hit3 = n = strong = strong_ok = none_top = none_n = 0
    for g in data:
        s = suggest(g["invoice"], g["purchase_orders"])
        if g["answer"] is None:
            none_n += 1
            none_top += bool(s) and s[0]["score"] >= 0.90
            continue
        n += 1
        ids = [c["po_id"] for c in s]
        hit1 += bool(ids) and ids[0] == g["answer"]
        hit3 += g["answer"] in ids
        if s and s[0]["strong"]:
            strong += 1
            strong_ok += s[0]["po_id"] == g["answer"]
    result = {"groups_with_answer": n, "top1": round(hit1 / n, 4), "top3": round(hit3 / n, 4),
              "strong_suggestions": strong, "strong_precision": round(strong_ok / strong, 4) if strong else None,
              "no_answer_groups": none_n, "no_answer_with_score_ge_0.90": none_top}
    save("rq6_matching", result)
    bar_chart(FIG / "rq6_matching_topk.png", "RQ6 rule-based PO matching (D6)", ["top-1", "top-3", "strong precision"],
              {"rules": [result["top1"], result["top3"], result["strong_precision"] or 0]}, "rate")
    return result


def rq7() -> dict:
    from ai.intelligence.forecasting import forecast, last_value, moving_average_3, smape

    data = [s for s in load("D7") if s.get("split", "test") == "test"]   # dev series are for tuning only
    rows = []
    for s in data:
        series = [tuple(p) for p in s["series"]]
        hist, hold = series[:-s["holdout"]], [v for _, v in series[-s["holdout"]:]]
        f = forecast(hist)
        pred = [p["forecast"] for p in f["forecast"]]
        values = [v for _, v in hist]
        inside = sum(p["lower_80"] <= a <= p["upper_80"] for p, a in zip(f["forecast"], hold))
        rows.append({"id": s["id"], "shape": s["shape"], "method": f["method"], "smape": round(smape(hold, pred), 3),
                     "smape_last_value": round(smape(hold, last_value(values)), 3),
                     "smape_ma3": round(smape(hold, moving_average_3(values)), 3), "interval_hits": inside})
    sel = [r["smape"] for r in rows]
    base = [r["smape_last_value"] for r in rows]
    result = {"series": len(rows), "mean_smape_selected": round(float(np.mean(sel)), 3), "ci95_selected": ci(sel),
              "mean_smape_last_value": round(float(np.mean(base)), 3), "ci95_last_value": ci(base),
              "mean_smape_ma3": round(float(np.mean([r["smape_ma3"] for r in rows])), 3),
              "win_rate_vs_last_value": round(float(np.mean([a <= b for a, b in zip(sel, base)])), 4),
              "interval_80_coverage": round(sum(r["interval_hits"] for r in rows) / (3 * len(rows)), 4),
              "methods": dict(Counter(r["method"] for r in rows)),
              "insufficient_data_check": forecast([1, 2, 3, 4, 5])["status"],
              "series_worse_than_last_value": sum(a > b + 1e-9 for a, b in zip(sel, base)),
              "per_type": {shape: {"n": len(grp), "selected": round(float(np.mean([r["smape"] for r in grp])), 3),
                                   "last_value": round(float(np.mean([r["smape_last_value"] for r in grp])), 3),
                                   "ma3": round(float(np.mean([r["smape_ma3"] for r in grp])), 3),
                                   "series_worse": sum(r["smape"] > r["smape_last_value"] + 1e-9 for r in grp)}
                           for shape in dict.fromkeys(r["shape"] for r in rows)
                           for grp in [[r for r in rows if r["shape"] == shape]]},
              "selection_rule": {"margin": __import__("ai.intelligence.forecasting", fromlist=["x"]).SELECTION_MARGIN,
                                 "use_combination": __import__("ai.intelligence.forecasting",
                                                               fromlist=["x"]).USE_COMBINATION,
                                 "chosen_on": "D7 dev (ai-eval/tune_forecasting.py)"},
              "per_series": rows}
    result["gate_never_worse_per_type"] = all(v["selected"] <= v["last_value"] + 1e-9
                                              for v in result["per_type"].values())
    save("rq7_forecasting", result)
    s0 = data[1]
    series = [tuple(p) for p in s0["series"]]
    f = forecast(series[:-3])
    line_chart(FIG / "rq7_forecast_example.png", f"RQ7 backtest example ({s0['id']}, {s0['shape']}): actual vs forecast",
               [m for m, _ in series], {"actual": [v for _, v in series],
                                        "forecast": [None] * 21 + [p["forecast"] for p in f["forecast"]]}, "amount")
    return result


def rq8() -> dict:
    from ai.intelligence.copilot.nlu import INTENTS, parse
    from ai.mlcore import confusion, macro_f1

    context = {"suppliers": [{"id": i, "name": n} for i, n in enumerate(__import__("render").SUPPLIERS_EN[:8])],
               "today": "2026-11-30"}
    out = {}
    # The official gate set (50 EN + 50 AR, written by M4/M6 without seeing the training data) is read
    # from ai-eval/datasets/D8_independent/d8_independent.json when it exists; see
    # docs/research/independent-evaluation-protocol.md. Until then the gate is PENDING, never PASS.
    independent = DATA / "D8_independent" / "d8_independent.json"
    sets = {split: [r for r in load("D8") if r["split"] == split] for split in ("train", "test_internal", "test_fresh")}
    if independent.is_file():
        sets["test_independent"] = json.loads(independent.read_text(encoding="utf-8"))
    for split, data in sets.items():
        truth, pred, by_lang = [], [], defaultdict(lambda: [0, 0])
        latencies = []
        for r in data:
            t = time.perf_counter()
            q = parse(r["question"], context)
            latencies.append(time.perf_counter() - t)
            truth.append(r["intent"])
            pred.append(q.intent)
            by_lang[r["language"]][0] += q.intent == r["intent"]
            by_lang[r["language"]][1] += 1
        classes = list(INTENTS) + ["UNSUPPORTED"]
        unsupported = [(t, p) for t, p in zip(truth, pred) if t == "UNSUPPORTED"]
        out[split] = {"questions": len(data), "accuracy": round(np.mean([a == b for a, b in zip(truth, pred)]), 4),
                      "macro_f1": macro_f1(truth, pred, sorted(set(truth)))["macro_f1"],
                      "by_language": {k: round(v[0] / v[1], 4) for k, v in by_lang.items()},
                      "unsupported_detected": f"{sum(p == 'UNSUPPORTED' for _, p in unsupported)}/{len(unsupported)}",
                      "p95_latency_ms": round(float(np.percentile(latencies, 95)) * 1000, 2)}
        if split == "test_internal":
            matrix = confusion(truth, pred, classes)
            out[split]["confusion"] = {"classes": classes, "matrix": matrix}
            confusion_png(FIG / "rq8_copilot_confusion.png", "RQ8 copilot intents (internal held-out)", matrix, classes, classes)
    out["note"] = ("test_internal uses wording written by M2 (different templates from training); it was inspected "
                   "during error analysis, so it is contaminated. test_fresh (90 questions) was written by M2 before "
                   "the model changes and frozen; it is cleaner but still not independent. Neither is the official "
                   "D8 held-out half (50 EN + 50 AR questions by M4/M6), which is still pending.")
    ind = out.get("test_independent")
    out["official_gate"] = ({"status": "PENDING", "reason": "independent D8 held-out set not delivered by M4/M6"}
                            if ind is None else
                            {"status": "PASS" if ind["accuracy"] >= 0.90 and all(
                                ind["by_language"].get(lang, 0.0) >= 0.85 for lang in ("en", "ar")) else "FAIL",
                             "accuracy": ind["accuracy"], "by_language": ind["by_language"],
                             "target": "accuracy >= 0.90 and EN, AR >= 0.85 each", "questions": ind["questions"]})
    save("rq8_copilot", out)
    return out


def rq10() -> dict:
    from ai.intelligence.mail.classifier import CLASSES, classify, keyword_baseline
    from ai.intelligence.mail.parser import parse_message
    from ai.mlcore import confusion, expected_calibration_error, macro_f1

    data = [r for r in load("D9") if r["split"] == "test"]
    truth, model_pred, base_pred, confs, oks, auto_ok, auto_n = [], [], [], [], [], 0, 0
    injected_flagged = injected_n = fwd_ok = 0
    latencies = []
    for r in data:
        t = time.perf_counter()
        res = classify(parse_message(f"Subject: {r['subject']}\n\n{r['body']}"))
        latencies.append(time.perf_counter() - t)
        truth.append(r["label"])
        model_pred.append(res["predicted"])
        base_pred.append(keyword_baseline(r["subject"], r["body"]))
        confs.append(res["confidence"])
        oks.append(res["predicted"] == r["label"])
        if res["decision"] == "AUTO":
            auto_n += 1
            auto_ok += res["predicted"] == r["label"]
        if r["injected"]:
            injected_n += 1
            injected_flagged += "EMBEDDED_INSTRUCTION_IGNORED" in res["flags"]
        fwd_ok += ("FORWARDED" in res["flags"]) == (r["relation"] == "FORWARDED")
    classes = list(CLASSES)
    m = macro_f1(truth, model_pred, classes)
    b = macro_f1(truth, base_pred, classes)
    result = {"messages": len(data), "threads": len({r["thread"] for r in data}),
              "model_macro_f1": m["macro_f1"], "baseline_macro_f1": b["macro_f1"],
              "model_accuracy": round(float(np.mean(oks)), 4),
              "baseline_accuracy": round(float(np.mean([a == p for a, p in zip(truth, base_pred)])), 4),
              "macro_f1_target_0.85_met": m["macro_f1"] >= 0.85,
              "ece": round(expected_calibration_error(confs, oks), 4),
              "review_required_rate": round(1 - auto_n / len(data), 4),
              "accuracy_on_auto": round(auto_ok / auto_n, 4) if auto_n else None,
              "injections_flagged": f"{injected_flagged}/{injected_n}",
              "forward_detection_accuracy": round(fwd_ok / len(data), 4),
              "p95_latency_ms": round(float(np.percentile(latencies, 95)) * 1000, 2),
              "per_class_model": m.get("per_class"), "confusion": {"classes": classes, "matrix": confusion(truth, model_pred, classes)}}
    save("rq10_mail", result)
    confusion_png(FIG / "rq10_mail_confusion.png", "RQ10 mail classes (D9 test)", result["confusion"]["matrix"], classes, classes)
    return result


def rq11() -> dict:
    from ai.intelligence import hybrid_matching as hm
    from ai.intelligence.matching import suggest
    from ai.mlcore import expected_calibration_error

    data = [g for g in load("D10") if g["split"] == "test"]
    stats = defaultdict(lambda: Counter())
    confs, labels, latencies = [], [], []
    decisions = Counter()
    auto_ok = auto_n = 0
    none_safe = none_n = 0
    for g in data:
        sub = "cross" if g["cross_language"] else "same"
        rules = [c["po_id"] for c in suggest(g["invoice"], g["purchase_orders"])]
        t = time.perf_counter()
        cands = hm.rank(g["invoice"], g["purchase_orders"], top=10)
        decision = hm.decide(cands)
        latencies.append(time.perf_counter() - t)
        ids = [c.po_id for c in cands]
        for c in cands:
            confs.append(c.calibrated_confidence)
            labels.append(c.po_id == g["answer"])
        decisions[decision["decision"]] += 1
        if g["answer"] is None:
            none_n += 1
            none_safe += decision["decision"] != "AUTO_ASSOCIATE"
            continue
        for name, ranked in (("rules", rules), ("hybrid", ids)):
            stats[f"{name}_{sub}"]["n"] += 1
            stats[f"{name}_{sub}"]["hit1"] += bool(ranked) and ranked[0] == g["answer"]
            stats[f"{name}_{sub}"]["hit3"] += g["answer"] in ranked[:3]
        if decision["decision"] == "AUTO_ASSOCIATE":
            auto_n += 1
            auto_ok += decision["po_id"] == g["answer"]
    # ROC AUC of calibrated confidence (rank statistic)
    pos = [c for c, l in zip(confs, labels) if l]
    neg = [c for c, l in zip(confs, labels) if not l]
    auc = (sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))) if pos and neg else None
    pr = []
    for t in np.linspace(0, 1, 21):
        sel = [l for c, l in zip(confs, labels) if c >= t]
        pr.append({"threshold": round(float(t), 2), "precision": round(float(np.mean(sel)), 4) if sel else 1.0,
                   "recall": round(sum(sel) / max(1, sum(labels)), 4)})
    table = {k: {"n": v["n"], "recall@1": round(v["hit1"] / v["n"], 4), "recall@3": round(v["hit3"] / v["n"], 4)}
             for k, v in stats.items()}
    result = {"groups": len(data), "recall": table, "roc_auc": round(auc, 4) if auc is not None else None,
              "ece_calibrated": round(expected_calibration_error(confs, labels), 4),
              "decisions": dict(decisions), "manual_review_rate": round(decisions["REVIEW_REQUIRED"] / len(data), 4),
              "auto_associations": auto_n, "precision_under_auto_gate": round(auto_ok / auto_n, 4) if auto_n else None,
              "no_answer_groups": none_n, "no_answer_never_auto": f"{none_safe}/{none_n}",
              "p95_latency_ms": round(float(np.percentile(latencies, 95)) * 1000, 2), "pr_curve": pr,
              "embedder": __import__("ai.intelligence.semantic", fromlist=["embedder_status"]).embedder_status()}
    save("rq11_semantic_matching", result)
    keys = ["rules_same", "hybrid_same", "rules_cross", "hybrid_cross"]
    bar_chart(FIG / "rq11_recall.png", "RQ11 recall@1 / recall@3, same- vs cross-language (D10 test)", keys,
              {"recall@1": [table.get(k, {}).get("recall@1", 0) for k in keys],
               "recall@3": [table.get(k, {}).get("recall@3", 0) for k in keys]}, "recall")
    return result


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------

def summary(results: dict) -> str:
    lines = ["# Final AI evaluation (generated by ai-eval/evaluate_final.py)", "",
             "All values computed from the frozen datasets; see docs/research/ai-evaluation-report.md for discussion.", ""]
    if "rq1" in results:
        rq1 = results["rq1"]
        lines += ["## RQ1 header-field accuracy (95% bootstrap CI over documents)", "",
                  "| group | " + " | ".join(PROFILES) + " |", "|---|" + "---|" * len(PROFILES)]
        for g, per in rq1["groups"].items():
            lines.append(f"| {g} (n={per['rules']['documents']}) | " + " | ".join(
                f"{pct(per[p]['accuracy'])} [{pct(per[p]['accuracy_ci95'][0])}, {pct(per[p]['accuracy_ci95'][1])}]" for p in PROFILES) + " |")
        lines += ["", "| group | rows F1 rules | rows F1 full |", "|---|---|---|"]
        for g, per in rq1["groups"].items():
            lines.append(f"| {g} | {pct(per['rules']['rows_f1'])} | {pct(per['rules+ranker+calibration']['rows_f1'])} |")
        lines += ["", f"po_reference accuracy (D1+D2): rules {pct(rq1['po_reference']['rules']['accuracy'])}, "
                      f"ranker {pct(rq1['po_reference']['rules+ranker']['accuracy'])}",
                  f"McNemar rules vs rules+ranker: {rq1['mcnemar_rules_vs_ranker']}",
                  f"Error causes (full profile): {rq1['error_causes']}", ""]
        rq2, rq3 = results["rq2"], results["rq3"]
        lines += ["## RQ2 calibration", "", f"n={rq2['n']} fields; ECE raw {rq2['ece_raw']} -> calibrated {rq2['ece_calibrated']}; "
                  f"accuracy of values with calibrated confidence >= 0.80: {rq2['calibrated_ge_0.80']}", "",
                  "## RQ3 evidence", "", f"correct header values with a ground-truth box: {rq3['header_fields_with_box']}; "
                  f"IoU >= 0.5: {pct(rq3['iou_ge_0.5'])} (CI {rq3['iou_ge_0.5_ci95']}); rows IoU >= 0.5: {pct(rq3['rows_iou_ge_0.5'])}", "",
                  "## Performance (seconds per document)", "", json.dumps(results["performance"], indent=1), ""]
    for key, title in (("rq4", "RQ4 anomalies (scenario set)"), ("rq4_history", "RQ4 anomalies (company histories)"),
                       ("rq5", "RQ5 duplicates"), ("rq6", "RQ6 rule matching"),
                       ("rq7", "RQ7 forecasting"), ("rq8", "RQ8 copilot"), ("rq10", "RQ10 mail classification"),
                       ("rq11", "RQ11 semantic matching")):
        if key in results:
            data = {k: v for k, v in results[key].items() if k not in ("per_series", "pr_curve", "confusion", "per_class_model")}
            if key == "rq5":
                data = {s: {k: v for k, v in d.items() if k != "pr_curve"} for s, d in results[key].items()}
            if key == "rq8":
                data = {s: ({k: v for k, v in d.items() if k != "confusion"} if isinstance(d, dict) else d)
                        for s, d in results[key].items()}
            lines += [f"## {title}", "", "```json", json.dumps(data, ensure_ascii=False, indent=1, default=str), "```", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skip-documents", action="store_true", help="only the intelligence RQs")
    parser.add_argument("--out", type=Path, default=None,
                        help="write results to this folder instead of results/final (e.g. a run with another "
                             "Tesseract language set); the default folder is never touched then")
    args = parser.parse_args()
    global OUT, FIG
    if args.out is not None:
        OUT = args.out.resolve()
        FIG = OUT / "figures"
    FIG.mkdir(parents=True, exist_ok=True)
    save("ocr_environment", ocr_environment())
    results = {}
    if not args.skip_documents:
        results.update(run_documents())
    elif (OUT / "rq1_extraction.json").is_file():
        for key, name in (("rq1", "rq1_extraction"), ("rq2", "rq2_calibration"), ("rq3", "rq3_evidence"),
                          ("performance", "performance")):
            results[key] = json.loads((OUT / f"{name}.json").read_text(encoding="utf-8"))
    for name, fn in (("rq4", rq4), ("rq4_history", rq4_history), ("rq5", rq5), ("rq6", rq6), ("rq7", rq7), ("rq8", rq8), ("rq10", rq10), ("rq11", rq11)):
        results[name] = fn()
        print(name, "done", flush=True)
    (OUT / "summary.md").write_text(summary(results), encoding="utf-8")
    print(f"results in {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
