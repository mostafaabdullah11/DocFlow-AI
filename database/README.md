# DocFlow AI: M1 database (DB-02, schema v2)

dbmate migrations `001`–`138` (numbering gaps are intentional), DB tests,
synthetic demo and performance seeds, and verification scripts.

Status (2026-12-11): every migration was applied and rolled back on a disposable
PostgreSQL 18.6 database; 131 DB tests and the DB-02 acceptance review pass.
PostgreSQL 16 CI is still pending. See `docs/known-gaps-and-gates.md`.

## Run the tests

Use an isolated, already-migrated database whose name ends in `_test`:

```powershell
$env:DOCFLOW_TEST_DATABASE_URL = "postgresql://<user>@localhost:5432/docflow_ai_test"
python -m pytest database/tests -q
```

The AI↔DB integration tests (`test_ai_db_integration.py`) also need the AI
requirements (`ai/requirements.txt`, Tesseract). They never call a network service.

## Demo data

```powershell
python database/seeds/demo/build_demo.py --seed 2026           # regenerate the SQL
make demo-reset DEMO_DATABASE_URL=postgresql://<user>@localhost:5432/docflow_demo
```

`demo-reset` drops, migrates (dbmate), loads and verifies the demo in under two
minutes (3.8 s measured). It refuses any database whose name does not end in `_demo`
or `_test`. The demo is synthetic: 2 companies, 4 roles each, Arabic and English
suppliers, 400 invoices, 120 POs, 18 months with Q4 seasonality, anomaly scenarios
A1–A8, a duplicate pair, unmatched invoices, and the D9–D12 fixtures (email and
ETA provenance, competing POs, and a 500k PO with partial invoices and a credit).
Accounts: `docs/demo-accounts.md`.

For load tests, see `database/seeds/perf/build_perf.sql` (10 × 1,000 documents).

## Documents

| Topic | File |
|---|---|
| Data dictionary (v2 + migration 138) | `docs/data-dictionary-v2.md` |
| ERD source / image | `docs/erd-source-v2.mmd`, `../docs/database/erd-v2.png` |
| Row-level security | `docs/rls-design.md` |
| Audit chain | `docs/audit-design.md` |
| Reconciliation ledger | `docs/reconciliation-design.md` |
| Measured performance | `docs/performance.md` |
| Migration guide | `docs/migration-guide-v2.md` |
| Open gates | `docs/known-gaps-and-gates.md` |

Never commit production secrets, raw access tokens or real mailbox contents.
