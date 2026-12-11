# QA-02 Test Report v2 — measured integration evidence (interim)

## 2026-12-11 integration checkpoint — NO-GO

See [integration evidence](evidence/qa02-integration-2026-12-11.md) for environment, run scope, results and limitations. This is a composite local integration snapshot, not a tagged release candidate: database/dev and remaining application files from `eebdb07`, backend/frontend from `69f29d3` (Seif), and QA tests from `feature/qa-02-ugrf-final`. Two QA fixtures were adapted in the disposable worktree for the retest; the original branch was not changed by those edits. Do not compare these runs as identical code/test snapshots.

| Run | Total | Passed | Failed | Skipped | Setup errors |
|---|---:|---:|---:|---:|---:|
| C/D initial integration | 241 | 123 | 83 | 20 | 15 |
| C/D integration retest | 241 | 133 | 88 | 20 | 0 |
| Worker opt-in subset | 64 | 32 | 13 | 0 | 19 |
| Chromium functional E2E | 5 | 1 | 4 | 0 | 0 |
| Accessibility opt-in retest | 8 | 0 | 8 | 0 | 0 |
| Firefox invoice smoke | 1 | 0 | 1 | 0 | 0 |

Runs overlap; do not sum counts as unique tests. The C/D retest passed 133/241 (55.19% of collected cases), or 133/221 (60.18% of non-skipped cases). These are test outcome ratios, not code coverage or release acceptance. WebKit, audit tamper, performance/resilience, UAT and independent research reproduction remain unverified. See [defect register](defect-register-v2.md) and [release readiness](release-readiness.md).

## Historical checkpoint — 2026-12-10

Historical candidate (2026-12-10): QA feature branch based on supplied dev snapshot `07950cb`. Local user-reported runs 2026-12-10, exact executed commit not captured. Historical QA-01 report retained in [archive](archive/qa-01/test-report.md). Do not combine unrelated snapshots or treat collection as execution.

| Suite / verification | Passed | Failed | Skipped / pending | Evidence |
|---|---:|---:|---:|---|
| Baseline auth | 8 | 0 | 0 | 9.08 s, local screenshot |
| Baseline security | 20 | 0 | 0 | 19.04 s, local screenshot |
| QA-02 C/D combined, offline | 109 | 6 | 126 | 10.40 s, local screenshot |
| Dataset integrity on Windows | 148 file hashes match | 0 mismatches | IM2 trusted freeze unverified | GHI follow-up evidence |
| Playwright discovery | 15 tests in 6 files discovered | — | runtime NOT RUN | GHI follow-up evidence |

Sources: [local run](evidence/qa02-local-run-2026-12-10.md), [follow-up](evidence/qa02-ghi-followup-2026-12-10.md). Six failed test IDs are not visible in the combined screenshot; do not infer exact identities. See individual tranche reports and [defect register](defect-register-v2.md). The database role assertion setup error was observed separately; no runtime result inferred for blocked tests. The explicit QA-02 file names require explicit invocation until test discovery and CI are fixed with M5.

## Remaining final release evidence (not established by these checkpoints)
- Database rebuild, AI/Backend/Frontend regression, lint/build and coverage against integrated candidate.
- Restricted v2 integration and security suite with all required cases executed; verify full RBAC matrix coverage against final OpenAPI.
- Full E2E-01…22, dark and light accessibility scans, final browser smoke, three consecutive green zero-retry runs.
- ZAP baseline/authenticated scan, ASVS review, manual exploratory/security sessions and supply chain scans.
- k6 mixed read/burst/soak, resilience, monitoring and recovery measurements; release CI/CD and production smoke.
- Independent H-18 reproduction, D3/D8, IM2 freeze comparison and 30 manual prediction checks; UAT and rehearsal results.

Record commit, command, environment, run timestamp, raw artifact path, pass/fail/skip, defect links and reviewer for each final run. Thresholds and complete gate list: [final acceptance](final-acceptance.md). No coverage, performance, UAT or release numbers invented.
