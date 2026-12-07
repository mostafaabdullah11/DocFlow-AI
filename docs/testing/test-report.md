# DocFlow AI — Test Report

| Item | Value |
|---|---|
| Execution date | 2026-12-04 |
| Application version | branch `dev`, base commit `a478bd3` + uncommitted review changes (`APP_VERSION` 0.1.0) |
| Environment | Local Windows 11 workstation, PostgreSQL test cluster, real AI/OCR with LLM disabled — see [test-environment.md](test-environment.md) |
| Executed by | Automated suites run during the task review (Claude Code), results copied from the console output |

All numbers below are measured results from this execution. Nothing was
estimated. Code coverage percentages were **not measured**.

## 1. Results by suite

| Suite | Command | Total | Passed | Failed | Skipped / not run |
|---|---|---|---|---|---|
| Database (M1) | `pytest database/tests` | 43 | 43 | 0 | 0 |
| Database rebuild | migrate → seed → tests → rollback all 17 → re-migrate → tests | 2 runs × 43 | 86 | 0 | 0 |
| AI/OCR (M2) | `pytest ai/tests` | 930 | 926 | 0 | 4 skipped: 3 live-Gemini tests (require `DOCFLOW_LIVE_TESTS=1`, paid service), 1 documented case (blank PDF passes file validation) |
| Backend (M3) | `pytest` in `backend/` with PostgreSQL | 381 | 381 | 0 | 0 |
| Backend lint | `ruff check .` | — | clean | 0 | — |
| Frontend (M4) | `npm test` (9 files) | 73 | 73 | 0 | 0 |
| Frontend lint / typecheck / build | `npm run lint`, `tsc`, `npm run build` | — | 0 errors (3 `react-hooks/exhaustive-deps` warnings), typecheck OK, build OK | 0 | — |
| QA integration (M6) | `pytest tests/integration` | 49 | 49 | 0 | 0 |
| QA security (M6) | `pytest tests/security` | 20 | 20 | 0 | 0 |
| QA E2E (M6) | Playwright, Chromium | 5 | 5 | 0 | 0 (executed 3 times, all passed) |
| Smoke test (M5 tooling) | `devops/scripts/smoke-test.sh` | 11 checks | 11 | 0 | 0 |
| Smoke outage check | same, backend unreachable | — | correctly failed (exit 1) | — | — |
| Backup/restore (M5 tooling) | `backup.sh` + `restore.sh` | 6 checks | 6 | 0 | 0 |
| DevOps infrastructure tests | `devops/tests/*` | — | — | — | **NOT RUN — Docker unavailable** |
| Docker Compose stack | `make up` | — | — | — | **NOT RUN — Docker unavailable** |
| GitHub Actions | 5 workflows | — | — | — | **NOT VERIFIED** — changes are uncommitted, no CI run |
| UAT | manual session | — | — | — | **NOT RUN** ([uat-results.md](uat-results.md)) |
| Production smoke | public HTTPS URL | — | — | — | **BLOCKED** — no deployment |

**Totals for executed automated tests:** 1,497 test cases run
(43 + 926 + 381 + 73 + 49 + 20 + 5), **1,497 passed, 0 failed**, 4 skipped
(AI, explained above). The database rebuild run, smoke checks and
backup/restore checks are counted separately above.

## 2. Coverage summary (functional)

All 19 functional requirement areas and the security/privacy NFRs in
[traceability.md](traceability.md) have at least one passing automated test,
including all five QA-01 E2E scenarios. Not covered: usability (UAT),
performance (no targets), Docker/production deployment, real-world
(non-synthetic) documents, live LLM extraction.

## 3. Defects found during the review

GitHub Issues were not created (no GitHub write access was used); the list
below should be transferred to Issues by the team.

| ID | Severity | Area / owner | Description | Status |
|---|---|---|---|---|
| DEF-01 | High | Frontend / M4 | Frontend test suite could not run: no Vitest configuration or DOM setup (`window is not defined`, jest-dom matchers missing); no `test` or `lint` script | Fixed — `vitest.config.ts`, `src/tests/setup.ts`, scripts; 73 tests pass |
| DEF-02 | Medium | Frontend / M4 | No ESLint configuration although FE-01 requires linting | Fixed — `eslint.config.js`; 0 errors |
| DEF-03 | Low | Backend / M3 | Unused imports reported by ruff; no lint configuration | Fixed — `ruff.toml`, imports removed |
| DEF-04 | Medium | Backend / M3 | Export omitted Subtotal, Tax and Discount columns required by BE-01 §Q | Fixed — `export_service.py`; verified by TC-EXP-01 |
| DEF-05 | High | DevOps / M5 | CI never ran on the `dev` branch; frontend CI ran no tests or lint; backend CI had no PostgreSQL/OCR or QA job | Fixed in workflows — **not yet verified on GitHub** |
| DEF-06 | High | QA / M6 | Independent integration, security and E2E suites were missing | Fixed — 69 integration/security tests, 5 E2E scenarios |
| DEF-07 | Low | Docs | Root, frontend, devops, tests and test-data READMEs were placeholders/stale; API contract listed document endpoints as "not implemented" | Fixed |
| OBS-01 | Medium (unverified) | DevOps / M5 | `db` is attached only to an `internal` network; its host port mapping may not be reachable | Open — verify with Docker |
| OBS-02 | Low | Backend / M3 | `app/api/documents.py` is an unmounted legacy router | Open — remove or document |

No Critical defects were found. No High defect remains open.

## 4. Regression

After each fix the affected suite and then all suites were re-run; the final
run of every suite listed in §1 was performed after the last code change
(E2E re-run after the last helper change).

## 5. Known limitations

* No SRS available → FR-level traceability blocked.
* AI accuracy verified only on 21 synthetic documents.
* Background processing is not durable.
* No login rate limiting or token revocation.
* PostgreSQL 18 used locally; CI uses PostgreSQL 16.

## 6. Recommendation

See [release-readiness.md](release-readiness.md).
