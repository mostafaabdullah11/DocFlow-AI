# Performance — planned verification, not benchmark results

- Dataset: `database/seeds/perf/build_perf.sql`, 10 synthetic companies × 1000
  synthetic documents. Apply only to a disposable performance DB.
- Demo: `database/seeds/demo/build_demo.py --seed 2026` has 400 invoices,
  120 POs, two companies, 18 months, sample partial allocations.
- Candidate indices: `131_query_indexes_v2.sql` + earlier migration-specific
  tenant/status/date/indexes. Queries: `database/scripts/explain_queries_v2.sql`.

Target under the assignment: listing/filter queries ≤100 ms; dashboard/analytics
views ≤200 ms on the representative dataset. **No EXPLAIN ANALYZE measurements
have been run here.** Run and record plans and buffers on PostgreSQL 16,
including two-tenant RLS and financial view joins, before acceptance.
