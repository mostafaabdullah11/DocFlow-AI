# DocFlow AI — M1 database bulk DB-02 (draft)

This directory is a **full drop-in replacement for the `database/` folder only**
of the user's 2026-12-09 upload. It preserves all baseline migrations
001–102 and tests, and adds migrations 103–136 plus security, audit, workers,
AI evidence, email/ETA source tracking, versioned PO allocation, financial
ledger, views, synthetic data generators, tests, and local verification scripts.

**IMPORTANT:** The added SQL has **not** been applied to PostgreSQL in the
artifact environment; do not merge until the Windows PostgreSQL local and PG16 CI
verification passes. See `database/docs/known-gaps-and-gates.md`.

## Run on Windows without Docker

Replace only `DocFlow-AI-team/database` after backing it up. From the repository
root, on Git branch `feature/db-02-core-schema`:

```powershell
powershell -ExecutionPolicy Bypass -File database/scripts/run_db02_windows.ps1
```

It reads your existing private `DOCFLOW_TEST_DATABASE_URL` (or the saved DB-01
`.env` locally) and creates a **new random disposable** `_test` database; it
does NOT drop your original `docflow_ai_test`. It then applies all migrations,
runs all Python DB tests, rolls down, reapplies and tests again. PostgreSQL
16 or 18, dbmate 2.37.0, Python 3.11+ and psycopg are required. A privileged
PostgreSQL test/migration account is required for the 110 role migration.

## Synthetic data

```powershell
python database/seeds/demo/build_demo.py --seed 2026
```

Produces SQL in `database/seeds/demo/generated_seed_2026.sql` by default;
synthetic only: two companies, four demo roles/company, 400 invoices, 120 POs,
18 months, A1–A8 mock flags and a sample 500k PO with two partial invoices and
an approved credit. A separate generated file ships in this package for ease.
Apply only to an **isolated demo DB after all schema migrations pass**.

For load tests, see `database/seeds/perf/build_perf.sql` (10×1000 documents).

## Team integration

This bundle is database code only. It does not modify backend, frontend, AI
or DevOps components, connect real Gmail/ETA accounts, or establish verified
PostgreSQL 16 performance results. Coordinate schema handoffs with M2/M3/M5/M6.
Never commit production secrets, raw access tokens, or real mailbox contents.
