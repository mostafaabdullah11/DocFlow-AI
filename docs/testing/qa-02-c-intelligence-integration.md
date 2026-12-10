# QA-02-C — Tranche 6: Intelligence (F-05, F-06, F-08)

Status: partial, component results measured; integrated verification NOT RUN.
Base: uploaded dev snapshot `07950cb` plus QA tranches 1–5. Requirements: master plan §6.4, §6.9, AI-02-F/G/H, BE-02-L, QA-02-C. All examples are fictional, independently constructed, and do not use frozen research data or Gemini.

| Cases | Coverage | Result |
|---|---|---|
| INTEL-DUP-01 (5 cases) | SHA-256, normalized supplier/number, dHash, text, probable duplicate | 5 passed |
| INTEL-DUP-02 (4 cases) | Date/amount/supplier negatives; dHash boundary; self-exclusion; strongest basis | 4 passed |
| INTEL-ANOM-01 (8 cases) | A1–A8 individually with positive and clean-control fixtures, severity and evidence | 8 passed |
| INTEL-ANOM-02 | Matched PO price above reference | 1 failed |
| INTEL-RISK-01 (5 cases) | Risk scores/levels, cap, resolved exclusion | 5 passed |
| INTEL-PO-01/02 | Supplier normalization, top 3 ranking, breakdown, alignment, ambiguous candidate | 2 passed |
| INTEL-API-01/02/03 | Same-file persistence, A5 resolution/risk recalculation, human acceptance creates PO match | 3 skipped (NOT RUN) |

Measured locally with the uploaded code: **24 passed, 1 failed, 3 skipped**, 28 collected. The direct tests call real pure intelligence functions, not HTTP or database mocks. This is component evidence, not proof of integrated feature acceptance or RQ4–RQ6 metrics.

## Potential defect QA-A2-PO-PRICE-01 (owner M2; confirm with M3)

- Contract §6.9: unit price increase >=20% above last approved price, **or above the matched PO price**. The literal second condition has no 20% floor.
- Reproduction: `python -m pytest tests/integration/qa02_intelligence_v2.py -k matched_po_price_increase_contract -v --tb=short`.
- Fictional item Paper, unit price 101; matched PO price 100; no previous approved price.
- Expected by literal §6.9: A2 MEDIUM with explanatory evidence. Actual: no A2 signal.
- `ai/intelligence/anomalies.py` uses the same 20% threshold for both references; uses PO only when the previous approved price is missing. Confirm intended semantics with feature owner and supervisor before changing contract or implementation. Suggested severity Medium, pending triage. Test remains failing intentionally. GitHub Issue still needs creation.
- Duplicate company default is 3 days (§6.4), whereas pure helper default is 30 days. Component tests pass the 3-day policy explicitly; verify backend passes company settings in integration. A differing helper default alone is not evidence of a runtime defect.

## External Gemini diagnostic (optional; X-06)

User's Windows terminal evidence: `ai/tests/test_live_gemini.py` returned 3 failures; first reported HTTP 401 UNAUTHENTICATED. Independent Google ListModels request returned API key not valid / ACCESS_TOKEN_TYPE_UNSUPPORTED even after key/project recreation. Authentication issue unresolved; no assertion about provider outage or root cause. User returned to offline mode. This is separate from required offline QA, and no credentials are retained in this report. No live Gemini requests were made by tranche 6.

## Run and handoff

```bash
python -m pytest tests/integration/qa02_intelligence_v2.py --collect-only -q
python -m pytest tests/integration/qa02_intelligence_v2.py -k 'not integrated' -v --tb=short
```

After reviewed DB v2, BE-02-L, and worker integration, use a dedicated migrated `*_test` database with a restricted `docflow_app`-member login, set `QA02_QUEUE_EXCLUSIVE=1`, stop other workers, then run the full module explicitly. Confirm H-03 final JSON shapes/statuses and worker launch contract first. No skip/assert bypass, no production data. No integrated results measured in this tranche.

Remaining: exercise all four duplicate bases through API and persistence (including actual rescan), seed approved history for A1–A8 via DB/API and verify stored evidence, N7/N8 delivery, permissions/tenant isolation, company-window wiring, A2 clarification and retest, suggestion dismissal, supplier price analytics, held-out benchmarks and CI discovery/gates. The provisional endpoint scenarios and fixture assumptions require validation after integration; not a completed QA-02-C sign-off.
