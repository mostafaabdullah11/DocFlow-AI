# DocFlow AI — Test Report v2 (QA-02-L)

| Item | Value |
|---|---|
| Execution date | 2026-12-15 |
| Code | branch `dev` (base `c9a154f`) plus the uncommitted QA-02 changes |
| Environment | `test-environment.md` v2 (Windows 11, PostgreSQL 18.6 disposable `docflow_qa2_test`, migrations 001–141) |
| Executed by | M6 QA, automated suites; results copied from the junit/console output |

All numbers are measured. Activities that did not take place are marked NOT RUN.

## 1. Automated suites

| Suite | Command | Result |
|---|---|---|
| Database | `pytest database/tests` | **165 passed** (incl. 22 ledger property tests, 3 monitoring tests) |
| AI | `pytest ai/tests` | **1,193 passed, 10 skipped** (skips: 6 need the Tesseract `ara` pack, 3 live Gemini tests off by design, 1 documented blank-PDF case; 0 outbound network attempts) |
| Backend | `pytest backend/tests` with the test database | **1,251 passed, 0 skipped** |
| QA integration + security + contract | `pytest tests/integration tests/security tests/contract` | **166 passed** (see note 1) |
| Frontend | `vitest run --maxWorkers=2` | **446 passed** (34 files); lint 0, tsc 0, build OK |
| AI evaluation reproduction | `ai-eval/evaluate_final.py` to a scratch folder | identical to `results/final` on 13 files; D8 gate PASS 0.95 |
| E2E (Playwright) | `tests/e2e` | NOT RUN this cycle (needs a composed stack; 5 scenarios passed on 2026-12-04) |

Note 1: the full QA run collected 165 tests. 164 passed. One (`test_rbac_matrix` setup) errored
with "token has expired" because the laptop slept from 15:07 to 19:21 during the run
(Windows Kernel-Power event 42). The test passed on immediate rerun, together with the
recovery-code test added after the run started (`test_sessions_mfa.py`), so 166 pass. This is
environment risk R4, not a product defect.

New QA-02 suites in this cycle: RBAC behaviour/matrix, sessions & MFA, isolation v2,
input safety, approval v2, audit & jobs, OpenAPI contract, ETA read-only (36), mail ingestion
at scale (1,000 messages), ledger properties (22), monitoring queue stats (3).

## 2. Coverage

| Area | Target (§6.12) | Measured | Status |
|---|---|---|---|
| Backend (`backend/app`, unit suite with DB) | ≥ 85 % lines | **73 %** (12,061 statements, 3,297 missed) | **Below target** — DEF2-09 |
| `ai/` | ≥ 85 % lines | not re-measured this cycle (M2 measured on 2026-12-07) | see M2 report |
| Frontend | ≥ 75 % statements | not measured — `@vitest/coverage-v8` not installed | DEF2-08 |

Lowest backend modules (missed lines): `services/persistent_auth.py` 47 %, `repositories/account_repository.py`
47 %, `api/live_ledger.py` 31 %, `integrations/mail_oauth.py` 30 %, `services/live_intelligence.py` 18 %,
`api/release_workflow.py` 19 %. Many of these paths are exercised by the QA integration suites,
which this measurement does not include.

## 3. Performance, security, AI, UAT

| Area | Result | Source |
|---|---|---|
| Performance | local in-process p95 36–75 ms; upload→processed median 1.50 s, max 4.27 s; 0 errors / 275 requests. k6 at 20 VUs NOT RUN | `performance-report.md` |
| Security | threat model T1–T20; ASVS 26 Pass, 9 Pass (review), 3 Pending, 1 Gap; 0 open Critical/High. gitleaks 8.30.1 offline over the source tree (excluding `.git`, `.github`, dependencies): 0 real secrets, 3 false positives in test fixtures. ZAP, pip-audit, npm audit, Trivy NOT RUN (CI/staging tasks) | `docs/security/` |
| AI verification | manifests unchanged; reproduction identical; D8 PASS; 30-sample hand review prepared, NOT RUN by a person | `ai-verification.md` |
| Provider contracts | mail and ETA MOCK_VERIFIED; live EXTERNAL_ACCESS_PENDING | `provider-contract-report.md` |
| UAT / usability | NOT RUN (kit ready) | `uat-results.md` v2 |

## 4. Defect log (QA-02-L)

| ID | Severity | Summary | Feature | Owner | Status |
|---|---|---|---|---|---|
| DEF2-01 | Medium | Arabic scanned documents 34.6 % (overall AR 60.9 % vs 85 % gate); Tesseract `ara` pack missing in runtime image | F-02 | M2, M5 | Open |
| DEF2-02 | Low | Some role-restricted endpoints return 422 (field names) before 403 for an invalid body | F-09, F-26 | M3 | Open (threat model R1) |
| DEF2-03 | Medium | No latency histogram in `/metrics`; p95 per route not observable in production (alert uses mean) | F-24, F-27 | M3 | Open (PERF-1) |
| DEF2-04 | Low | Copilot answers an out-of-scope request ("write me a poem…") with confidence 0.86 instead of refusing; 4 other intent confusions on D8 | F-04 | M2 | Open |
| DEF2-05 | Low | Frontend tests wait 1 s in `findBy`; flaky when the CPU is throttled (pass with `--maxWorkers=2`) | F-17 | M4 | Open |
| DEF2-06 | Low | Base images pinned to major tags only (`postgres:16`, `caddy:2`), not digests | F-26 | M5 | Open |
| DEF2-07 | Medium | ASVS 2.1.7: passwords not checked against a breached-password list | F-12, F-26 | M3 | Open |
| DEF2-08 | Low | Frontend coverage tool not installed; coverage not measured | F-28 | M4 | Open |
| DEF2-09 | Medium | Backend unit coverage 73 % < 85 % target | F-28 | M3 | Open |
| DEF2-10 | Low | Evidence panel showed raw reason codes (e.g. `LOW_OCR_CONFIDENCE`) instead of text | F-03 | M4 | **Fixed** (`reasonCodes.ts`, 5 tests) |
| DEF2-11 | Medium | Monitoring could not read queue/auth health without bypassing RLS | F-24 | M1 | **Fixed** (migration 141, 3 tests) |

No Critical or High defect is open.

## 5. Not run in this cycle (and why)

| Activity | Reason |
|---|---|
| E2E-06 … E2E-22, cross-browser, axe | not yet automated; Playwright needs a composed stack |
| k6 load, soak, burst | k6 and a staging VM not available (scripts ready in `tests/performance/`) |
| ZAP, dependency audits, image scans, git-history secret scan | need Docker/CI; dependency audits would send the inventory to an external service from a developer machine |
| `docker compose config` for the monitoring overlay | Docker not installed; YAML structure validated in Python |
| PostgreSQL 16 compatibility run | no PostgreSQL 16 server available — **pending** |
| UAT, usability study, demo rehearsals, AI hand review | need people |

---

# v1 — Test Report (QA-01, 2026-12-04) — history

| Item | Value |
|---|---|
| Execution date | 2026-12-04 |
| Application version | branch `dev`, base commit `a478bd3` + uncommitted review changes (`APP_VERSION` 0.1.0) |
| Environment | Local Windows 11 workstation, PostgreSQL test cluster, real AI/OCR with LLM disabled — see [test-environment.md](test-environment.md) |
| Executed by | Automated suites run during the task review, results copied from the console output |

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
