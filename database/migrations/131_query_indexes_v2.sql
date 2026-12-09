-- migrate:up

CREATE INDEX ix_documents_company_status_date ON documents(company_id,status,created_at DESC) WHERE archived_at IS NULL;
CREATE INDEX ix_documents_company_risk ON documents(company_id,risk_level,risk_score DESC) WHERE archived_at IS NULL;
CREATE INDEX ix_documents_company_type ON documents(company_id,doc_type,created_at DESC);
CREATE INDEX ix_invoices_company_supplier_date ON invoices(company_id,supplier_id,invoice_date DESC);
CREATE INDEX ix_invoices_company_currency_total ON invoices(company_id,currency,total_amount);
CREATE INDEX ix_pos_company_supplier_date ON purchase_orders(company_id,supplier_id,order_date DESC);
CREATE INDEX ix_sessions_company_user_expiry ON user_sessions(company_id,user_id,idle_expires_at) WHERE revoked_at IS NULL;
CREATE INDEX ix_comments_company_document ON document_comments(company_id,document_id,created_at DESC);
CREATE INDEX ix_po_versions_current ON po_versions(company_id,purchase_order_id,created_at DESC);

-- migrate:down

DROP INDEX ix_po_versions_current;
DROP INDEX ix_comments_company_document;
DROP INDEX ix_sessions_company_user_expiry;
DROP INDEX ix_pos_company_supplier_date;
DROP INDEX ix_invoices_company_currency_total;
DROP INDEX ix_invoices_company_supplier_date;
DROP INDEX ix_documents_company_type;
DROP INDEX ix_documents_company_risk;
DROP INDEX ix_documents_company_status_date;
