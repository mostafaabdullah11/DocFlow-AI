# DB-02 — Bulk replacement and migration guide

## Exact baseline and boundary

This bundle was built from the user-supplied `database.zip` of **2026-12-09**.
The original 20 migrations `001` through `102`, their tests, and all existing scripts
were copied without replacing application/backend source. 25 new migrations start
at `103` and end at `138` (unused numeric IDs are intentionally left vacant).
Migrations `139` and `140` were added during the full-stack integration audit
(2026-12-12): they create schema objects the backend already required.

The local branch expected for integration is `feature/db-02-core-schema`.
Previously committed migrations 100, 101, 102 must not be recreated with new IDs.
**Do not delete files from `docs/database` or any other repository directory**:
this ZIP replaces only the `database` directory. New documentation is in
`database/docs`, for the team to reconcile into `docs/database` during review.

## Installation on Windows (without Docker)

1. In the project root run `git status --short` and copy/back up your original
   `database` folder before replacing it.
2. Extract this ZIP so that `DocFlow-AI-team/database/migrations` exists.
   Do not copy the ZIP contents into a *nested* `database/database/` directory.
3. Read `database/docs/known-gaps-and-gates.md` and coordinate with M3/M5/M6.
4. Reuse the existing secret **local** PostgreSQL test connection in your
   PowerShell session; never paste a URL/password into chat or Git.
5. Run `powershell -ExecutionPolicy Bypass -File database/scripts/run_db02_windows.ps1`
   from the repository root. This creates and drops a **new, random, isolated**
   `_test` database; it never drops the original `docflow_ai_test`.
6. All 47 migrations (through `140`) were verified on a disposable PostgreSQL 18.6
   database on 2026-12-12. That run covered up, down (all), up again, 140 DB tests
   and the acceptance review. It is still not a substitute for the PostgreSQL 16 CI
   run.
7. Only after the complete rebuild succeeds, review `git diff`, database-team
   contract compatibility, CI on PostgreSQL 16, then commit and create a PR.

**PostgreSQL 16 production/CI required; 18 Windows testing is useful but not a
substitute.** Migration 110 creates global roles and requires a *privileged*
migration account with `CREATEROLE`/`BYPASSRLS` role-management permissions and
object ownership privileges. It is not suitable for a restricted application
DB login. M5 must provision the LOGIN role and its secrets outside migrations.

## Migration inventory

| IDs | Functionality |
|---|---|
| 001–102 | Existing baseline (unaltered) |
| 103 | Login attempts, indexes, 30-day purge |
| 104 | Company settings and creation backfill |
| 105 | pgcrypto hash-chained audit log, immutable records, verifier |
| 106 | Rejection state and approvals |
| 107 | Durable processing jobs |
| 110 | Tenant RLS, DB roles, company scope, login/worker functions |
| 120–126 | Suppliers, extraction evidence, duplicates, anomalies, suggestions, notifications, archive/comments |
| 127 | External provider connections, email import, provenance, idempotency |
| 128 | Canonical document types and immutable PO revision tables |
| 129 | Read-only ETA registry/status history |
| 130 | RLS-invoker dashboard/analytics views |
| 131 | Query indexes |
| 132 | Review decisions, candidates, credits, line allocations |
| 133 | Immutable exact-decimal ledger and balance views |
| 134 | Verified fulfilment/payment, statuses, requirements, alerts |
| 135 | Financial workspace and payment-aware outstanding views |
| 136 | Extra irreversible-posting guards and source-currency/approval checks |
| 137 | Concurrency-safe audit hash chain ordering |
| 139 | Backend contract: TOTP setup/replay columns, `auth_mfa_challenges`, `auth_ip_attempts_recent`, `documents.analysis_status`, `approval_steps.policy_digest`, `docflow_worker` role and `docflow_worker_companies()` |
| 140 | `invoice_due_dates` (verified due date with evidence) and `order_document_links` |
| 138 | Settings defaults; UNKNOWN type; job complete/fail/backoff; AI extraction runs, field results and correction history (`ai_store_*`, `ai_record_correction`); document revision and stale approvals; amount-only allocation guard; one posting/reversal per allocation; bounded corrections; payment ≤ total − credits; due dates; invoice-payment and PO lifecycle views; `connection_purge_content` |

## Rollback

`dbmate down` only removes the latest applied migration. The supplied
`verify_db02_bundle.py` rolls down all 47 migrations **only inside a brand-new
randomly named test database**, then re-applies all 47 and runs tests twice.

Production rollback is **not** data-lossless after new canonical document types,
ledger events, or email/ETA records have been written. In particular, migration
128 deliberately refuses downgrade if incompatible new document MIME/type data
remain, rather than deleting records. Finance changes must use *compensating
ledger entries*; not arbitrary UPDATE/DELETE or wholesale downgrade.

Role creation is cluster-global and intentionally not dropped by `110 down`.
Record a DBA-led rollback decision and a separate backup before any deployment.

## Handoffs

- **M3:** review composite FKs, raw token never persisted, trigger-approved
  allocations, authentication SECURITY DEFINER routines and tenant context;
  wire API/worker transaction protocols. No new REST endpoints are implemented
  in this database-only replacement.
- **M5:** provision `docflow_app` group member login and isolated owner/migration
  credentials, RLS context, backups including role definitions, PostgreSQL 16
  CI runs, recovery tests, provider secret envelope and encryption key rotation.
- **M6:** validate all isolation tests under `docflow_app`, concurrent worker
  claims, tamper simulation, ledger replay/property tests, true D9–D12 fixtures,
  explain plans, UGRF scenario expected balances and 2-minute reset objective.
- **M2:** agree evidence method/source/field contract and supplier normalization,
  cross-language features and document renderer; database does not train AI.
