# QA-02 local integration evidence — 2026-12-11

Status: interim, user-reported execution plus initial JUnit summary; not a release candidate or final sign-off.

## Environment and provenance

- Windows/Git Bash, detached `DocFlow-QA-Integration` worktree based on `origin/dev` at `eebdb07`; backend and frontend restored from `69f29d3` (Seif); QA tests restored from `feature/qa-02-ugrf-final` (exact QA SHA not captured here). This composite has no single release SHA. No commit, merge or push from the worktree.
- Isolated PostgreSQL 16 container `docflow-qa-v2-db`, port 15433, database `docflow_qa_v2_test`; 44 migrations applied. Restricted test login verified; no superuser or BYPASSRLS. Old unrelated containers not used. No passwords or tokens recorded.
- Backend :8000, frontend :5173 live, real AI processing configured, external LLM disabled. Frontend dependencies installed; npm ci reported zero vulnerabilities in that install, not full supply-chain approval. Playwright 1.66.0 reported. No staging or production test.
- Retest adapted only management and approval test fixtures in disposable worktree (temporary password flow, routes, fixture values and company settings GET/PUT). This changes test inputs/setup; comparison is not a pure product regression.

## Execution records

| Run | Total | Pass | Fail | Skip | Errors | Duration |
|---|---:|---:|---:|---:|---:|---|
| 2026-12-10 offline C/D | 241 | 109 | 6 | 126 | 0 | 10.40 s |
| 2026-12-11 initial C/D | 241 | 123 | 83 | 20 | 15 | 38.79 s |
| 2026-12-11 C/D retest | 241 | 133 | 88 | 20 | 0 | 98.01 s |
| Worker opt-in subset | 64 | 32 | 13 | 0 | 19 | 17.05 s |
| Chromium initial E2E including disabled axe tests | 13 | 1 | 4 | 8 | 0 | 1.7 min |
| Chromium first axe opt-in, duplicated command | 13 | 1 | 12 | 0 | 0 | 3.0 min |
| Accessibility-only retest | 8 | 0 | 8 | 0 | 0 | Not captured |
| Firefox invoice smoke | 1 | 0 | 1 | 0 | 0 | Not captured |

Initial integration JUnit timestamp 2026-12-11T11:51:39.481860+02:00; durations above are user-reported pytest/Playwright summaries. Setup errors are distinct from assertion failures; repeated/subset runs overlap and must not be summed. Some attempts never reached their assertions. Full QA-02 acceptance is not inferred from test collection.

## Initial integration JUnit breakdown (241 cases, before fixture adaptations)

| Suite | Pass | Fail | Skip | Error |
|---|---:|---:|---:|---:|
| AI | 8 | 2 | 2 | 0 |
| Analytics | 15 | 4 | 0 | 0 |
| Approval | 0 | 1 | 0 | 15 |
| Audit | 5 | 13 | 1 | 0 |
| Auth | 2 | 10 | 0 | 0 |
| Copilot | 61 | 8 | 0 | 0 |
| Intelligence | 24 | 1 | 3 | 0 |
| Management | 1 | 12 | 0 | 0 |
| Notifications | 0 | 10 | 9 | 0 |
| Processing | 0 | 0 | 5 | 0 |
| Security | 7 | 22 | 0 | 0 |
| Total | 123 | 83 | 20 | 15 |

Do not reuse these component counts for the retest without its JUnit XML.

## Browser and special tests

- Chromium company isolation passed; duplicate, failed extraction recovery and invoice workflows failed at review-button locator. PO matching failed at HTTP 422 missing revision. No assertion-level conclusion on later workflow steps.
- Accessibility: initial opt-in failed on six missing axe dependencies plus two page/locator failures. Local axe installation was attempted without saving package/lock changes. Final eight failures reported, with traces and error contexts; no final scan/violation counts established. Light theme only; dark theme and full WCAG compliance not verified.
- Firefox baseline invoice workflow failed; detailed cause not captured. WebKit download failed with timeout/connection reset. Full v2 cross-browser smoke scope not implemented in current configuration.
- Worker opt-in: `QA02_QUEUE_EXCLUSIVE=1` with AI/intelligence/notifications/processing explicit test files; 19 setup errors due to expected entrypoint mismatch. Restart durability not measured.
- Audit tamper: single opt-in attempted, connection failed before scenario; no tamper verdict. Not included in 241-case retest counts above.
- Performance: staging-only scripts present; k6 missing and approved staging prerequisites unconfirmed. Not run. UAT: real participants pending; QA-02 requires >=6, >=85% success and SUS >=70. Independent evaluation/freeze/H-18 reproduction not established.

## Evidence locations on the tester's machine (not committed here)

Under `DocFlow-QA-Integration/`: `qa02-integration-results.txt`, `qa02-integration-results.xml`, `qa02-retest-results.txt`, `qa02-retest-results.xml`, `qa02-worker-results.txt`, `qa02-worker-results.xml`. Browser artifacts under `tests/e2e/`: `test-results-accessibility/`, `test-results-axe-final/`, `test-results-firefox/`; default report/JUnit locations may have been overwritten by later invocations. Preserve available run-specific artifacts; do not assume all original reports remain. Raw logs/traces may include test credentials or tokens; redact before sharing, do not commit indiscriminately. No raw logs or secrets included by this documentation update.

## Recommendation

NO-GO for v1.0.0 and unverified final live demo. Continue QA remediation and evidence collection only. Defect owners and severities require team triage; no GitHub issue filing or sign-off claimed. Final acceptance remains pending/failed/blocked as indicated in the checklist.
