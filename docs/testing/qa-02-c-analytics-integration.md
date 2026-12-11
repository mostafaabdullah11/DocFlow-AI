# QA-02-C — Tranche 7: Analytics and forecasting (F-07, F-18, F-22)

Status: partial; component results measured, integrated scenarios NOT RUN.
Base: supplied dev snapshot `07950cb` plus QA tranches 1–6. Requirements: QA-02-C, AI-02-I, DB-02-I, BE-02-M, §5.1, §6.12 and RQ7. Independent fictional examples; no frozen D7 data or live LLM requests.

| Case group | Verification | Result |
|---|---|---|
| AN-01 | Empty, one and five months return insufficient data | 3 passed |
| AN-02 | Last value, moving average and Holt arithmetic | 1 passed |
| AN-03 | Rolling-origin sMAPE, MAE and residual reference | 1 passed |
| AN-04 | Four series: deterministic, three months, ordered finite intervals, selected backtest score not worse than baseline | 4 passed |
| AN-05 | Linear trend and year boundary | 1 passed |
| AN-06 | Ordered nonnegative forecast interval after spending drops to zero | 1 failed |
| AN-07 | Monthly totals, missing months, invalid/missing fields | 1 passed |
| AN-08 | Month-over-month change, zero denominator | 1 passed |
| AN-09 | Supplier Pareto, concentration and invoice mean, zero spend | 2 passed |
| AN-DB-01 | Real monthly view: approval state, currency, company isolation | NOT RUN |
| AN-API-01 | Monthly API currency filter | NOT RUN |
| AN-API-02 | Forecast API insufficient history | NOT RUN |
| AN-API-03 | CSV report values and date filtering | NOT RUN |

Measured command: `env -u DOCFLOW_TEST_DATABASE_URL python -m pytest tests/integration/qa02_analytics_v2.py -q --tb=short -rs` — **14 passed, 1 failed, 4 skipped** (19 cases). The four integrated cases require the restricted application role, reviewed migrations and backend H-14. The skip is not acceptance evidence. Component cases call real functions, not mocks.

## Defect QA-F07-INTERVAL-01 — forecast interval bounds (M2; suggested Medium)

- Reproduction: `python -m pytest tests/integration/qa02_analytics_v2.py -k interval_bounds_after_spend_drops_to_zero -v --tb=short`.
- Input: six months `[100, 100, 100, 100, 100, 0]` starting January 2026.
- Expected: ordered nonnegative interval (`0 <= lower_80 <= upper_80`).
- Actual: August forecast 0, lower bound 0, upper bound -10; September upper bound -100. The code clips only the lower bound. The interval is inverted, irrespective of whether negative spending is a supported concept.
- Source: `ai/intelligence/forecasting.py`, `forecast()`. Notify M2; no production code changed. GitHub Issue and retest pending.

## Integration fixture and contract assumptions

Fixture uses a newly registered fictional tenant, seeds six invoice/document pairs in a restricted `*_test` database, and checks exact expected totals: EGP January 150 (2 approved), EGP February 70 (1), USD January 30 (1). Pending and archived-pending invoices are excluded. Another tenant's 9999 EGP is not visible through the unfiltered view. Seeded approved states deliberately isolate reporting arithmetic; they do not verify approval workflow. No production or frozen research data. API response `data`, field names and CSV headers are provisional (mapped from migration 130 view); confirm against H-14 OpenAPI and final report schema before interpreting failures. No API/DB scenarios executed here.

## Run

```bash
python -m pytest tests/integration/qa02_analytics_v2.py --collect-only -q
python -m pytest tests/integration/qa02_analytics_v2.py -k 'not integrated' -v --tb=short
```

After reviewed DB and backend handoffs, run the whole module with `DOCFLOW_TEST_DATABASE_URL` set to a migrated isolated `*_test` DB, using a restricted docflow_app-member login. No bypass of the security fixture. Explicit invocation until CI discovery is integrated.

Remaining: all other report types and JSON/XLSX exports, supplier-filtered forecasting, full KPI/dashboard validation and separate validation counters, six-month/three-month API forecast with seeded history, role-denial tests, supplier views, seed verification, E2E-17, RQ7 held-out benchmark, CI and release verification. This tranche does not close QA-02-C or prove RQ7.
