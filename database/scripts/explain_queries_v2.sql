-- Run on the synthetic perf DB only after 135 is applied.
-- These are measurements to collect; no timings claimed by this package.
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM v_dashboard_counts LIMIT 10;
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM documents WHERE status='PENDING_REVIEW' AND archived_at IS NULL ORDER BY created_at DESC LIMIT 50;
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM v_monthly_spend ORDER BY spend_month DESC LIMIT 20;
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM v_supplier_summary ORDER BY spend_12m DESC LIMIT 20;
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM v_po_balance LIMIT 20;
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM v_order_workspace LIMIT 20;
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM notifications WHERE read_at IS NULL ORDER BY created_at DESC LIMIT 100;
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM audit_logs WHERE created_at > now()-interval '7 days' ORDER BY created_at DESC LIMIT 100;
