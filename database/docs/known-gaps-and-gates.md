# DB-02 bulk delivery — what's verified and what is NOT

This is a substantial **implementation draft**, not a verified production release.
It was generated from the exact user-provided `database.zip` and the M1
integrated assignment. The original 100–102 SQL and tests are preserved.

## Performed in the artifact environment

- Inspected all original migration files and test fixtures in the uploaded ZIP.
- Created new numbered dbmate `migrate:up`/`migrate:down` SQL files 103–136
  (with intentional numbering gaps).
- Added database tests for security, tenant isolation, audit, mail provenance,
  ETA identity, immutable PO version, matching, credits, partial invoicing,
  verified payments and balance views.
- Ran Python AST/bytecode checks and verified deterministic generated SQL text.
- Parsed the synthetic PDF fixture with PyMuPDF: 1 page, readable text.
- **Could NOT run PostgreSQL, dbmate, 43 migrations, or any new DB integration
  tests in the artifact environment** (no PostgreSQL server/dbmate available).
  Previously reported user-local success through 102 and 66 tests is historical,
  not evidence for the 23 added migrations.

## Required acceptance work before merge

1. Run `database/scripts/run_db02_windows.ps1` against a local PostgreSQL 18
   install. It creates an isolated database, exercises all up/down/up migrations
   and runs the entire suite twice; inspect all errors and fix them.
2. Run the same on PostgreSQL **16** in CI. Verify dbmate 2.37.0 and SQL privileges.
3. Backend M3 must switch to tenant-scoped `docflow_app`, wire auth and worker
   SQL protocols, approval/rejection authorization, audit logging, token hashing,
   account locking, ETA read-only import and human-posted ledger allocation.
4. M5 must provide DB role credentials/managed secrets, backup/restore including
   roles, live/sandbox permissions, retention and key rotation. No Docker required
   for the user's local DB test, but release CI infrastructure is still M5's scope.
5. M2 must reconcile evidence methods, supplier normalization, bilingual
   classification, source-part provenance, and render full synthetic documents.
6. M6 needs full RLS coverage on every tenant table, 1000-row concurrent audit
   tests, two simultaneous worker claims, ledger-based property tests, D9–D12
   scenarios, query EXPLAIN plans and performance evidence.
7. 18-month demo generator builds 2 companies, 400 invoices, 120 POs, labelled
   A1–A8 and a 500k PO/partial invoice/credit example. It does not provide
   completed research-grade evaluation or an instant 2-minute reset guarantee.
8. Existing central `docs/database/{erd,data-dictionary,...}` in the root
   repository were not uploaded; supplement/review them with the draft docs
   included in `database/docs` before final PR.
9. DB-02-A's already committed first-admin trigger does not prevent a company
   from temporarily existing with no OWNER when only an EMPLOYEE is inserted.
   Tenant onboarding should use `auth_register_company`; a strict global invariant
   under all SQL write patterns needs a coordinated migration/fixture change.

**Do not claim RELEASE COMPLETE, RLS tested, audit verified under concurrency,
financially reconciled, or production safe until the above gates pass.**
