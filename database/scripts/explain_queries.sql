-- Run after loading synthetic seed data. Small datasets may produce sequential scans legitimately.
EXPLAIN (ANALYZE, BUFFERS) SELECT id, invoice_number, supplier_name FROM invoices
 WHERE company_id = (SELECT id FROM companies WHERE name='Nile Trading (Demo)') AND normalized_number='INV2026105';
EXPLAIN (ANALYZE, BUFFERS) SELECT id,status FROM documents
 WHERE company_id = (SELECT id FROM companies WHERE name='Nile Trading (Demo)') AND status='PENDING_REVIEW';
EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM v_dashboard_counts
 WHERE company_id = (SELECT id FROM companies WHERE name='Nile Trading (Demo)');
