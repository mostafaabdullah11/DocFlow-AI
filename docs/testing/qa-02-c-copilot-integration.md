# QA-02-C — Tranche 8: Financial copilot (F-04)

Status: partial; offline component checks measured; integrated API scenarios NOT RUN.
Base: uploaded dev `07950cb` with QA tranches 1–7 applied. Requirements: master plan §6.10, BE-02-N, QA-02-C/D/I, RQ8. No live Gemini or real company data.

| Cases | Scope | Measured result |
|---|---|---|
| COP-01 | 13 master catalogue intents × English/Arabic, language, permission metadata, confidence, deterministic output | 26 passed |
| COP-02 | Amount, currency and month/year slots | 2 passed |
| COP-03 | Comparison periods in EN/AR | 1 passed, 1 failed |
| COP-04 | Negated approval status | 1 failed |
| COP-05 | Out-of-scope and write requests, read-only refusal and suggestions | 4 passed |
| COP-06 | 13 answer templates × EN/AR, reference values, chart data and citation pass-through | 26 passed |
| COP-07 | Empty results in EN/AR | 2 passed |
| COP-API-01 | EN/AR total spend, exact seeded totals, other tenant excluded, citations present | 2 NOT RUN |
| COP-API-02 | EN/AR employee financial permissions | 2 NOT RUN |
| COP-API-03 | Question length limit and suggestions endpoint | 2 NOT RUN |

Measured `python -m pytest tests/integration/qa02_copilot_v2.py -q --tb=short -rs` with no test database URL: **61 passed, 2 failed, 6 skipped (69 total)** in 0.84 s. Component tests invoke real NLU and renderer with fictional values. Renderer tests do not establish correctness of backend calculations or authorization. No frozen D8 data was used.

## Findings for M2

### QA-COP-AR-PERIOD-01 — missing comparison month (suggested Medium)

- Reproduce: `python -m pytest tests/integration/qa02_copilot_v2.py -k compare_periods_keeps_both_months -v --tb=short`.
- Input: `قارن إنفاق مارس وأبريل`, context date 2026-06-15.
- Expected: `compare_periods`, March 1–31, and `compare_to` April 1–30.
- Actual: intent correct; only March returned; `compare_to` absent. English equivalent passes.
- Source: `ai/intelligence/copilot/nlu.py`, `extract_period()`: token-based month recognition; investigate Arabic conjunction handling. No fix applied.

### QA-COP-NEGATED-STATUS-01 — negated filter interpreted as positive (potential requirement/behavior defect, suggested Medium)

- Reproduce: `python -m pytest tests/integration/qa02_copilot_v2.py -k negated_approval -v --tb=short`.
- Input: `What invoices are not approved?`.
- Expected: do not select only APPROVED invoices; a supported negated filter or unsupported response is acceptable.
- Actual: `documents_by_status`, `status=APPROVED`, confidence 0.8123. API execution not observed.
- Source: `ai/intelligence/copilot/nlu.py`, `extract_slots()`; substring status detection. Negation behavior is not explicitly specified in §6.10; confirm scope with M2/M3. Do not confuse NLU output with actual database leakage.

## Integrated cases and limitations

`POST /copilot/query` and `GET /copilot/suggestions` are specified by BE-02-N. Nested response `data` fields follow the renderer contract provisionally; H-14 must confirm them. The tests reuse the fictional analytics seed (January approved EGP 150 from two invoices; pending, USD, February and another tenant's EGP 9999 excluded). The presence of citations is checked, not full citation correctness: exact IDs/filters and their contribution must be verified after H-14. Restricted application DB guard is unchanged. No integrated case was executed here.

Run the direct tests locally even if the current DB is privileged:

```bash
python -m pytest tests/integration/qa02_copilot_v2.py --collect-only -q
python -m pytest tests/integration/qa02_copilot_v2.py -k 'not integrated' -v --tb=short
```

Remaining: real API results and exact citations for all 13 intents in both languages; supplier-context cross-tenant leakage and own-task scope; permission matrix, parameterized query inspection, injection and rate-limit tests (QA-02-D); audit events, E2E-16/21; CI discovery and RQ8 independent gate. Current AI snapshot additionally contains 7 lifecycle intents documented by M2; their baseline scope requires team confirmation, not silently treated as part of the 13-intent gate. The independent protocol assigns M6 50 Arabic questions, written without prior exposure to model/training/error analysis: arrange an unexposed writer or supervisor-approved protocol adjustment and document authorship before freezing; these smoke cases cannot substitute. This tranche does not close QA-02-C or RQ8.
