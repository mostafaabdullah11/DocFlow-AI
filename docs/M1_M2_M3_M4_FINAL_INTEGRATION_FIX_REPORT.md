# DocFlow AI — Final Full-Stack Integration Audit and Fix Report (M1–M4)

**Date:** 2026-12-12
**Scope:** M1 Database (DB-02-A…T), M2 AI/OCR (AI-02-A…S), M3 Backend (BE-02-A…U), M4 Frontend (FE-02-A…U), and the end-to-end path Frontend → Backend → AI/OCR → Database → Backend → Frontend.
**Environment:** Windows 11, Python 3.13 (`.venv`), PostgreSQL 18.6 (disposable local cluster, port 55432, `*_test` databases only), Tesseract 5.5.3 with `eng`, `osd` and an isolated `ara` model, Node/Vite frontend toolchain.
**Ground rules applied:** no change to evaluation ground truth, thresholds or held-out data; no weakened assertions; additive, reversible migrations verified on disposable databases only; no production data touched; no external LLM calls in any test.

---

## Summary of the starting state

| Suite | Before this audit | After this audit |
|---|---|---|
| QA integration + security (`tests/integration`, `tests/security`, real app + real PostgreSQL) | **0 passed**: 66 errors + 1 failure. Every login returned `503 DATABASE_SCHEMA_ERROR` | **71 passed**, 3 consecutive runs on fresh databases |
| Backend (`backend/tests`, with PostgreSQL) | 1223 passed, 1 failed (OpenAPI drift) | **1238 passed**, 0 failed |
| Database (`database/tests`) | 131 passed | **140 passed** |
| DB-02 acceptance review | 45 migrations | **all checks PASS** on 47 migrations (2 environment WARNs, see H) |
| AI (`ai/tests`) | all passed | **1172 passed**, 5 skipped (expected skips) |
| Frontend (typecheck, lint, unit tests, build) | green | **green**: tsc OK, ESLint clean, 441/441, production build OK |

The backend unit suite was green while the real application could not authenticate a single user. Most backend tests mock the database layer. The schema mismatch only surfaced when the real application ran against a really migrated database (QA suite).

---

## A. Issues table

| Issue ID | Module | Original Problem | Root Cause | Fix Implemented | Files Changed | Verification | Status |
|---|---|---|---|---|---|---|---|
| I-01 | M3 Backend | OpenAPI contract test failed: `/users` routes documented the 422 response as "Unprocessable Entity" while the committed contract says "Validation Error" | The router relied on Starlette's default phrase for 422, which changed between Starlette versions ("Unprocessable Entity" → "Unprocessable Content") | Explicit `description: "Validation Error"` on the 422 response; contract file synchronised (4 occurrences) | `backend/app/api/users.py`, `docs/openapi.json` | `backend/tests/test_health.py` 13/13; full backend suite green | Fixed |
| I-02 | M1 ↔ M3 | Real application refused every login (`503 DATABASE_SCHEMA_ERROR`); the QA suite produced 66 errors | `backend/app/db/session.py` requires migrations `139` and `140` and their objects, but no such migrations existed. Missing objects: `auth_mfa_challenges`, `auth_ip_attempts_recent()`, `users.mfa_setup_expires_at`, `users.mfa_last_step`, `documents.analysis_status`, `approval_steps.policy_digest`, role `docflow_worker`, `docflow_worker_companies()`, `invoice_due_dates`, `order_document_links` | Two additive, reversible migrations with tenant RLS, composite tenant foreign keys, least-privilege grants and pinned `search_path` on SECURITY DEFINER functions | `database/migrations/139_auth_workflow_contract.sql`, `database/migrations/140_financial_lifecycle_links.sql` | `up → down(all) → up` on a disposable DB; static SQL contract check (EXPLAIN of 505 backend statements): no undefined column or function remains, and the remaining undefined-table items are concatenation fragments; 9 new DB tests; acceptance review PASS; QA login path green | Fixed |
| I-03 | M3 ↔ M1 | ORM model did not match the migrated schema after I-02 | `User` and `Document` models lacked `mfa_setup_expires_at`, `mfa_last_step`, `analysis_status` | Columns mapped with server-side defaults | `backend/app/db/models.py` | `test_workflow_release.py::test_mappings_match_migrated_columns` PASS | Fixed |
| I-04 | M3 ↔ M1 | `POST /exports` returned **500** in PostgreSQL mode | The export repository executed `SET TRANSACTION ISOLATION LEVEL …` inside a tenant transaction that had already run `SET LOCAL ROLE` and `set_config`; PostgreSQL only accepts it before the first query | `tenant_session()` accepts an optional, allow-listed isolation level and issues it as the first statement; the export endpoint opens its transaction with `REPEATABLE READ` (one snapshot for rows and line items; not READ ONLY because the same transaction writes the audit entry); the repository no longer issues the statement inside a bound transaction | `backend/app/repositories/tenant_scope.py`, `backend/app/api/workspace.py`, `backend/app/repositories/postgres_workspace_repository.py` | TC-EXP-01…05 and TC-ISO-03 PASS; unit tests for statement order and allow-list | Fixed |
| I-05 | M3 ↔ M4 | Approve returned **403 Forbidden** for document-state blockers (`DOCUMENT_NOT_REVIEWED`, repeated approval of an approved document), while rejection returned 409 for the same condition | All approval blockers were raised as 403, contrary to `docs/backend/business-rules.md` ("Status is REVIEWED → 409") and to the frontend's 409 reload-and-explain handling | Document-state reasons (`DOCUMENT_ARCHIVED`, `DOCUMENT_NOT_REVIEWED`, `ANALYSIS_REQUIRED`, `APPROVAL_HISTORY_STALE`, `APPROVAL_COMPLETE`, `PRECONDITIONS_FAILED`) → 409; actor reasons (SoD, limits, role) stay 403. Reason codes unchanged, so frontend messages are unaffected | `backend/app/services/workflow_integration.py` | TC-APP-02/03 PASS; 9 parametrised unit tests | Fixed |
| I-06 | M2 (Copilot) | "Show supplier profile for QA Fictional Supplies" resolved the slot to a **different** supplier ("ABC Supplies", score 1.0) | Token-set similarity scores any subset of a name as 1.0, so the generic word "supplies" tied with the fully named supplier; the tie went to list order | Ties broken by coverage of the candidate name, then by matched-window length; similarity function and the 0.85 threshold unchanged | `ai/intelligence/copilot/nlu.py`, `ai/tests/test_intel_mail_copilot.py` | New regression test (both list orders); AI suite 1172 passed; live copilot probe | Fixed |
| I-07 | QA harness ↔ M3 | After I-02, the QA suite still failed (35 failures, 6 errors) on behaviour that the final specification requires | The QA harness pre-dated the final specification (UGRF F-13, F-21, separation of duties, X-01): it assumed password-only admin login, an unthrottled single client address, admin-supplied passwords, synchronous processing, self-approval, 8-hour access tokens, and fixture data that is a genuine probable duplicate (AI-02-F) | Harness aligned to the specification without loosening checks: TOTP completion for OWNER/ADMIN (throwaway Fernet key per run); one client address per simulated user; temporary-password flow; a separate ADMIN approver; the production `ReleaseProcessingWorker` is run in-process after each upload and the retry back-off is fast-forwarded on the disposable DB; access-token lifetime 15 min with `sid`; the "pending" export fixture uses a distinct supplier. New tests TC-SEC-14 (per-IP limit 429) and TC-SEC-15 (privileged login requires TOTP) | `tests/conftest.py`, `tests/qa_support.py`, `tests/integration/test_auth_integration.py`, `tests/integration/test_business_workflow.py`, `tests/integration/test_document_processing.py`, `tests/security/test_api_security.py`, `docs/testing/test-cases.md` | 71/71 PASS, three consecutive runs on freshly migrated databases | Fixed |
| I-08 | M2 OCR | Arabic held-out header accuracy 79.7% < 85% gate (AI-02-C / RQ1) | Error analysis of the recorded held-out run: Arabic text PDFs 35/35 (100%); the 4 Arabic raster documents 16/29 (≈55%). 34 of 53 errors are `VALUE_NOT_IN_TEXT (OCR)`. The installed `ara` model is the 1.4 MB `tessdata_fast` variant | Investigation only (no tuning on held-out data, no threshold change): a train/dev-only diagnostic of preprocessing variants and render DPI | none (diagnostic kept outside the repository) | See section C | **Open** (blocker, see H) |
| I-09 | Environment | Backend failed to import (`ModuleNotFoundError: segno`) | Declared dependencies (`cryptography`, `segno`) were missing from the local virtual environment | Installed exactly the versions declared in `backend/requirements.txt` | none (environment) | Backend suite runs | Fixed (environment) |

Static-analysis candidates investigated and not counted as defects:
- 52 of the 505 statements cannot be planned in isolation: 3 grouping, 7 undefined-table and 42 syntax items. They are SQL fragments that the code concatenates with a shared base query (for example `LEDGER_BASE` and `INVOICE_BASE`).
- The reporting and copilot fragments were confirmed by execution: all 6 report types (`/reports/{type}`) and 13 bilingual copilot questions covering all 12 intents returned 200 with correct values against the migrated database.
- A live sweep of every GET route whose parameters could be resolved returned no 5xx. The 71 QA tests exercise the main write paths.

---

## B. Database fixes (M1)

**Migration 139 — `139_auth_workflow_contract.sql`**
- `users.mfa_setup_expires_at TIMESTAMPTZ NULL`; `users.mfa_last_step BIGINT NOT NULL DEFAULT -1` with `CHECK (mfa_last_step >= -1)` (TOTP replay protection).
- `auth_mfa_challenges`:
  - Columns: SHA-256 token hash (unique, 64 hex characters), purpose `LOGIN|ENROLL`, encrypted pending secret (allowed only for `ENROLL`), role and password timestamp at issue, expiry, attempt counter (`≥ 0`), consumption time.
  - Composite foreign key `(company_id, user_id) → users(company_id, id)` and a partial index on open challenges.
  - Tenant RLS through `docflow_secure_tenant_table`. The app role has no DELETE.
- `auth_ip_attempts_recent(inet, timestamptz)`:
  - SECURITY DEFINER, owned by `docflow_owner`, `search_path` pinned.
  - EXECUTE granted to `docflow_app` only.
  - Counts every attempt from an address, as required by the per-IP limit.
- `documents.analysis_status TEXT NOT NULL DEFAULT 'NOT_RUN'`, with `CHECK IN ('NOT_RUN','READY','FAILED')`.
- `approval_steps.policy_digest`: NULL or 64 hex characters. Pre-existing steps stay NULL and are therefore treated as stale by the backend.
- Role `docflow_worker` (NOLOGIN, NOBYPASSRLS, no table privileges) and `docflow_worker_companies()` (SECURITY DEFINER; EXECUTE for `docflow_worker` only).
- The down section reverses everything. The cluster-wide role is dropped only when nothing depends on it.

**Migration 140 — `140_financial_lifecycle_links.sql`**
- `invoice_due_dates`:
  - One row per invoice, `UNIQUE (company_id, invoice_id)`, matching the backend's upsert target.
  - Composite tenant foreign keys to invoice, evidence document and verifying user.
  - Tenant RLS. The app role has no DELETE.
- `order_document_links`:
  - `UNIQUE (company_id, purchase_order_id, document_id)`, so `ON CONFLICT DO NOTHING` is idempotent.
  - Composite tenant foreign keys and tenant RLS. Insert-only for the app role.

**Tests and documentation**
- `database/tests/test_auth_workflow_contract_v2.py` (9 tests) covers:
  - defaults and constraints;
  - cross-tenant foreign-key rejection;
  - RLS visibility and denied DELETE/UPDATE under `docflow_app`;
  - pre-tenant IP counting under `docflow_app`;
  - worker discovery under `docflow_worker`, with no direct table access;
  - due-date upsert and idempotent links.
- `database/docs/data-dictionary-v2.md` has new sections for migrations 139 and 140.
- `migration-guide-v2.md`, `known-gaps-and-gates.md` and `performance.md` were updated to 47 migrations. The performance figures stay labelled as measured on the 45-migration schema.

## C. AI / OCR fixes (M2)

- **Copilot supplier slot (I-06).** Resolution now prefers the supplier the question names in full. A regression test checks both list orders. Committed RQ8 evaluation artefacts were not regenerated.
- **Arabic OCR gate (I-08), investigation.** Per the evaluation protocol (section 5), the held-out set was not re-run and nothing was tuned on it. A diagnostic was run on the D2 **train and dev** Arabic/mixed raster documents only (199 ground-truth values). It measured the share of values that occur in the OCR text, using the production OCR path:

| Render DPI | Preprocessing variant | Values present in OCR text |
|---|---|---|
| 200 (current) | `gray_300dpi_deskew_median_otsu` (current default) | 124/199 = 62.3% |
| 200 | `none` | 132/199 = 66.3% |
| 200 | `gray_300dpi` / `gray_300dpi_adaptive` | 134/199 = 67.3% |
| 300 | best of the same variants | 134/199 = 67.3% |

  **Conclusion:** preprocessing and DPI change Arabic raster OCR recall by at most ≈5 points on non-held-out data. Higher DPI adds nothing. This cannot close a 5.3-point accuracy gap that comes almost entirely from Arabic raster OCR, while Arabic text PDFs are already at 100%. The limiting factor is the Arabic recognition model (`tessdata_fast`). The production default was left unchanged: changing it would require a new frozen evaluation round, and the D0 English no-regression gate depends on it.
- AI suite: 1172 passed. The 5 skips are expected: 3 live-Gemini tests (forbidden), 1 test that requires Tesseract *without* `ara`, and 1 documented blank-PDF case.

## D. Backend fixes (M3)

- I-01: explicit 422 description, so the contract is stable across Starlette versions.
- I-03: ORM mappings for the migration-139 columns.
- I-04: the transaction isolation level is set at transaction start. `tenant_session(..., isolation=...)` uses an allow-list, so no SQL text is built from input. Export runs under `REPEATABLE READ`.
- I-05: approval blockers are split into 409 (document state) and 403 (actor), matching the documented business rules.
- New offline regression tests in `backend/tests/test_schema_contract.py` (14 tests):
  - every entry of `REQUIRED_MIGRATIONS` has a migration file;
  - migrations 139/140 define the objects the backend uses;
  - isolation-level ordering and allow-list;
  - approval status mapping.
- `ruff check backend/app backend/tests`: all checks passed.

## E. Frontend fixes (M4)

No frontend code change was required. The following was verified:
- **API contract.** Every API path literal in `frontend/src` was compared with the OpenAPI document generated by the backend in PostgreSQL mode (156 paths). There are no mismatches in live mode. The only unmatched literals belong to pages mounted exclusively in local (in-memory) mode, and those routes exist in that mode.
- **MFA settings actions.** `disable` and `recovery-codes` match `/auth/mfa/{disable,recovery-codes}`.
- **Forecast.** The forecast panel sends the required `currency` parameter.
- **Approval reasons.** The approval panel's reason messages key off reason codes, so the 409/403 split (I-05) does not change what users read. The 409 path triggers the existing reload-and-explain behaviour.
- **Role gating.** OWNER and ADMIN are both treated as administrators (`canManageUsers`). The local-mode PO-matching page is ADMIN-only on both frontend and backend, so they are consistent.
- **Checks.** `npm run typecheck`, `npm run lint`, `npx vitest run` (33 files, 441 tests) and `npm run build` all pass.

## F. Cross-module fixes

| Boundary | Finding | Resolution |
|---|---|---|
| DB ↔ BE | Backend required two undelivered migrations (I-02); ORM drift (I-03); isolation statement issued after queries (I-04) | Migrations 139/140; ORM mapping; transaction-start isolation; static contract test prevents a recurrence of I-02 |
| AI ↔ BE | Worker path now runs the production extraction entry point and finalisation, including retry → DEAD → `PENDING_REVIEW` with a failed-extraction state | Verified through every QA upload (TC-UP-01…04, TC-PROC-01/02, TC-APP-07) |
| BE ↔ FE | Approval status codes contradicted the documented contract (I-05) | 409/403 split; reason codes unchanged |
| AI ↔ DB | Extraction runs, field results, evidence and corrections persisted through the real pipeline | TC-UP-01 asserts the stored row (company, uploader, size, SHA-256, bytes, MIME, outcome, OCR text); DB suite covers provenance |
| Full workflow | QA harness out of date with the final specification (I-07) | Aligned; 71/71 three times |

**End-to-end scenario coverage (real app, real PostgreSQL, real OCR, no LLM)**

| Scenario | Evidence | Result |
|---|---|---|
| Registration, login, roles, MFA | TC-AUTH-01…08, TC-SEC-01…05, TC-SEC-15 | PASS |
| Per-IP authentication limit | TC-SEC-14 | PASS |
| Tenant isolation | TC-ISO-01…03; DB acceptance: RLS forced on 55 tenant tables, fail-closed, cross-company read/write denied | PASS |
| Upload PDF / PNG / JPG; invalid files | TC-UP-01…04, TC-SEC-06…09 | PASS |
| English and Arabic extraction | AI suite; recorded evaluation: English held-out 97.0%, Arabic text PDF 100% | PASS, except the Arabic raster gate (I-08) |
| Persistence and confidence | TC-UP-01; DB provenance tests | PASS |
| Evidence boxes | `GET /documents/{id}/evidence` in the live route sweep; DB evidence constraints | PASS |
| Corrections and history | TC-VAL-07; DB correction-history tests | PASS |
| Invoice ↔ PO matching | TC-MATCH-01…04 | PASS |
| Duplicates (exact and probable) | TC-DUP-01…06; probable duplicate confirmed against AI-02-F | PASS |
| Anomalies | `/reports/anomalies` live (A8 flag reported); AI anomaly tests | PASS |
| Approvals, SoD, read-only after approval, stale revision | TC-APP-01…08 | PASS |
| Payments and balances | DB acceptance: 500k PO − 150k − 200k + 50k credit = 200k remaining; DB payment tests | PASS (DB level; not driven through the UI in this audit) |
| Analytics and forecasts | All 6 report types live with correct totals; forecast endpoint contract checked; DB analytics-view tests | PASS |
| Email classification | AI mail-classifier tests | PASS (model level; live mailbox sync needs an external provider and was not exercised) |
| Read-only copilot | 13 live questions (EN/AR) across all 12 intents → 200; action requests refused (AI tests) | PASS |
| Async jobs | Every QA upload goes through the durable job queue and production worker; DB acceptance: two concurrent workers claim a job exactly once | PASS |
| Database-backed display in the frontend | API contract comparison (0 live-mode mismatches); 441 frontend tests; live GET sweep of every parameter-resolvable route: no 5xx | PASS (no browser end-to-end run in this audit) |

## G. Test commands and results

All commands were run from the repository root unless stated. `DB` is `postgresql://docflow_test@127.0.0.1:55432/docflow_m1_test`, a disposable database rebuilt from `database/migrations`.

| Command | Result |
|---|---|
| Rebuild: drop/create the `*_test` database, apply all migrations, roll back all, re-apply | 47 migrations up/down/up OK |
| `DOCFLOW_TEST_DATABASE_URL=$DB python -m pytest database/tests -q` | **140 passed** |
| DB-02 acceptance review (`database/scripts/db02_acceptance_review.py`, driven without git against `docflow_ai_test`) | All checks PASS; 2 WARN (PostgreSQL 16 must be confirmed in CI; populated downgrade below 128 is correctly blocked) |
| `cd backend && DOCFLOW_TEST_DATABASE_URL=$DB python -m pytest -q` | **1238 passed** |
| `cd backend && python -m pytest -q` (no database) | 1215 passed, 23 skipped (database-only tests) |
| `python -m ruff check backend/app backend/tests` | All checks passed |
| `DOCFLOW_TEST_DATABASE_URL=$DB python -m pytest tests/integration tests/security -q` | **71 passed**; repeated on two further freshly migrated databases: 71 passed, 71 passed |
| `TESSDATA_PREFIX=<isolated ara folder> python -m pytest ai/tests -q` | **1172 passed**, 5 skipped (expected) |
| `cd frontend && npm run typecheck && npm run lint && npx vitest run && npm run build` | tsc OK; ESLint clean; **441/441** (33 files); build OK |

## H. Remaining blockers and limitations

1. **Arabic held-out OCR gate (AI-02-C / RQ1): FAIL, 79.7% < 85%.**
   - The remaining gap is Arabic raster OCR quality with the `tessdata_fast` `ara` model (section C).
   - Required next steps:
     - Obtain a higher-accuracy Arabic recognition model (for example `tessdata_best`) through an approved channel, and add `tesseract-ocr-ara` to the container images (M5).
     - Freeze any change on train/dev data.
     - Run one new held-out evaluation under `docs/research/independent-evaluation-protocol.md`.
   - The 85% threshold must not be lowered.
2. **PostgreSQL 16 verification.** All database evidence comes from PostgreSQL 18.6. The PostgreSQL 16 CI run is still required for release acceptance.
3. **Deployment steps introduced by migration 139** (M5):
   - Worker login roles need `GRANT docflow_worker TO <worker_login>`.
   - `MFA_ENCRYPTION_KEY` must be configured, because privileged logins require TOTP.
   - When upgrading a database that already holds data:
     - documents start at `analysis_status = 'NOT_RUN'` and need analysis before approval;
     - approval steps recorded before 139 have no policy digest and are treated as stale (by design).
4. **Not verified in this audit (outside the verified scope):**
   - live Gemini calls (forbidden in tests);
   - live mailbox synchronisation and the ETA connector (external services);
   - browser end-to-end runs;
   - the independent D8 copilot held-out set (not delivered);
   - the RQ9 user study.

No other blockers remain in the verified scope.

## I. Final summary

| Item | Count |
|---|---|
| Issues identified | 9 |
| Fixed | 8 (7 code/test, 1 environment) |
| Open | 1 (I-08 Arabic raster OCR gate) |
| New migrations | 2 (139, 140), additive and reversible |
| New or updated regression tests | 9 DB + 14 backend + 1 AI + 2 new QA security tests; 6 QA modules aligned to the final specification |

| Module | Status |
|---|---|
| M1 Database | **PASS** in verified scope: 47 migrations, 140 DB tests, acceptance review; PostgreSQL 16 CI pending |
| M2 AI/OCR | **PASS except the Arabic held-out gate**: suite green; copilot slot defect fixed; AI-02-C remains FAIL (I-08) |
| M3 Backend | **PASS**: 1238 tests with PostgreSQL; export 500 and approval status contract fixed; lint clean |
| M4 Frontend | **PASS**: no defects found at the API boundary; typecheck, lint, 441 tests and build green |
| Full stack (real app + PostgreSQL + OCR) | **PASS**: 71/71 QA integration and security tests, three consecutive runs |

The system is **not** declared release-ready. The Arabic held-out gate (H-1) and the PostgreSQL 16 CI run (H-2) are still open.
