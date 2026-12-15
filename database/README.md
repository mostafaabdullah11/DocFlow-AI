# DocFlow AI database (M1)

The PostgreSQL schema of DocFlow AI: 47 dbmate migrations, the database test suite, synthetic demo and
performance seeds, and verification scripts. This README is the single guide to the folder. It replaces the
documents that used to live in `database/docs/` and the two Arabic notes in `database/scripts/`; their content
is merged below.

**Status (2026-12-14):** all 47 migrations (`001` to `140`) apply, roll back completely and re-apply on a
disposable PostgreSQL 18.6 database; `pytest database/tests` reports **140 passed**; the offline bundle check passes.
The PostgreSQL 16 run (the version used by `compose.yaml` and CI) is still **pending**. See [H. Tested setup and testing](#h-tested-setup-and-testing)
and [K. Future work](#k-future-work-and-open-items).

A printable companion with the same ERDs, the full mapping and a Phase 1 audit is in
`deliverables/DocFlow_AI_Phase_1_Project_and_Database_Guide.pdf`.

## Contents

- [A. Introduction](#a-introduction)
- [B. Architecture](#b-architecture)
- [C. Folder tree](#c-folder-tree)
- [D. Every file explained](#d-every-file-explained)
- [E. Tables, relationships, mapping and ERD](#e-tables-relationships-mapping-and-erd)
- [F. Constraints, security and RLS](#f-constraints-security-and-rls)
- [G. Migration guide](#g-migration-guide)
- [H. Tested setup and testing](#h-tested-setup-and-testing)
- [I. Troubleshooting](#i-troubleshooting)
- [J. Phase 1 checklist](#j-phase-1-checklist)
- [K. Future work and open items](#k-future-work-and-open-items)

---

## A. Introduction

DocFlow AI receives business documents (invoices, purchase orders, credit notes, receipts and others), extracts
their data with OCR and AI, matches invoices to purchase orders, routes them through approval, and tracks
payments and order balances. The database is the system of record for all of it:

- **Multi-tenant.** Every customer is a company. All 56 application tables except the global `login_attempts`
  carry `company_id` and are protected by Row-Level Security (RLS) and composite tenant foreign keys.
- **Exact money.** Amounts are `NUMERIC(14,2)`, quantities `NUMERIC(18,3)`, unit prices `NUMERIC(14,4)`. No floating point.
- **Evidence and history.** AI output is stored without loss (runs, field results, evidence boxes), human
  corrections are append-only, the audit log is a SHA-256 hash chain, and the financial ledger is append-only.
- **Rules in the database.** 177 CHECK constraints, 81 unique constraints and indexes,
  151 foreign keys and 31 triggers enforce the rules that must hold even if the application has a bug.

| Object | Count | Notes |
|---|---:|---|
| Application tables | 56 | plus `schema_migrations` (dbmate bookkeeping); 642 columns |
| Views | 18 | all `security_invoker=true`, so RLS applies to the caller |
| Functions | 49 | 12 SECURITY DEFINER with a pinned `search_path` (2 added by migration 141) |
| Foreign keys | 151 | 99 composite `(company_id, x)` + 52 to `companies(id)` |
| CHECK / UNIQUE | 177 / 81 | unique count includes partial unique indexes |
| Indexes / triggers | 219 / 31 | |
| RLS | 55 tables | ENABLE + FORCE, one policy per table |
| Database roles | 5 | `docflow_app`, `docflow_readonly`, `docflow_worker`, `docflow_owner`, `docflow_monitor` (migration 141) |

Conventions: plural snake_case table names; prefixes `ck_` (check), `fk_` (foreign key), `uq_` (unique), `ix_` (index),
`ux_` (unique index), `trg_` (trigger), `docflow_` (internal functions). Primary keys are UUIDs from `gen_random_uuid()`,
except the append-only `audit_logs` and `login_attempts` (BIGINT identity). Timestamps are `timestamptz`.
Enumerations are CHECK constraints on text columns, not PostgreSQL ENUM types, so a value can be added by a small reversible migration.

---

## B. Architecture

```mermaid
%%{init: {'themeVariables': {'fontSize': '20px'}, 'flowchart': {'nodeSpacing': 50, 'rankSpacing': 70, 'wrappingWidth': 330}}}%%
flowchart TB
  FE["<b>Frontend</b><br/>React 19 single-page app<br/>(frontend/)"]
  API["<b>Backend API</b><br/>FastAPI: auth, permissions,<br/>approval policy (backend/app)"]
  WRK["<b>Background worker</b><br/>backend/app/worker.py"]
  AI["<b>AI/OCR library</b> (ai/)<br/>PDF text, Tesseract OCR,<br/>extraction, matching, anomalies"]
  DB[("<b>PostgreSQL</b> (database/)<br/>56 tables, 18 views, 47 migrations<br/>RLS on 55 tables, 4 roles<br/>functions and triggers")]
  FE -- "HTTPS + JSON (JWT)" --> API
  API -- "tenant transaction<br/>(role + company)" --> DB
  API -- "matching, copilot" --> AI
  WRK -- "claim job,<br/>store extraction" --> DB
  WRK -- "extract fields" --> AI
  API -. "enqueue job" .-> WRK
  classDef db fill:#e8f3ec,stroke:#2f7d4f,color:#0b3d20
  classDef app fill:#eef4fb,stroke:#3b6ea5,color:#102a43
  class DB db
  class FE,API,WRK,AI app
```

- The **frontend** never talks to PostgreSQL. The **backend** (`backend/app`) and the **background worker**
  (`backend/app/worker.py`) are the only database clients.
- The **AI/OCR module** (`ai/`) is a Python library. It returns JSON; the backend or worker stores it.
- Every tenant request runs in one transaction opened by `tenant_session()` in
  `backend/app/repositories/tenant_scope.py`:

```mermaid
%%{init: {'themeVariables': {'fontSize': '19px'}, 'flowchart': {'nodeSpacing': 40, 'rankSpacing': 45, 'wrappingWidth': 420}}}%%
flowchart TB
  R["HTTP route (backend/app/api/*.py)"] --> P["Permission check<br/>(core/permissions.py)"]
  P --> S["Service layer (services/*.py)<br/>approval policy, matching, ledger rules"]
  S --> REP["Repositories (repositories/*.py)<br/>SQLAlchemy ORM for 10 core tables,<br/>parameterised SQL for the rest"]
  REP --> TX["tenant_session(): BEGIN<br/>[SET TRANSACTION ISOLATION LEVEL]<br/>SET LOCAL ROLE docflow_app<br/>set_config('app.company_id', id, true)"]
  TX --> PG[("PostgreSQL<br/>constraints, triggers, RLS policies")]
  PG -->|"COMMIT or ROLLBACK<br/>(tenant setting ends with the transaction)"| TX
```

```sql
BEGIN;
-- optional: SET TRANSACTION ISOLATION LEVEL ...
SET LOCAL ROLE docflow_app;
SELECT set_config('app.company_id', '<company uuid from the authenticated principal>', true);
-- ... queries ...
COMMIT;   -- the role and the tenant setting end with the transaction
```

The `true` argument makes the setting transaction-local, which is what makes pooled connections safe. Never use a
session-level `SET` on a shared connection. Some backend paths use the lighter `tenant()` helper, which sets only
`app.company_id`; those paths rely on the login itself being a member of `docflow_app` (M5 provisions it).

**Where each layer stores data**

| Component | Writes | Reads |
|---|---|---|
| Backend API | users, sessions, documents, invoices, POs, approvals, comments, matching decisions, allocations, ledger, payments, audit | everything through RLS and the views |
| Worker | job status, `ai_store_extraction()` results, document status, notifications | `processing_jobs` via `jobs_claim_next()` |
| AI/OCR | nothing directly | nothing directly |

---

## C. Folder tree

```text
database/
├── README.md
├── migrations/
│   ├── .gitkeep
│   ├── 001_companies.sql
│   ├── 002_users.sql
│   ├── ...  (47 numbered .sql files, listed in D.1)
│   ├── 139_auth_workflow_contract.sql
│   └── 140_financial_lifecycle_links.sql
├── scripts/
│   ├── db02_acceptance_review.py
│   ├── demo_reset.py
│   ├── explain_queries.sql
│   ├── explain_queries_v2.sql
│   ├── inspect.sql
│   ├── run_db02_acceptance.ps1
│   ├── run_db02_windows.ps1
│   ├── static_bundle_checks.py
│   ├── verify_db02_bundle.py
│   ├── verify_rebuild.py
│   ├── verify_roles_owner_rebuild.py
│   ├── verify_user_profile_security_rebuild.py
│   └── verify_user_sessions_rebuild.py
├── seeds/
│   ├── .gitkeep
│   ├── demo/
│   │   ├── build_demo.py
│   │   └── generated_seed_2026.sql
│   ├── perf/
│   │   └── build_perf.sql
│   └── scenarios.sql
└── tests/
    ├── .gitkeep
    ├── conftest.py
    ├── test_ai_db_integration.py
    ├── test_analytics_views_v2.py
    ├── test_auth_workflow_contract_v2.py
    ├── test_companies.py
    ├── test_company_isolation.py
    ├── test_dashboard.py
    ├── test_demo_seed.py
    ├── test_documents.py
    ├── test_duplicate_flags.py
    ├── test_final_integrity_v2.py
    ├── test_finance_ledger_v2.py
    ├── test_intelligence_provenance_v2.py
    ├── test_invoices.py
    ├── test_migrations.py
    ├── test_po_matches.py
    ├── test_purchase_orders.py
    ├── test_review_fixes.py
    ├── test_roles_owner_v2.py
    ├── test_security_workflow_v2.py
    ├── test_user_profile_security_v2.py
    ├── test_user_sessions_v2.py
    ├── test_users.py
    └── test_validation_issues.py
```

`docs/database/` (outside this folder) keeps the v1 data dictionary, the v1 ERD sources and the rendered `erd-v2.png`.
Its index now points to this README.

---

## D. Every file explained

### D.1 Migrations (`migrations/`)

dbmate format: each file has a `-- migrate:up` and a `-- migrate:down` section, applied in version order and recorded in
`schema_migrations`. Numbering gaps (for example 003 to 009) are intentional and reserve room per area.
`.gitkeep` keeps the folder in version control.

| File | What it does |
|---|---|
| `001_companies.sql` | Creates `companies`, the tenant root (UUID id, name, three-letter default currency). |
| `002_users.sql` | Creates `users` with role, Argon2 password hash and the case-insensitive unique e-mail index `uq_users_email_ci`. |
| `010_documents.sql` | Creates `documents`: file bytes, SHA-256, MIME type and size checks, workflow status, OCR text, raw AI JSON, reviewer and approver columns, and the `(company_id, id)` key used by composite tenant FKs. |
| `020_invoices.sql` | Creates `invoices`, the structured invoice header, one per document (`UNIQUE (document_id)`). |
| `021_invoice_items.sql` | Creates `invoice_items` (invoice lines, `UNIQUE (invoice_id, line_no)`). |
| `030_purchase_orders.sql` | Creates `purchase_orders`, the structured PO header, one per document. |
| `031_po_items.sql` | Creates `po_items` (PO lines, `UNIQUE (purchase_order_id, line_no)`). |
| `040_po_matches.sql` | Creates `po_matches`, the invoice/PO match result (`MATCHED` or `HAS_DIFFERENCES`). |
| `041_validation_issues.sql` | Creates `validation_issues` (rule code, ERROR/WARNING, acknowledgement). |
| `042_duplicate_flags.sql` | Creates `duplicate_flags` and the undirected-pair unique index so (A,B) and (B,A) cannot both exist. |
| `050_document_type_guards.sql` | Triggers that stop `documents.doc_type` from changing once invoice or PO data exists, and that require child rows to match the document type. |
| `060_query_indexes.sql` | 24 tenant-leading indexes for list screens and foreign keys. |
| `070_dashboard_view.sql` | First version of `v_dashboard_counts`. |
| `080_document_upload_timestamps.sql` | Adds `documents.created_at`/`updated_at` and the newest-first listing index. |
| `090_record_creation_timestamps.sql` | Adds `created_at` to companies, users, invoices and purchase orders. |
| `091_extraction_outcome_constraint.sql` | Aligns `documents.extraction_outcome` with the AI contract (SUCCESS, PARTIAL, FAILED). |
| `092_workspace_integration.sql` | Adds `documents.page_count` (1 to 10), `workspace_managed` flags and `duplicate_flags.resolution_note`. |
| `100_roles_owner.sql` | Four roles (OWNER, ADMIN, MANAGER, EMPLOYEE); exactly one active OWNER (partial unique index); promotion of the first ADMIN; last-owner protection; `users.approval_limit` (required for MANAGER). |
| `101_user_profile_security.sql` | Profile, theme, MFA and lockout columns on `users`; creates `user_recovery_codes` (hashed, single use). |
| `102_user_sessions.sql` | Creates `user_sessions`: hashed refresh tokens, token families, idle and absolute expiry, revocation. |
| `103_login_attempts.sql` | Creates the global `login_attempts` table, its indexes and the 30-day purge function. |
| `104_company_settings.sql` | Creates `company_settings` (approval and security policy), a trigger that creates the row for every new company, and a backfill. |
| `105_audit_logs.sql` | Creates the append-only, SHA-256 hash-chained `audit_logs` (pgcrypto) and `verify_audit_chain()`. |
| `106_approval_workflow.sql` | Adds the REJECTED status, rejection fields and `documents.revision`; creates `approval_steps`. |
| `107_processing_jobs.sql` | Creates the durable job queue `processing_jobs`. |
| `110_row_level_security.sql` | Creates roles `docflow_app`, `docflow_readonly`, `docflow_owner`; `docflow_secure_tenant_table()`; ENABLE + FORCE RLS with the tenant policy on every tenant table; SECURITY DEFINER entry points for login, registration, login throttling and job claiming. Needs a migration account with CREATEROLE. |
| `120_suppliers.sql` | Creates `suppliers` (unique normalised key per company) and `supplier_id` on invoices and purchase orders. |
| `121_extraction_v2.sql` | Creates `extraction_evidence` and `field_corrections`; adds `documents.language` and `invoices.po_reference`. |
| `122_duplicate_flags_v2.sql` | Adds SAME_CONTENT and PROBABLE_DUPLICATE bases, `similarity_score` and `explanation`. |
| `123_anomaly_flags.sql` | Creates `anomaly_flags` (A1 to A8) and adds `documents.risk_score`/`risk_level`. |
| `124_match_suggestions.sql` | Creates `po_match_suggestions` (ranked PO suggestions per invoice). |
| `125_notifications.sql` | Creates `notifications` and `user_notification_preferences`. |
| `126_document_management.sql` | Creates `document_comments`; adds archiving (`archived_at`, `archived_by`). |
| `127_external_provenance.sql` | Creates `external_connections`, `email_threads`, `email_messages`, `email_attachments`, `sync_cursors` and `source_links`, with the source-link guard. |
| `128_canonical_po_versions.sql` | Creates `projects`, `counterparties`, immutable `po_versions`/`po_version_lines`; widens document types and MIME types; one effective version per PO. Its rollback refuses to run while newer document types exist. |
| `129_eta_invoice_records.sql` | Creates the read-only e-invoice registry `external_invoice_records` and its immutable status history. |
| `130_analytics_views.sql` | Analytics views: dashboard counts, monthly spend, supplier summary, item price history, anomaly summary, approval turnaround, extraction quality (all `security_invoker`). |
| `131_query_indexes_v2.sql` | Nine tenant/status/date indexes for the v2 list and analytics queries. |
| `132_matching_allocations.sql` | Creates `matching_candidates`, `matching_decisions`, `credit_notes`, `credit_note_lines` and `invoice_po_line_allocations` with the posting guard. |
| `133_reconciliation_ledger.sql` | Creates the append-only, exact-decimal `reconciliation_events` ledger and the balance views `v_po_line_balance`, `v_po_balance`, `v_invoice_outstanding`. |
| `134_fulfilment_payment_lifecycles.sql` | Creates `fulfilment_events`, `payment_events`, `po_status_events`, `document_requirements`, `due_date_rules`, `exception_cases`, `business_notification_events` and the payment guard. |
| `135_business_analytics.sql` | Order workspace, business exception summary, canonical source timeline; payment-aware `v_invoice_outstanding`. |
| `136_integrity_hardening.sql` | Posted allocations become immutable; a PO version with an un-reversed ledger balance cannot be superseded; stricter currency and approval checks. |
| `137_audit_concurrent_chain.sql` | Fixes audit-chain ordering under concurrent inserts: the row id is allocated after the per-company advisory lock. |
| `138_final_audit_integrity_and_ai_persistence.sql` | Lossless AI persistence (`extraction_runs`, `extraction_field_results`, `ai_classifications`, `ai_store_*`, `ai_record_correction`); job complete/fail with back-off; revision bump and stale approvals; one posting and one reversal per allocation; bounded corrections; payments never above total minus credits; lifecycle views; mailbox content purge. |
| `139_auth_workflow_contract.sql` | Backend contract: `auth_mfa_challenges`, TOTP replay and setup columns, `auth_ip_attempts_recent()`, `documents.analysis_status`, `approval_steps.policy_digest`, role `docflow_worker` and `docflow_worker_companies()`. |
| `140_financial_lifecycle_links.sql` | Creates `invoice_due_dates` (verified due date with evidence) and `order_document_links` (documents linked to a PO). |

### D.2 Tests (`tests/`)

pytest suite run against an already migrated database whose name ends in `_test`. Each test runs inside a transaction
that is rolled back, so the database stays clean. 140 tests are collected (some functions are parametrised).

| File | Tests | What it checks |
|---|---|---|
| `conftest.py` | fixture | Connects to `DOCFLOW_TEST_DATABASE_URL`; refuses to run unless the database name ends in `_test` and `schema_migrations` exists. Every test runs in a transaction that is rolled back. |
| `test_ai_db_integration.py` | 7 | Stores real output of `ai.pipeline.process_document` (rules-only, offline) and `ai.intelligence` through the `ai_store_*` functions and checks the stored runs, fields, evidence and flags. |
| `test_analytics_views_v2.py` | 8 | Analytics and workspace views on small, hand-calculated data sets. |
| `test_auth_workflow_contract_v2.py` | 9 | Migrations 139/140: MFA challenges, per-IP throttling, analysis gate, policy digest, worker role, due dates and order links. |
| `test_companies.py` | 3 | Valid company, invalid currency code, missing company name. |
| `test_company_isolation.py` | 2 | Composite tenant FKs reject references to another company; reads must be filtered by company. |
| `test_dashboard.py` | 2 | `v_dashboard_counts`: empty company, tenant scope, no double counting. |
| `test_demo_seed.py` | 6 | The demo generator is deterministic and every labelled scenario (A1 to A8) is backed by data. |
| `test_documents.py` | 7 | Document checks: file bytes and size, type and status, MIME type, SHA-256 format, approval identity, cross-company uploader. |
| `test_duplicate_flags.py` | 4 | Duplicate pairs: valid and confirmed flags, self and reversed pairs, basis, resolution and resolver, cross-tenant documents. |
| `test_final_integrity_v2.py` | 23 | Migration 138: settings defaults, jobs, ledger, payments, lifecycles, purge and lossless AI storage. |
| `test_finance_ledger_v2.py` | 4 | Exact-decimal PO, credit and partial-invoicing invariants (the 500k PO case). |
| `test_intelligence_provenance_v2.py` | 6 | Supplier tenant link, evidence box range, foreign e-mail source rejected, e-mail retry de-duplicated, one effective PO version, ETA status idempotency. |
| `test_invoices.py` | 6 | Invoice header and lines: duplicate line numbers rejected, wrong parent or tenant rejected, an invoice cannot use a PO document, a financial mismatch can be stored (for validation to report it). |
| `test_migrations.py` | 2 | Static: up/down markers, unique versions, expected tables present in the migration sources. |
| `test_po_matches.py` | 3 | Invoice/PO match: valid result, duplicate pair and bad result rejected, cross-tenant and missing invoice rejected. |
| `test_purchase_orders.py` | 4 | PO header and lines: duplicate line, wrong document type, cross-tenant, document type protected after insert. |
| `test_review_fixes.py` | 3 | Regression tests for earlier review findings: creation timestamps and extraction outcome values. |
| `test_roles_owner_v2.py` | 6 | One owner per company, second active owner rejected, last owner cannot be deactivated, MANAGER approval-limit rules. |
| `test_security_workflow_v2.py` | 9 | Settings created for new tenants, login attempts and purge, audit hash chain and append-only rule, rejection needs a reason, one approval decision per user and revision, idempotent tenant-scoped job claim, RLS fail-closed and cross-tenant write, minimal columns from the auth lookup. |
| `test_user_profile_security_v2.py` | 9 | Profile, MFA, lockout and recovery codes. |
| `test_user_sessions_v2.py` | 8 | Session rotation, expiry and revocation rules. |
| `test_users.py` | 4 | Users: case-insensitive and trimmed e-mail uniqueness, role check, password hash required, valid company. |
| `test_validation_issues.py` | 3 | Validation issues: severity values, acknowledgement needs user and time, invalid document and cross-tenant rejected. |

### D.3 Scripts (`scripts/`)

| File | Type | Purpose |
|---|---|---|
| `db02_acceptance_review.py` | Python | One-run acceptance review: creates a random `_test` database, applies all migrations with dbmate, runs the DB tests, checks RLS/views/grants as `docflow_app`, a 1,000-row audit chain with tamper detection, concurrent audit writers and job claims, the demo SQL, 10k-document EXPLAIN targets, then rolls everything down and up again. Writes a Markdown and JSON report to `%TEMP%\DocFlow_DB02_Reviews`. Needs dbmate, psycopg, pytest and a local PostgreSQL 16+ used only for development (migration 110 creates cluster-wide roles). |
| `demo_reset.py` | Python | Drops, migrates (dbmate), loads and verifies the synthetic demo. Refuses any database whose name does not end in `_demo` or `_test`. Used by `make demo-reset`. |
| `static_bundle_checks.py` | Python | Offline checks: unique migration numbers, one up and one down marker per file, Python syntax of tests and scripts, deterministic demo generator. Does not need PostgreSQL. |
| `verify_db02_bundle.py` | Python | Non-destructive full rebuild on a new random database: up, tests, down (all), up, tests. Needs dbmate. |
| `verify_rebuild.py` | Python | Rebuild sequence on an isolated database: apply, verify tables and dashboard view, seed, run tests, roll back, re-apply, verify. Needs dbmate. |
| `verify_roles_owner_rebuild.py` | Python | Migration 100 (roles and owner rule) on a temporary database, including rollback. |
| `verify_user_profile_security_rebuild.py` | Python | Migration 101 rollback and re-apply on a temporary database. |
| `verify_user_sessions_rebuild.py` | Python | Migration 102 on an isolated database. |
| `run_db02_acceptance.ps1` | PowerShell | Windows wrapper that runs `db02_acceptance_review.py` against a local development cluster. |
| `run_db02_windows.ps1` | PowerShell | Windows wrapper that runs `verify_db02_bundle.py`. |
| `explain_queries.sql` | SQL | EXPLAIN statements for the original list queries (run after loading seed data). |
| `explain_queries_v2.sql` | SQL | EXPLAIN statements for the v2 acceptance queries (run on the performance data set after migration 135). |
| `inspect.sql` | SQL | Read-only inspection queries for the current database. |

The PowerShell wrappers and the acceptance and rebuild scripts create **cluster-wide roles** through migration 110.
Run them only on a PostgreSQL cluster dedicated to development, never on a shared or production server.

### D.4 Seeds (`seeds/`)

| File | Purpose |
|---|---|
| `seeds/scenarios.sql` | Small fictional seed for development: companies, users, documents and invoices, including intentionally invalid financial values for validation tests. Apply after migrations on an empty development or test database. Test-only password placeholders cannot be used to log in. |
| `seeds/demo/build_demo.py` | Deterministic generator of the synthetic demo (`--seed 2026`): 2 companies (Nile Valley Trading, Delta Office Supplies), 4 users each (OWNER, ADMIN, MANAGER, EMPLOYEE), Arabic and English suppliers, 400 invoices, 120 POs over 18 months with Q4 seasonality, anomaly scenarios A1 to A8, a duplicate pair, unmatched invoices, comments, a partial payment, an AI extraction run and a human correction, and fixtures D9 to D12 (e-mail and ETA provenance, competing POs, a 500k PO with partial invoices and a credit). |
| `seeds/demo/generated_seed_2026.sql` | The generated demo SQL for seed 2026 (about 2 MB). Requires migrations through 138 and a dedicated demo database. |
| `seeds/perf/build_perf.sql` | Synthetic performance data: 10 companies x 1,000 documents with stable UUIDs and ON CONFLICT, for EXPLAIN measurements. Run only on a disposable performance database. |
| `seeds/.gitkeep`, `tests/.gitkeep`, `migrations/.gitkeep` | Empty placeholders that keep the folders in version control. |

---

## E. Tables, relationships, mapping and ERD

### E.1 Domains

| Domain | Tables |
|---|---|
| Companies and tenant configuration | `companies`, `company_settings` |
| Users, authentication and sessions | `users`, `user_sessions`, `user_recovery_codes`, `auth_mfa_challenges`, `login_attempts` |
| Suppliers, counterparties and projects | `suppliers`, `counterparties`, `projects` |
| Documents and human review | `documents`, `document_comments`, `validation_issues`, `document_requirements` |
| AI extraction, evidence and corrections | `extraction_runs`, `extraction_field_results`, `extraction_evidence`, `field_corrections`, `ai_classifications` |
| Invoices, purchase orders and credit notes | `invoices`, `invoice_items`, `purchase_orders`, `po_items`, `credit_notes`, `credit_note_lines`, `invoice_due_dates`, `order_document_links` |
| Matching, PO versions and allocations | `po_matches`, `po_match_suggestions`, `po_versions`, `po_version_lines`, `matching_candidates`, `matching_decisions`, `invoice_po_line_allocations` |
| Approval workflow | `approval_steps` |
| Payments, fulfilment and the financial ledger | `reconciliation_events`, `payment_events`, `fulfilment_events`, `po_status_events` |
| Duplicate, anomaly and exception detection | `duplicate_flags`, `anomaly_flags`, `exception_cases` |
| Notifications and reminders | `notifications`, `user_notification_preferences`, `business_notification_events`, `due_date_rules` |
| Email and e-invoice integrations | `external_connections`, `email_threads`, `email_messages`, `email_attachments`, `sync_cursors`, `source_links`, `external_invoice_records`, `external_invoice_status_events` |
| Audit log | `audit_logs` |
| Background processing | `processing_jobs` |

### E.2 How to read the diagrams

- Crow's-foot notation. `||` exactly one, `|o` zero or one, `}o` zero or more, `}|` one or more.
- **Solid line:** identifying relationship (the child's key includes the parent's key, for example `company_settings`).
  **Dashed line:** non-identifying relationship.
- **Line labels** are the foreign-key columns of the child, without `company_id`. Every such FK is composite:
  `(company_id, column) → parent(company_id, id)`, so a child can only point to a parent of the same company.
- **`company_id` FK** appears in every tenant entity. The line to `companies` is drawn only where the table has no
  other tenant parent; otherwise the composite FKs already carry the company.
- An entity that shows only `id PK` is detailed in another diagram (context).
- An attribute marked `to users` is an actor column (uploaded, approved, decided by...). Lines to `users` are drawn in the
  identity diagrams and listed in [E.5](#e5-relationship-summary); elsewhere they are annotated to keep diagrams readable.
- Detailed diagrams show all key columns and two further columns per entity; the complete columns are in [E.6](#e6-relational-mapping).

Automated cross-check of these diagrams against the catalog: 56/56 tables each detailed exactly once;
151 FKs = 80 drawn + 26 annotated `to users` + 45 tenant FKs implied by a composite FK;
381 attributes checked; 0 mismatches.

### E.3 High-level ERD

The main business entities and how they connect (attributes omitted).

```mermaid
%%{init: {'themeVariables': {'fontSize': '22px'}, 'er': {'fontSize': 22, 'nodeSpacing': 28, 'rankSpacing': 46}}}%%
erDiagram
  direction TB
  users ||..o{ approval_steps : ""
  documents ||..o{ approval_steps : ""
  companies ||..o{ documents : ""
  users ||..o{ documents : ""
  documents ||--o{ extraction_runs : ""
  invoices ||--o{ invoice_items : ""
  invoice_items |o..o{ invoice_po_line_allocations : ""
  matching_decisions |o..o{ invoice_po_line_allocations : ""
  po_version_lines ||..o{ invoice_po_line_allocations : ""
  documents ||..o| invoices : ""
  suppliers |o..o{ invoices : ""
  invoices ||..o{ matching_decisions : ""
  po_versions ||..o{ matching_decisions : ""
  invoices ||..o{ payment_events : ""
  po_versions ||--o{ po_version_lines : ""
  po_versions |o..o{ po_versions : ""
  purchase_orders ||--o{ po_versions : ""
  documents |o..o{ po_versions : ""
  documents ||..o| purchase_orders : ""
  suppliers |o..o{ purchase_orders : ""
  invoice_po_line_allocations ||..o{ reconciliation_events : ""
  po_versions ||..o{ reconciliation_events : ""
  companies ||..o{ suppliers : ""
  companies ||..o{ users : ""
```

**Domain map** (number of foreign keys between domains; `companies` and `users` are referenced by every domain):

```mermaid
%%{init: {'themeVariables': {'fontSize': '20px'}, 'flowchart': {'nodeSpacing': 45, 'rankSpacing': 60, 'wrappingWidth': 300}}}%%
flowchart TB
  erd_identity["<b>Tenancy, identity, audit</b><br/>10 tables"]
  erd_documents["<b>Documents and review</b><br/>10 tables"]
  erd_ai["<b>AI extraction</b><br/>5 tables"]
  erd_finance["<b>Invoices, POs, suppliers</b><br/>11 tables"]
  erd_ledger["<b>PO versions, matching, ledger</b><br/>6 tables"]
  erd_lifecycle["<b>Payments and lifecycle</b><br/>6 tables"]
  erd_sources["<b>Email and ETA sources</b><br/>8 tables"]
  erd_documents -- "4 FK" --> erd_ai
  erd_documents -- "7 FK" --> erd_finance
  erd_documents -- "1 FK" --> erd_ledger
  erd_documents -- "2 FK" --> erd_lifecycle
  erd_documents -- "2 FK" --> erd_sources
  erd_finance -- "5 FK" --> erd_ledger
  erd_finance -- "3 FK" --> erd_lifecycle
  erd_identity -- "1 FK" --> erd_ledger
  erd_ledger -- "2 FK" --> erd_lifecycle
  classDef g fill:#eef4fb,stroke:#3b6ea5,color:#102a43
  class erd_identity,erd_documents,erd_ai,erd_finance,erd_ledger,erd_lifecycle,erd_sources g
```

### E.4 Detailed ERDs by domain

#### E.4.1 Companies, settings, users and login throttling

Detailed: `companies`, `company_settings`, `users`, `login_attempts`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  companies {
    uuid id PK
    text name
    varchar default_currency
  }
  company_settings {
    uuid company_id PK,FK
    char default_currency
    numeric dual_approval_threshold
    uuid updated_by FK
  }
  users {
    uuid id PK
    uuid company_id FK
    text email
    text full_name
  }
  login_attempts {
    bigint id PK
    text email_normalized
    inet ip_address
  }
  companies ||--o| company_settings : "company_id"
  users |o..o{ company_settings : "updated_by"
  companies ||..o{ users : "company_id"
```

#### E.4.2 Sessions, recovery codes and MFA challenges

Detailed: `user_sessions`, `user_recovery_codes`, `auth_mfa_challenges`. Context: `users`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  user_sessions {
    uuid id PK
    uuid company_id
    uuid user_id FK
    text refresh_token_hash UK
    text previous_token_hash
  }
  user_recovery_codes {
    uuid id PK
    uuid company_id
    uuid user_id FK,UK
    text code_hash UK
  }
  auth_mfa_challenges {
    uuid id PK
    uuid company_id FK
    uuid user_id FK
    text token_hash UK
    text purpose
    bytea pending_secret_encrypted
  }
  users {
    uuid id PK
  }
  users ||..o{ auth_mfa_challenges : "user_id"
  users ||..o{ user_recovery_codes : "user_id"
  users ||..o{ user_sessions : "user_id"
```

#### E.4.3 Notifications and the audit log

Detailed: `notifications`, `user_notification_preferences`, `audit_logs`. Context: `users`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  notifications {
    uuid id PK
    uuid company_id FK
    uuid user_id FK
    text event_code
    text title
  }
  user_notification_preferences {
    uuid company_id PK,FK
    uuid user_id PK,FK
    text event_code PK
    bool in_app_enabled
  }
  audit_logs {
    bigint id PK
    uuid company_id FK
    uuid actor_user_id FK
    text actor_role
    text action
  }
  users {
    uuid id PK
  }
  users |o..o{ audit_logs : "actor_user_id"
  users ||..o{ notifications : "user_id"
  users ||--o{ user_notification_preferences : "user_id"
```

#### E.4.4 Documents, comments, validation issues and approval steps

Detailed: `documents`, `document_comments`, `validation_issues`, `approval_steps`. Context: `counterparties`, `projects`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  documents {
    uuid id PK
    uuid company_id FK
    uuid uploaded_by FK "to users"
    text doc_type
    text status
    uuid reviewed_by FK "to users"
    uuid approved_by FK "to users"
    uuid rejected_by FK "to users"
    uuid archived_by FK "to users"
    uuid project_id FK
    uuid counterparty_id FK
  }
  document_comments {
    uuid id PK
    uuid company_id FK
    uuid document_id FK
    uuid author_id FK "to users"
    text body
  }
  validation_issues {
    uuid id PK
    uuid company_id FK
    uuid document_id FK
    text rule_code
    text severity
    uuid acknowledged_by FK "to users"
  }
  approval_steps {
    uuid id PK
    uuid company_id FK
    uuid document_id FK,UK
    int step_number UK
    text decision
    uuid decided_by FK,UK "to users"
    text decided_role
    int document_revision UK
  }
  counterparties {
    uuid id PK
  }
  projects {
    uuid id PK
  }
  documents ||..o{ approval_steps : "document_id"
  documents ||..o{ document_comments : "document_id"
  counterparties |o..o{ documents : "counterparty_id"
  projects |o..o{ documents : "project_id"
  documents ||..o{ validation_issues : "document_id"
```

#### E.4.5 Duplicate flags, anomaly flags and processing jobs

Detailed: `duplicate_flags`, `anomaly_flags`, `processing_jobs`. Context: `documents`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  duplicate_flags {
    uuid id PK
    uuid company_id FK
    uuid document_id FK
    uuid matched_document_id FK
    text basis
    text resolution
    uuid resolved_by FK "to users"
  }
  anomaly_flags {
    uuid id PK
    uuid company_id FK
    uuid document_id FK
    text code
    text severity
    uuid resolved_by FK "to users"
  }
  processing_jobs {
    uuid id PK
    uuid company_id FK
    uuid document_id FK
    text kind
    text status
  }
  documents {
    uuid id PK
  }
  documents ||..o{ anomaly_flags : "document_id"
  documents ||..o{ duplicate_flags : "document_id"
  documents ||..o{ duplicate_flags : "matched_document_id"
  documents ||..o{ processing_jobs : "document_id"
```

#### E.4.6 Projects, counterparties and document requirements

Detailed: `projects`, `counterparties`, `document_requirements`. Context: `companies`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  projects {
    uuid id PK
    uuid company_id FK
    text project_code UK
    text name
  }
  counterparties {
    uuid id PK
    uuid company_id FK
    text kind
    text display_name
    text normalized_key UK
  }
  document_requirements {
    uuid id PK
    uuid company_id FK
    uuid project_id FK
    text document_type
    text required_for
  }
  companies {
    uuid id PK
  }
  companies ||..o{ counterparties : "company_id"
  projects |o..o{ document_requirements : "project_id"
  companies ||..o{ projects : "company_id"
```

#### E.4.7 AI extraction runs, field results and evidence

Detailed: `extraction_runs`, `extraction_field_results`, `extraction_evidence`. Context: `documents`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  extraction_runs {
    uuid id PK
    uuid company_id FK
    uuid document_id FK,UK
    int run_no UK
    smallint contract_version
    text document_type
    uuid created_by FK "to users"
  }
  extraction_field_results {
    uuid id PK
    uuid company_id FK
    uuid run_id FK,UK
    uuid document_id FK
    text field_name UK
    text value
    numeric confidence
  }
  extraction_evidence {
    uuid id PK
    uuid company_id FK
    uuid document_id FK
    text target
    text field_name
    uuid run_id FK
  }
  documents {
    uuid id PK
  }
  documents ||..o{ extraction_evidence : "document_id"
  extraction_runs |o..o{ extraction_evidence : "run_id"
  documents ||..o{ extraction_field_results : "document_id"
  extraction_runs ||--o{ extraction_field_results : "run_id"
  documents ||--o{ extraction_runs : "document_id"
```

#### E.4.8 Human corrections and AI classifications

Detailed: `field_corrections`, `ai_classifications`. Context: `documents`, `extraction_runs`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  field_corrections {
    uuid id PK
    uuid company_id FK
    uuid document_id FK
    text field_name
    jsonb ai_value
    uuid corrected_by FK "to users"
    uuid run_id FK
  }
  ai_classifications {
    uuid id PK
    uuid company_id FK
    text subject_kind
    uuid subject_id
    uuid reviewed_by FK "to users"
  }
  documents {
    uuid id PK
  }
  extraction_runs {
    uuid id PK
  }
  documents ||..o{ field_corrections : "document_id"
  extraction_runs |o..o{ field_corrections : "run_id"
```

#### E.4.9 Suppliers, invoices and purchase orders

Detailed: `suppliers`, `invoices`, `invoice_items`, `purchase_orders`, `po_items`. Context: `companies`, `documents`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  suppliers {
    uuid id PK
    uuid company_id FK
    text display_name
    text normalized_key UK
  }
  invoices {
    uuid id PK
    uuid company_id FK
    uuid document_id FK,UK
    text invoice_number
    text supplier_name
    uuid supplier_id FK
  }
  invoice_items {
    uuid id PK
    uuid company_id FK
    uuid invoice_id FK,UK
    int line_no UK
    text description
    numeric quantity
  }
  purchase_orders {
    uuid id PK
    uuid company_id FK
    uuid document_id FK,UK
    text po_number
    text supplier_name
    uuid supplier_id FK
  }
  po_items {
    uuid id PK
    uuid company_id FK
    uuid purchase_order_id FK,UK
    int line_no UK
    text description
    numeric quantity
  }
  companies {
    uuid id PK
  }
  documents {
    uuid id PK
  }
  invoices ||--o{ invoice_items : "invoice_id"
  documents ||..o| invoices : "document_id"
  suppliers |o..o{ invoices : "supplier_id"
  purchase_orders ||--o{ po_items : "purchase_order_id"
  documents ||..o| purchase_orders : "document_id"
  suppliers |o..o{ purchase_orders : "supplier_id"
  companies ||..o{ suppliers : "company_id"
```

#### E.4.10 Original matching model and order document links

Detailed: `po_matches`, `po_match_suggestions`, `order_document_links`. Context: `documents`, `invoices`, `purchase_orders`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  po_matches {
    uuid id PK
    uuid company_id FK
    uuid invoice_id FK,UK
    uuid purchase_order_id FK,UK
    text result
    jsonb differences
    uuid created_by FK "to users"
  }
  po_match_suggestions {
    uuid id PK
    uuid company_id FK
    uuid invoice_document_id FK,UK
    uuid po_document_id FK,UK
    int rank UK
    numeric score
    jsonb breakdown
  }
  order_document_links {
    uuid id PK
    uuid company_id FK
    uuid purchase_order_id FK,UK
    uuid document_id FK,UK
    uuid linked_by FK "to users"
  }
  documents {
    uuid id PK
  }
  invoices {
    uuid id PK
  }
  purchase_orders {
    uuid id PK
  }
  documents ||..o{ order_document_links : "document_id"
  purchase_orders ||..o{ order_document_links : "purchase_order_id"
  documents ||..o{ po_match_suggestions : "invoice_document_id"
  documents ||..o{ po_match_suggestions : "po_document_id"
  invoices ||..o{ po_matches : "invoice_id"
  purchase_orders ||..o{ po_matches : "purchase_order_id"
```

#### E.4.11 Credit notes and verified due dates

Detailed: `credit_notes`, `credit_note_lines`, `invoice_due_dates`. Context: `documents`, `invoices`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  credit_notes {
    uuid id PK
    uuid company_id FK
    uuid document_id FK,UK
    uuid source_invoice_id FK
    text credit_number
    char currency
  }
  credit_note_lines {
    uuid id PK
    uuid company_id FK
    uuid credit_note_id FK,UK
    int line_no UK
    text description
    numeric quantity
  }
  invoice_due_dates {
    uuid id PK
    uuid company_id FK
    uuid invoice_id FK,UK
    date due_date
    uuid evidence_document_id FK
    uuid verified_by FK "to users"
  }
  documents {
    uuid id PK
  }
  invoices {
    uuid id PK
  }
  credit_notes ||--o{ credit_note_lines : "credit_note_id"
  documents ||..o| credit_notes : "document_id"
  invoices |o..o{ credit_notes : "source_invoice_id"
  documents ||..o{ invoice_due_dates : "evidence_document_id"
  invoices ||..o| invoice_due_dates : "invoice_id"
```

#### E.4.12 PO versions and AI/human matching

Detailed: `po_versions`, `po_version_lines`, `matching_candidates`, `matching_decisions`. Context: `documents`, `invoices`, `purchase_orders`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  po_versions {
    uuid id PK
    uuid company_id FK
    uuid purchase_order_id FK,UK
    int version_no UK
    uuid source_document_id FK
    uuid parent_version_id FK
    text status
    bool is_effective
    uuid created_by FK "to users"
  }
  po_version_lines {
    uuid id PK
    uuid company_id FK
    uuid po_version_id FK,UK
    int line_no UK
    text item_code
    text description
  }
  matching_candidates {
    uuid id PK
    uuid company_id FK
    uuid invoice_id FK
    uuid po_version_id FK
    text model_version
    jsonb rule_features
  }
  matching_decisions {
    uuid id PK
    uuid company_id FK
    uuid candidate_id FK
    uuid invoice_id FK
    uuid po_version_id FK
    text decision
    uuid actor_user_id FK "to users"
    int document_revision
    text idempotency_key UK
  }
  documents {
    uuid id PK
  }
  invoices {
    uuid id PK
  }
  purchase_orders {
    uuid id PK
  }
  invoices ||..o{ matching_candidates : "invoice_id"
  po_versions ||..o{ matching_candidates : "po_version_id"
  matching_candidates |o..o{ matching_decisions : "candidate_id"
  invoices ||..o{ matching_decisions : "invoice_id"
  po_versions ||..o{ matching_decisions : "po_version_id"
  po_versions ||--o{ po_version_lines : "po_version_id"
  po_versions |o..o{ po_versions : "parent_version_id"
  purchase_orders ||--o{ po_versions : "purchase_order_id"
  documents |o..o{ po_versions : "source_document_id"
```

#### E.4.13 Line allocations and the reconciliation ledger

Detailed: `invoice_po_line_allocations`, `reconciliation_events`. Context: `audit_logs`, `credit_note_lines`, `invoice_items`, `matching_decisions`, `po_version_lines`, `po_versions`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  invoice_po_line_allocations {
    uuid id PK
    uuid company_id FK
    uuid invoice_item_id FK
    uuid credit_note_line_id FK
    uuid po_version_line_id FK
    uuid matching_decision_id FK
    text state
    numeric quantity
    uuid authorized_by FK "to users"
    text idempotency_key UK
  }
  reconciliation_events {
    uuid id PK
    uuid company_id FK
    text source_event_id UK
    uuid po_version_id FK,UK
    uuid allocation_id FK
    text event_kind UK
    numeric signed_quantity
    numeric signed_net
    uuid actor_user_id FK "to users"
    bigint audit_log_id FK
  }
  audit_logs {
    bigint id PK
  }
  credit_note_lines {
    uuid id PK
  }
  invoice_items {
    uuid id PK
  }
  matching_decisions {
    uuid id PK
  }
  po_version_lines {
    uuid id PK
  }
  po_versions {
    uuid id PK
  }
  credit_note_lines |o..o{ invoice_po_line_allocations : "credit_note_line_id"
  invoice_items |o..o{ invoice_po_line_allocations : "invoice_item_id"
  matching_decisions |o..o{ invoice_po_line_allocations : "matching_decision_id"
  po_version_lines ||..o{ invoice_po_line_allocations : "po_version_line_id"
  invoice_po_line_allocations ||..o{ reconciliation_events : "allocation_id"
  audit_logs |o..o{ reconciliation_events : "audit_log_id"
  po_versions ||..o{ reconciliation_events : "po_version_id"
```

#### E.4.14 Payments and fulfilment

Detailed: `payment_events`, `fulfilment_events`. Context: `invoices`, `po_version_lines`, `projects`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  payment_events {
    uuid id PK
    uuid company_id FK
    uuid invoice_id FK
    numeric amount
    char currency
    uuid authorised_by FK "to users"
    text idempotency_key UK
  }
  fulfilment_events {
    uuid id PK
    uuid company_id FK
    uuid po_version_line_id FK
    uuid project_id FK
    numeric quantity
    text uom
    uuid authorized_by FK "to users"
    text idempotency_key UK
  }
  invoices {
    uuid id PK
  }
  po_version_lines {
    uuid id PK
  }
  projects {
    uuid id PK
  }
  po_version_lines ||..o{ fulfilment_events : "po_version_line_id"
  projects |o..o{ fulfilment_events : "project_id"
  invoices ||..o{ payment_events : "invoice_id"
```

#### E.4.15 PO lifecycle events and business exceptions

Detailed: `po_status_events`, `exception_cases`. Context: `documents`, `po_versions`, `purchase_orders`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  po_status_events {
    uuid id PK
    uuid company_id FK
    uuid purchase_order_id FK
    uuid po_version_id FK
    text lifecycle
    text status
    uuid actor_user_id FK "to users"
    text idempotency_key UK
  }
  exception_cases {
    uuid id PK
    uuid company_id FK
    uuid document_id FK
    uuid purchase_order_id FK
    text code
    text severity
    uuid assigned_to FK "to users"
  }
  documents {
    uuid id PK
  }
  po_versions {
    uuid id PK
  }
  purchase_orders {
    uuid id PK
  }
  documents |o..o{ exception_cases : "document_id"
  purchase_orders |o..o{ exception_cases : "purchase_order_id"
  po_versions |o..o{ po_status_events : "po_version_id"
  purchase_orders ||..o{ po_status_events : "purchase_order_id"
```

#### E.4.16 Reminder rules and business notification events

Detailed: `due_date_rules`, `business_notification_events`. Context: `companies`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  due_date_rules {
    uuid id PK
    uuid company_id FK
    text event_code UK
    int days_before
    bool enabled
  }
  business_notification_events {
    uuid id PK
    uuid company_id FK
    text event_code UK
    text subject_type
    uuid subject_id
    text idempotency_key UK
  }
  companies {
    uuid id PK
  }
  companies ||..o{ business_notification_events : "company_id"
  companies ||..o{ due_date_rules : "company_id"
```

#### E.4.17 Mailbox connections and imported e-mail

Detailed: `external_connections`, `email_threads`, `email_messages`, `email_attachments`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  external_connections {
    uuid id PK
    uuid company_id FK
    text provider UK
    text account_label UK
    uuid consented_by FK "to users"
    text credential_envelope_ref
    text_array scopes
  }
  email_threads {
    uuid id PK
    uuid company_id FK
    uuid connection_id FK,UK
    text provider_thread_id UK
    text subject
  }
  email_messages {
    uuid id PK
    uuid company_id FK
    uuid connection_id FK,UK
    uuid thread_id FK
    text provider_message_id UK
    text rfc_message_id
    text rfc_in_reply_to
  }
  email_attachments {
    uuid id PK
    uuid company_id FK
    uuid email_message_id FK,UK
    text provider_attachment_id UK
    text source_sha256
    text mime_type
  }
  email_messages ||..o{ email_attachments : "email_message_id"
  external_connections ||..o{ email_messages : "connection_id"
  email_threads |o..o{ email_messages : "thread_id"
  external_connections ||..o{ email_threads : "connection_id"
```

#### E.4.18 Sync cursors, document provenance and ETA records

Detailed: `sync_cursors`, `source_links`, `external_invoice_records`, `external_invoice_status_events`. Context: `documents`, `external_connections`.

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'er': {'fontSize': 15, 'nodeSpacing': 26, 'rankSpacing': 52}}}%%
erDiagram
  direction TB
  sync_cursors {
    uuid id PK
    uuid company_id FK
    uuid connection_id FK,UK
    text mailbox UK
    text folder_key UK
    text cursor_value
    text lease_owner
  }
  source_links {
    uuid id PK
    uuid company_id FK
    uuid document_id FK,UK
    text source_kind UK
    uuid source_id UK
    int source_version UK
    text evidence_ref
    uuid linked_by FK "to users"
  }
  external_invoice_records {
    uuid id PK
    uuid company_id FK
    text authority UK
    text official_uuid UK
    text internal_id
    text issuer_tax_id
    uuid source_link_id FK
    uuid canonical_document_id FK
  }
  external_invoice_status_events {
    uuid id PK
    uuid company_id FK
    uuid external_invoice_record_id FK,UK
    text provider_event_key UK
    text old_status
    text new_status
  }
  documents {
    uuid id PK
  }
  external_connections {
    uuid id PK
  }
  documents |o..o{ external_invoice_records : "canonical_document_id"
  source_links |o..o{ external_invoice_records : "source_link_id"
  external_invoice_records ||..o{ external_invoice_status_events : "external_invoice_record_id"
  documents ||..o{ source_links : "document_id"
  external_connections ||..o{ sync_cursors : "connection_id"
```

### E.5 Relationship summary

All 151 foreign keys. Cardinality is `parent : child`, derived from nullability (optional parent = `0..1`) and
uniqueness (a unique FK gives `0..1` children). `ON DELETE` is `NO ACTION` almost everywhere: deleting a parent that still
has children fails, which protects history.

| Child | FK columns | Parent | Cardinality | ON DELETE | Note |
|---|---|---|---|---|---|
| `ai_classifications` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `ai_classifications` | company_id, reviewed_by | `users` | 0..1 : 0..N | NO ACTION |  |
| `anomaly_flags` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `anomaly_flags` | company_id, document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `anomaly_flags` | company_id, resolved_by | `users` | 0..1 : 0..N | NO ACTION |  |
| `approval_steps` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `approval_steps` | company_id, document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `approval_steps` | company_id, decided_by | `users` | 1 : 0..N | NO ACTION |  |
| `audit_logs` | company_id | `companies` | 0..1 : 0..N | NO ACTION | tenant |
| `audit_logs` | company_id, actor_user_id | `users` | 0..1 : 0..N | NO ACTION |  |
| `auth_mfa_challenges` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `auth_mfa_challenges` | company_id, user_id | `users` | 1 : 0..N | NO ACTION |  |
| `business_notification_events` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `company_settings` | company_id | `companies` | 1 : 0..1 | CASCADE | tenant |
| `company_settings` | company_id, updated_by | `users` | 0..1 : 0..N | NO ACTION |  |
| `counterparties` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `credit_note_lines` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `credit_note_lines` | company_id, credit_note_id | `credit_notes` | 1 : 0..N | NO ACTION |  |
| `credit_notes` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `credit_notes` | company_id, document_id | `documents` | 1 : 0..1 | NO ACTION | 1:1 |
| `credit_notes` | company_id, source_invoice_id | `invoices` | 0..1 : 0..N | NO ACTION |  |
| `document_comments` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `document_comments` | company_id, document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `document_comments` | company_id, author_id | `users` | 1 : 0..N | NO ACTION |  |
| `document_requirements` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `document_requirements` | company_id, project_id | `projects` | 0..1 : 0..N | NO ACTION |  |
| `documents` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `documents` | company_id, counterparty_id | `counterparties` | 0..1 : 0..N | NO ACTION |  |
| `documents` | company_id, project_id | `projects` | 0..1 : 0..N | NO ACTION |  |
| `documents` | company_id, approved_by | `users` | 0..1 : 0..N | NO ACTION |  |
| `documents` | company_id, archived_by | `users` | 0..1 : 0..N | NO ACTION |  |
| `documents` | company_id, rejected_by | `users` | 0..1 : 0..N | NO ACTION |  |
| `documents` | company_id, reviewed_by | `users` | 0..1 : 0..N | NO ACTION |  |
| `documents` | company_id, uploaded_by | `users` | 1 : 0..N | NO ACTION |  |
| `due_date_rules` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `duplicate_flags` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `duplicate_flags` | company_id, document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `duplicate_flags` | company_id, matched_document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `duplicate_flags` | company_id, resolved_by | `users` | 0..1 : 0..N | NO ACTION |  |
| `email_attachments` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `email_attachments` | company_id, email_message_id | `email_messages` | 1 : 0..N | NO ACTION |  |
| `email_messages` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `email_messages` | company_id, thread_id | `email_threads` | 0..1 : 0..N | NO ACTION |  |
| `email_messages` | company_id, connection_id | `external_connections` | 1 : 0..N | NO ACTION |  |
| `email_threads` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `email_threads` | company_id, connection_id | `external_connections` | 1 : 0..N | NO ACTION |  |
| `exception_cases` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `exception_cases` | company_id, document_id | `documents` | 0..1 : 0..N | NO ACTION |  |
| `exception_cases` | company_id, purchase_order_id | `purchase_orders` | 0..1 : 0..N | NO ACTION |  |
| `exception_cases` | company_id, assigned_to | `users` | 0..1 : 0..N | NO ACTION |  |
| `external_connections` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `external_connections` | company_id, consented_by | `users` | 1 : 0..N | NO ACTION |  |
| `external_invoice_records` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `external_invoice_records` | company_id, canonical_document_id | `documents` | 0..1 : 0..N | NO ACTION |  |
| `external_invoice_records` | company_id, source_link_id | `source_links` | 0..1 : 0..N | NO ACTION |  |
| `external_invoice_status_events` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `external_invoice_status_events` | company_id, external_invoice_record_id | `external_invoice_records` | 1 : 0..N | NO ACTION |  |
| `extraction_evidence` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `extraction_evidence` | company_id, document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `extraction_evidence` | company_id, run_id | `extraction_runs` | 0..1 : 0..N | NO ACTION |  |
| `extraction_field_results` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `extraction_field_results` | company_id, document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `extraction_field_results` | company_id, run_id | `extraction_runs` | 1 : 0..N | NO ACTION |  |
| `extraction_runs` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `extraction_runs` | company_id, document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `extraction_runs` | company_id, created_by | `users` | 0..1 : 0..N | NO ACTION |  |
| `field_corrections` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `field_corrections` | company_id, document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `field_corrections` | company_id, run_id | `extraction_runs` | 0..1 : 0..N | NO ACTION |  |
| `field_corrections` | company_id, corrected_by | `users` | 1 : 0..N | NO ACTION |  |
| `fulfilment_events` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `fulfilment_events` | company_id, po_version_line_id | `po_version_lines` | 1 : 0..N | NO ACTION |  |
| `fulfilment_events` | company_id, project_id | `projects` | 0..1 : 0..N | NO ACTION |  |
| `fulfilment_events` | company_id, authorized_by | `users` | 1 : 0..N | NO ACTION |  |
| `invoice_due_dates` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `invoice_due_dates` | company_id, evidence_document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `invoice_due_dates` | company_id, invoice_id | `invoices` | 1 : 0..1 | NO ACTION | 1:1 |
| `invoice_due_dates` | company_id, verified_by | `users` | 1 : 0..N | NO ACTION |  |
| `invoice_items` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `invoice_items` | company_id, invoice_id | `invoices` | 1 : 0..N | NO ACTION |  |
| `invoice_po_line_allocations` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `invoice_po_line_allocations` | company_id, credit_note_line_id | `credit_note_lines` | 0..1 : 0..N | NO ACTION |  |
| `invoice_po_line_allocations` | company_id, invoice_item_id | `invoice_items` | 0..1 : 0..N | NO ACTION |  |
| `invoice_po_line_allocations` | company_id, matching_decision_id | `matching_decisions` | 0..1 : 0..N | NO ACTION |  |
| `invoice_po_line_allocations` | company_id, po_version_line_id | `po_version_lines` | 1 : 0..N | NO ACTION |  |
| `invoice_po_line_allocations` | company_id, authorized_by | `users` | 0..1 : 0..N | NO ACTION |  |
| `invoices` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `invoices` | company_id, document_id | `documents` | 1 : 0..1 | NO ACTION | 1:1 |
| `invoices` | company_id, supplier_id | `suppliers` | 0..1 : 0..N | NO ACTION |  |
| `matching_candidates` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `matching_candidates` | company_id, invoice_id | `invoices` | 1 : 0..N | NO ACTION |  |
| `matching_candidates` | company_id, po_version_id | `po_versions` | 1 : 0..N | NO ACTION |  |
| `matching_decisions` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `matching_decisions` | company_id, invoice_id | `invoices` | 1 : 0..N | NO ACTION |  |
| `matching_decisions` | company_id, candidate_id | `matching_candidates` | 0..1 : 0..N | NO ACTION |  |
| `matching_decisions` | company_id, po_version_id | `po_versions` | 1 : 0..N | NO ACTION |  |
| `matching_decisions` | company_id, actor_user_id | `users` | 1 : 0..N | NO ACTION |  |
| `notifications` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `notifications` | company_id, user_id | `users` | 1 : 0..N | NO ACTION |  |
| `order_document_links` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `order_document_links` | company_id, document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `order_document_links` | company_id, purchase_order_id | `purchase_orders` | 1 : 0..N | NO ACTION |  |
| `order_document_links` | company_id, linked_by | `users` | 1 : 0..N | NO ACTION |  |
| `payment_events` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `payment_events` | company_id, invoice_id | `invoices` | 1 : 0..N | NO ACTION |  |
| `payment_events` | company_id, authorised_by | `users` | 1 : 0..N | NO ACTION |  |
| `po_items` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `po_items` | company_id, purchase_order_id | `purchase_orders` | 1 : 0..N | NO ACTION |  |
| `po_match_suggestions` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `po_match_suggestions` | company_id, invoice_document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `po_match_suggestions` | company_id, po_document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `po_matches` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `po_matches` | company_id, invoice_id | `invoices` | 1 : 0..N | NO ACTION |  |
| `po_matches` | company_id, purchase_order_id | `purchase_orders` | 1 : 0..N | NO ACTION |  |
| `po_matches` | company_id, created_by | `users` | 0..1 : 0..N | NO ACTION |  |
| `po_status_events` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `po_status_events` | company_id, po_version_id | `po_versions` | 0..1 : 0..N | NO ACTION |  |
| `po_status_events` | company_id, purchase_order_id | `purchase_orders` | 1 : 0..N | NO ACTION |  |
| `po_status_events` | company_id, actor_user_id | `users` | 1 : 0..N | NO ACTION |  |
| `po_version_lines` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `po_version_lines` | company_id, po_version_id | `po_versions` | 1 : 0..N | NO ACTION |  |
| `po_versions` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `po_versions` | company_id, source_document_id | `documents` | 0..1 : 0..N | NO ACTION |  |
| `po_versions` | company_id, parent_version_id | `po_versions` | 0..1 : 0..N | NO ACTION |  |
| `po_versions` | company_id, purchase_order_id | `purchase_orders` | 1 : 0..N | NO ACTION |  |
| `po_versions` | company_id, created_by | `users` | 1 : 0..N | NO ACTION |  |
| `processing_jobs` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `processing_jobs` | company_id, document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `projects` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `purchase_orders` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `purchase_orders` | company_id, document_id | `documents` | 1 : 0..1 | NO ACTION | 1:1 |
| `purchase_orders` | company_id, supplier_id | `suppliers` | 0..1 : 0..N | NO ACTION |  |
| `reconciliation_events` | company_id, audit_log_id | `audit_logs` | 0..1 : 0..N | NO ACTION |  |
| `reconciliation_events` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `reconciliation_events` | company_id, allocation_id | `invoice_po_line_allocations` | 1 : 0..N | NO ACTION |  |
| `reconciliation_events` | company_id, po_version_id | `po_versions` | 1 : 0..N | NO ACTION |  |
| `reconciliation_events` | company_id, actor_user_id | `users` | 1 : 0..N | NO ACTION |  |
| `source_links` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `source_links` | company_id, document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `source_links` | company_id, linked_by | `users` | 0..1 : 0..N | NO ACTION |  |
| `suppliers` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `sync_cursors` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `sync_cursors` | company_id, connection_id | `external_connections` | 1 : 0..N | NO ACTION |  |
| `user_notification_preferences` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `user_notification_preferences` | company_id, user_id | `users` | 1 : 0..N | NO ACTION | identifying |
| `user_recovery_codes` | company_id, user_id | `users` | 1 : 0..N | CASCADE |  |
| `user_sessions` | company_id, user_id | `users` | 1 : 0..N | CASCADE |  |
| `users` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `validation_issues` | company_id | `companies` | 1 : 0..N | NO ACTION | tenant |
| `validation_issues` | company_id, document_id | `documents` | 1 : 0..N | NO ACTION |  |
| `validation_issues` | company_id, acknowledged_by | `users` | 0..1 : 0..N | NO ACTION |  |

**One-to-one relationships:** `companies` 1 : 0..1 `company_settings` via (company_id); `documents` 1 : 0..1 `credit_notes` via (document_id); `invoices` 1 : 0..1 `invoice_due_dates` via (invoice_id); `documents` 1 : 0..1 `invoices` via (document_id); `documents` 1 : 0..1 `purchase_orders` via (document_id).
**Many-to-many** relationships are resolved by associative tables: `invoice_po_line_allocations` (invoice or credit-note
lines ↔ PO version lines), `order_document_links` (documents ↔ purchase orders), `source_links` (documents ↔ external
sources), `duplicate_flags` (document ↔ document) and `po_matches` / `matching_candidates` (invoices ↔ POs).

### E.6 Relational mapping

Notation: `table(col, ...)` with the primary key in **bold**. Each table lists its PK, FKs, unique keys, protections,
the features that use it, and (expandable) every column with type, nullability, default and key role. The data comes
directly from the catalog of the migrated database.

#### E.6.1 Companies and tenant configuration

##### `companies`

Every customer organisation is a tenant. All business data hangs off one company row, so the company is the root of tenant isolation.

`companies`(**id**, name, default_currency, created_at)

- **PK:** (id)
- **FK:** none
- **Unique:** none (besides the PK)
- **CHECK constraints:** 1; **indexes:** 1; **triggers:** `trg_company_settings_after_create`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Registration, tenant isolation (RLS), company profile, default currency used by the approval policy.

<details><summary>Columns (4)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `name` | text | NOT NULL |  |  |
| `default_currency` | varchar(3) | NOT NULL | 'EGP'::character varying |  |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `company_settings`

Holds the per-company approval and security policy that Owners and Admins can edit, separated from the identity row of the company.

`company_settings`(**company_id**, default_currency, dual_approval_threshold, enforce_separation_of_duties, require_2fa_for_privileged, duplicate_window_days, updated_by, updated_at)

- **PK:** (company_id)
- **FK:** `(company_id) → companies(id)`; `(company_id, updated_by) → users(company_id, id)`
- **Unique:** none (besides the PK)
- **CHECK constraints:** 3; **indexes:** 1; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Approval policy (dual-approval threshold, separation of duties), 2FA requirement for privileged users, duplicate-detection window.

<details><summary>Columns (8)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `company_id` | uuid | NOT NULL |  | PK,FK |
| `default_currency` | char(3) | NOT NULL | 'EGP'::bpchar |  |
| `dual_approval_threshold` | numeric(14,2) | NOT NULL | 50000.00 |  |
| `enforce_separation_of_duties` | boolean | NOT NULL | true |  |
| `require_2fa_for_privileged` | boolean | NOT NULL | true |  |
| `duplicate_window_days` | int | NOT NULL | 3 |  |
| `updated_by` | uuid | NULL |  | FK |
| `updated_at` | timestamptz | NOT NULL | now() |  |

</details>

#### E.6.2 Users, authentication and sessions

##### `users`

Stores the people who work inside a company, their role and their security state (password hash, MFA, lockout).

`users`(**id**, company_id, email, full_name, password_hash, role, is_active, created_at, approval_limit, phone, theme_preference, mfa_enabled, mfa_secret_encrypted, mfa_enrolled_at, password_changed_at, must_change_password, failed_login_count, locked_until, last_login_at, mfa_setup_expires_at, mfa_last_step)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`
- **Unique:** `(company_id, id)`; `(lower(btrim(email)))`; `(company_id) WHERE ((role = 'OWNER'::text) AND (is_active IS TRUE))`
- **CHECK constraints:** 9; **indexes:** 4; **triggers:** `trg_db02_first_admin`, `trg_db02_last_owner`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Login, roles and permissions (OWNER/ADMIN/MANAGER/EMPLOYEE), approval limits, MFA, profile and theme, account lockout.

<details><summary>Columns (21)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `email` | text | NOT NULL |  |  |
| `full_name` | text | NOT NULL |  |  |
| `password_hash` | text | NOT NULL |  |  |
| `role` | text | NOT NULL |  |  |
| `is_active` | boolean | NOT NULL | true |  |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `approval_limit` | numeric(14,2) | NULL |  |  |
| `phone` | text | NULL |  |  |
| `theme_preference` | text | NOT NULL | 'SYSTEM'::text |  |
| `mfa_enabled` | boolean | NOT NULL | false |  |
| `mfa_secret_encrypted` | bytea | NULL |  |  |
| `mfa_enrolled_at` | timestamptz | NULL |  |  |
| `password_changed_at` | timestamptz | NULL |  |  |
| `must_change_password` | boolean | NOT NULL | false |  |
| `failed_login_count` | int | NOT NULL | 0 |  |
| `locked_until` | timestamptz | NULL |  |  |
| `last_login_at` | timestamptz | NULL |  |  |
| `mfa_setup_expires_at` | timestamptz | NULL |  |  |
| `mfa_last_step` | bigint | NOT NULL | '-1'::integer |  |

</details>

##### `user_sessions`

Implements refresh-token sessions on the server so that sessions can be rotated, limited and revoked.

`user_sessions`(**id**, company_id, user_id, refresh_token_hash, previous_token_hash, family_id, user_agent, ip_address, created_at, last_used_at, idle_expires_at, absolute_expires_at, revoked_at, revoked_reason)

- **PK:** (id)
- **FK:** `(company_id, user_id) → users(company_id, id)`
- **Unique:** `(company_id, id)`; `(refresh_token_hash)`
- **CHECK constraints:** 7; **indexes:** 8; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Secure session management: refresh rotation, idle (30 min) and absolute (8 h) expiry, logout and logout-all, reuse detection.

<details><summary>Columns (14)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `user_id` | uuid | NOT NULL |  | FK |
| `refresh_token_hash` | text | NOT NULL |  | UK |
| `previous_token_hash` | text | NULL |  |  |
| `family_id` | uuid | NOT NULL | gen_random_uuid() |  |
| `user_agent` | text | NULL |  |  |
| `ip_address` | inet | NULL |  |  |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `last_used_at` | timestamptz | NOT NULL | now() |  |
| `idle_expires_at` | timestamptz | NOT NULL |  |  |
| `absolute_expires_at` | timestamptz | NOT NULL |  |  |
| `revoked_at` | timestamptz | NULL |  |  |
| `revoked_reason` | text | NULL |  |  |

</details>

##### `user_recovery_codes`

Stores the single-use 2FA recovery codes of a user, hashed.

`user_recovery_codes`(**id**, company_id, user_id, code_hash, created_at, used_at)

- **PK:** (id)
- **FK:** `(company_id, user_id) → users(company_id, id)`
- **Unique:** `(company_id, user_id, code_hash)`
- **CHECK constraints:** 1; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Two-factor authentication fallback when the authenticator device is lost.

<details><summary>Columns (6)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `user_id` | uuid | NOT NULL |  | FK,UK |
| `code_hash` | text | NOT NULL |  | UK |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `used_at` | timestamptz | NULL |  |  |

</details>

##### `auth_mfa_challenges`

Holds the short-lived, single-purpose token issued between the password step and the TOTP step of login, and during 2FA enrolment.

`auth_mfa_challenges`(**id**, company_id, user_id, token_hash, purpose, pending_secret_encrypted, account_role, password_changed_at, expires_at, attempts, consumed_at, created_at)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, user_id) → users(company_id, id)`
- **Unique:** `(company_id, id)`; `(token_hash)`
- **CHECK constraints:** 5; **indexes:** 4; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Two-step login with TOTP, 2FA enrolment.

<details><summary>Columns (12)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `user_id` | uuid | NOT NULL |  | FK |
| `token_hash` | text | NOT NULL |  | UK |
| `purpose` | text | NOT NULL |  |  |
| `pending_secret_encrypted` | bytea | NULL |  |  |
| `account_role` | text | NOT NULL |  |  |
| `password_changed_at` | timestamptz | NULL |  |  |
| `expires_at` | timestamptz | NOT NULL |  |  |
| `attempts` | int | NOT NULL | 0 |  |
| `consumed_at` | timestamptz | NULL |  |  |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `login_attempts`

Records login attempts by normalised e-mail and IP address for throttling. It is intentionally global (no company_id) because at login time the tenant is not yet known.

`login_attempts`(**id**, email_normalized, ip_address, succeeded, attempted_at)

- **PK:** (id)
- **FK:** none
- **Unique:** none (besides the PK)
- **CHECK constraints:** 1; **indexes:** 3; **triggers:** none
- **RLS:** not enabled (global pre-tenant table; no direct grants to the application role)
- **Used by:** Account lockout and per-IP rate limiting of authentication.

<details><summary>Columns (5)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | bigint | NOT NULL | identity | PK |
| `email_normalized` | text | NOT NULL |  |  |
| `ip_address` | inet | NOT NULL |  |  |
| `succeeded` | boolean | NOT NULL |  |  |
| `attempted_at` | timestamptz | NOT NULL | now() |  |

</details>

#### E.6.3 Suppliers, counterparties and projects

##### `suppliers`

The supplier master list of a company, keyed by a normalised name so the same supplier is not created twice.

`suppliers`(**id**, company_id, display_name, normalized_key, created_at)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`
- **Unique:** `(company_id, id)`; `(company_id, normalized_key)`
- **CHECK constraints:** 2; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Supplier insights, linking invoices and purchase orders to a supplier, supplier summary analytics.

<details><summary>Columns (5)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `display_name` | text | NOT NULL |  |  |
| `normalized_key` | text | NOT NULL |  | UK |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `counterparties`

A canonical list of business partners (suppliers, customers or both) used by the newer document model.

`counterparties`(**id**, company_id, kind, display_name, tax_id, normalized_key, created_at)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`
- **Unique:** `(company_id, id)`; `(company_id, normalized_key)`
- **CHECK constraints:** 1; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Canonical document linking (documents.counterparty_id) for the PO-version and lifecycle model.

<details><summary>Columns (7)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `kind` | text | NOT NULL |  |  |
| `display_name` | text | NOT NULL |  |  |
| `tax_id` | text | NULL |  |  |
| `normalized_key` | text | NOT NULL |  | UK |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `projects`

Groups documents, fulfilment events and document requirements under a project code.

`projects`(**id**, company_id, project_code, name, created_at)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`
- **Unique:** `(company_id, id)`; `(company_id, project_code)`
- **CHECK constraints:** 0; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Project-based document requirements, fulfilment tracking by project.

<details><summary>Columns (5)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `project_code` | text | NOT NULL |  | UK |
| `name` | text | NOT NULL |  |  |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

#### E.6.4 Documents and human review

##### `documents`

The central entity: one uploaded file (or imported attachment) and its whole workflow state.

`documents`(**id**, company_id, uploaded_by, doc_type, status, extraction_outcome, original_filename, mime_type, size_bytes, sha256, file_data, ocr_text, ai_raw, error_message, reviewed_by, reviewed_at, approved_by, approved_at, created_at, updated_at, page_count, rejected_by, rejected_at, rejection_reason, revision, language, risk_score, risk_level, archived_at, archived_by, source_version, source_part, project_id, counterparty_id, analysis_status)

- **PK:** (id)
- **FK:** `(company_id, rejected_by) → users(company_id, id)`; `(company_id, approved_by) → users(company_id, id)`; `(company_id, archived_by) → users(company_id, id)`; `(company_id) → companies(id)`; `(company_id, counterparty_id) → counterparties(company_id, id)`; `(company_id, project_id) → projects(company_id, id)`; `(company_id, reviewed_by) → users(company_id, id)`; `(company_id, uploaded_by) → users(company_id, id)`
- **Unique:** `(company_id, id)`
- **CHECK constraints:** 18; **indexes:** 12; **triggers:** `trg_documents_protect_type`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Upload, OCR processing, review, approval and rejection, archiving, risk score, language, revision tracking, document management.

<details><summary>Columns (35)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `uploaded_by` | uuid | NOT NULL |  | FK |
| `doc_type` | text | NOT NULL |  |  |
| `status` | text | NOT NULL | 'UPLOADED'::text |  |
| `extraction_outcome` | text | NULL |  |  |
| `original_filename` | text | NOT NULL |  |  |
| `mime_type` | text | NOT NULL |  |  |
| `size_bytes` | bigint | NOT NULL |  |  |
| `sha256` | text | NOT NULL |  |  |
| `file_data` | bytea | NOT NULL |  |  |
| `ocr_text` | text | NULL |  |  |
| `ai_raw` | jsonb | NULL |  |  |
| `error_message` | text | NULL |  |  |
| `reviewed_by` | uuid | NULL |  | FK |
| `reviewed_at` | timestamptz | NULL |  |  |
| `approved_by` | uuid | NULL |  | FK |
| `approved_at` | timestamptz | NULL |  |  |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `updated_at` | timestamptz | NOT NULL | now() |  |
| `page_count` | int | NULL |  |  |
| `rejected_by` | uuid | NULL |  | FK |
| `rejected_at` | timestamptz | NULL |  |  |
| `rejection_reason` | text | NULL |  |  |
| `revision` | int | NOT NULL | 1 |  |
| `language` | text | NULL |  |  |
| `risk_score` | smallint | NULL |  |  |
| `risk_level` | text | NULL |  |  |
| `archived_at` | timestamptz | NULL |  |  |
| `archived_by` | uuid | NULL |  | FK |
| `source_version` | int | NOT NULL | 1 |  |
| `source_part` | jsonb | NULL |  |  |
| `project_id` | uuid | NULL |  | FK |
| `counterparty_id` | uuid | NULL |  | FK |
| `analysis_status` | text | NOT NULL | 'NOT_RUN'::text |  |

</details>

##### `document_comments`

Free-text discussion attached to a document.

`document_comments`(**id**, company_id, document_id, author_id, body, created_at, edited_at, deleted_at)

- **PK:** (id)
- **FK:** `(company_id, author_id) → users(company_id, id)`; `(company_id, document_id) → documents(company_id, id)`; `(company_id) → companies(id)`
- **Unique:** none (besides the PK)
- **CHECK constraints:** 1; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Document collaboration in the review screen.

<details><summary>Columns (8)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK |
| `document_id` | uuid | NOT NULL |  | FK |
| `author_id` | uuid | NOT NULL |  | FK |
| `body` | text | NOT NULL |  |  |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `edited_at` | timestamptz | NULL |  |  |
| `deleted_at` | timestamptz | NULL |  |  |

</details>

##### `validation_issues`

Stores the results of business validation rules for a document (missing fields, totals that do not add up, and so on).

`validation_issues`(**id**, company_id, document_id, rule_code, severity, field_key, line_no, message, is_acknowledged, acknowledged_by, acknowledged_at, note, workspace_managed)

- **PK:** (id)
- **FK:** `(company_id, acknowledged_by) → users(company_id, id)`; `(company_id) → companies(id)`; `(company_id, document_id) → documents(company_id, id)`
- **Unique:** none (besides the PK)
- **CHECK constraints:** 3; **indexes:** 4; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Review screen issue list; approval precondition (no unacknowledged ERROR).

<details><summary>Columns (13)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK |
| `document_id` | uuid | NOT NULL |  | FK |
| `rule_code` | text | NOT NULL |  |  |
| `severity` | text | NOT NULL |  |  |
| `field_key` | text | NULL |  |  |
| `line_no` | int | NULL |  |  |
| `message` | text | NOT NULL |  |  |
| `is_acknowledged` | boolean | NOT NULL | false |  |
| `acknowledged_by` | uuid | NULL |  | FK |
| `acknowledged_at` | timestamptz | NULL |  |  |
| `note` | text | NULL |  |  |
| `workspace_managed` | boolean | NOT NULL | false |  |

</details>

##### `document_requirements`

Declares which document types are required at each stage of a project (order, execution, invoicing, payment).

`document_requirements`(**id**, company_id, project_id, document_type, required_for, is_required, due_at)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, project_id) → projects(company_id, id)`
- **Unique:** `(company_id, id)`
- **CHECK constraints:** 1; **indexes:** 2; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Business exception detection (missing required documents).

<details><summary>Columns (7)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `project_id` | uuid | NULL |  | FK |
| `document_type` | text | NOT NULL |  |  |
| `required_for` | text | NOT NULL |  |  |
| `is_required` | boolean | NOT NULL | true |  |
| `due_at` | timestamptz | NULL |  |  |

</details>

#### E.6.5 AI extraction, evidence and corrections

##### `extraction_runs`

One row per AI/OCR extraction attempt for a document; keeps the complete AI output as immutable history.

`extraction_runs`(**id**, company_id, document_id, run_no, contract_version, document_type, outcome, mode, execution, language, text_source, pages, ocr_engine, ocr_languages, missing_ocr_languages, extraction_profile, model_versions, review_required, review_reasons, warnings, field_sources, payload, payload_sha256, invalid_evidence_count, created_by, created_at)

- **PK:** (id)
- **FK:** `(company_id, created_by) → users(company_id, id)`; `(company_id, document_id) → documents(company_id, id)`; `(company_id) → companies(id)`
- **Unique:** `(company_id, document_id, run_no)`; `(company_id, id)`
- **CHECK constraints:** 9; **indexes:** 4; **triggers:** `trg_extraction_runs_immutable`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** AI extraction persistence, explainability, research evaluation, extraction quality analytics.

<details><summary>Columns (26)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `document_id` | uuid | NOT NULL |  | FK,UK |
| `run_no` | int | NOT NULL |  | UK |
| `contract_version` | smallint | NOT NULL |  |  |
| `document_type` | text | NOT NULL |  |  |
| `outcome` | text | NOT NULL |  |  |
| `mode` | text | NULL |  |  |
| `execution` | text | NULL |  |  |
| `language` | text | NULL |  |  |
| `text_source` | text | NULL |  |  |
| `pages` | int | NULL |  |  |
| `ocr_engine` | jsonb | NULL |  |  |
| `ocr_languages` | text[] | NOT NULL | '{}'::text[] |  |
| `missing_ocr_languages` | text[] | NOT NULL | '{}'::text[] |  |
| `extraction_profile` | text | NULL |  |  |
| `model_versions` | jsonb | NOT NULL | '{}'::jsonb |  |
| `review_required` | boolean | NOT NULL | false |  |
| `review_reasons` | text[] | NOT NULL | '{}'::text[] |  |
| `warnings` | text[] | NOT NULL | '{}'::text[] |  |
| `field_sources` | jsonb | NOT NULL | '{}'::jsonb |  |
| `payload` | jsonb | NOT NULL |  |  |
| `payload_sha256` | text | NOT NULL |  |  |
| `invalid_evidence_count` | int | NOT NULL | 0 |  |
| `created_by` | uuid | NULL |  | FK |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `extraction_field_results`

One row per extracted header field of a run, with value, confidence and method.

`extraction_field_results`(**id**, company_id, run_id, document_id, field_name, value, confidence, raw_confidence, method, reasons, evidence_count)

- **PK:** (id)
- **FK:** `(company_id, document_id) → documents(company_id, id)`; `(company_id) → companies(id)`; `(company_id, run_id) → extraction_runs(company_id, id)`
- **Unique:** `(company_id, id)`; `(company_id, run_id, field_name)`
- **CHECK constraints:** 7; **indexes:** 4; **triggers:** `trg_field_results_immutable`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Field-level confidence display, extraction quality view, research metrics.

<details><summary>Columns (11)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `run_id` | uuid | NOT NULL |  | FK,UK |
| `document_id` | uuid | NOT NULL |  | FK |
| `field_name` | text | NOT NULL |  | UK |
| `value` | text | NULL |  |  |
| `confidence` | numeric(5,4) | NULL |  |  |
| `raw_confidence` | numeric(5,4) | NULL |  |  |
| `method` | text | NOT NULL |  |  |
| `reasons` | text[] | NOT NULL | '{}'::text[] |  |
| `evidence_count` | int | NOT NULL | 0 |  |

</details>

##### `extraction_evidence`

Stores where on the page each extracted value was found (normalised bounding box).

`extraction_evidence`(**id**, company_id, document_id, target, field_name, line_item_id, page, bbox_x0, bbox_y0, bbox_x1, bbox_y1, source_text, method, confidence, raw_confidence, reasons, extraction_run, created_at, run_id, line_no)

- **PK:** (id)
- **FK:** `(company_id, document_id) → documents(company_id, id)`; `(company_id) → companies(id)`; `(company_id, run_id) → extraction_runs(company_id, id)`
- **Unique:** `(company_id, id)`
- **CHECK constraints:** 8; **indexes:** 4; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Explainable AI: highlighting the source of each value on the document image.

<details><summary>Columns (20)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `document_id` | uuid | NOT NULL |  | FK |
| `target` | text | NOT NULL |  |  |
| `field_name` | text | NOT NULL |  |  |
| `line_item_id` | uuid | NULL |  |  |
| `page` | int | NOT NULL |  |  |
| `bbox_x0` | numeric(6,5) | NOT NULL |  |  |
| `bbox_y0` | numeric(6,5) | NOT NULL |  |  |
| `bbox_x1` | numeric(6,5) | NOT NULL |  |  |
| `bbox_y1` | numeric(6,5) | NOT NULL |  |  |
| `source_text` | text | NULL |  |  |
| `method` | text | NULL |  |  |
| `confidence` | numeric(4,3) | NULL |  |  |
| `raw_confidence` | numeric(4,3) | NULL |  |  |
| `reasons` | text[] | NOT NULL | '{}'::text[] |  |
| `extraction_run` | int | NOT NULL | 1 |  |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `run_id` | uuid | NULL |  | FK |
| `line_no` | int | NULL |  |  |

</details>

##### `field_corrections`

Records every human change to an AI-extracted value, together with the AI value and confidence at that time.

`field_corrections`(**id**, company_id, document_id, field_name, ai_value, ai_confidence, human_value, corrected_by, corrected_at, run_id, ai_method, ai_had_evidence, document_revision)

- **PK:** (id)
- **FK:** `(company_id, corrected_by) → users(company_id, id)`; `(company_id, document_id) → documents(company_id, id)`; `(company_id) → companies(id)`; `(company_id, run_id) → extraction_runs(company_id, id)`
- **Unique:** none (besides the PK)
- **CHECK constraints:** 3; **indexes:** 2; **triggers:** `trg_field_corrections_immutable`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Correction history, anomaly A8 (high-confidence value later corrected), research correction rate.

<details><summary>Columns (13)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK |
| `document_id` | uuid | NOT NULL |  | FK |
| `field_name` | text | NOT NULL |  |  |
| `ai_value` | jsonb | NULL |  |  |
| `ai_confidence` | numeric(4,3) | NULL |  |  |
| `human_value` | jsonb | NULL |  |  |
| `corrected_by` | uuid | NOT NULL |  | FK |
| `corrected_at` | timestamptz | NOT NULL | now() |  |
| `run_id` | uuid | NULL |  | FK |
| `ai_method` | text | NULL |  |  |
| `ai_had_evidence` | boolean | NULL |  |  |
| `document_revision` | int | NULL |  |  |

</details>

##### `ai_classifications`

Stores the result of the document/e-mail classifier (is this an invoice, a PO, a contract...?).

`ai_classifications`(**id**, company_id, subject_kind, subject_id, label, predicted_label, confidence, probabilities, decision, flags, evidence, model_version, reviewed_label, reviewed_by, reviewed_at, created_at)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, reviewed_by) → users(company_id, id)`
- **Unique:** `(company_id, id)`
- **CHECK constraints:** 7; **indexes:** 3; **triggers:** `trg_classification_guard`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** E-mail ingestion triage, document type suggestion, human review of uncertain labels.

<details><summary>Columns (16)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `subject_kind` | text | NOT NULL |  |  |
| `subject_id` | uuid | NOT NULL |  |  |
| `label` | text | NOT NULL |  |  |
| `predicted_label` | text | NOT NULL |  |  |
| `confidence` | numeric(5,4) | NOT NULL |  |  |
| `probabilities` | jsonb | NOT NULL | '{}'::jsonb |  |
| `decision` | text | NOT NULL |  |  |
| `flags` | text[] | NOT NULL | '{}'::text[] |  |
| `evidence` | jsonb | NOT NULL | '[]'::jsonb |  |
| `model_version` | text | NOT NULL |  |  |
| `reviewed_label` | text | NULL |  |  |
| `reviewed_by` | uuid | NULL |  | FK |
| `reviewed_at` | timestamptz | NULL |  |  |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

#### E.6.6 Invoices, purchase orders and credit notes

##### `invoices`

The structured header of an invoice document (number, supplier, dates, amounts).

`invoices`(**id**, company_id, document_id, invoice_number, supplier_name, invoice_date, currency, subtotal, tax_amount, discount_amount, total_amount, field_confidence, normalized_number, normalized_supplier, created_at, supplier_id, po_reference, due_date)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, document_id) → documents(company_id, id)`; `(company_id, supplier_id) → suppliers(company_id, id)`
- **Unique:** `(document_id)`; `(company_id, id)`
- **CHECK constraints:** 2; **indexes:** 9; **triggers:** `trg_invoices_document_type`, `trg_invoices_revision`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Review form, duplicates, matching, approval limits, payments, analytics, copilot answers.

<details><summary>Columns (18)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `document_id` | uuid | NOT NULL |  | FK,UK |
| `invoice_number` | text | NULL |  |  |
| `supplier_name` | text | NULL |  |  |
| `invoice_date` | date | NULL |  |  |
| `currency` | varchar(3) | NULL |  |  |
| `subtotal` | numeric(14,2) | NULL |  |  |
| `tax_amount` | numeric(14,2) | NULL |  |  |
| `discount_amount` | numeric(14,2) | NULL |  |  |
| `total_amount` | numeric(14,2) | NULL |  |  |
| `field_confidence` | jsonb | NULL |  |  |
| `normalized_number` | text | NULL |  |  |
| `normalized_supplier` | text | NULL |  |  |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `supplier_id` | uuid | NULL |  | FK |
| `po_reference` | text | NULL |  |  |
| `due_date` | date | NULL |  |  |

</details>

##### `invoice_items`

The line items of an invoice.

`invoice_items`(**id**, company_id, invoice_id, line_no, description, quantity, unit_price, line_total)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, invoice_id) → invoices(company_id, id)`
- **Unique:** `(company_id, id)`; `(invoice_id, line_no)`
- **CHECK constraints:** 1; **indexes:** 4; **triggers:** `trg_invoice_items_revision`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Line review, line-level PO allocations, price-history analytics.

<details><summary>Columns (8)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `invoice_id` | uuid | NOT NULL |  | FK,UK |
| `line_no` | int | NOT NULL |  | UK |
| `description` | text | NULL |  |  |
| `quantity` | numeric(18,3) | NULL |  |  |
| `unit_price` | numeric(14,4) | NULL |  |  |
| `line_total` | numeric(14,2) | NULL |  |  |

</details>

##### `purchase_orders`

The structured header of a purchase-order document.

`purchase_orders`(**id**, company_id, document_id, po_number, supplier_name, order_date, currency, total_amount, field_confidence, normalized_number, normalized_supplier, created_at, supplier_id)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, document_id) → documents(company_id, id)`; `(company_id, supplier_id) → suppliers(company_id, id)`
- **Unique:** `(document_id)`; `(company_id, id)`
- **CHECK constraints:** 1; **indexes:** 7; **triggers:** `trg_purchase_orders_document_type`, `trg_purchase_orders_revision`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Invoice/PO matching, order workspace, supplier analytics.

<details><summary>Columns (13)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `document_id` | uuid | NOT NULL |  | FK,UK |
| `po_number` | text | NULL |  |  |
| `supplier_name` | text | NULL |  |  |
| `order_date` | date | NULL |  |  |
| `currency` | varchar(3) | NULL |  |  |
| `total_amount` | numeric(14,2) | NULL |  |  |
| `field_confidence` | jsonb | NULL |  |  |
| `normalized_number` | text | NULL |  |  |
| `normalized_supplier` | text | NULL |  |  |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `supplier_id` | uuid | NULL |  | FK |

</details>

##### `po_items`

The line items of a purchase-order document as extracted (the original v1 model).

`po_items`(**id**, company_id, purchase_order_id, line_no, description, quantity, unit_price, line_total)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, purchase_order_id) → purchase_orders(company_id, id)`
- **Unique:** `(purchase_order_id, line_no)`
- **CHECK constraints:** 1; **indexes:** 3; **triggers:** `trg_po_items_revision`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Line-level matching in the original matching screen.

<details><summary>Columns (8)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK |
| `purchase_order_id` | uuid | NOT NULL |  | FK,UK |
| `line_no` | int | NOT NULL |  | UK |
| `description` | text | NULL |  |  |
| `quantity` | numeric(18,3) | NULL |  |  |
| `unit_price` | numeric(14,4) | NULL |  |  |
| `line_total` | numeric(14,2) | NULL |  |  |

</details>

##### `credit_notes`

The header of a credit-note document that reduces what is owed on an invoice.

`credit_notes`(**id**, company_id, document_id, source_invoice_id, credit_number, currency, total_amount, created_at)

- **PK:** (id)
- **FK:** `(company_id, document_id) → documents(company_id, id)`; `(company_id) → companies(id)`; `(company_id, source_invoice_id) → invoices(company_id, id)`
- **Unique:** `(company_id, document_id)`; `(company_id, id)`
- **CHECK constraints:** 2; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Credits in the reconciliation ledger and in outstanding balances.

<details><summary>Columns (8)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `document_id` | uuid | NOT NULL |  | FK,UK |
| `source_invoice_id` | uuid | NULL |  | FK |
| `credit_number` | text | NULL |  |  |
| `currency` | char(3) | NOT NULL |  |  |
| `total_amount` | numeric(14,2) | NOT NULL |  |  |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `credit_note_lines`

The lines of a credit note, which can be allocated to PO lines.

`credit_note_lines`(**id**, company_id, credit_note_id, line_no, description, quantity, net_amount, tax_amount)

- **PK:** (id)
- **FK:** `(company_id, credit_note_id) → credit_notes(company_id, id)`; `(company_id) → companies(id)`
- **Unique:** `(company_id, credit_note_id, line_no)`; `(company_id, id)`
- **CHECK constraints:** 4; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Credit allocations and ledger CREDIT events.

<details><summary>Columns (8)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `credit_note_id` | uuid | NOT NULL |  | FK,UK |
| `line_no` | int | NOT NULL |  | UK |
| `description` | text | NULL |  |  |
| `quantity` | numeric(18,3) | NOT NULL |  |  |
| `net_amount` | numeric(14,2) | NOT NULL |  |  |
| `tax_amount` | numeric(14,2) | NOT NULL | 0 |  |

</details>

##### `invoice_due_dates`

A verified due date for an invoice, with the document that proves it.

`invoice_due_dates`(**id**, company_id, invoice_id, due_date, evidence_document_id, verified_by, verified_at, created_at)

- **PK:** (id)
- **FK:** `(company_id, evidence_document_id) → documents(company_id, id)`; `(company_id, invoice_id) → invoices(company_id, id)`; `(company_id, verified_by) → users(company_id, id)`; `(company_id) → companies(id)`
- **Unique:** `(company_id, id)`; `(company_id, invoice_id)`
- **CHECK constraints:** 0; **indexes:** 5; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Payment-due reminders and the financial lifecycle API.

<details><summary>Columns (8)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `invoice_id` | uuid | NOT NULL |  | FK,UK |
| `due_date` | date | NOT NULL |  |  |
| `evidence_document_id` | uuid | NOT NULL |  | FK |
| `verified_by` | uuid | NOT NULL |  | FK |
| `verified_at` | timestamptz | NOT NULL | now() |  |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `order_document_links`

Links any document (delivery note, contract, amendment) to a purchase order: a junction table for a many-to-many relationship.

`order_document_links`(**id**, company_id, purchase_order_id, document_id, linked_by, linked_at)

- **PK:** (id)
- **FK:** `(company_id, document_id) → documents(company_id, id)`; `(company_id, linked_by) → users(company_id, id)`; `(company_id, purchase_order_id) → purchase_orders(company_id, id)`; `(company_id) → companies(id)`
- **Unique:** `(company_id, id)`; `(company_id, purchase_order_id, document_id)`
- **CHECK constraints:** 0; **indexes:** 4; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Order workspace (all documents of one order).

<details><summary>Columns (6)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `purchase_order_id` | uuid | NOT NULL |  | FK,UK |
| `document_id` | uuid | NOT NULL |  | FK,UK |
| `linked_by` | uuid | NOT NULL |  | FK |
| `linked_at` | timestamptz | NOT NULL | now() |  |

</details>

#### E.6.7 Matching, PO versions and allocations

##### `po_matches`

The result of matching an invoice to a purchase order in the original matching model (matched or has differences). Junction between invoices and purchase_orders.

`po_matches`(**id**, company_id, invoice_id, purchase_order_id, result, differences, created_by, created_at)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, created_by) → users(company_id, id)`; `(company_id, invoice_id) → invoices(company_id, id)`; `(company_id, purchase_order_id) → purchase_orders(company_id, id)`
- **Unique:** `(invoice_id, purchase_order_id)`
- **CHECK constraints:** 1; **indexes:** 5; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Invoice/PO matching screen, approval precondition (no stale match).

<details><summary>Columns (8)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK |
| `invoice_id` | uuid | NOT NULL |  | FK,UK |
| `purchase_order_id` | uuid | NOT NULL |  | FK,UK |
| `result` | text | NOT NULL |  |  |
| `differences` | jsonb | NULL |  |  |
| `created_by` | uuid | NULL |  | FK |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `po_match_suggestions`

Ranked PO suggestions for an invoice, produced by the matcher, before a person decides.

`po_match_suggestions`(**id**, company_id, invoice_document_id, po_document_id, rank, score, breakdown, created_at, dismissed_at)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, invoice_document_id) → documents(company_id, id)`; `(company_id, po_document_id) → documents(company_id, id)`
- **Unique:** `(invoice_document_id, po_document_id, rank)`
- **CHECK constraints:** 3; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Smart matching suggestions in the review screen.

<details><summary>Columns (9)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK |
| `invoice_document_id` | uuid | NOT NULL |  | FK,UK |
| `po_document_id` | uuid | NOT NULL |  | FK,UK |
| `rank` | int | NOT NULL |  | UK |
| `score` | numeric(4,3) | NOT NULL |  |  |
| `breakdown` | jsonb | NOT NULL | '{}'::jsonb |  |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `dismissed_at` | timestamptz | NULL |  |  |

</details>

##### `po_versions`

Immutable versions of a purchase order. Amendments create a new version instead of editing the old one.

`po_versions`(**id**, company_id, purchase_order_id, version_no, source_document_id, parent_version_id, status, is_effective, effective_at, currency, change_reason, created_by, created_at)

- **PK:** (id)
- **FK:** `(company_id, created_by) → users(company_id, id)`; `(company_id) → companies(id)`; `(company_id, parent_version_id) → po_versions(company_id, id)`; `(company_id, purchase_order_id) → purchase_orders(company_id, id)`; `(company_id, source_document_id) → documents(company_id, id)`
- **Unique:** `(company_id, id)`; `(company_id, purchase_order_id, version_no)`; `(company_id, purchase_order_id) WHERE is_effective`
- **CHECK constraints:** 4; **indexes:** 5; **triggers:** `trg_po_version_financial_guard`, `trg_po_versions_guard`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** PO amendments, change impact, ledger posting against the effective version.

<details><summary>Columns (13)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `purchase_order_id` | uuid | NOT NULL |  | FK,UK |
| `version_no` | int | NOT NULL |  | UK |
| `source_document_id` | uuid | NULL |  | FK |
| `parent_version_id` | uuid | NULL |  | FK |
| `status` | text | NOT NULL | 'DRAFT'::text |  |
| `is_effective` | boolean | NOT NULL | false |  |
| `effective_at` | timestamptz | NULL |  |  |
| `currency` | char(3) | NOT NULL |  |  |
| `change_reason` | text | NULL |  |  |
| `created_by` | uuid | NOT NULL |  | FK |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `po_version_lines`

The immutable lines of one PO version.

`po_version_lines`(**id**, company_id, po_version_id, line_no, item_code, description, uom, quantity, unit_price, discount_amount, tax_amount, delivery_terms, deadline, created_at)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, po_version_id) → po_versions(company_id, id)`
- **Unique:** `(company_id, id)`; `(company_id, po_version_id, line_no)`
- **CHECK constraints:** 5; **indexes:** 3; **triggers:** `trg_po_version_lines_guard`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Line-level allocations, PO line balance view, fulfilment events.

<details><summary>Columns (14)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `po_version_id` | uuid | NOT NULL |  | FK,UK |
| `line_no` | int | NOT NULL |  | UK |
| `item_code` | text | NULL |  |  |
| `description` | text | NOT NULL |  |  |
| `uom` | text | NOT NULL | 'EA'::text |  |
| `quantity` | numeric(18,3) | NOT NULL |  |  |
| `unit_price` | numeric(14,4) | NOT NULL |  |  |
| `discount_amount` | numeric(14,2) | NOT NULL | 0 |  |
| `tax_amount` | numeric(14,2) | NOT NULL | 0 |  |
| `delivery_terms` | text | NULL |  |  |
| `deadline` | date | NULL |  |  |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `matching_candidates`

Stores the AI matching output (scores, features, proposed line links) for an invoice and a PO version, immutably.

`matching_candidates`(**id**, company_id, invoice_id, po_version_id, model_version, rule_features, semantic_features, calibrated_score, runner_up_gap, conflict_flags, immutable_evidence, created_at, raw_score, reasons, anchors, proposed_line_links, candidate_rank, ai_recommendation)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, invoice_id) → invoices(company_id, id)`; `(company_id, po_version_id) → po_versions(company_id, id)`
- **Unique:** `(company_id, id)`
- **CHECK constraints:** 5; **indexes:** 3; **triggers:** `trg_candidates_immutable`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Explainable matching, human confirm/reject screen.

<details><summary>Columns (18)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `invoice_id` | uuid | NOT NULL |  | FK |
| `po_version_id` | uuid | NOT NULL |  | FK |
| `model_version` | text | NOT NULL |  |  |
| `rule_features` | jsonb | NOT NULL | '{}'::jsonb |  |
| `semantic_features` | jsonb | NOT NULL | '{}'::jsonb |  |
| `calibrated_score` | numeric(4,3) | NOT NULL |  |  |
| `runner_up_gap` | numeric(4,3) | NULL |  |  |
| `conflict_flags` | text[] | NOT NULL | '{}'::text[] |  |
| `immutable_evidence` | jsonb | NOT NULL | '{}'::jsonb |  |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `raw_score` | numeric(5,4) | NULL |  |  |
| `reasons` | text[] | NOT NULL | '{}'::text[] |  |
| `anchors` | text[] | NOT NULL | '{}'::text[] |  |
| `proposed_line_links` | jsonb | NOT NULL | '[]'::jsonb |  |
| `candidate_rank` | int | NULL |  |  |
| `ai_recommendation` | text | NULL |  |  |

</details>

##### `matching_decisions`

The human decision (CONFIRM, REJECT, MANUAL) about an invoice and a PO version.

`matching_decisions`(**id**, company_id, candidate_id, invoice_id, po_version_id, decision, actor_user_id, document_revision, note, idempotency_key, decided_at)

- **PK:** (id)
- **FK:** `(company_id, actor_user_id) → users(company_id, id)`; `(company_id, candidate_id) → matching_candidates(company_id, id)`; `(company_id) → companies(id)`; `(company_id, invoice_id) → invoices(company_id, id)`; `(company_id, po_version_id) → po_versions(company_id, id)`
- **Unique:** `(company_id, id)`; `(company_id, idempotency_key)`
- **CHECK constraints:** 2; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Matching approval; a POSTED allocation must reference a decision.

<details><summary>Columns (11)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `candidate_id` | uuid | NULL |  | FK |
| `invoice_id` | uuid | NOT NULL |  | FK |
| `po_version_id` | uuid | NOT NULL |  | FK |
| `decision` | text | NOT NULL |  |  |
| `actor_user_id` | uuid | NOT NULL |  | FK |
| `document_revision` | int | NOT NULL |  |  |
| `note` | text | NULL |  |  |
| `idempotency_key` | text | NOT NULL |  | UK |
| `decided_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `invoice_po_line_allocations`

Allocates a quantity and amount of an invoice line (or credit-note line) to a PO version line. Junction entity between source lines and PO lines.

`invoice_po_line_allocations`(**id**, company_id, invoice_item_id, credit_note_line_id, po_version_line_id, matching_decision_id, state, quantity, uom, net_amount, discount_amount, tax_amount, gross_amount, currency, authorized_by, authorized_at, idempotency_key, created_at)

- **PK:** (id)
- **FK:** `(company_id, authorized_by) → users(company_id, id)`; `(company_id, credit_note_line_id) → credit_note_lines(company_id, id)`; `(company_id) → companies(id)`; `(company_id, invoice_item_id) → invoice_items(company_id, id)`; `(company_id, matching_decision_id) → matching_decisions(company_id, id)`; `(company_id, po_version_line_id) → po_version_lines(company_id, id)`
- **Unique:** `(company_id, id)`; `(company_id, idempotency_key)`; `(company_id, credit_note_line_id, po_version_line_id) WHERE ((state = 'POSTED'::text) AND (credit_note_line_id IS NOT NULL))`; `(company_id, invoice_item_id, po_version_line_id) WHERE ((state = 'POSTED'::text) AND (invoice_item_id IS NOT NULL))`
- **CHECK constraints:** 9; **indexes:** 7; **triggers:** `trg_allocation_post_guard`, `trg_posted_allocation_immutable`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Partial invoicing, PO remaining balance, ledger posting.

<details><summary>Columns (18)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `invoice_item_id` | uuid | NULL |  | FK,UK |
| `credit_note_line_id` | uuid | NULL |  | FK,UK |
| `po_version_line_id` | uuid | NOT NULL |  | FK,UK |
| `matching_decision_id` | uuid | NULL |  | FK |
| `state` | text | NOT NULL | 'DRAFT'::text |  |
| `quantity` | numeric(18,3) | NOT NULL |  |  |
| `uom` | text | NOT NULL |  |  |
| `net_amount` | numeric(14,2) | NOT NULL |  |  |
| `discount_amount` | numeric(14,2) | NOT NULL | 0 |  |
| `tax_amount` | numeric(14,2) | NOT NULL | 0 |  |
| `gross_amount` | numeric(14,2) | NOT NULL |  |  |
| `currency` | char(3) | NOT NULL |  |  |
| `authorized_by` | uuid | NULL |  | FK |
| `authorized_at` | timestamptz | NULL |  |  |
| `idempotency_key` | text | NOT NULL |  | UK |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

#### E.6.8 Approval workflow

##### `approval_steps`

Each approve or reject decision for a specific document revision, so that multi-level approval and stale approvals can be handled.

`approval_steps`(**id**, company_id, document_id, step_number, decision, decided_by, decided_role, document_revision, comment, decided_at, policy_digest)

- **PK:** (id)
- **FK:** `(company_id, decided_by) → users(company_id, id)`; `(company_id, document_id) → documents(company_id, id)`; `(company_id) → companies(id)`
- **Unique:** `(company_id, id)`; `(document_id, document_revision, decided_by)`; `(document_id, document_revision, step_number)`
- **CHECK constraints:** 5; **indexes:** 5; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Two-level approval, separation of duties, approval history, approval turnaround analytics.

<details><summary>Columns (11)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `document_id` | uuid | NOT NULL |  | FK,UK |
| `step_number` | int | NOT NULL |  | UK |
| `decision` | text | NOT NULL |  |  |
| `decided_by` | uuid | NOT NULL |  | FK,UK |
| `decided_role` | text | NOT NULL |  |  |
| `document_revision` | int | NOT NULL |  | UK |
| `comment` | text | NULL |  |  |
| `decided_at` | timestamptz | NOT NULL | now() |  |
| `policy_digest` | text | NULL |  |  |

</details>

#### E.6.9 Payments, fulfilment and the financial ledger

##### `reconciliation_events`

The append-only financial ledger: every posting, credit, correction and reversal of an allocation as signed amounts.

`reconciliation_events`(**id**, company_id, source_event_id, po_version_id, allocation_id, event_kind, signed_quantity, signed_net, signed_discount, signed_tax, signed_gross, currency, actor_user_id, audit_log_id, correlation_id, posted_at)

- **PK:** (id)
- **FK:** `(company_id, actor_user_id) → users(company_id, id)`; `(company_id, allocation_id) → invoice_po_line_allocations(company_id, id)`; `(company_id, audit_log_id) → audit_logs(company_id, id)`; `(company_id) → companies(id)`; `(company_id, po_version_id) → po_versions(company_id, id)`
- **Unique:** `(company_id, id)`; `(company_id, source_event_id, event_kind, po_version_id)`; `(company_id, allocation_id) WHERE (event_kind = ANY (ARRAY['INVOICE'::text, 'CREDIT'::text]))`; `(company_id, allocation_id) WHERE (event_kind = 'REVERSAL'::text)`
- **CHECK constraints:** 4; **indexes:** 7; **triggers:** `trg_ledger_adjustment_guard`, `trg_ledger_immutable`, `trg_ledger_insert_guard`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** PO balances, invoice outstanding, order workspace, auditability of financial changes.

<details><summary>Columns (16)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `source_event_id` | text | NOT NULL |  | UK |
| `po_version_id` | uuid | NOT NULL |  | FK,UK |
| `allocation_id` | uuid | NOT NULL |  | FK,UK |
| `event_kind` | text | NOT NULL |  | UK |
| `signed_quantity` | numeric(18,3) | NOT NULL |  |  |
| `signed_net` | numeric(14,2) | NOT NULL |  |  |
| `signed_discount` | numeric(14,2) | NOT NULL | 0 |  |
| `signed_tax` | numeric(14,2) | NOT NULL | 0 |  |
| `signed_gross` | numeric(14,2) | NOT NULL |  |  |
| `currency` | char(3) | NOT NULL |  |  |
| `actor_user_id` | uuid | NOT NULL |  | FK |
| `audit_log_id` | bigint | NULL |  | FK |
| `correlation_id` | uuid | NOT NULL |  |  |
| `posted_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `payment_events`

Verified payments against an invoice.

`payment_events`(**id**, company_id, invoice_id, amount, currency, paid_at, authorised_by, verified_evidence_ref, idempotency_key, recorded_at)

- **PK:** (id)
- **FK:** `(company_id, authorised_by) → users(company_id, id)`; `(company_id) → companies(id)`; `(company_id, invoice_id) → invoices(company_id, id)`
- **Unique:** `(company_id, id)`; `(company_id, idempotency_key)`
- **CHECK constraints:** 2; **indexes:** 3; **triggers:** `trg_payment_guard`, `trg_payment_immutable`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Payment tracking, outstanding amount, invoice payment status view.

<details><summary>Columns (10)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `invoice_id` | uuid | NOT NULL |  | FK |
| `amount` | numeric(14,2) | NOT NULL |  |  |
| `currency` | char(3) | NOT NULL |  |  |
| `paid_at` | timestamptz | NOT NULL |  |  |
| `authorised_by` | uuid | NOT NULL |  | FK |
| `verified_evidence_ref` | text | NOT NULL |  |  |
| `idempotency_key` | text | NOT NULL |  | UK |
| `recorded_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `fulfilment_events`

Verified deliveries or execution progress against PO version lines.

`fulfilment_events`(**id**, company_id, po_version_line_id, project_id, quantity, uom, occurred_at, verified_evidence_ref, authorized_by, idempotency_key, created_at)

- **PK:** (id)
- **FK:** `(company_id, authorized_by) → users(company_id, id)`; `(company_id) → companies(id)`; `(company_id, po_version_line_id) → po_version_lines(company_id, id)`; `(company_id, project_id) → projects(company_id, id)`
- **Unique:** `(company_id, id)`; `(company_id, idempotency_key)`
- **CHECK constraints:** 1; **indexes:** 3; **triggers:** `trg_fulfilment_immutable`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Execution lifecycle status of a purchase order.

<details><summary>Columns (11)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `po_version_line_id` | uuid | NOT NULL |  | FK |
| `project_id` | uuid | NULL |  | FK |
| `quantity` | numeric(18,3) | NOT NULL |  |  |
| `uom` | text | NOT NULL |  |  |
| `occurred_at` | timestamptz | NOT NULL |  |  |
| `verified_evidence_ref` | text | NOT NULL |  |  |
| `authorized_by` | uuid | NOT NULL |  | FK |
| `idempotency_key` | text | NOT NULL |  | UK |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `po_status_events`

Append-only history of status changes for the four independent PO lifecycles (document, execution, invoicing, payment).

`po_status_events`(**id**, company_id, purchase_order_id, po_version_id, lifecycle, status, change_reason, actor_user_id, occurred_at, idempotency_key)

- **PK:** (id)
- **FK:** `(company_id, actor_user_id) → users(company_id, id)`; `(company_id) → companies(id)`; `(company_id, po_version_id) → po_versions(company_id, id)`; `(company_id, purchase_order_id) → purchase_orders(company_id, id)`
- **Unique:** `(company_id, id)`; `(company_id, idempotency_key)`
- **CHECK constraints:** 1; **indexes:** 3; **triggers:** `trg_po_status_immutable`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** PO lifecycle timeline and current status views.

<details><summary>Columns (10)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `purchase_order_id` | uuid | NOT NULL |  | FK |
| `po_version_id` | uuid | NULL |  | FK |
| `lifecycle` | text | NOT NULL |  |  |
| `status` | text | NOT NULL |  |  |
| `change_reason` | text | NULL |  |  |
| `actor_user_id` | uuid | NOT NULL |  | FK |
| `occurred_at` | timestamptz | NOT NULL | now() |  |
| `idempotency_key` | text | NOT NULL |  | UK |

</details>

#### E.6.10 Duplicate, anomaly and exception detection

##### `duplicate_flags`

A suspected duplicate pair of documents and how it was resolved.

`duplicate_flags`(**id**, company_id, document_id, matched_document_id, basis, resolution, resolved_by, resolved_at, resolution_note, workspace_managed, similarity_score, explanation)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, document_id) → documents(company_id, id)`; `(company_id, matched_document_id) → documents(company_id, id)`; `(company_id, resolved_by) → users(company_id, id)`
- **Unique:** `(company_id, LEAST(document_id, matched_document_id), GREATEST(document_id, matched_document_id))`
- **CHECK constraints:** 5; **indexes:** 5; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Duplicate detection (same file, same supplier and number, same content, probable duplicate), approval precondition.

<details><summary>Columns (12)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `document_id` | uuid | NOT NULL |  | FK |
| `matched_document_id` | uuid | NOT NULL |  | FK |
| `basis` | text | NOT NULL |  |  |
| `resolution` | text | NOT NULL | 'UNRESOLVED'::text |  |
| `resolved_by` | uuid | NULL |  | FK |
| `resolved_at` | timestamptz | NULL |  |  |
| `resolution_note` | text | NULL |  |  |
| `workspace_managed` | boolean | NOT NULL | false |  |
| `similarity_score` | numeric(4,3) | NULL |  |  |
| `explanation` | jsonb | NULL |  |  |

</details>

##### `anomaly_flags`

Fraud/anomaly signals A1-A8 raised for a document, with severity and resolution.

`anomaly_flags`(**id**, company_id, document_id, code, severity, explanation, evidence, status, resolution_note, resolved_by, resolved_at, detected_at)

- **PK:** (id)
- **FK:** `(company_id, document_id) → documents(company_id, id)`; `(company_id) → companies(id)`; `(company_id, resolved_by) → users(company_id, id)`
- **Unique:** `(document_id, code) WHERE (status = 'OPEN'::text)`
- **CHECK constraints:** 6; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Anomaly detection and risk score, high-risk approval rule, anomaly reports.

<details><summary>Columns (12)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK |
| `document_id` | uuid | NOT NULL |  | FK,UK |
| `code` | text | NOT NULL |  | UK |
| `severity` | text | NOT NULL |  |  |
| `explanation` | text | NOT NULL |  |  |
| `evidence` | jsonb | NOT NULL | '{}'::jsonb |  |
| `status` | text | NOT NULL | 'OPEN'::text |  |
| `resolution_note` | text | NULL |  |  |
| `resolved_by` | uuid | NULL |  | FK |
| `resolved_at` | timestamptz | NULL |  |  |
| `detected_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `exception_cases`

Business exceptions in the order lifecycle (missing document, over-invoicing, late delivery...).

`exception_cases`(**id**, company_id, document_id, purchase_order_id, code, severity, status, evidence, assigned_to, created_at, resolved_at)

- **PK:** (id)
- **FK:** `(company_id, assigned_to) → users(company_id, id)`; `(company_id, document_id) → documents(company_id, id)`; `(company_id) → companies(id)`; `(company_id, purchase_order_id) → purchase_orders(company_id, id)`
- **Unique:** `(company_id, id)`
- **CHECK constraints:** 2; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Business exception summary and workspace.

<details><summary>Columns (11)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `document_id` | uuid | NULL |  | FK |
| `purchase_order_id` | uuid | NULL |  | FK |
| `code` | text | NOT NULL |  |  |
| `severity` | text | NOT NULL |  |  |
| `status` | text | NOT NULL | 'OPEN'::text |  |
| `evidence` | jsonb | NOT NULL | '{}'::jsonb |  |
| `assigned_to` | uuid | NULL |  | FK |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `resolved_at` | timestamptz | NULL |  |  |

</details>

#### E.6.11 Notifications and reminders

##### `notifications`

In-app notifications for a user.

`notifications`(**id**, company_id, user_id, event_code, title, body, entity_type, entity_id, created_at, read_at)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, user_id) → users(company_id, id)`
- **Unique:** `(company_id, id)`
- **CHECK constraints:** 1; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Notifications and alerts (bell icon), unread count.

<details><summary>Columns (10)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `user_id` | uuid | NOT NULL |  | FK |
| `event_code` | text | NOT NULL |  |  |
| `title` | text | NOT NULL |  |  |
| `body` | text | NOT NULL |  |  |
| `entity_type` | text | NULL |  |  |
| `entity_id` | uuid | NULL |  |  |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `read_at` | timestamptz | NULL |  |  |

</details>

##### `user_notification_preferences`

Which notification events each user wants to receive in the app.

`user_notification_preferences`(**company_id**, **user_id**, **event_code**, in_app_enabled)

- **PK:** (company_id, user_id, event_code)
- **FK:** `(company_id) → companies(id)`; `(company_id, user_id) → users(company_id, id)`
- **Unique:** none (besides the PK)
- **CHECK constraints:** 0; **indexes:** 1; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Notification settings in the user profile.

<details><summary>Columns (4)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `company_id` | uuid | NOT NULL |  | PK,FK |
| `user_id` | uuid | NOT NULL |  | PK,FK |
| `event_code` | text | NOT NULL |  | PK |
| `in_app_enabled` | boolean | NOT NULL | true |  |

</details>

##### `business_notification_events`

De-duplicates business reminders such as "payment due in 7 days" so that each is sent once.

`business_notification_events`(**id**, company_id, event_code, subject_type, subject_id, idempotency_key, triggered_at)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`
- **Unique:** `(company_id, event_code, idempotency_key)`; `(company_id, id)`
- **CHECK constraints:** 0; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Due-date and lifecycle reminders.

<details><summary>Columns (7)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `event_code` | text | NOT NULL |  | UK |
| `subject_type` | text | NOT NULL |  |  |
| `subject_id` | uuid | NOT NULL |  |  |
| `idempotency_key` | text | NOT NULL |  | UK |
| `triggered_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `due_date_rules`

Per-company reminder rules (how many days before an event to remind).

`due_date_rules`(**id**, company_id, event_code, days_before, enabled)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`
- **Unique:** `(company_id, event_code)`; `(company_id, id)`
- **CHECK constraints:** 1; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Payment and delivery reminders.

<details><summary>Columns (5)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `event_code` | text | NOT NULL |  | UK |
| `days_before` | int | NOT NULL | 7 |  |
| `enabled` | boolean | NOT NULL | true |  |

</details>

#### E.6.12 Email and e-invoice integrations

##### `external_connections`

A consented connection to an external mailbox or to the e-invoice authority (ETA).

`external_connections`(**id**, company_id, provider, account_label, consented_by, credential_envelope_ref, scopes, readiness, last_error_category, connected_at, disconnected_at)

- **PK:** (id)
- **FK:** `(company_id, consented_by) → users(company_id, id)`; `(company_id) → companies(id)`
- **Unique:** `(company_id, id)`; `(company_id, provider, account_label)`
- **CHECK constraints:** 3; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** E-mail ingestion and ETA import configuration and readiness.

<details><summary>Columns (11)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `provider` | text | NOT NULL |  | UK |
| `account_label` | text | NOT NULL |  | UK |
| `consented_by` | uuid | NOT NULL |  | FK |
| `credential_envelope_ref` | text | NULL |  |  |
| `scopes` | text[] | NOT NULL | '{}'::text[] |  |
| `readiness` | text | NOT NULL | 'EXTERNAL_ACCESS_PENDING'::text |  |
| `last_error_category` | text | NULL |  |  |
| `connected_at` | timestamptz | NOT NULL | now() |  |
| `disconnected_at` | timestamptz | NULL |  |  |

</details>

##### `email_threads`

Mail threads imported from a connection.

`email_threads`(**id**, company_id, connection_id, provider_thread_id, subject, last_message_at, created_at)

- **PK:** (id)
- **FK:** `(company_id, connection_id) → external_connections(company_id, id)`; `(company_id) → companies(id)`
- **Unique:** `(company_id, connection_id, provider_thread_id)`; `(company_id, id)`
- **CHECK constraints:** 0; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** E-mail inbox view and thread grouping.

<details><summary>Columns (7)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `connection_id` | uuid | NOT NULL |  | FK,UK |
| `provider_thread_id` | text | NOT NULL |  | UK |
| `subject` | text | NULL |  |  |
| `last_message_at` | timestamptz | NULL |  |  |
| `created_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `email_messages`

Individual imported e-mail messages (metadata and a reference to stored body content).

`email_messages`(**id**, company_id, connection_id, thread_id, provider_message_id, rfc_message_id, rfc_in_reply_to, rfc_references, sender_address, recipient_addresses, subject, direction, classification, body_storage_ref, body_digest, received_at, imported_at, deleted_at)

- **PK:** (id)
- **FK:** `(company_id, connection_id) → external_connections(company_id, id)`; `(company_id) → companies(id)`; `(company_id, thread_id) → email_threads(company_id, id)`
- **Unique:** `(company_id, connection_id, provider_message_id)`; `(company_id, id)`
- **CHECK constraints:** 1; **indexes:** 4; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** E-mail ingestion, classification, provenance of imported documents.

<details><summary>Columns (18)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `connection_id` | uuid | NOT NULL |  | FK,UK |
| `thread_id` | uuid | NULL |  | FK |
| `provider_message_id` | text | NOT NULL |  | UK |
| `rfc_message_id` | text | NULL |  |  |
| `rfc_in_reply_to` | text | NULL |  |  |
| `rfc_references` | text[] | NULL |  |  |
| `sender_address` | text | NULL |  |  |
| `recipient_addresses` | text[] | NULL |  |  |
| `subject` | text | NULL |  |  |
| `direction` | text | NOT NULL | 'INBOUND'::text |  |
| `classification` | text | NULL |  |  |
| `body_storage_ref` | text | NULL |  |  |
| `body_digest` | text | NULL |  |  |
| `received_at` | timestamptz | NULL |  |  |
| `imported_at` | timestamptz | NOT NULL | now() |  |
| `deleted_at` | timestamptz | NULL |  |  |

</details>

##### `email_attachments`

Attachments of imported messages, identified by hash for idempotent import.

`email_attachments`(**id**, company_id, email_message_id, provider_attachment_id, source_sha256, mime_type, size_bytes, normalized_filename, content_storage_ref, processing_result, imported_at)

- **PK:** (id)
- **FK:** `(company_id, email_message_id) → email_messages(company_id, id)`; `(company_id) → companies(id)`
- **Unique:** `(company_id, email_message_id, provider_attachment_id)`; `(company_id, id)`
- **CHECK constraints:** 2; **indexes:** 3; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Turning e-mail attachments into documents.

<details><summary>Columns (11)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `email_message_id` | uuid | NOT NULL |  | FK,UK |
| `provider_attachment_id` | text | NOT NULL |  | UK |
| `source_sha256` | text | NOT NULL |  |  |
| `mime_type` | text | NULL |  |  |
| `size_bytes` | bigint | NULL |  |  |
| `normalized_filename` | text | NOT NULL |  |  |
| `content_storage_ref` | text | NULL |  |  |
| `processing_result` | text | NULL |  |  |
| `imported_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `sync_cursors`

Where synchronisation of a mailbox folder stopped, plus a lease so only one worker syncs it at a time.

`sync_cursors`(**id**, company_id, connection_id, mailbox, folder_key, cursor_value, watermark_at, history_start_at, lease_owner, lease_until, updated_at)

- **PK:** (id)
- **FK:** `(company_id, connection_id) → external_connections(company_id, id)`; `(company_id) → companies(id)`
- **Unique:** `(company_id, connection_id, mailbox, folder_key)`; `(company_id, id)`
- **CHECK constraints:** 0; **indexes:** 4; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Incremental, restartable mailbox synchronisation.

<details><summary>Columns (11)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `connection_id` | uuid | NOT NULL |  | FK,UK |
| `mailbox` | text | NOT NULL |  | UK |
| `folder_key` | text | NOT NULL | 'INBOX'::text | UK |
| `cursor_value` | text | NULL |  |  |
| `watermark_at` | timestamptz | NULL |  |  |
| `history_start_at` | timestamptz | NULL |  |  |
| `lease_owner` | text | NULL |  |  |
| `lease_until` | timestamptz | NULL |  |  |
| `updated_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `source_links`

Provenance: links a document to where it came from (e-mail message, attachment, ETA record or manual upload).

`source_links`(**id**, company_id, document_id, source_kind, source_id, source_version, evidence_ref, linked_by, linked_at)

- **PK:** (id)
- **FK:** `(company_id, document_id) → documents(company_id, id)`; `(company_id) → companies(id)`; `(company_id, linked_by) → users(company_id, id)`
- **Unique:** `(company_id, document_id, source_kind, source_id, source_version)`; `(company_id, id)`
- **CHECK constraints:** 2; **indexes:** 4; **triggers:** `trg_source_link_guard`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Canonical source timeline, audit of imported documents.

<details><summary>Columns (9)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `document_id` | uuid | NOT NULL |  | FK,UK |
| `source_kind` | text | NOT NULL |  | UK |
| `source_id` | uuid | NOT NULL |  | UK |
| `source_version` | int | NOT NULL | 1 | UK |
| `evidence_ref` | text | NULL |  |  |
| `linked_by` | uuid | NULL |  | FK |
| `linked_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `external_invoice_records`

Invoices reported by the national e-invoicing authority (ETA), identified by their official UUID.

`external_invoice_records`(**id**, company_id, authority, official_uuid, internal_id, issuer_tax_id, receiver_tax_id, reported_currency, reported_total, record_type, external_status, status_checked_at, source_payload_digest, source_link_id, canonical_document_id, imported_at)

- **PK:** (id)
- **FK:** `(company_id, canonical_document_id) → documents(company_id, id)`; `(company_id) → companies(id)`; `(company_id, source_link_id) → source_links(company_id, id)`
- **Unique:** `(company_id, authority, official_uuid)`; `(company_id, id)`
- **CHECK constraints:** 4; **indexes:** 4; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** ETA reconciliation, canonical document linking.

<details><summary>Columns (16)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `authority` | text | NOT NULL | 'ETA'::text | UK |
| `official_uuid` | text | NOT NULL |  | UK |
| `internal_id` | text | NULL |  |  |
| `issuer_tax_id` | text | NULL |  |  |
| `receiver_tax_id` | text | NULL |  |  |
| `reported_currency` | char(3) | NOT NULL |  |  |
| `reported_total` | numeric(14,2) | NULL |  |  |
| `record_type` | text | NOT NULL |  |  |
| `external_status` | text | NOT NULL |  |  |
| `status_checked_at` | timestamptz | NULL |  |  |
| `source_payload_digest` | text | NULL |  |  |
| `source_link_id` | uuid | NULL |  | FK |
| `canonical_document_id` | uuid | NULL |  | FK |
| `imported_at` | timestamptz | NOT NULL | now() |  |

</details>

##### `external_invoice_status_events`

Append-only history of status changes reported by the ETA for an official invoice.

`external_invoice_status_events`(**id**, company_id, external_invoice_record_id, provider_event_key, old_status, new_status, observed_at, source_payload_digest)

- **PK:** (id)
- **FK:** `(company_id, external_invoice_record_id) → external_invoice_records(company_id, id)`; `(company_id) → companies(id)`
- **Unique:** `(company_id, external_invoice_record_id, provider_event_key)`; `(company_id, id)`
- **CHECK constraints:** 0; **indexes:** 3; **triggers:** `trg_eta_status_history_guard`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** ETA status timeline.

<details><summary>Columns (8)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `external_invoice_record_id` | uuid | NOT NULL |  | FK,UK |
| `provider_event_key` | text | NOT NULL |  | UK |
| `old_status` | text | NULL |  |  |
| `new_status` | text | NOT NULL |  |  |
| `observed_at` | timestamptz | NOT NULL | now() |  |
| `source_payload_digest` | text | NULL |  |  |

</details>

#### E.6.13 Audit log

##### `audit_logs`

Tamper-evident record of every sensitive action (who, what, when, outcome), hash-chained per company.

`audit_logs`(**id**, company_id, actor_user_id, actor_role, action, entity_type, entity_id, outcome, ip_address, user_agent, request_id, details, created_at, prev_hash, row_hash)

- **PK:** (id)
- **FK:** `(company_id) → companies(id)`; `(company_id, actor_user_id) → users(company_id, id)`
- **Unique:** `(company_id, id)`
- **CHECK constraints:** 4; **indexes:** 6; **triggers:** `trg_audit_append`, `trg_audit_immutable`
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Audit log screen, audit export and verification (AAA accounting), security investigations.

<details><summary>Columns (15)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | bigint | NOT NULL | identity | PK |
| `company_id` | uuid | NULL |  | FK,UK |
| `actor_user_id` | uuid | NULL |  | FK |
| `actor_role` | text | NULL |  |  |
| `action` | text | NOT NULL |  |  |
| `entity_type` | text | NOT NULL |  |  |
| `entity_id` | uuid | NULL |  |  |
| `outcome` | text | NOT NULL |  |  |
| `ip_address` | inet | NULL |  |  |
| `user_agent` | text | NULL |  |  |
| `request_id` | text | NULL |  |  |
| `details` | jsonb | NOT NULL | '{}'::jsonb |  |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `prev_hash` | bytea | NOT NULL |  |  |
| `row_hash` | bytea | NOT NULL |  |  |

</details>

#### E.6.14 Background processing

##### `processing_jobs`

A durable queue of OCR/extraction jobs so uploads are processed in the background and survive restarts.

`processing_jobs`(**id**, company_id, document_id, kind, status, attempts, max_attempts, run_after, locked_by, locked_at, last_error, created_at, finished_at)

- **PK:** (id)
- **FK:** `(company_id, document_id) → documents(company_id, id)`; `(company_id) → companies(id)`
- **Unique:** `(company_id, id)`
- **CHECK constraints:** 6; **indexes:** 4; **triggers:** none
- **RLS:** enabled and forced, policy `docflow_tenant_scope`
- **Used by:** Durable background processing, retries with back-off, DEAD jobs after max attempts.

<details><summary>Columns (13)</summary>

| Column | Type | Null | Default | Key |
|---|---|---|---|---|
| `id` | uuid | NOT NULL | gen_random_uuid() | PK |
| `company_id` | uuid | NOT NULL |  | FK,UK |
| `document_id` | uuid | NOT NULL |  | FK |
| `kind` | text | NOT NULL |  |  |
| `status` | text | NOT NULL | 'QUEUED'::text |  |
| `attempts` | int | NOT NULL | 0 |  |
| `max_attempts` | int | NOT NULL | 3 |  |
| `run_after` | timestamptz | NOT NULL | now() |  |
| `locked_by` | text | NULL |  |  |
| `locked_at` | timestamptz | NULL |  |  |
| `last_error` | text | NULL |  |  |
| `created_at` | timestamptz | NOT NULL | now() |  |
| `finished_at` | timestamptz | NULL |  |  |

</details>

### E.7 Views

All views are created with `security_invoker=true`: they run with the caller's rights, so RLS filters them per company.

| View | Purpose |
|---|---|
| `v_ai_correction_feed` | Human corrections in the vocabulary of the anomaly detector (A8). |
| `v_anomaly_summary` | Open anomaly flags by code and severity. |
| `v_approval_turnaround` | Time from upload to final approval. |
| `v_business_exception_summary` | Open business exceptions by code and severity. |
| `v_canonical_source_timeline` | Where each document came from, in time order. |
| `v_current_approval_steps` | Approval steps that belong to the current document revision only. |
| `v_dashboard_counts` | Document counts per status and type for the dashboard. |
| `v_document_ai_fields` | Latest AI value of each field with its evidence boxes (review UI). |
| `v_extraction_quality` | Extraction quality per field and method (AI research metric). |
| `v_invoice_outstanding` | Invoice gross minus credits minus verified payments. |
| `v_invoice_payment_status` | Payment lifecycle status of each invoice. |
| `v_item_price_history` | Unit price of each item over time (price-change insight). |
| `v_monthly_spend` | Approved invoice spend per month and currency (analytics, forecasting input, copilot). |
| `v_order_workspace` | One row per order with all balances for the order workspace. |
| `v_po_balance` | The same balance aggregated per PO version, with invoicing progress. |
| `v_po_lifecycle_status` | The four independent lifecycle statuses of each PO. |
| `v_po_line_balance` | Ordered, invoiced and remaining gross per effective PO version line (from the ledger). |
| `v_supplier_summary` | Invoice count and spend per supplier. |

### E.8 Schema v2 objects by migration (former data dictionary)

| Tables | Purpose | Identity/tenant model |
|---|---|---|
| company_settings | Settings, thresholds, separation of duties and 2FA policy | company_id PK/FK |
| user_recovery_codes, user_sessions | Hash-only security and session families | company_id+user_id FK |
| login_attempts | Pre-tenant login rate history, 30-day purge | global BIGINT id |
| audit_logs | Append-only per-company SHA-256 audit | company_id nullable for platform events |
| approval_steps | One reviewer action per revision | company_id+document_id FK |
| processing_jobs | Durable, claimable OCR tasks | company_id+document_id FK |
| suppliers | Normalised tenant supplier identities | company_id+normalized_key UNIQUE |
| extraction_evidence, field_corrections | AI rationale / human corrections | company_id+document_id FK |
| anomaly_flags, po_match_suggestions | Risk flags / review candidates | company_id+document FK |
| notifications, user_notification_preferences | Personal notification state | company_id+user_id FK |
| document_comments | Time-stamped review comments | company_id+document FK |
| external_connections, sync_cursors | Consent-based provider state and replay cursors | tenant + provider identity |
| email_threads, email_messages, email_attachments | Idempotent mail-import metadata | composite tenant FKs |
| source_links | One canonical document, many sources | tenant+document+source version |
| projects, counterparties | Internal project; supplier/customer tax reference | tenant scope |
| po_versions, po_version_lines | Immutable PO revision snapshot | tenant, PO, version, line |
| external_invoice_records, external_invoice_status_events | Read-only ETA registry and status history | tenant+authority+UUID |
| matching_candidates, matching_decisions | Explainable suggestion + human choice | tenant+invoice+version |
| credit_notes, credit_note_lines | Canonical credit document and amounts | tenant+document |
| invoice_po_line_allocations | Posted many-to-many invoice/credit-to-PO lines | tenant, exact decimal, reviewer |
| reconciliation_events | Immutable, idempotent financial postings | tenant+source+kind+version |
| fulfilment_events, payment_events | Verified execution and real payment | tenant+line/invoice |
| po_status_events | Four independent lifecycle transitions | tenant+PO |
| document_requirements, due_date_rules | Completeness and alert policy | tenant |
| exception_cases, business_notification_events | Review queue and idempotent alerts | tenant+entity |

**Migration 138: final audit corrections and AI persistence**

| Object | Purpose | Key rules |
|---|---|---|
| `extraction_runs` | One row per AI extraction of a document: contract version (1/2), outcome, language, text source, OCR engine, OCR languages and **missing** OCR languages, profile, model versions, review flags and reasons, warnings, field sources, the complete payload (minus `ocr_text`) and its SHA-256, and the count of evidence boxes that could not be drawn | `run_no` increases per document; append-only (the app role has no UPDATE/DELETE; a trigger blocks UPDATE for everyone) |
| `extraction_field_results` | Per field: value, calibrated `confidence`, `raw_confidence`, `method` (PDF_TEXT_*/OCR_*/LLM/MISSING), reasons, evidence count | A missing value has no confidence and no evidence; a value without evidence carries `NO_EVIDENCE` |
| `extraction_evidence.run_id`, `.line_no` | Links each box to its run and line | Boxes are normalised and checked (`0 ≤ x0 < x1 ≤ 1`) |
| `field_corrections.run_id`, `ai_method`, `ai_had_evidence`, `document_revision` | AI value vs human value with the AI context (input of anomaly A8) | Append-only |
| `ai_classifications` | Mail, thread, attachment or document classification: label, predicted label, confidence, probabilities, decision, flags, evidence, model version, human review | `REVIEW_REQUIRED` ⇒ label `UNKNOWN`; AI columns immutable; only the review may be added |
| `matching_candidates.raw_score`, `reasons`, `anchors`, `proposed_line_links`, `candidate_rank`, `ai_recommendation` | Full `MatchingCandidate` contract | Immutable; never creates a decision, allocation or ledger row |
| `invoices.due_date` | Payment due date (OVERDUE) | `due_date ≥ invoice_date` |
| `documents.doc_type = 'UNKNOWN'` | Unclassified documents | Never reaches the ledger |

| Function (SECURITY INVOKER unless noted) | Behaviour |
|---|---|
| `ai_store_extraction(document, payload, actor)` | Stores a nested or flat v2 result, or a v1 result, without loss. Rejects a `document_type` that differs from the document. Fills `documents.language`, and fills `invoices.po_reference` unless a human has corrected it |
| `ai_record_correction(document, field, human_value, actor)` | Records a change against the latest AI run. Returns NULL when there is no AI run, or when the value is unchanged (`1500` = `1500.00`) |
| `ai_store_classification`, `ai_store_anomalies`, `ai_store_duplicates`, `ai_store_match_candidates` | Persist the `ai.intelligence` outputs idempotently (tested; not yet called by the backend, see K) |
| `docflow_doc_type_for_label(label)` | Maps classifier labels to `doc_type` (`PURCHASE_ORDER` → `PO`; unknown → `UNKNOWN`) |
| `jobs_claim_next` / `jobs_requeue_stuck` (SECURITY DEFINER) | Work across tenants when no tenant context is set (worker); stay tenant-scoped when it is set |
| `jobs_complete`, `jobs_fail` | Success; retry with back-off `2^attempts` minutes, then `DEAD` |
| `connection_purge_content(connection, actor, reason)` | Redacts mailbox content and cursors after a disconnect. Keeps identities and hashes. Audited |

Guards added or replaced by 138: the sum of POSTED allocations never exceeds the source line amount (the line is
row-locked); at most one INVOICE/CREDIT posting and one REVERSAL per allocation, a REVERSAL exactly negates the posting,
a CORRECTION keeps the running total within the authorised amount; payments only on APPROVED invoices and never above
gross − credits; a RESOLVED or DISMISSED anomaly needs a note; any business edit raises `documents.revision` once per
transaction. Views added: `v_document_ai_fields`, `v_ai_correction_feed`, `v_current_approval_steps`,
`v_invoice_payment_status` (UNPAID / PARTIALLY_PAID / PAID / OVERDUE), `v_po_lifecycle_status` (execution, invoicing,
payment and document status, independently) and `v_extraction_quality` (rebuilt on field results).

**Migration 139: backend authentication and workflow contract** (`backend/app/db/session.py` lists `139` in `REQUIRED_MIGRATIONS`)

| Object | Purpose | Key rules |
|---|---|---|
| `users.mfa_setup_expires_at` | Deadline of a pending, not yet confirmed TOTP setup | NULL when no setup is pending |
| `users.mfa_last_step` | Last accepted TOTP time step (replay protection) | `BIGINT NOT NULL DEFAULT -1`, `≥ -1` |
| `auth_mfa_challenges` | Login and enrollment MFA challenges: SHA-256 token hash, purpose, encrypted pending secret (enrollment only), role and password timestamp at issue, expiry, attempt counter, consumption time | Tenant RLS; composite FK to `users(company_id, id)`; `purpose IN ('LOGIN','ENROLL')`; only `ENROLL` may hold a secret; hash is 64 hex characters; the app role cannot DELETE |
| `documents.analysis_status` | Automatic analysis gate for approval | `NOT_RUN` (default) / `READY` / `FAILED`; approval requires `READY` |
| `approval_steps.policy_digest` | SHA-256 of the approval policy in force when the step was recorded | NULL (pre-139 steps, treated as stale) or 64 hex characters |
| role `docflow_worker` | NOLOGIN role used by background workers only to discover tenants | No table privileges; worker logins need `GRANT docflow_worker TO <login>` |
| `auth_ip_attempts_recent(ip, since)` (SECURITY DEFINER) | Authentication attempts from an address since a time (pre-tenant; limit 20 per minute) | EXECUTE: `docflow_app` |
| `docflow_worker_companies()` (SECURITY DEFINER) | Company ids for worker cycles | EXECUTE: `docflow_worker` |

**Migration 140: financial lifecycle links**

| Object | Purpose | Key rules |
|---|---|---|
| `invoice_due_dates` | Due date verified by a user against an evidence document | One row per invoice (`UNIQUE (company_id, invoice_id)`, upserted); composite FKs to invoice, evidence document and verifying user; tenant RLS; the app role cannot DELETE |
| `order_document_links` | Explicit link of a supporting document to a purchase order | `UNIQUE (company_id, purchase_order_id, document_id)` (idempotent insert); composite FKs; tenant RLS; insert-only for the app role |

### E.9 Legacy ERD source (superseded)

The hand-written relationship list that used to be `docs/erd-source-v2.mmd`, kept verbatim for reference. It names
relationships with verbs but has no attributes and omits several tables and FKs; the generated diagrams in E.3 and
E.4 supersede it. The rendered picture `docs/database/erd-v2.png` was produced from this source.

```mermaid
erDiagram
  companies ||--o{ users : employs
  companies ||--|| company_settings : configures
  companies ||--o{ documents : owns
  users ||--o{ user_sessions : signs_in
  users ||--o{ user_recovery_codes : recovers
  documents ||--o{ approval_steps : reviewed_with
  documents ||--o{ processing_jobs : processed_as
  documents ||--o{ audit_logs : audited_as
  documents ||--o{ extraction_evidence : explains
  documents ||--o{ field_corrections : corrected_by
  documents ||--o{ anomaly_flags : risk_scored
  documents ||--o{ document_comments : discussed
  suppliers ||--o{ invoices : bills
  suppliers ||--o{ purchase_orders : supplies
  companies ||--o{ external_connections : consents
  external_connections ||--o{ sync_cursors : syncs
  external_connections ||--o{ email_threads : imports
  email_threads ||--o{ email_messages : groups
  email_messages ||--o{ email_attachments : includes
  documents ||--o{ source_links : sourced_from
  external_invoice_records ||--o{ external_invoice_status_events : updates
  purchase_orders ||--o{ po_versions : revised_into
  po_versions ||--o{ po_version_lines : snapshot
  invoices ||--o{ invoice_items : contains
  invoices ||--o{ matching_decisions : decides
  matching_candidates ||--o{ matching_decisions : reviewed
  credit_notes ||--o{ credit_note_lines : contains
  po_version_lines ||--o{ invoice_po_line_allocations : billed_against
  invoice_po_line_allocations ||--o{ reconciliation_events : posts
  invoices ||--o{ payment_events : paid_with
  po_version_lines ||--o{ fulfilment_events : delivered_against
  purchase_orders ||--o{ po_status_events : lifecycle
  companies ||--o{ exception_cases : flags
  companies ||--o{ business_notification_events : notifies
  documents ||--o{ extraction_runs : extracted_by
  extraction_runs ||--o{ extraction_field_results : field_values
  extraction_runs ||--o{ extraction_evidence : boxes
  extraction_runs ||--o{ field_corrections : corrected_from
  invoices ||--o{ matching_candidates : ai_candidates
  po_versions ||--o{ matching_candidates : proposed
  email_messages ||--o{ ai_classifications : classified
  documents ||--o{ ai_classifications : classified
  documents ||--o{ duplicate_flags : duplicate_of
  credit_note_lines ||--o{ invoice_po_line_allocations : credited_against
```

---

## F. Constraints, security and RLS

### F.1 Row-Level Security design (migration 110)

Every tenant table created from migration 120 on calls `docflow_secure_tenant_table('public.TABLE'::regclass)` in its
`migrate:up`. The helper enables **and forces** RLS, creates the policy `docflow_tenant_scope` for `docflow_app` and
`docflow_readonly`, and grants minimal DML. `companies` is scoped by `id`; every other tenant table by `company_id`:

```sql
USING      (company_id = NULLIF(current_setting('app.company_id', true), '')::uuid)
WITH CHECK (company_id = NULLIF(current_setting('app.company_id', true), '')::uuid)
```

- **Fail closed.** With no tenant setting, SELECT returns zero rows and INSERT/UPDATE are rejected.
- **The client never chooses the tenant.** The backend takes the company from the authenticated principal.
- **Two independent layers.** Even if a query forgets a `WHERE company_id = ...`, RLS filters it; even if RLS were
  bypassed by a privileged role, the composite FKs `(company_id, parent_id) → parent(company_id, id)` still prevent a
  row from linking to another company's data.
- `login_attempts` (pre-tenant, global) and `schema_migrations` have no RLS. The application role has no direct grants on
  `login_attempts`; it is reached only through SECURITY DEFINER functions.

Observed behaviour on the disposable database:

| Probe | Observed result (2026-12-14, disposable database) |
|---|---|
| Read own company rows as `docflow_app` | [(1,)] rows |
| Read another company's rows | [(0,)] rows |
| Read without `app.company_id` | [(0,)] rows |
| Insert a row for another company | rejected, SQLSTATE 42501: new row violates row-level security policy for table "projects" |
| Update another company's row | 0 rows updated |
| Child row pointing to another company's parent | rejected, SQLSTATE 23503: Parent document 64508679-d951-482c-9df1-6e4e3d4ea14e does not exist in company fb35a673-497a-462b-aec5-60e312a |
| Second invoice for the same document | rejected, SQLSTATE 23505: duplicate key value violates unique constraint "invoices_document_id_key" |
| Currency `egp` | rejected, SQLSTATE 23514: new row for relation "invoices" violates check constraint "ck_invoices_currency" |

### F.2 Roles

| Role | Login | Purpose and privileges |
|---|---|---|
| `docflow_app` | NOLOGIN, NOBYPASSRLS | Group role for the backend. DML through RLS. INSERT/SELECT only on append-only tables (audit, ledger, payments, extraction history, lifecycle events, order links); `auth_mfa_challenges` and `invoice_due_dates` also allow UPDATE. M5 creates the LOGIN member. |
| `docflow_readonly` | NOLOGIN | SELECT only, RLS-restricted (reporting). |
| `docflow_worker` | NOLOGIN | No table privileges; may only call `docflow_worker_companies()` to discover tenants. |
| `docflow_owner` | NOLOGIN, BYPASSRLS | Owns the SECURITY DEFINER functions needed before a tenant exists (login, registration, throttling, job claiming, audit append). **Never grant it to the backend login.** |

### F.3 Privileged entry points

The 12 SECURITY DEFINER functions, each with `search_path=pg_catalog,public` and fixed output columns:

| Function | Owner | Purpose |
|---|---|---|
| `auth_find_user_by_email` | docflow_owner | Login lookup before any tenant is known; returns minimal columns. |
| `auth_ip_attempts_recent` | docflow_owner | Per-IP throttling count (migration 139). |
| `auth_register_company` | docflow_owner | Creates company, settings (by trigger) and the OWNER in one transaction; the only cross-tenant sign-up path. |
| `docflow_audit_append` | docflow_owner | Audit trigger function: per-company lock, final id, hash chain (migration 137). |
| `docflow_secure_tenant_table` | postgres | Migration-only helper that secures new tables; EXECUTE revoked from application roles; owned by the migration account. |
| `docflow_worker_companies` | docflow_owner | Tenant discovery for workers (migration 139). |
| `jobs_claim_next` | docflow_owner | Claims the next job with `FOR UPDATE SKIP LOCKED`; cross-tenant only when no tenant is set. |
| `jobs_requeue_stuck` | docflow_owner | Returns jobs whose lease expired to the queue. |
| `login_attempts_recent` | docflow_owner | Per-e-mail throttling count from the global `login_attempts` table. |
| `login_attempts_record` | docflow_owner | Records an attempt without granting table access. |
| `monitoring_auth_stats` | docflow_owner | Failed sign-ins in the last 5 minutes and currently locked accounts, as two counts; EXECUTE only for `docflow_monitor` (migration 141). |
| `monitoring_queue_stats` | docflow_owner | Processing-job count and oldest age per status, counts only; EXECUTE only for `docflow_monitor` (migration 141). |

No application-supplied dynamic SQL identifiers are accepted. Review permissions on `public` and ownership of extension
objects in each deployment.

### F.4 Integrity rules enforced by PostgreSQL

| Rule | Mechanism | Example of a rejected change |
|---|---|---|
| One invoice per document; one PO per document | `UNIQUE (document_id)` | second `invoices` row for the same document (23505) |
| Currency is three upper-case letters | `ck_invoices_currency`, `ck_companies_currency`... | `egp` (23514) |
| Due date not before invoice date | `ck_invoices_due_date` | due 2026-01-01 for an invoice dated 2026-02-01 |
| Uploaded file is consistent | `ck_documents_file_bytes_match`, `ck_documents_mime`, SHA-256 format | size column different from the stored bytes |
| A rejection has a reason | `ck_document_rejection` | REJECTED without `rejection_reason` |
| Exactly one active OWNER per company; MANAGER needs a limit | `ux_users_one_active_owner`, `ck_users_manager_limit` | second active OWNER |
| E-mail unique across the platform, ignoring case and surrounding spaces | `uq_users_email_ci` on `lower(btrim(email))` | `Sara@x.com` next to `sara@x.com` |
| Document type frozen once structured data exists | trigger (migration 050) | "Cannot change doc_type of linked document" |
| PO versions and their lines are immutable | triggers (128) | "PO version lines are immutable" |
| Human decision must match the invoice and the current PO version | trigger (136) | decision for a superseded version |
| Allocation money identity and one source | `ck_allocation_money`, `ck_allocation_one_source` | an allocation with both an invoice line and a credit line |
| Payments only on approved invoices, never above gross − credits | trigger (138) | "Payments can only be recorded against an approved invoice with a total" |
| Audit, ledger, payments, extraction history are append-only | triggers + grants | UPDATE/DELETE on `audit_logs` ("audit_logs is append-only") |
| No cross-tenant links | composite FKs, plus guard triggers (050) with a readable message | "Parent document ... does not exist in company ..." (23503) |

**Enforced by the application, not the database:** password strength and Argon2 hashing, JWT and session handling,
permission checks per role, the approval policy calculation (thresholds, separation of duties; the database stores the
`policy_digest` and enforces one decision per user and revision), file-type sniffing before insert, the AI pipeline,
and the reading of `company_settings.default_currency` for the policy.

### F.5 Tamper-evident audit log (migrations 105 and 137)

`audit_logs` has a BIGINT identity, `prev_hash` and `row_hash`. Each new event takes the previous hash of the **same
company** (or a 32-byte zero genesis hash) and stores `row_hash = SHA256(prev_hash || canonical text)`, where the
canonical text is a JSONB array of explicit values, epoch timestamps and JSONB-normalised details. Passwords and raw
tokens must never be placed in `details`. UPDATE and DELETE always raise; `docflow_app` has INSERT/SELECT only, under
RLS. Platform-level events have `company_id` NULL and are intentionally invisible to tenant logins.

`verify_audit_chain(company_id)` returns `(valid, first_broken_id, checked)`. It detects modifications even by a
superuser who temporarily disables the audit triggers (observed in this audit: `(true, null, 3)` before tampering,
`(false, 20, 1)` after). It is not a guarantee against an administrator who rewrites the **entire** chain, so M5 should
periodically anchor chain hashes in an independent immutable store. Minimum retention is **one year**; there is no
automatic purge. Legal retention and backups are configured with M5.

**Concurrent inserts (migration 137).** An identity value is normally assigned before the `BEFORE INSERT` trigger, so a
per-company advisory lock alone does not guarantee that id order matches chain order under concurrency. Migration 137
replaces the trigger so the definitive id is allocated **after** the lock is taken. It is a narrow SECURITY DEFINER
trigger owned by `docflow_owner`, so the application role needs no sequence access. Gaps in ids are expected; existing
records are not rewritten. The acceptance review inserts 80 audit records from two concurrent `docflow_app` sessions and
verifies the chain. A broken chain must be investigated, never silently rebuilt or erased.

### F.6 Matching and the reconciliation ledger (migrations 132 to 136)

**No automatic posting.** An AI candidate has no monetary effect. A POSTED allocation needs a human CONFIRM/MANUAL
decision by an authorised user, the same tenant and currency, and the currently effective PO version. Ledger insertion
checks approval, line source type, currency and signed amounts again and locks the PO version row.
`source_event_id + action + PO version` is unique per tenant, so retries cannot double count. Posted allocations and
ledger rows are not editable; corrections are compensating events, never deletions.

Formulas per effective PO version:

- ordered gross = `SUM(quantity * unit_price - discounts + taxes)`
- invoiced gross = `SUM(reconciliation_events.signed_gross)`
- remaining gross = `ordered_gross - invoiced_gross` (a negative value stays visible)
- progress = `CASE WHEN ordered_gross = 0 THEN 0 ELSE invoiced_gross / ordered_gross END`
- verified invoice outstanding = `invoice_total - accepted_credits - verified_payments`

`v_po_line_balance`, `v_po_balance`, `v_invoice_outstanding` and `v_order_workspace` are `security_invoker`.
`v_invoice_outstanding` keeps invoiced, credited, paid and outstanding separately and never assumes a payment because an
e-mail claims one.

**UGRF reference case:** a 500,000 EGP effective PO with two accepted invoices of 150,000 + 200,000 EGP gives 350,000
invoiced, 150,000 remaining, 70.00% progress. A following approved 50,000 EGP credit gives 300,000 net invoiced and
200,000 remaining. A verified payment changes the invoice outstanding amount but **not** the PO invoicing progress.
(`test_finance_ledger_v2.py` and the demo fixture D11 check these numbers.)

Migration 136 rejects deactivating a PO version that still has a ledger balance: compensating entries are required
before switching the effective version.

---

## G. Migration guide

### G.1 Rules for new migrations

1. Never edit or renumber an applied migration (in particular 100, 101 and 102 must keep their ids). Add a new file with
   the next free number in the right range.
2. Every file needs `-- migrate:up` and `-- migrate:down`; the down section must undo exactly the up section.
3. Prefer additive, expand-then-contract changes: add a nullable column or a new table, backfill, switch the code, and
   only then tighten constraints or remove old objects in a later migration.
4. New tenant tables: `company_id uuid NOT NULL REFERENCES companies(id)`, `UNIQUE (company_id, id)` if the table can be a
   parent, composite FKs to tenant parents, and `SELECT docflow_secure_tenant_table('public.<table>'::regclass);`.
5. New views: `WITH (security_invoker = true)`.
6. New SECURITY DEFINER functions: owner `docflow_owner`, `SET search_path = pg_catalog, public`, fixed output columns,
   EXECUTE granted explicitly.
7. Run the static check and the full test suite (section H) before sharing the change.

### G.2 Applying migrations

| Environment | Command |
|---|---|
| Docker (PostgreSQL 16) | `make db-start` then `make db-up` (application DB) or `make db-test-up` (disposable `docflow_migration_test`) |
| Compose service | `migrate` runs `dbmate --wait --migrations-dir /db/migrations --no-dump-schema up` |
| Local dbmate | `dbmate --url "$DATABASE_URL" --migrations-dir database/migrations --no-dump-schema up` |

Migration 110 creates **cluster-global roles**. It needs a privileged migration account (CREATEROLE, role management,
object ownership); a restricted application login cannot run it. M5 provisions the LOGIN roles and their secrets outside
the migrations.

### G.3 Installing on Windows without Docker

1. Back up your current `database` folder before replacing or updating it.
2. Make sure `database/migrations` sits directly under the repository root (not a nested `database/database/`).
3. Read [K. Future work and open items](#k-future-work-and-open-items) and coordinate with M3, M5 and M6.
4. Keep the PostgreSQL connection string in your PowerShell session only; never paste URLs or passwords into chat,
   tickets or committed files.
5. Run `powershell -ExecutionPolicy Bypass -File database/scripts/run_db02_windows.ps1` from the repository root. It
   creates and drops a **new, randomly named** `_test` database and never drops an existing one such as `docflow_ai_test`.
6. Review the result and the open items before sharing the change. A PostgreSQL 18 run on Windows is useful but does not
   replace the PostgreSQL 16 CI run.

### G.4 History of the bundle

The schema was built from the `database.zip` baseline of 2026-12-09: the original 20 migrations `001` to `102` were kept
unchanged, 25 new migrations were added from `103` to `138` (unused numbers left vacant on purpose), and `139` and `140`
were added in the full-stack integration audit of 2026-12-12 to create objects the backend already required.
`141_monitoring_queue_stats.sql` (2026-12-15, OPS-02-D) is additive: it creates the NOLOGIN role `docflow_monitor` and
the two aggregate monitoring functions above for postgres-exporter (`docs/devops/monitoring.md`); its down block drops
them again. Verified up → down → up on a disposable PostgreSQL 18 database; tests in
`database/tests/test_monitoring_queue_stats.py`.
Migration-by-migration contents are in [D.1](#d1-migrations-migrations).

### G.5 Rollback

- `dbmate down` removes only the latest applied migration. `make db-rollback` is deliberately disabled for the
  application database; use `make db-test-rollback` on a disposable database.
- `verify_db02_bundle.py` rolls down all 47 migrations **only inside a new, randomly named test database**, re-applies
  them and runs the tests twice.
- Production rollback is **not** lossless once new document types, ledger events or e-mail/ETA records exist. Migration
  128 refuses to downgrade while v2-only document types or MIME types are present, rather than deleting records (the
  acceptance review reports this as an expected WARN, not a FAIL). Finance corrections use compensating ledger entries,
  never UPDATE/DELETE or a downgrade.
- `110 down` intentionally does not drop the cluster-wide roles. Record a DBA-approved rollback decision and take a
  separate backup before any deployment.

---

## H. Tested setup and testing

### H.1 Disposable test database

Tests and scripts refuse to run unless the database name ends in `_test` (or `_demo` for the demo). Use a database
created only for testing:

```powershell
# a dedicated development cluster or the Docker db service
createdb -h 127.0.0.1 -U <admin user> docflow_phase1_test
dbmate --url "postgresql://<admin user>@127.0.0.1:5432/docflow_phase1_test?sslmode=disable" --migrations-dir database/migrations --no-dump-schema up
```

### H.2 Running the checks

```powershell
# from the repository root, using the project virtual environment
.venv\Scripts\python.exe database/scripts/static_bundle_checks.py          # offline, no PostgreSQL needed
$env:DOCFLOW_TEST_DATABASE_URL = "postgresql://<user>@127.0.0.1:5432/docflow_phase1_test"
.venv\Scripts\python.exe -m pytest database/tests -q
.venv\Scripts\python.exe database/scripts/db02_acceptance_review.py         # needs dbmate; dev-only cluster
```

`test_ai_db_integration.py` also needs the AI requirements (`ai/requirements.txt`, Tesseract); without them those tests
are skipped. No test calls a network service.

### H.3 Results of the 2026-12-14 audit

| Check | How | Result |
|---|---|---|
| Server | fresh local cluster on 127.0.0.1, database `docflow_phase1_test` | PostgreSQL 18.6 |
| Migrations up | all 47 files, each up section in its own transaction, versions recorded in `schema_migrations` (dbmate is not installed on the audit machine; an equivalent runner applying the same sections was used) | PASS, 57 tables |
| Full rollback | every down section in reverse order | PASS, empty schema |
| Re-apply | all 47 again | PASS |
| `pytest database/tests` | against the migrated database (run before and again after the documentation cleanup, each on a freshly migrated database) | **140 passed** |
| `static_bundle_checks.py` | offline | STATIC PASS |
| Catalog verification | counts, RLS, views, grants (sections A and F) | PASS |
| Behaviour probes | RLS, composite FKs, CHECK/UNIQUE, triggers, audit tamper detection (section F) | PASS |
| `db02_acceptance_review.py` | needs dbmate | **PENDING** on this machine; the integration report of 2026-12-12 records a full PASS |
| PostgreSQL 16 | CI | **PENDING** |

Earlier evidence (2026-12-11/12, not re-run here): the acceptance review passed every check, including forced RLS on
all tenant tables, invoker views, app-role isolation, a 1,000-row audit chain with tamper detection, 80 concurrent
audit writers, two concurrent job claims, the demo SQL (400 invoices, 120 POs, D11 = 200,000 remaining) and the 10k
EXPLAIN targets. The backend (1,238 tests), frontend (441) and QA integration/security suites (71) were reported passing
against the migrated schema in `docs/M1_M2_M3_M4_FINAL_INTEGRATION_FIX_REPORT.md`.

### H.4 What the acceptance review checks

`db02_acceptance_review.py` (wrapper `run_db02_acceptance.ps1`) is a one-run local review, not a production readiness
certificate. It accepts only a local `_test` connection, creates a random temporary database and drops it at the end:

- migration syntax and the demo generator; all migrations on an empty database, then `database/tests`;
- every tenant table: RLS ENABLE/FORCE, policies, views and grants;
- real `docflow_app` sessions: no rows without tenant context, no INSERT for another company;
- 1,000 audit events, then a tampered row in the temporary database must be detected;
- concurrent audit inserts from two writers; one job claimed by two workers without duplication;
- the generated demo SQL (400 invoices, 120 POs) with the D11/D12 balances and the credit note;
- 10,000 synthetic documents with `EXPLAIN (ANALYZE, BUFFERS)` under `docflow_app` against the 100/200 ms targets;
- rollback of all migrations, re-apply and the tests again.

A Markdown and a JSON report are written to `%TEMP%\DocFlow_DB02_Reviews`. **FAIL** means a defect to fix; **WARN**
means an acceptance or integration condition not met (for example the PostgreSQL 16 version or the intentional
downgrade block of migration 128). A WARN is not a pass.

### H.5 Measured performance

Targets: list and filter queries ≤ 100 ms; dashboard and analytics views ≤ 200 ms, measured as `docflow_app` with a
tenant context so RLS is part of the plan. Environment: PostgreSQL 18.6 on Windows 11, local disposable cluster,
migrations `001` to `138` (before 139/140, which add only small indexed tables), `build_perf.sql` (10 companies × 1,000
documents) plus the demo: 10,521 documents, `ANALYZE` first, measured 2026-12-11 with `EXPLAIN (ANALYZE)`.

| Query (as `docflow_app`) | Measured | Target |
|---|---:|---:|
| `v_dashboard_counts LIMIT 10` | 3.84 ms | 200 ms |
| `documents` pending review, not archived, newest 50 | 0.04 ms | 100 ms |
| `v_monthly_spend` newest 20 months | 0.11 ms | 200 ms |
| `v_supplier_summary` top 20 by 12-month spend | 0.07 ms | 200 ms |
| `v_po_balance LIMIT 20` | 0.10 ms | 200 ms |
| `v_order_workspace LIMIT 20` | 0.11 ms | 200 ms |
| unread `notifications`, newest 100 | 0.03 ms | 100 ms |
| `audit_logs` last 7 days, newest 100 | 0.03 ms | 100 ms |

| Query (as `docflow_app`) | 10k perf tenant | Demo tenant | Target |
|---|---:|---:|---:|
| `v_po_lifecycle_status LIMIT 50` | 0.74 ms | 4.14 ms | 200 ms |
| `v_invoice_payment_status` overdue, 50 | 0.15 ms | 1.42 ms | 200 ms |
| `v_document_ai_fields` one document | n/a (no runs) | 0.15 ms | 100 ms |
| `v_extraction_quality` | 0.06 ms | 0.12 ms | 200 ms |
| `v_ai_correction_feed LIMIT 50` | 0.02 ms | 0.04 ms | 100 ms |
| `v_current_approval_steps LIMIT 50` | 0.02 ms | 0.03 ms | 100 ms |

`ai_store_extraction()` with the real AI result `docs/ai/samples/v2/en_pdf.json` (9 fields with evidence and line
evidence), 50 calls as `docflow_app`: median 4.46 ms, p95 6.30 ms, max 13.80 ms. A full demo reset (drop, migrations,
2,118 demo statements, verification) took 3.8 s against a limit of 120 s. The data set is small (largest tenant 1,000
documents); re-measure on PostgreSQL 16 and a larger tenant before production sizing.

### H.6 Demo data and demo accounts (synthetic, never production)

```powershell
python database/seeds/demo/build_demo.py --seed 2026                                   # regenerate the SQL
make demo-reset DEMO_DATABASE_URL=postgresql://<user>@localhost:5432/docflow_demo     # drop, migrate, load, verify
```

`demo-reset` (`scripts/demo_reset.py`) refuses any database whose name does not end in `_demo` or `_test`. The demo
contains 2 companies (company 0 = **Nile Valley Trading**, company 1 = **Delta Office Supplies**), 4 roles each, Arabic
and English suppliers, 400 invoices, 120 POs, 18 months with Q4 seasonality, anomaly scenarios A1 to A8, a duplicate
pair, unmatched invoices, comments, a partial payment, an AI extraction run and a human correction, and the D9 to D12
fixtures (e-mail and ETA provenance, competing POs, a 500k PO with partial invoices and a credit).

Accounts: `demo-{company}-{role}@example.invalid`, company index 0 or 1, role index 0 = OWNER, 1 = ADMIN, 2 = MANAGER,
3 = EMPLOYEE (for example `demo-0-0@example.invalid` is the owner of Nile Valley Trading). All eight accounts share the
**demo-only** password `DocFlowDemo!2026` (its Argon2id hash is in the generator). Never reuse these accounts, ids,
e-mails, password or data in production, and reset or delete the demo database afterwards. All documents are fictitious;
mock Gmail and ETA sources are marked **MOCK** and must never be presented as connected to a live provider.

Load tests: `seeds/perf/build_perf.sql` (10 × 1,000 documents) on a disposable performance database.

---

## I. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Tests are skipped with "Set DOCFLOW_TEST_DATABASE_URL" | variable not set in this shell | set it to a migrated `_test` database |
| `Safety: ... must end with _test` | the URL points to a non-test database | create a dedicated `..._test` database |
| `relation "schema_migrations" does not exist` in tests | database not migrated | apply all migrations first |
| Query returns 0 rows as `docflow_app` | `app.company_id` not set in this transaction | call `set_config('app.company_id', id, true)` after `BEGIN` |
| `new row violates row-level security policy` (42501) | inserting for a company other than the tenant setting | use the authenticated company id |
| `... does not exist in company ...` (23503) | composite FK: parent belongs to another company | link only rows of the same company |
| `permission denied to create role` in migration 110 | migration account lacks CREATEROLE | run migrations with the privileged migration account |
| `role "docflow_app" already exists` notices | roles are cluster-wide and survive `110 down` | expected; migration 110 reuses them |
| Downgrade below 128 fails | v2-only document types present | intended; export or migrate the data first |
| `audit_logs is append-only` | UPDATE/DELETE on audit rows | write a new event instead |
| `PO version lines are immutable` / ledger rows immutable | history tables | create a new PO version or a compensating event |
| Backend refuses to start: missing migration | `REQUIRED_MIGRATIONS` includes 139/140 | apply all migrations |
| Worker finds no tenants | worker login is not a member of `docflow_worker` | `GRANT docflow_worker TO <worker login>` |
| AI integration tests skipped | AI dependencies or Tesseract missing | install `ai/requirements.txt` and Tesseract |

---

## J. Phase 1 checklist

| Requirement | Evidence | Status | Notes |
|---|---|---|---|
| Final ERD | high-level ERD (E.3), domain map, 18 detailed ERDs (E.4), relationship summary (E.5); generated from the migrated schema | PASS | every table and FK represented; cross-check 0 mismatches |
| Database mapping | relational mapping of all 56 tables with every column, PK, FK, unique key and protection (E.6), views (E.7) | PASS | from the catalog after migration 140 |
| ERD/mapping consistency | automated comparison of the diagrams with the catalog (E.2) | PASS | 56/56 tables, 151/151 FKs, 381 attributes |
| Next implementation plan | section K and the roadmap in the Phase 1 guide (PDF, section 12) | PASS | separates implementation from verification; M5/M6 future work only |
| Migrations apply and roll back | H.3 | PASS | PostgreSQL 18.6; 16 pending |
| Database tests | H.3 | PASS | 140 passed |

**Decision: ready for the Phase 1 discussion.** Open items that do not block Phase 1: the PostgreSQL 16 run, the
acceptance review on a machine with dbmate, and the items in K.

---

## K. Future work and open items

### K.1 Open items (updated 2026-12-14)

1. **PostgreSQL 16** acceptance in CI (M5). Only 18.6 was available locally, so the acceptance review reports WARN for
   the server version.
2. **Backend use of the intelligence functions (M3 with M1).** The backend runs as `docflow_app` with `app.company_id`
   and already stores extraction runs and corrections through `ai_store_extraction` / `ai_record_correction`. It still
   writes `anomaly_flags` and `duplicate_flags` with direct INSERTs and does not call `ai_store_anomalies`,
   `ai_store_duplicates`, `ai_store_match_candidates` or `ai_store_classification`; the worker finalises jobs with its
   own UPDATEs instead of `jobs_complete` / `jobs_fail`.
3. **Currency source.** The approval policy reads `company_settings.default_currency`; `companies.default_currency` is
   not kept in sync. An additive migration should make one of them the single source.
4. **Run/document consistency.** `extraction_field_results`, `extraction_evidence` and `field_corrections` reference a
   run and a document separately; no constraint yet requires the run to belong to the same document
   (fix: `UNIQUE (company_id, document_id, id)` on runs plus a composite FK).
5. **Frontend role flag (M4).** The backend treats OWNER as an administrator, and most screens accept OWNER and ADMIN;
   one navigation flag in `frontend/src/components/layout/AriesWorkspace.tsx` still checks `role === "ADMIN"`.
6. **Operations (M5):** managed role credentials (backend login in `docflow_app`, worker login in `docflow_worker`,
   isolated owner/migration credentials), backups and restore including role definitions, a retention schedule that
   calls `connection_purge_content`, external anchoring of the audit chain, encryption-key rotation for provider secrets.
7. **Downgrade below 128** is intentionally blocked while v2-only document types exist (acceptance WARN by design).
8. A company can briefly have no OWNER if only an EMPLOYEE is inserted directly in SQL. Onboarding must use
   `auth_register_company`.

### K.2 Hand-offs by module

- **M2 (AI):** agree the evidence method, source and field contract and supplier normalisation; cross-language features;
  the database does not train models.
- **M3 (backend):** items 2 to 4 above; keep composite FKs and tenant context in every new query; never persist raw tokens.
- **M4 (frontend):** item 5; payment and ledger actions end to end in the UI.
- **M5 (DevOps, future work):** PostgreSQL 16 CI, item 6, recovery tests.
- **M6 (QA, future work):** isolation tests under a real `docflow_app` login, concurrent worker claims, tamper
  simulation, ledger replay and property tests, the D9 to D12 fixtures, EXPLAIN plans, the UGRF expected balances and the
  2-minute reset objective.

Further acceptance gaps for the financial area: full concurrent posting, multi-currency FX rules, property-based reversal
arithmetic, tax and credit-dispute workflows, and complete match-evaluation fixtures.
