# DocFlow AI — Master Test Plan v2 (QA-02-B)

Version 2.0, 2026-12-15. Supersedes v1 (kept below as history) for the UGRF release
(F-01 … F-45). Requirements: `requirements-v2.md`.

## 1. Scope and levels

| Level | Owner | Location | Tooling |
|---|---|---|---|
| Unit / component | each member | `database/tests`, `ai/tests`, `backend/tests`, `frontend/src/**/*.test.ts(x)` | pytest, Vitest |
| Integration (API + DB) | M6 | `tests/integration/` | pytest + real PostgreSQL `*_test` |
| Security (RBAC, isolation, sessions, input safety) | M6 | `tests/security/` | pytest |
| Contract (OpenAPI) | M6 | `tests/contract/` | pytest vs `docs/openapi.production.json` |
| Ledger properties / invariants | M6 + M1 | `database/tests/test_ledger_properties_qa02.py` | seeded property generation |
| Provider contracts (mail, ETA) | M6 + M3 | `tests/integration/test_eta_readonly_qa02.py`, `test_mail_ingestion_scale_qa02.py`, backend connector tests | strict stubs, fake mailbox |
| End-to-end + accessibility | M6 | `tests/e2e/` | Playwright (Chromium; Firefox/WebKit smoke), `@axe-core/playwright` |
| Performance | M6 + M5 | `tests/performance/` | k6; in-process baseline `local_baseline.py` |
| AI evaluation verification | M6 | `docs/testing/ai-verification.md` | `ai-eval/` scripts |
| UAT + explainability study | M6 | `uat-results.md`, `docs/research/usability-study.md` | observed sessions |

Out of scope: live provider accounts in CI, bank/payment systems, legal compliance claims.

## 2. Environments

| Environment | Purpose | Data | Status |
|---|---|---|---|
| Local | developer and QA runs | disposable `*_test` database, fictional files | in use |
| CI | every PR and merge to `dev` | service container `*_test` | configured by M5 |
| Staging | nightly E2E, ZAP, k6 | demo companies only | pending VM (M5) |
| Production | release gate (read-mostly smoke company) | smoke/demo companies only | pending VM (M5) |

Details: `test-environment.md` v2.

## 3. Entry and exit criteria per milestone

| Milestone | Entry | Exit |
|---|---|---|
| IM3 (F3) | features merged to `dev`, migrations apply | integration + security suites green; 0 Critical open |
| IM4 (F4) | feature freeze | all suites green; E2E 3 consecutive green runs; 0 Critical/High; AI verification done |
| IM5 (F5) | release candidate on staging | performance targets met; ZAP clean of High; UAT exit met; release readiness signed |
| UGRF (F6/F7) | IM5 passed | three demo rehearsals; evidence pack complete |

## 4. Quality gates

| Gate | Threshold | Enforced |
|---|---|---|
| Suites | 100 % pass; skips only with a recorded reason | CI |
| Lint / types | 0 errors (ruff, ESLint, tsc) | CI |
| Coverage (§6.12) | backend ≥ 85 % lines; `ai/` ≥ 85 % lines (`ai/intelligence/` ≥ 90 %); frontend ≥ 75 % statements | CI (frontend plugin not yet installed — DEF2-08) |
| Defects | 0 open Critical/High at IM4 and IM5 | release review |
| Security | ZAP: 0 High; dependency audit: 0 High/Critical; secret scan clean | CI / staging |
| Performance (§6.12) | API reads p95 < 500 ms at 20 users; copilot p95 < 1.5 s; 1-page text PDF p95 ≤ 5 s, scan ≤ 20 s; 30-document burst ≤ 10 min, 0 jobs lost; < 1 % non-4xx errors | staging k6 |
| Accessibility | axe 0 serious/critical on main pages, light and dark | E2E |

## 5. Defect severity

| Severity | Definition | Example |
|---|---|---|
| Critical | data loss, cross-company exposure, auth bypass, wrong posted money | another tenant's invoice visible |
| High | core workflow blocked or wrong result without workaround | approval impossible for a valid case |
| Medium | wrong or missing behaviour with a workaround; requirement gate missed | Arabic scan accuracy below gate |
| Low | cosmetic, minor information exposure, test-environment sensitivity | 422 before 403 |

Defects are tracked as repository issues (labels: severity, feature ID); the current list is in `test-report.md` v2.

## 6. Regression policy

Full suites run on every merge to `dev` (CI) and before each milestone. A fixed defect gets a
regression test in the suite that would have caught it. Flaky tests are fixed or quarantined
with an issue, never retried silently.

## 7. Test data management

Fictional data only. `tests/` and `database/tests/` refuse database names not ending in `_test`.
Staging/production runs use only the dedicated smoke/demo companies. Demo data are reset with
`make demo-reset` on `_demo` databases. No real mailbox, tax account or personal data.

---

# v1 — Software Test Plan (QA-01, 2026-12-04) — history

QA-01 §B. Version 1.0, 2026-12-04.

## 1. Objectives

Establish, with reproducible evidence, that DocFlow AI:

1. performs the agreed workflow (register → upload → extract → validate →
   detect duplicates → match → review → approve → export → dashboard);
2. keeps every company's data isolated and rejects unauthenticated,
   unauthorised and malicious input;
3. fails safely when AI extraction fails;
4. can be deployed, verified and recovered (smoke test, backup/restore).

## 2. Scope

**In scope:** all functional areas in
[requirements-checklist.md](requirements-checklist.md), the REST API, the live
frontend, PostgreSQL persistence, offline AI/OCR, CI workflows, backup/restore
and smoke tooling.

**Out of scope:** live Gemini/LLM extraction (disabled by default, paid
service), load/performance testing (no targets defined), real customer
documents, production infrastructure (not deployed).

## 3. Test levels and owners

| Level | Owner | Suite / location | Tooling |
|---|---|---|---|
| Unit — database | M1 | `database/tests` | pytest + PostgreSQL |
| Unit — AI/OCR | M2 | `ai/tests`, `ai-eval/` | pytest, offline |
| Unit/API — backend | M3 | `backend/tests` | pytest, FastAPI TestClient |
| Component — frontend | M4 | `frontend/src/**/*.test.tsx` | Vitest, Testing Library |
| Database verification | M1 + M6 | migrations rebuild, seed scenarios | dbmate, pytest |
| Integration (API + DB + AI) | M6 | `tests/integration` | pytest, real PostgreSQL, real OCR |
| Security | M6 | `tests/security` | pytest |
| End-to-end | M6 | `tests/e2e` | Playwright (Chromium) |
| Infrastructure/smoke | M5 | `devops/tests`, `devops/scripts/smoke-test.sh` | Docker, bash |
| Regression | M6 (CI by M5) | all automated suites in GitHub Actions | GitHub Actions |
| Acceptance (UAT) | M6 with 2–3 users | [uat-results.md](uat-results.md) | manual |

## 4. Environments

See [test-environment.md](test-environment.md): disposable PostgreSQL `_test`
databases, backend with `AUTH_STORAGE=postgres`, `AI_PROCESSING_MODE=real`,
`DOCFLOW_ENABLE_LLM=0`; frontend in `live` mode; Docker Compose for
infrastructure tests; GitHub Actions (`ubuntu-latest`, PostgreSQL 16 service).

## 5. Test data

* Documents: fictional generated invoices/POs in `ai-eval/documents/` and
  `test-data/documents/`.
* Business data: created by each test in its own fictional company with
  `@example.com` addresses; no shared state between tests.
* Reset: drop and re-migrate the `_test` database. The test fixtures refuse
  any database whose name does not end in `_test`.

## 6. Entry criteria

* Feature merged into the integration branch and its owner's unit tests pass.
* Migrations apply cleanly to an empty database.
* Test environment ready (`/ready` reports database connected, schema ready).

## 7. Exit criteria

* All automated suites executed with **0 failures** and no unexplained skips
  (QA CI job fails on skips).
* All five E2E scenarios pass.
* No open Critical or High defects.
* UAT executed and findings triaged.
* Deployment smoke test passes on the release environment.

## 8. Defect management

* Every confirmed defect is a GitHub Issue with: ID, title, feature,
  environment, commit, severity, priority, preconditions, steps, expected,
  actual, evidence, assignee, status, retest result.
* Severity: Critical (security/data integrity, essential workflow unusable),
  High (major feature failure), Medium (workaround exists), Low (minor UI/docs).
* Workflow: Reported → Confirmed → Assigned → In Progress → Fixed → Ready for
  Retest → Verified → Closed; reopen on failed verification.
* Routing: schema → M1, extraction → M2, API/business logic → M3, UI → M4,
  Docker/CI/hosting → M5, test implementation → M6.
* Regression: re-run the failing test, related tests and the full CI suite.

## 9. Deliverables

`docs/testing/*.md` (this plan, checklist, test cases, environment,
traceability, report, UAT, release readiness); automated suites in `tests/`;
CI artifacts (`qa-integration-results` JUnit XML, Playwright HTML/JUnit
reports); defect Issues.

## 10. Risks and limitations

| Risk | Mitigation |
|---|---|
| SRS (FR IDs) unavailable | Trace to assignment functional areas; flag as blocked |
| Small, synthetic AI evaluation set | AI accuracy reported by M2 separately; real-world documents remain untested |
| OCR depends on Tesseract installation | CI installs `tesseract-ocr`; smoke test checks OCR |
| Background processing not durable | Reprocess test; documented limitation |
| No production environment | Deployment and HTTPS verification blocked |
| Docker unavailable on some workstations | Infrastructure tests run in CI |
