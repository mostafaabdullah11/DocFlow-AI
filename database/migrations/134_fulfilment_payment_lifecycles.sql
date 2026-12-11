-- migrate:up

CREATE TABLE fulfilment_events (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 po_version_line_id UUID NOT NULL,
 project_id UUID,
 quantity NUMERIC(18,3) NOT NULL CHECK(quantity>0),
 uom TEXT NOT NULL,
 occurred_at TIMESTAMPTZ NOT NULL,
 verified_evidence_ref TEXT NOT NULL,
 authorized_by UUID NOT NULL,
 idempotency_key TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id),UNIQUE(company_id,idempotency_key),
 FOREIGN KEY(company_id,po_version_line_id) REFERENCES po_version_lines(company_id,id),
 FOREIGN KEY(company_id,project_id) REFERENCES projects(company_id,id),
 FOREIGN KEY(company_id,authorized_by) REFERENCES users(company_id,id)
);
CREATE TABLE payment_events (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 invoice_id UUID NOT NULL,
 amount NUMERIC(14,2) NOT NULL CHECK(amount>0),
 currency CHAR(3) NOT NULL CHECK(currency ~ '^[A-Z]{3}$'),
 paid_at TIMESTAMPTZ NOT NULL,
 authorised_by UUID NOT NULL,
 verified_evidence_ref TEXT NOT NULL,
 idempotency_key TEXT NOT NULL,
 recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id), UNIQUE(company_id,idempotency_key),
 FOREIGN KEY(company_id,invoice_id) REFERENCES invoices(company_id,id),
 FOREIGN KEY(company_id,authorised_by) REFERENCES users(company_id,id)
);
CREATE TABLE po_status_events (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 purchase_order_id UUID NOT NULL,
 po_version_id UUID,
 lifecycle TEXT NOT NULL CHECK(lifecycle IN ('EXECUTION','INVOICING','PAYMENT','DOCUMENT')),
 status TEXT NOT NULL,
 change_reason TEXT,
 actor_user_id UUID NOT NULL,
 occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 idempotency_key TEXT NOT NULL,
 UNIQUE(company_id,id), UNIQUE(company_id,idempotency_key),
 FOREIGN KEY(company_id,purchase_order_id) REFERENCES purchase_orders(company_id,id),
 FOREIGN KEY(company_id,po_version_id) REFERENCES po_versions(company_id,id),
 FOREIGN KEY(company_id,actor_user_id) REFERENCES users(company_id,id)
);
CREATE TABLE document_requirements (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 project_id UUID,
 document_type TEXT NOT NULL,
 required_for TEXT NOT NULL CHECK(required_for IN ('ORDER','EXECUTION','INVOICING','PAYMENT')),
 is_required BOOLEAN NOT NULL DEFAULT TRUE,
 due_at TIMESTAMPTZ,
 UNIQUE(company_id,id),
 FOREIGN KEY(company_id,project_id) REFERENCES projects(company_id,id)
);
CREATE TABLE due_date_rules (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 event_code TEXT NOT NULL,
 days_before INTEGER NOT NULL DEFAULT 7 CHECK(days_before BETWEEN 0 AND 3650),
 enabled BOOLEAN NOT NULL DEFAULT TRUE,
 UNIQUE(company_id,id),UNIQUE(company_id,event_code)
);
CREATE TABLE exception_cases (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 document_id UUID,
 purchase_order_id UUID,
 code TEXT NOT NULL,
 severity TEXT NOT NULL CHECK(severity IN ('LOW','MEDIUM','HIGH','CRITICAL')),
 status TEXT NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN','RESOLVED','DISMISSED')),
 evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
 assigned_to UUID,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 resolved_at TIMESTAMPTZ,
 UNIQUE(company_id,id),
 FOREIGN KEY(company_id,document_id) REFERENCES documents(company_id,id),
 FOREIGN KEY(company_id,purchase_order_id) REFERENCES purchase_orders(company_id,id),
 FOREIGN KEY(company_id,assigned_to) REFERENCES users(company_id,id)
);
CREATE INDEX ix_exception_cases_open ON exception_cases(company_id,severity,created_at DESC) WHERE status='OPEN';
CREATE TABLE business_notification_events (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 event_code TEXT NOT NULL,
 subject_type TEXT NOT NULL,
 subject_id UUID NOT NULL,
 idempotency_key TEXT NOT NULL,
 triggered_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id),UNIQUE(company_id,event_code,idempotency_key)
);
-- Business event stores are immutable: changes require compensating entries.
CREATE FUNCTION docflow_lifecycle_immutable() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'Lifecycle history is immutable' USING ERRCODE='23514'; END;
$$;
CREATE TRIGGER trg_fulfilment_immutable BEFORE UPDATE OR DELETE ON fulfilment_events FOR EACH ROW EXECUTE FUNCTION docflow_lifecycle_immutable();
CREATE TRIGGER trg_payment_immutable BEFORE UPDATE OR DELETE ON payment_events FOR EACH ROW EXECUTE FUNCTION docflow_lifecycle_immutable();
CREATE TRIGGER trg_po_status_immutable BEFORE UPDATE OR DELETE ON po_status_events FOR EACH ROW EXECUTE FUNCTION docflow_lifecycle_immutable();
-- A payment-confirmation email never creates a payment event by itself.
CREATE FUNCTION docflow_payment_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE invoice_currency TEXT;
BEGIN
 SELECT currency INTO invoice_currency FROM invoices
 WHERE company_id=NEW.company_id AND id=NEW.invoice_id;
 IF invoice_currency IS DISTINCT FROM NEW.currency THEN
  RAISE EXCEPTION 'Payment currency does not match invoice currency' USING ERRCODE='23514';
 END IF;
 IF btrim(NEW.verified_evidence_ref)='' THEN
  RAISE EXCEPTION 'Verified payment evidence required' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END;
$$;
CREATE TRIGGER trg_payment_guard BEFORE INSERT ON payment_events
FOR EACH ROW EXECUTE FUNCTION docflow_payment_guard();
SELECT docflow_secure_tenant_table('public.fulfilment_events'::regclass);
SELECT docflow_secure_tenant_table('public.payment_events'::regclass);
SELECT docflow_secure_tenant_table('public.po_status_events'::regclass);
SELECT docflow_secure_tenant_table('public.document_requirements'::regclass);
SELECT docflow_secure_tenant_table('public.due_date_rules'::regclass);
SELECT docflow_secure_tenant_table('public.exception_cases'::regclass);
SELECT docflow_secure_tenant_table('public.business_notification_events'::regclass);
REVOKE UPDATE,DELETE ON fulfilment_events,payment_events,po_status_events FROM docflow_app;

-- migrate:down

DROP TABLE business_notification_events;
DROP TABLE exception_cases;
DROP TABLE due_date_rules;
DROP TABLE document_requirements;
DROP TABLE po_status_events;
DROP TABLE payment_events;
DROP TABLE fulfilment_events;
DROP FUNCTION docflow_payment_guard();
DROP FUNCTION docflow_lifecycle_immutable();
