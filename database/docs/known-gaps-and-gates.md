# DB-02: what is verified and what is not (2026-12-11)

Full evidence: `docs/M1_M2_FINAL_AUDIT_AND_COMPLETION_REPORT.md`.

## Verified on a disposable PostgreSQL 18.6 database

- All 47 migrations (`001`–`140`) apply. A full `up → down (all) → up` round trip passes.
- `pytest database/tests`: **140 passed** (re-run 2026-12-12 after migrations 139/140). This covers security, RLS on every tenant
  table, audit, workers (including cross-tenant claim, backoff and DEAD), provenance,
  ETA, PO versions, matching, allocations (no double allocation), the ledger
  (single posting, mirrored reversal, bounded correction), payments (approved only,
  no overpayment), the four lifecycles, analytics views with hand-calculated
  numbers, purge, the demo (deterministic, A1–A8 backed by data), and AI↔DB
  integration on real `ai.pipeline` output.
- DB-02 acceptance review (`db02_acceptance_review.py`, run through a Git-free
  driver): every check passes, including 52 tenant tables with forced RLS and
  18 invoker views, app-role isolation, a 1,000-row audit chain with tamper
  detection, 80 concurrent audit writers, two concurrent job claims, the demo SQL
  (400 invoices, 120 POs, D11 = 200,000 remaining) and the 10k EXPLAIN targets.
- Performance figures are measured; see `performance.md`.
- The backend (382 tests) and the QA integration and security tests (69) pass
  against the migrated schema.

## Still open (owner)

1. **PostgreSQL 16** acceptance in CI (M5). Only 18.6 was available locally, so
   the acceptance review reports WARN for the server version.
2. The frontend still checks `role === "ADMIN"`. The registering user is `OWNER`
   (DB-02-A), so OWNER accounts do not see admin screens until M4 accepts
   OWNER/ADMIN (`src/App.tsx`, `src/context/AuthContext.tsx`, `src/pages/UsersPage.tsx`).
   The backend already treats OWNER as an administrator.
3. M3 must run as `docflow_app` with `app.company_id` set per request. It must call
   `jobs_complete`/`jobs_fail` from the worker and store the `ai.intelligence`
   outputs (`ai_store_anomalies`, `ai_store_duplicates`,
   `ai_store_match_candidates`, `ai_store_classification`). Extraction runs and
   human corrections are already wired in `postgres_workflow_repository.py`.
4. M5: managed DB role credentials, backup and restore including roles, and a
   retention schedule that calls `connection_purge_content`.
5. Populated downgrade below migration 128 is intentionally blocked while
   v2-only document types exist (acceptance WARN by design).
6. A company can briefly have no OWNER if only an EMPLOYEE is inserted directly in
   SQL. Onboarding must use `auth_register_company`.
