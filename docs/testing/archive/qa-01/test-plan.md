# DocFlow AI — Software Test Plan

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
[requirements-checklist.md](../../requirements-checklist.md), the REST API, the live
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
| Acceptance (UAT) | M6 with 2–3 users | [uat-results.md](../../uat-results.md) | manual |

## 4. Environments

See [test-environment.md](../../test-environment.md): disposable PostgreSQL `_test`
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
