-- migrate:up

DROP VIEW v_dashboard_counts;
CREATE VIEW v_dashboard_counts WITH (security_invoker=true) AS
SELECT c.id AS company_id,
 COUNT(d.id)::BIGINT AS total_uploaded_documents,
 COUNT(d.id) FILTER(WHERE d.status IN ('PENDING_REVIEW','REVIEWED','APPROVED','DUPLICATE','REJECTED'))::BIGINT AS total_processed_documents,
 COUNT(d.id) FILTER(WHERE d.status='PENDING_REVIEW')::BIGINT AS awaiting_review_documents,
 COUNT(d.id) FILTER(WHERE d.status='APPROVED')::BIGINT AS approved_documents,
 COUNT(d.id) FILTER(WHERE d.status='DUPLICATE' OR EXISTS (
  SELECT 1 FROM duplicate_flags f WHERE f.company_id=d.company_id AND f.document_id=d.id AND f.resolution='UNRESOLVED'
 ))::BIGINT AS potential_duplicate_documents,
 COUNT(d.id) FILTER(WHERE EXISTS (
  SELECT 1 FROM validation_issues v WHERE v.company_id=d.company_id AND v.document_id=d.id AND v.severity='WARNING'
 ))::BIGINT AS documents_with_validation_warnings,
 COUNT(d.id) FILTER(WHERE d.status='REJECTED')::BIGINT AS rejected_documents,
 COUNT(d.id) FILTER(WHERE EXISTS (
  SELECT 1 FROM validation_issues v WHERE v.company_id=d.company_id AND v.document_id=d.id AND v.severity='ERROR' AND NOT v.is_acknowledged
 ))::BIGINT AS unacknowledged_validation_errors,
 COUNT(d.id) FILTER(WHERE EXISTS (
  SELECT 1 FROM validation_issues v WHERE v.company_id=d.company_id AND v.document_id=d.id AND v.severity='WARNING' AND NOT v.is_acknowledged
 ))::BIGINT AS low_confidence_warnings,
 COUNT(d.id) FILTER(WHERE d.status='REVIEWED')::BIGINT AS pending_approvals,
 COUNT(d.id) FILTER(WHERE EXISTS (
  SELECT 1 FROM anomaly_flags a WHERE a.company_id=d.company_id AND a.document_id=d.id AND a.status='OPEN'
 ))::BIGINT AS documents_with_open_anomalies
FROM companies c LEFT JOIN documents d ON d.company_id=c.id AND d.archived_at IS NULL
GROUP BY c.id;

CREATE VIEW v_monthly_spend WITH (security_invoker=true) AS
SELECT i.company_id,i.currency,date_trunc('month',i.invoice_date)::date AS spend_month,
 sum(coalesce(i.total_amount,0))::numeric(18,2) AS approved_total,
 count(*)::bigint AS document_count
FROM invoices i JOIN documents d ON d.company_id=i.company_id AND d.id=i.document_id
WHERE d.status='APPROVED' AND d.archived_at IS NULL AND i.invoice_date IS NOT NULL
GROUP BY i.company_id,i.currency,date_trunc('month',i.invoice_date)::date;

CREATE VIEW v_supplier_summary WITH (security_invoker=true) AS
SELECT i.company_id,i.supplier_id,s.display_name AS supplier_name,i.currency,
 sum(coalesce(i.total_amount,0))::numeric(18,2) AS spend_12m,
 count(*)::bigint AS invoice_count,
 avg(i.total_amount)::numeric(18,2) AS average_invoice,
 max(i.invoice_date) AS last_invoice_date,
 (count(*) FILTER (WHERE EXISTS (
  SELECT 1 FROM po_matches m WHERE m.company_id=i.company_id AND m.invoice_id=i.id
 ))::numeric/NULLIF(count(*),0))::numeric(6,4) AS po_match_rate,
 count(*) FILTER (WHERE EXISTS (
  SELECT 1 FROM validation_issues v WHERE v.company_id=i.company_id AND v.document_id=i.document_id AND v.severity='ERROR'
 ))::bigint AS discrepancy_count,
 count(*) FILTER (WHERE EXISTS (
  SELECT 1 FROM duplicate_flags f WHERE f.company_id=i.company_id AND f.document_id=i.document_id AND f.resolution='UNRESOLVED'
 ))::bigint AS duplicate_count,
 count(*) FILTER (WHERE EXISTS (
  SELECT 1 FROM anomaly_flags a WHERE a.company_id=i.company_id AND a.document_id=i.document_id AND a.status='OPEN'
 ))::bigint AS open_anomaly_count
FROM invoices i JOIN documents d ON d.company_id=i.company_id AND d.id=i.document_id
LEFT JOIN suppliers s ON s.company_id=i.company_id AND s.id=i.supplier_id
WHERE d.status='APPROVED' AND d.archived_at IS NULL
 AND i.invoice_date>=CURRENT_DATE-INTERVAL '12 months'
GROUP BY i.company_id,i.supplier_id,s.display_name,i.currency;

CREATE VIEW v_item_price_history WITH (security_invoker=true) AS
SELECT l.company_id,i.supplier_id,lower(btrim(l.description)) AS normalized_description,
 l.unit_price,i.currency,i.invoice_date,i.document_id,l.id AS invoice_line_id
FROM invoice_items l JOIN invoices i ON i.company_id=l.company_id AND i.id=l.invoice_id
JOIN documents d ON d.company_id=i.company_id AND d.id=i.document_id
WHERE d.status='APPROVED' AND d.archived_at IS NULL;

CREATE VIEW v_approval_turnaround WITH (security_invoker=true) AS
SELECT s.company_id,s.document_id,s.document_revision,s.decided_by,s.decided_role,
 s.decision,d.reviewed_at,s.decided_at,
 extract(epoch FROM (s.decided_at-d.reviewed_at))::numeric(18,2) AS seconds_from_review
FROM approval_steps s JOIN documents d ON d.company_id=s.company_id AND d.id=s.document_id;

CREATE VIEW v_extraction_quality WITH (security_invoker=true) AS
SELECT e.company_id,e.field_name,d.language,e.method,
 count(*)::bigint AS extracted_count,
 count(*) FILTER (WHERE EXISTS (
  SELECT 1 FROM field_corrections f WHERE f.company_id=e.company_id
  AND f.document_id=e.document_id AND f.field_name=e.field_name
 ))::bigint AS corrected_count,
 avg(e.confidence)::numeric(4,3) AS mean_confidence
FROM extraction_evidence e JOIN documents d ON d.company_id=e.company_id AND d.id=e.document_id
GROUP BY e.company_id,e.field_name,d.language,e.method;

CREATE VIEW v_anomaly_summary WITH (security_invoker=true) AS
SELECT company_id,code,severity,status,date_trunc('month',detected_at)::date AS detected_month,
 count(*)::bigint AS flag_count
FROM anomaly_flags GROUP BY company_id,code,severity,status,date_trunc('month',detected_at)::date;
GRANT SELECT ON v_dashboard_counts,v_monthly_spend,v_supplier_summary,
 v_item_price_history,v_approval_turnaround,v_extraction_quality,v_anomaly_summary
 TO docflow_app,docflow_readonly;

-- migrate:down

DROP VIEW v_anomaly_summary;
DROP VIEW v_extraction_quality;
DROP VIEW v_approval_turnaround;
DROP VIEW v_item_price_history;
DROP VIEW v_supplier_summary;
DROP VIEW v_monthly_spend;
DROP VIEW v_dashboard_counts;
CREATE VIEW v_dashboard_counts AS
SELECT c.id AS company_id,
 COUNT(d.id)::bigint AS total_uploaded_documents,
 COUNT(d.id) FILTER(WHERE d.status IN ('PENDING_REVIEW','REVIEWED','APPROVED','DUPLICATE'))::bigint AS total_processed_documents,
 COUNT(d.id) FILTER(WHERE d.status='PENDING_REVIEW')::bigint AS awaiting_review_documents,
 COUNT(d.id) FILTER(WHERE d.status='APPROVED')::bigint AS approved_documents,
 COUNT(d.id) FILTER (WHERE d.status='DUPLICATE' OR EXISTS (
  SELECT 1 FROM duplicate_flags f WHERE f.company_id=d.company_id AND f.document_id=d.id AND f.resolution='UNRESOLVED'
 ))::bigint AS potential_duplicate_documents,
 COUNT(d.id) FILTER(WHERE EXISTS (
  SELECT 1 FROM validation_issues v WHERE v.company_id=d.company_id AND v.document_id=d.id AND v.severity='WARNING'
 ))::bigint AS documents_with_validation_warnings
FROM companies c LEFT JOIN documents d ON d.company_id=c.id GROUP BY c.id;
