# DocFlow AI — Sprint 1 Database Foundation (DB-01)

This repository folder is the complete **database implementation package**, designed for **PostgreSQL 16** and **dbmate**. It implements the original 10 application tables (97 columns, 24 FKs), a `v_dashboard_counts` view, integrity rules, indexes, reproducible fictional data, Python/pytest tests, and detailed documentation.

> **Verification honesty:** Static checks passed in the authoring environment. The new versioned migrations, PostgreSQL 16 integration tests and backend connection **have not been executed against a running PostgreSQL server in this environment**. Run the commands below or push the provided workflow to GitHub to obtain DB-01 acceptance evidence.

## Folder structure

```text
database/
  migrations/       13 ordered dbmate SQL files (up/down)
  seeds/            scenarios.sql — realistic fictional test records
  tests/            11 Python pytest modules + conftest.py
  scripts/          inspect.sql, explain_queries.sql, verify_rebuild.py
  README.md         database setup/handoff notes

docs/database/
  erd-source.drawio editable diagrams.net source
  erd-source.mmd    editable Mermaid source
  erd.png           detailed ERD
  data-dictionary.md
  conventions.md
  db-verification.md
.github/workflows/database.yml
.env.example
requirements-dev.txt
```

## 1. Install

- PostgreSQL **16**; use an empty database, e.g. `docflow_ai_sprint1`.
- [dbmate](https://github.com/amacneil/dbmate) version **2.34.1** or compatible.
- Python 3.12+ and `python -m pip install -r requirements-dev.txt`.
- Use `Copy-Item .env.example .env` and change values locally; `.env` is gitignored. Never commit real passwords.

**Existing local `docflow_ai` from our earlier pgAdmin sessions:** that database was created with a single legacy schema file and has **no dbmate migration history**. **Do not run `dbmate up` on it**, because it would attempt to create tables that already exist. Create a **new** empty database for the new migration-driven schema. Keep your old database/backup safe. If it has meaningful data to migrate, plan an explicit migration with the Backend team.

## 2. Create the schema

Run from repository root. The connection URL must point to a **NEW/EMPTY** database.

```powershell
# Windows PowerShell (replace local credentials; URL-encode special characters)
$env:DATABASE_URL = "postgres://postgres:YOUR_PASSWORD@localhost:5432/docflow_ai_sprint1?sslmode=disable"
dbmate --migrations-dir database/migrations --no-dump-schema up
```

`dbmate` creates its own technical `schema_migrations` table. The system still has exactly **10 core business tables**.

Create an isolated `docflow_ai_test` database using `dbmate` (requires sufficient database privileges), then execute the tests:

```powershell
$env:DOCFLOW_TEST_DATABASE_URL = "postgres://postgres:YOUR_PASSWORD@localhost:5432/docflow_ai_test?sslmode=disable"
dbmate --url "$env:DOCFLOW_TEST_DATABASE_URL" --migrations-dir database/migrations --no-dump-schema up
python -m pytest -q database/tests
```

> **Test safeguards:** Test fixture rejects database names not ending in `_test`. Never set `DOCFLOW_TEST_DATABASE_URL` to the production/development database.

## 3. Load reproducible business scenarios

In a **dedicated demo database** where the migrations have already been applied:

```powershell
psql "$env:DATABASE_URL" -v ON_ERROR_STOP=1 -f database/seeds/scenarios.sql
```

Or open `database/seeds/scenarios.sql` using pgAdmin Query Tool, connected to **the new demo database**, and run once. Seed IDs are deterministic and inserts are idempotent by ID, but do not edit existing records and then expect the seed to overwrite them. Demo users are deliberately **disabled**, with placeholders instead of usable password hashes.

## 4. Verify and inspect

Run `database/scripts/inspect.sql` via pgAdmin/psql, and `database/scripts/explain_queries.sql` to inspect query plans. `EXPLAIN ANALYZE` depends on actual row counts and statistics; sequential scans on tiny seed sets are expected.

### Full destructive rebuild (only disposable test DB)

```powershell
$env:DOCFLOW_REBUILD_DATABASE_URL = "postgres://postgres:YOUR_PASSWORD@localhost:5432/docflow_ai_rebuild_test?sslmode=disable"
python database/scripts/verify_rebuild.py --allow-drop
```

This **drops only the explicitly provided `_rebuild_test` database**, applies migrations, seeds, runs pytest, rolls back all migration versions and reapplies. The script refuses unsafe target names and requires `--allow-drop`. It must never be run against shared or production data.

## 5. Database behavior and integration contracts

- Company-level **reference integrity** is enforced with composite FKs across tenant-owned data. **Read isolation requires Backend company-scoped queries or properly configured RLS**; FKs do not authorize SELECT requests.
- A user belongs to one company. Case-insensitive trimmed emails are globally unique.
- `documents` stores PDF/JPEG/PNG bytes in `BYTEA`, maximum 10 MiB, SHA-256 hex in `sha256`, and review/approval metadata. Real MIME sniffing, SHA calculation, file safety scanning and upload rules belong to Backend.
- `users.password_hash` stores the Backend-generated salted Argon2id encoded hash. Database does not hash or authenticate passwords.
- Invoice/PO are 0-or-1 child per document, with document-type triggers. Supplier/invoice numbers may repeat deliberately for duplicate detection.
- PO matches are header-level pairs; detailed differences JSONB is calculated by Backend and stored as `po_matches.differences`.
- Incorrect financial totals **must remain storable** for subsequent validation, so SQL does not reject them.
- `v_dashboard_counts` groups by company, avoids multiplicative double counting and returns zero values for empty tenants. See `data-dictionary.md` for metric definitions.

## 6. GitHub / handoff

Push this package to a feature branch (e.g., `feature/db-01-foundation`), open a PR against `development`, and request reviews from M3 (Backend) and M6 (QA). CI tests PostgreSQL 16 automatically and exports logs. The actual GitHub PR/CI run requires access to the team repository and cannot be completed by local file generation alone.

**M3 handoffs:** Users/companies → documents → invoices and POs → matching/validation/duplicates/dashboard. M5 provides CI / docker / environments. M6 independently validates after database engineer's own tests.

## 7. Remaining integration decisions

1. Confirm whether `companies.default_currency='EGP'` is a required **default** or a strictly enforced **only allowed value**.
2. Confirm dashboard processed and potential duplicate definitions with M3.
3. Approve if/when any file should be accepted before its SHA-256 hash is computed (this schema requires SHA-256 at insertion).
4. Backend and DevOps must configure non-superuser access controls, scoped queries and TLS for hosted DB connections.
