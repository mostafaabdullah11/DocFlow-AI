# QA-02 Test Report v2 — interim measured evidence

Candidate: QA feature branch based on supplied dev snapshot `07950cb`. Local user-reported runs 2026-12-10, exact executed commit not captured. Historical QA-01 report retained in [archive](archive/qa-01/test-report.md). Do not combine unrelated snapshots or treat collection as execution.

| Suite / verification | Passed | Failed | Skipped / pending | Evidence |
|---|---:|---:|---:|---|
| Baseline auth | 8 | 0 | 0 | 9.08 s, local screenshot |
| Baseline security | 20 | 0 | 0 | 19.04 s, local screenshot |
| QA-02 C/D combined, offline | 109 | 6 | 126 | 10.40 s, local screenshot |
| Dataset integrity on Windows | 148 file hashes match | 0 mismatches | IM2 trusted freeze unverified | GHI follow-up evidence |
| Playwright discovery | 15 tests in 6 files discovered | — | runtime NOT RUN | GHI follow-up evidence |

Sources: [local run](evidence/qa02-local-run-2026-12-10.md), [follow-up](evidence/qa02-ghi-followup-2026-12-10.md). Six failed test IDs are not visible in the combined screenshot; do not infer exact identities. See individual tranche reports and [defect register](defect-register-v2.md). The database role assertion setup error was observed separately; no runtime result inferred for blocked tests. The explicit QA-02 file names require explicit invocation until test discovery and CI are fixed with M5.

## Required final evidence (not measured here)
- Database rebuild, AI/Backend/Frontend regression, lint/build and coverage against integrated candidate.
- Restricted v2 integration and security suite with all required cases executed; verify full RBAC matrix coverage against final OpenAPI.
- Full E2E-01…22, dark and light accessibility scans, final browser smoke, three consecutive green zero-retry runs.
- ZAP baseline/authenticated scan, ASVS review, manual exploratory/security sessions and supply chain scans.
- k6 mixed read/burst/soak, resilience, monitoring and recovery measurements; release CI/CD and production smoke.
- Independent H-18 reproduction, D3/D8, IM2 freeze comparison and 30 manual prediction checks; UAT and rehearsal results.

Record commit, command, environment, run timestamp, raw artifact path, pass/fail/skip, defect links and reviewer for each final run. Thresholds and complete gate list: [final acceptance](final-acceptance.md). No coverage, performance, UAT or release numbers invented.
