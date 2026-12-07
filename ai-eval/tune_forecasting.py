"""Choose the forecasting selection rule on the D7 *dev* series only (AI-02-I, RQ7).

    python ai-eval/tune_forecasting.py

Grid: relative margin a method must beat the last-value baseline by on the
rolling-origin backtest, with and without the combination method. Objective,
in order: fewest series types whose mean hold-out sMAPE is worse than the
baseline's, then fewest single series worse than the baseline, then lowest
mean sMAPE. The D7 test series are never read. Prints the grid and writes
ai-eval/results/final/rq7_selection_dev.json; the chosen values are then set
as SELECTION_MARGIN / USE_COMBINATION in ai/intelligence/forecasting.py.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.intelligence.forecasting import forecast, last_value, smape  # noqa: E402

MARGINS = (0.0, 0.05, 0.10, 0.15, 0.20, 0.30)


def evaluate(series_list, margin, use_combination):
    by_type, worse = defaultdict(list), 0
    for s in series_list:
        series = [tuple(p) for p in s["series"]]
        hist, hold = series[:-s["holdout"]], [v for _, v in series[-s["holdout"]:]]
        f = forecast(hist, margin=margin, use_combination=use_combination)
        sel = smape(hold, [p["forecast"] for p in f["forecast"]])
        base = smape(hold, last_value([v for _, v in hist]))
        worse += sel > base + 1e-9
        by_type[s["shape"]].append((sel, base))
    types_worse = sum(np.mean([a for a, _ in v]) > np.mean([b for _, b in v]) + 1e-9 for v in by_type.values())
    mean = float(np.mean([a for v in by_type.values() for a, _ in v]))
    return {"margin": margin, "use_combination": use_combination, "types_worse": int(types_worse),
            "series_worse": int(worse), "mean_smape": round(mean, 3),
            "per_type": {k: {"selected": round(float(np.mean([a for a, _ in v])), 3),
                             "last_value": round(float(np.mean([b for _, b in v])), 3)} for k, v in by_type.items()}}


def main() -> None:
    data = json.loads((ROOT / "ai-eval" / "datasets" / "D7" / "d7.json").read_text(encoding="utf-8"))
    dev = [s for s in data if s.get("split") == "dev"]
    assert dev, "D7 has no dev split: run ai-eval/build_intel_datasets.py"
    grid = [evaluate(dev, m, c) for c in (False, True) for m in MARGINS]
    best = min(grid, key=lambda g: (g["types_worse"], g["series_worse"], g["mean_smape"]))
    for g in grid:
        print(f"margin={g['margin']:.2f} combo={g['use_combination']!s:5}  types_worse={g['types_worse']} "
              f"series_worse={g['series_worse']:2d}  mean_sMAPE={g['mean_smape']}")
    print("chosen:", best["margin"], best["use_combination"])
    out = ROOT / "ai-eval" / "results" / "final"
    out.mkdir(parents=True, exist_ok=True)
    (out / "rq7_selection_dev.json").write_text(json.dumps({"dev_series": len(dev), "grid": grid, "chosen": best},
                                                           indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
