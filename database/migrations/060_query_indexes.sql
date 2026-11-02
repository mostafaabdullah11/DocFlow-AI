-- migrate:up
CREATE INDEX ix_documents_company_status_type ON documents (company_id, status, doc_type);
CREATE INDEX ix_documents_company_hash ON documents (company_id, sha256)
    WHERE sha256 IS NOT NULL;
CREATE INDEX ix_documents_uploader ON documents (company_id, uploaded_by);
CREATE INDEX ix_documents_reviewer ON documents (company_id, reviewed_by)
    WHERE reviewed_by IS NOT NULL;
CREATE INDEX ix_documents_approver ON documents (company_id, approved_by)
    WHERE approved_by IS NOT NULL;
CREATE INDEX ix_invoices_company_document ON invoices (company_id, document_id);
CREATE INDEX ix_invoices_normalized_search ON invoices
    (company_id, normalized_supplier, normalized_number);
CREATE INDEX ix_invoice_items_invoice ON invoice_items (company_id, invoice_id);
CREATE INDEX ix_purchase_orders_company_document ON purchase_orders (company_id, document_id);
CREATE INDEX ix_purchase_orders_normalized_search ON purchase_orders
    (company_id, normalized_supplier, normalized_number);
CREATE INDEX ix_po_items_po ON po_items (company_id, purchase_order_id);
CREATE INDEX ix_po_matches_invoice ON po_matches (company_id, invoice_id);
CREATE INDEX ix_po_matches_po ON po_matches (company_id, purchase_order_id);
CREATE INDEX ix_po_matches_creator ON po_matches (company_id, created_by)
    WHERE created_by IS NOT NULL;
CREATE INDEX ix_validation_issues_document ON validation_issues (company_id, document_id);
CREATE INDEX ix_validation_issues_open ON validation_issues (company_id, document_id)
    WHERE is_acknowledged = FALSE;
CREATE INDEX ix_validation_issues_ack_by ON validation_issues (company_id, acknowledged_by)
    WHERE acknowledged_by IS NOT NULL;
CREATE INDEX ix_duplicate_flags_document ON duplicate_flags (company_id, document_id);
CREATE INDEX ix_duplicate_flags_matched ON duplicate_flags (company_id, matched_document_id);
CREATE INDEX ix_duplicate_flags_resolved_by ON duplicate_flags (company_id, resolved_by)
    WHERE resolved_by IS NOT NULL;
CREATE INDEX ix_invoices_company_invoice_no ON invoices (company_id, normalized_number);
CREATE INDEX ix_invoices_company_date ON invoices (company_id, invoice_date DESC);
CREATE INDEX ix_purchase_orders_company_po_no ON purchase_orders (company_id, normalized_number);
CREATE INDEX ix_documents_company_doc_type ON documents (company_id, doc_type);

-- migrate:down
DROP INDEX IF EXISTS ix_documents_company_doc_type;
DROP INDEX IF EXISTS ix_purchase_orders_company_po_no;
DROP INDEX IF EXISTS ix_invoices_company_date;
DROP INDEX IF EXISTS ix_invoices_company_invoice_no;
DROP INDEX IF EXISTS ix_duplicate_flags_resolved_by;
DROP INDEX IF EXISTS ix_duplicate_flags_matched;
DROP INDEX IF EXISTS ix_duplicate_flags_document;
DROP INDEX IF EXISTS ix_validation_issues_ack_by;
DROP INDEX IF EXISTS ix_validation_issues_open;
DROP INDEX IF EXISTS ix_validation_issues_document;
DROP INDEX IF EXISTS ix_po_matches_creator;
DROP INDEX IF EXISTS ix_po_matches_po;
DROP INDEX IF EXISTS ix_po_matches_invoice;
DROP INDEX IF EXISTS ix_po_items_po;
DROP INDEX IF EXISTS ix_purchase_orders_normalized_search;
DROP INDEX IF EXISTS ix_purchase_orders_company_document;
DROP INDEX IF EXISTS ix_invoice_items_invoice;
DROP INDEX IF EXISTS ix_invoices_normalized_search;
DROP INDEX IF EXISTS ix_invoices_company_document;
DROP INDEX IF EXISTS ix_documents_approver;
DROP INDEX IF EXISTS ix_documents_reviewer;
DROP INDEX IF EXISTS ix_documents_uploader;
DROP INDEX IF EXISTS ix_documents_company_hash;
DROP INDEX IF EXISTS ix_documents_company_status_type;
