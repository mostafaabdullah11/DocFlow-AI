-- migrate:up

-- Change-impact and order workspace queries use current effective versions only.
CREATE VIEW v_order_workspace WITH (security_invoker=true) AS
SELECT b.company_id,b.purchase_order_id,b.po_version_id,p.po_number,b.currency,
 b.ordered_gross,b.invoiced_gross,b.remaining_gross,b.invoicing_progress,
 COALESCE(f.fulfilled_quantity,0)::numeric(18,3) AS fulfilled_quantity,
 COALESCE(x.open_exceptions,0)::bigint AS open_exceptions,
 pv.effective_at
FROM v_po_balance b
JOIN purchase_orders p ON p.company_id=b.company_id AND p.id=b.purchase_order_id
JOIN po_versions pv ON pv.company_id=b.company_id AND pv.id=b.po_version_id
LEFT JOIN (
 SELECT l.company_id,v.purchase_order_id,sum(f.quantity) AS fulfilled_quantity
 FROM fulfilment_events f JOIN po_version_lines l ON l.company_id=f.company_id AND l.id=f.po_version_line_id
 JOIN po_versions v ON v.company_id=l.company_id AND v.id=l.po_version_id
 GROUP BY l.company_id,v.purchase_order_id
) f ON f.company_id=b.company_id AND f.purchase_order_id=b.purchase_order_id
LEFT JOIN (
 SELECT company_id,purchase_order_id,count(*) AS open_exceptions
 FROM exception_cases WHERE status='OPEN' GROUP BY company_id,purchase_order_id
) x ON x.company_id=b.company_id AND x.purchase_order_id=b.purchase_order_id;

-- Correct payable outstanding = gross - credits - verified payments.
-- Ledger rows from invoice allocations and credit allocations are distinct.
DROP VIEW v_invoice_outstanding;
CREATE VIEW v_invoice_outstanding WITH (security_invoker=true) AS
SELECT i.company_id,i.id AS invoice_id,i.currency,
 COALESCE(i.total_amount,0)::numeric(18,2) AS invoice_gross,
 COALESCE(c.credited_gross,0)::numeric(18,2) AS credited_gross,
 COALESCE(a.allocated_gross,0)::numeric(18,2) AS allocated_gross,
 COALESCE(p.paid_gross,0)::numeric(18,2) AS paid_gross,
 (COALESCE(i.total_amount,0)-COALESCE(c.credited_gross,0)-COALESCE(p.paid_gross,0))::numeric(18,2) AS outstanding_gross
FROM invoices i
LEFT JOIN (
 SELECT i2.company_id,i2.id AS invoice_id,sum(e.signed_gross) AS allocated_gross
 FROM invoices i2 JOIN invoice_items il ON il.company_id=i2.company_id AND il.invoice_id=i2.id
 JOIN invoice_po_line_allocations a ON a.company_id=il.company_id AND a.invoice_item_id=il.id
 JOIN reconciliation_events e ON e.company_id=a.company_id AND e.allocation_id=a.id
 WHERE e.event_kind='INVOICE' GROUP BY i2.company_id,i2.id
) a ON a.company_id=i.company_id AND a.invoice_id=i.id
LEFT JOIN (
 SELECT cn.company_id,cn.source_invoice_id AS invoice_id,sum(-e.signed_gross) AS credited_gross
 FROM credit_notes cn JOIN credit_note_lines cl ON cl.company_id=cn.company_id AND cl.credit_note_id=cn.id
 JOIN invoice_po_line_allocations a ON a.company_id=cl.company_id AND a.credit_note_line_id=cl.id
 JOIN reconciliation_events e ON e.company_id=a.company_id AND e.allocation_id=a.id
 WHERE e.event_kind='CREDIT' AND cn.source_invoice_id IS NOT NULL
 GROUP BY cn.company_id,cn.source_invoice_id
) c ON c.company_id=i.company_id AND c.invoice_id=i.id
LEFT JOIN (
 SELECT company_id,invoice_id,sum(amount) AS paid_gross FROM payment_events GROUP BY company_id,invoice_id
) p ON p.company_id=i.company_id AND p.invoice_id=i.id;

CREATE VIEW v_business_exception_summary WITH (security_invoker=true) AS
SELECT company_id,code,severity,status,count(*)::bigint AS case_count,
 min(created_at) AS oldest_created_at
FROM exception_cases GROUP BY company_id,code,severity,status;

CREATE VIEW v_canonical_source_timeline WITH (security_invoker=true) AS
SELECT company_id,document_id,source_kind,source_id,source_version,evidence_ref,linked_at
FROM source_links;
GRANT SELECT ON v_order_workspace,v_invoice_outstanding,
 v_business_exception_summary,v_canonical_source_timeline TO docflow_app,docflow_readonly;

-- migrate:down

DROP VIEW v_canonical_source_timeline;
DROP VIEW v_business_exception_summary;
DROP VIEW v_order_workspace;
DROP VIEW v_invoice_outstanding;
CREATE VIEW v_invoice_outstanding WITH (security_invoker=true) AS
SELECT i.company_id,i.id AS invoice_id,i.currency,
 COALESCE(i.total_amount,0)::numeric(18,2) AS invoice_gross,
 COALESCE(sum(CASE WHEN e.event_kind='CREDIT' THEN -e.signed_gross ELSE 0 END),0)::numeric(18,2) AS credited_gross,
 COALESCE(sum(CASE WHEN e.event_kind='INVOICE' THEN e.signed_gross ELSE 0 END),0)::numeric(18,2) AS allocated_gross,
 (COALESCE(i.total_amount,0)-COALESCE(sum(CASE WHEN e.event_kind='CREDIT' THEN -e.signed_gross ELSE 0 END),0))::numeric(18,2) AS outstanding_gross
FROM invoices i LEFT JOIN invoice_items il ON il.company_id=i.company_id AND il.invoice_id=i.id
LEFT JOIN invoice_po_line_allocations a ON a.company_id=il.company_id AND a.invoice_item_id=il.id
LEFT JOIN reconciliation_events e ON e.company_id=a.company_id AND e.allocation_id=a.id
GROUP BY i.company_id,i.id,i.currency,i.total_amount;
GRANT SELECT ON v_invoice_outstanding TO docflow_app,docflow_readonly;
