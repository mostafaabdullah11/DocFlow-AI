# Database Verification — Execution Evidence

## What has actually been verified for this Sprint 1 package

- [x] Every new migration contains explicit `-- migrate:up` / `-- migrate:down` sections (source validation).
- [x] Source inventory: **10 application tables, 97 columns, 24 foreign keys** (source parsing).
- [x] Python test files and scripts pass syntax compilation.
- [x] ERD source and exported PNG generated from source schema.
- [ ] **NOT YET EXECUTED HERE**: PostgreSQL 16 + dbmate migrations up/down against a live database.
- [ ] **NOT YET EXECUTED HERE**: full pytest integration coverage with a running PostgreSQL 16 server.
- [ ] **NOT YET EXECUTED HERE**: CI run evidence / GitHub Pull Request review / Backend connectivity acceptance.

The prior hand-tested PostgreSQL 18 database (separate legacy schema) had 10 tables / 97 columns / 24 FKs and the earlier 12 SQL constraint tests passed. **Those prior results do not prove the new PostgreSQL 16 migration package passed.**

## How to obtain acceptance evidence

1. Start a PostgreSQL 16 database and install `dbmate` and Python dependencies.
2. Run `dbmate --url "$DOCFLOW_TEST_DATABASE_URL" --migrations-dir database/migrations --no-dump-schema up`.
3. Run `python -m pytest -q database/tests`, then save test output.
4. On a **separate disposable** `_rebuild_test` database, run `python database/scripts/verify_rebuild.py --allow-drop`.
5. Run `database/scripts/inspect.sql` and `database/scripts/explain_queries.sql` against seeded DB.
6. Save PostgreSQL version, pytest counts, dbmate up/down logs, dashboard output, and the CI run link in this report.

## Pending contract confirmations

- Whether `default_currency` must always equal EGP or only have EGP as the default.
- Whether `sha256` may be NULL during an intermediate upload (this implementation requires it at insertion).
- Definition of 'processed' and 'potential duplicate' dashboard metric (specified in data dictionary).
- No RLS is installed; API read-level tenant isolation remains Backend authorization scope.

### Authoring-environment static test run (2026-10-30)

```text
pytest database/tests
2 passed, 38 skipped
```

38 skipped because this build environment does **not** have `psycopg` and a reachable PostgreSQL server. Static tests and Python compilation completed; this is **not** a substitute for PostgreSQL 16 functional verification.
