# Performance: measured on a disposable database

Targets (DB-02-K): listing and filter queries ≤ 100 ms; dashboard and analytics
views ≤ 200 ms on the representative data set, measured as the application role
`docflow_app` with a tenant context, so row-level security is part of the plan.

## Environment

- PostgreSQL **18.6** on Windows 11, local disposable cluster (127.0.0.1 only).
  PostgreSQL 16 still has to be measured in M5 CI (see `known-gaps-and-gates.md`).
- Schema: the 45 migrations `001`–`138` (measured before migrations 139/140, which add only small indexed tables).
- Data: `database/seeds/perf/build_perf.sql` (10 companies × 1,000 documents)
  plus the demo (`build_demo.py --seed 2026`: 2 companies, 400 invoices,
  120 POs). That is 10,521 documents in total. `ANALYZE` was run before measuring.
- Measured on 2026-12-11. Times are `EXPLAIN (ANALYZE)` execution times.

## Results: acceptance queries (`database/scripts/explain_queries_v2.sql`)

Run by `database/scripts/db02_acceptance_review.py` (the check fails over target).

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

## Results: objects added by migration 138

| Query (as `docflow_app`) | 10k perf tenant | Demo tenant | Target |
|---|---:|---:|---:|
| `v_po_lifecycle_status LIMIT 50` | 0.74 ms | 4.14 ms | 200 ms |
| `v_invoice_payment_status` overdue, 50 | 0.15 ms | 1.42 ms | 200 ms |
| `v_document_ai_fields` one document | n/a (no runs) | 0.15 ms | 100 ms |
| `v_extraction_quality` | 0.06 ms | 0.12 ms | 200 ms |
| `v_ai_correction_feed LIMIT 50` | 0.02 ms | 0.04 ms | 100 ms |
| `v_current_approval_steps LIMIT 50` | 0.02 ms | 0.03 ms | 100 ms |

`ai_store_extraction()` stores the real AI result `docs/ai/samples/v2/en_pdf.json`
(9 fields with evidence boxes and line evidence). Over 50 calls as `docflow_app`
it took a median of 4.46 ms, with p95 6.30 ms and max 13.80 ms.

`database/scripts/demo_reset.py` performs a full demo reset: drop, 45
migrations, 2,118 demo statements and verification. It took **3.8 s** against a
limit of 120 s.

## Limits of these numbers

The data set is small: the largest tenant has 1,000 documents. The new views
are tenant-scoped and use the indexes of `131_query_indexes_v2.sql` (tenant,
status, date). Re-measure on PostgreSQL 16 and on a larger tenant before
production sizing.
