-- migrate:up

-- Append-only financial posting. All amounts are exact decimals; never floats.
ALTER TABLE audit_logs ADD CONSTRAINT uq_audit_company_id UNIQUE(company_id,id);
CREATE TABLE reconciliation_events (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 source_event_id TEXT NOT NULL CHECK(btrim(source_event_id)<>''),
 po_version_id UUID NOT NULL,
 allocation_id UUID NOT NULL,
 event_kind TEXT NOT NULL CHECK(event_kind IN ('INVOICE','CREDIT','CORRECTION','REVERSAL')),
 signed_quantity NUMERIC(18,3) NOT NULL,
 signed_net NUMERIC(14,2) NOT NULL,
 signed_discount NUMERIC(14,2) NOT NULL DEFAULT 0,
 signed_tax NUMERIC(14,2) NOT NULL DEFAULT 0,
 signed_gross NUMERIC(14,2) NOT NULL,
 currency CHAR(3) NOT NULL CHECK(currency ~ '^[A-Z]{3}$'),
 actor_user_id UUID NOT NULL,
 audit_log_id BIGINT,
 correlation_id UUID NOT NULL,
 posted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id),
 UNIQUE(company_id,source_event_id,event_kind,po_version_id),
 FOREIGN KEY(company_id,po_version_id) REFERENCES po_versions(company_id,id),
 FOREIGN KEY(company_id,allocation_id) REFERENCES invoice_po_line_allocations(company_id,id),
 FOREIGN KEY(company_id,actor_user_id) REFERENCES users(company_id,id),
 FOREIGN KEY(company_id,audit_log_id) REFERENCES audit_logs(company_id,id),
 CONSTRAINT ck_ledger_money CHECK(signed_gross=signed_net-signed_discount+signed_tax)
);
CREATE INDEX ix_ledger_po_version ON reconciliation_events(company_id,po_version_id,posted_at DESC);
CREATE INDEX ix_ledger_allocation ON reconciliation_events(company_id,allocation_id);
CREATE FUNCTION docflow_ledger_post_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE v_version UUID;
    v_currency CHAR(3);
    v_is_effective BOOLEAN;
    v_state TEXT;
BEGIN
 SELECT pv.id,pv.currency,pv.is_effective,a.state INTO v_version,v_currency,v_is_effective,v_state
 FROM invoice_po_line_allocations a
 JOIN po_version_lines l ON l.company_id=a.company_id AND l.id=a.po_version_line_id
 JOIN po_versions pv ON pv.company_id=l.company_id AND pv.id=l.po_version_id
 WHERE a.company_id=NEW.company_id AND a.id=NEW.allocation_id
 FOR UPDATE OF pv;
 IF NOT FOUND OR v_version<>NEW.po_version_id OR v_currency<>NEW.currency
   OR NOT v_is_effective OR v_state<>'POSTED' THEN
  RAISE EXCEPTION 'Ledger event requires authorised posted allocation on active version/currency' USING ERRCODE='23514';
 END IF;
 IF NEW.event_kind='INVOICE' AND (NEW.signed_net<0 OR NEW.signed_quantity<0) THEN
  RAISE EXCEPTION 'Invoice ledger event must be nonnegative' USING ERRCODE='23514';
 END IF;
 IF NEW.event_kind='CREDIT' AND (NEW.signed_net>0 OR NEW.signed_quantity>0) THEN
  RAISE EXCEPTION 'Credit ledger event must be nonpositive' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END;
$$;
CREATE TRIGGER trg_ledger_insert_guard BEFORE INSERT ON reconciliation_events
FOR EACH ROW EXECUTE FUNCTION docflow_ledger_post_guard();
CREATE FUNCTION docflow_ledger_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'Reconciliation ledger is immutable' USING ERRCODE='23514'; END;
$$;
CREATE TRIGGER trg_ledger_immutable BEFORE UPDATE OR DELETE ON reconciliation_events
FOR EACH ROW EXECUTE FUNCTION docflow_ledger_immutable();
SELECT docflow_secure_tenant_table('public.reconciliation_events'::regclass);
REVOKE UPDATE,DELETE ON reconciliation_events FROM docflow_app;

CREATE VIEW v_po_line_balance WITH (security_invoker=true) AS
SELECT l.company_id,l.id AS po_version_line_id,l.po_version_id,v.purchase_order_id,v.currency,
 l.quantity AS ordered_quantity,
 COALESCE(sum(e.signed_quantity),0)::numeric(18,3) AS invoiced_quantity,
 (l.quantity-COALESCE(sum(e.signed_quantity),0))::numeric(18,3) AS remaining_quantity,
 (l.quantity*l.unit_price-l.discount_amount+l.tax_amount)::numeric(18,2) AS ordered_gross,
 COALESCE(sum(e.signed_gross),0)::numeric(18,2) AS invoiced_gross,
 (l.quantity*l.unit_price-l.discount_amount+l.tax_amount-COALESCE(sum(e.signed_gross),0))::numeric(18,2) AS remaining_gross
FROM po_version_lines l JOIN po_versions v ON v.company_id=l.company_id AND v.id=l.po_version_id
LEFT JOIN reconciliation_events e ON e.company_id=l.company_id AND e.po_version_id=l.po_version_id
 AND e.allocation_id IN (SELECT a.id FROM invoice_po_line_allocations a WHERE a.company_id=l.company_id AND a.po_version_line_id=l.id)
WHERE v.is_effective
GROUP BY l.company_id,l.id,l.po_version_id,v.purchase_order_id,v.currency,l.quantity,l.unit_price,l.discount_amount,l.tax_amount;

CREATE VIEW v_po_balance WITH (security_invoker=true) AS
SELECT company_id,purchase_order_id,po_version_id,currency,
 sum(ordered_gross)::numeric(18,2) AS ordered_gross,
 sum(invoiced_gross)::numeric(18,2) AS invoiced_gross,
 sum(remaining_gross)::numeric(18,2) AS remaining_gross,
 CASE WHEN sum(ordered_gross)=0 THEN 0::numeric(6,4)
 ELSE (sum(invoiced_gross)/sum(ordered_gross))::numeric(6,4) END AS invoicing_progress
FROM v_po_line_balance
GROUP BY company_id,purchase_order_id,po_version_id,currency;

-- Payment totals are added by migration 135; for now this view reports
-- approved invoice value versus posted invoice-line allocations.
CREATE VIEW v_invoice_outstanding WITH (security_invoker=true) AS
SELECT i.company_id,i.id AS invoice_id,i.currency,
 COALESCE(i.total_amount,0)::numeric(18,2) AS invoice_gross,
 COALESCE(sum(CASE WHEN e.event_kind='CREDIT' THEN -e.signed_gross ELSE 0 END),0)::numeric(18,2) AS credited_gross,
 COALESCE(sum(CASE WHEN e.event_kind='INVOICE' THEN e.signed_gross ELSE 0 END),0)::numeric(18,2) AS allocated_gross,
 (COALESCE(i.total_amount,0)-COALESCE(sum(CASE WHEN e.event_kind='CREDIT' THEN -e.signed_gross ELSE 0 END),0))::numeric(18,2) AS outstanding_gross
FROM invoices i
LEFT JOIN invoice_items il ON il.company_id=i.company_id AND il.invoice_id=i.id
LEFT JOIN invoice_po_line_allocations a ON a.company_id=il.company_id AND a.invoice_item_id=il.id
LEFT JOIN reconciliation_events e ON e.company_id=a.company_id AND e.allocation_id=a.id
GROUP BY i.company_id,i.id,i.currency,i.total_amount;
GRANT SELECT ON v_po_line_balance,v_po_balance,v_invoice_outstanding TO docflow_app,docflow_readonly;

-- migrate:down

DROP VIEW v_invoice_outstanding;
DROP VIEW v_po_balance;
DROP VIEW v_po_line_balance;
DROP TRIGGER trg_ledger_immutable ON reconciliation_events;
DROP TRIGGER trg_ledger_insert_guard ON reconciliation_events;
DROP FUNCTION docflow_ledger_immutable();
DROP FUNCTION docflow_ledger_post_guard();
DROP TABLE reconciliation_events;
ALTER TABLE audit_logs DROP CONSTRAINT uq_audit_company_id;
