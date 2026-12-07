"""Monthly spending forecasts and spending analysis (AI-02-I, F-07, RQ7). numpy only.

* Methods: ``last_value`` (baseline), ``moving_average_3``, ``holt`` (linear
  exponential smoothing, alpha and beta grid-searched per series on the
  backtest).
* Selection: rolling-origin backtest over the history (horizons 1-3 months),
  metric sMAPE (MAE secondary). Needs at least 6 months; otherwise
  ``status = INSUFFICIENT_DATA`` and no forecast.
* Output: 3 future months with point forecasts and an 80% interval from the
  empirical backtest residual quantiles (10th/90th, per horizon), the chosen
  method, its backtest error and a plain explanation.
"""
from __future__ import annotations

from datetime import date

import numpy as np

MIN_MONTHS = 6
HORIZON = 3
ALPHAS = (0.2, 0.4, 0.6, 0.8)
BETAS = (0.0, 0.1, 0.3, 0.5)


def smape(actual, predicted) -> float:
    a, p = np.asarray(actual, dtype=float), np.asarray(predicted, dtype=float)
    denom = np.abs(a) + np.abs(p)
    mask = denom > 0
    if not mask.any():
        return 0.0
    return float(np.mean(2 * np.abs(a[mask] - p[mask]) / denom[mask]) * 100)


def last_value(history, horizon: int = HORIZON, **_):
    return [float(history[-1])] * horizon


def moving_average_3(history, horizon: int = HORIZON, **_):
    return [float(np.mean(history[-3:]))] * horizon


def holt(history, horizon: int = HORIZON, alpha: float = 0.5, beta: float = 0.1):
    y = np.asarray(history, dtype=float)
    level, trend = y[0], (y[1] - y[0]) if len(y) > 1 else 0.0
    for value in y[1:]:
        previous = level
        level = alpha * value + (1 - alpha) * (level + trend)
        trend = beta * (level - previous) + (1 - beta) * trend
    return [float(max(0.0, level + (h + 1) * trend)) for h in range(horizon)]


def combination(history, horizon: int = HORIZON, **_):
    """Equal-weight mean of last value, 3-month average and Holt (alpha 0.4, beta 0.1).
    Forecast combination is a standard way to reduce the risk of a single bad pick."""

    parts = [last_value(history, horizon), moving_average_3(history, horizon), holt(history, horizon, 0.4, 0.1)]
    return [float(np.mean([p[h] for p in parts])) for h in range(horizon)]


METHODS = {"last_value": last_value, "moving_average_3": moving_average_3, "holt": holt, "combination": combination}

# Selection rule, chosen on the D7 *dev* series only (ai-eval/tune_forecasting.py; never on test):
# a method other than the last-value baseline is used only when its backtest sMAPE beats the
# baseline's by at least SELECTION_MARGIN (relative); otherwise the baseline is kept.
# USE_COMBINATION adds the combination method to the candidates.
SELECTION_MARGIN = 0.30
USE_COMBINATION = True


def backtest(history, method: str, params: dict | None = None, horizon: int = HORIZON, min_train: int = 3):
    """Rolling-origin backtest: errors per horizon step. Returns (smape, mae, residuals[h])."""

    fn = METHODS[method]
    params = params or {}
    actual, predicted = [], []
    residuals = {h: [] for h in range(horizon)}
    for origin in range(min_train, len(history)):
        forecast = fn(history[:origin], horizon=horizon, **params)
        for h in range(horizon):
            if origin + h < len(history):
                actual.append(history[origin + h])
                predicted.append(forecast[h])
                residuals[h].append(history[origin + h] - forecast[h])
    if not actual:
        return float("inf"), float("inf"), residuals
    return smape(actual, predicted), float(np.mean(np.abs(np.subtract(actual, predicted)))), residuals


def _add_months(year: int, month: int, n: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + n
    return index // 12, index % 12 + 1


def forecast(series: list[tuple[str, float]] | list[float], horizon: int = HORIZON, start: str | None = None,
             margin: float | None = None, use_combination: bool | None = None) -> dict:
    """``series``: [(YYYY-MM, amount), ...] in time order (or plain amounts with ``start``)."""

    if series and isinstance(series[0], (tuple, list)):
        months = [m for m, _ in series]
        values = [float(v) for _, v in series]
    else:
        values = [float(v) for v in series or []]
        months = []
        if start:
            y, m = int(start[:4]), int(start[5:7])
            months = [f"{_add_months(y, m, i)[0]:04d}-{_add_months(y, m, i)[1]:02d}" for i in range(len(values))]
    if len(values) < MIN_MONTHS:
        return {"status": "INSUFFICIENT_DATA", "months_available": len(values), "months_required": MIN_MONTHS,
                "explanation": f"At least {MIN_MONTHS} months of history are needed; {len(values)} available.",
                "forecast": []}

    margin = SELECTION_MARGIN if margin is None else margin
    use_combination = USE_COMBINATION if use_combination is None else use_combination
    candidates = [("last_value", {}), ("moving_average_3", {})]
    candidates += [("holt", {"alpha": a, "beta": b}) for a in ALPHAS for b in BETAS]
    if use_combination:
        candidates.append(("combination", {}))
    results = []
    for method, params in candidates:
        s, mae, residuals = backtest(values, method, params, horizon)
        results.append((round(s, 6), round(mae, 6), method, params, residuals))
    results.sort(key=lambda r: (r[0], r[1], list(METHODS).index(r[2]), sorted(r[3].items())))
    baseline = next(r for r in results if r[2] == "last_value")
    best = results[0]
    if best[2] != "last_value" and best[0] > baseline[0] * (1 - margin):
        best = baseline            # not clearly better than the baseline on the backtest: keep the baseline
    point = METHODS[best[2]](values, horizon=horizon, **best[3])

    if months:
        y, m = int(months[-1][:4]), int(months[-1][5:7])
        future = [f"{_add_months(y, m, i + 1)[0]:04d}-{_add_months(y, m, i + 1)[1]:02d}" for i in range(horizon)]
    else:
        future = [f"+{i + 1}" for i in range(horizon)]
    out = []
    for h in range(horizon):
        res = best[4].get(h) or [0.0]
        lo, hi = np.quantile(res, 0.10), np.quantile(res, 0.90)
        out.append({"month": future[h], "forecast": round(point[h], 2),
                    "lower_80": round(max(0.0, point[h] + float(lo)), 2), "upper_80": round(point[h] + float(hi), 2)})
    label = {"last_value": "Last value", "moving_average_3": "3-month moving average", "holt": "Holt",
             "combination": "Combination (last value, 3-month average, Holt)"}[best[2]]
    return {
        "status": "OK", "method": best[2], "params": best[3],
        "backtest_smape": round(best[0], 2), "backtest_mae": round(best[1], 2),
        "baseline_smape": round(baseline[0], 2),
        "explanation": f"{label} chosen: backtest sMAPE {best[0]:.1f}% vs baseline {baseline[0]:.1f}%.",
        "forecast": out,
    }


# ---------------------------------------------------------------------------
# Spending analysis
# ---------------------------------------------------------------------------

def monthly_totals(documents: list[dict]) -> list[tuple[str, float]]:
    """[(YYYY-MM, total)] from documents with 'date' and 'total_amount', gaps filled with 0."""

    sums: dict[str, float] = {}
    for d in documents:
        if d.get("date") and d.get("total_amount") is not None:
            key = str(d["date"])[:7]
            sums[key] = sums.get(key, 0.0) + float(d["total_amount"])
    if not sums:
        return []
    keys = sorted(sums)
    y, m = int(keys[0][:4]), int(keys[0][5:7])
    end = keys[-1]
    out = []
    i = 0
    while True:
        yy, mm = _add_months(y, m, i)
        key = f"{yy:04d}-{mm:02d}"
        out.append((key, round(sums.get(key, 0.0), 2)))
        if key == end:
            return out
        i += 1


def month_over_month(series: list[tuple[str, float]]) -> list[dict]:
    out = []
    for (m0, v0), (m1, v1) in zip(series, series[1:]):
        out.append({"month": m1, "change": round(v1 - v0, 2), "change_pct": round((v1 - v0) / v0, 4) if v0 else None})
    return out


def supplier_shares(documents: list[dict]) -> dict:
    """Pareto of spend by supplier: shares, top-3 concentration and average invoice value."""

    from ai.intelligence.suppliers import supplier_key

    totals: dict[str, float] = {}
    names: dict[str, str] = {}
    amounts = []
    for d in documents:
        if d.get("total_amount") is None:
            continue
        key = supplier_key(d.get("supplier_name")) or "(unknown)"
        names.setdefault(key, d.get("supplier_name") or "(unknown)")
        totals[key] = totals.get(key, 0.0) + float(d["total_amount"])
        amounts.append(float(d["total_amount"]))
    grand = sum(totals.values())
    ranked = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    cumulative, rows = 0.0, []
    for key, value in ranked:
        cumulative += value
        rows.append({"supplier": names[key], "total": round(value, 2), "share": round(value / grand, 4) if grand else 0.0,
                     "cumulative_share": round(cumulative / grand, 4) if grand else 0.0})
    return {
        "suppliers": rows,
        "top3_share": round(sum(r["total"] for r in rows[:3]) / grand, 4) if grand else 0.0,
        "average_invoice_value": round(float(np.mean(amounts)), 2) if amounts else 0.0,
        "documents": len(amounts),
    }


def current_month(today: date | None = None) -> str:
    today = today or date.today()
    return f"{today.year:04d}-{today.month:02d}"
