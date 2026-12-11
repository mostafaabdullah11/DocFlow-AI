-- migrate:up

CREATE TABLE external_invoice_records (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 authority TEXT NOT NULL DEFAULT 'ETA',
 official_uuid TEXT NOT NULL,
 internal_id TEXT,
 issuer_tax_id TEXT,
 receiver_tax_id TEXT,
 reported_currency CHAR(3) NOT NULL CHECK(reported_currency ~ '^[A-Z]{3}$'),
 reported_total NUMERIC(14,2),
 record_type TEXT NOT NULL CHECK(record_type IN ('INVOICE','CREDIT_NOTE')),
 external_status TEXT NOT NULL,
 status_checked_at TIMESTAMPTZ,
 source_payload_digest TEXT,
 source_link_id UUID,
 canonical_document_id UUID,
 imported_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id),
 UNIQUE(company_id,authority,official_uuid),
 FOREIGN KEY(company_id,source_link_id) REFERENCES source_links(company_id,id),
 FOREIGN KEY(company_id,canonical_document_id) REFERENCES documents(company_id,id),
 CONSTRAINT ck_eta_identifier CHECK(btrim(official_uuid)<>''),
 CONSTRAINT ck_eta_digest CHECK(source_payload_digest IS NULL OR source_payload_digest ~ '^[0-9a-fA-F]{64}$')
);
CREATE TABLE external_invoice_status_events (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 external_invoice_record_id UUID NOT NULL,
 provider_event_key TEXT NOT NULL,
 old_status TEXT,
 new_status TEXT NOT NULL,
 observed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 source_payload_digest TEXT,
 UNIQUE(company_id,id),
 UNIQUE(company_id,external_invoice_record_id,provider_event_key),
 FOREIGN KEY(company_id,external_invoice_record_id) REFERENCES external_invoice_records(company_id,id)
);
CREATE INDEX ix_eta_status_lookup ON external_invoice_records(company_id,external_status,status_checked_at DESC);
CREATE FUNCTION docflow_eta_status_immutable() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 RAISE EXCEPTION 'ETA status history is immutable' USING ERRCODE='23514';
END;
$$;
CREATE TRIGGER trg_eta_status_history_guard BEFORE UPDATE OR DELETE ON external_invoice_status_events
 FOR EACH ROW EXECUTE FUNCTION docflow_eta_status_immutable();
-- Enable source-link validation for ETA records as well.
CREATE OR REPLACE FUNCTION docflow_source_link_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.source_kind='EMAIL_MESSAGE' AND NOT EXISTS (
  SELECT 1 FROM email_messages WHERE company_id=NEW.company_id AND id=NEW.source_id
 ) THEN RAISE EXCEPTION 'Missing tenant email message' USING ERRCODE='23503'; END IF;
 IF NEW.source_kind='EMAIL_ATTACHMENT' AND NOT EXISTS (
  SELECT 1 FROM email_attachments WHERE company_id=NEW.company_id AND id=NEW.source_id
 ) THEN RAISE EXCEPTION 'Missing tenant email attachment' USING ERRCODE='23503'; END IF;
 IF NEW.source_kind='ETA' AND NOT EXISTS (
  SELECT 1 FROM external_invoice_records WHERE company_id=NEW.company_id AND id=NEW.source_id
 ) THEN RAISE EXCEPTION 'Missing tenant ETA record' USING ERRCODE='23503'; END IF;
 RETURN NEW;
END;
$$;
SELECT docflow_secure_tenant_table('public.external_invoice_records'::regclass);
SELECT docflow_secure_tenant_table('public.external_invoice_status_events'::regclass);

-- migrate:down

DROP TRIGGER trg_eta_status_history_guard ON external_invoice_status_events;
DROP FUNCTION docflow_eta_status_immutable();
DROP TABLE external_invoice_status_events;
DROP TABLE external_invoice_records;
CREATE OR REPLACE FUNCTION docflow_source_link_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.source_kind='EMAIL_MESSAGE' AND NOT EXISTS (
  SELECT 1 FROM email_messages WHERE company_id=NEW.company_id AND id=NEW.source_id
 ) THEN RAISE EXCEPTION 'Missing tenant email message' USING ERRCODE='23503'; END IF;
 IF NEW.source_kind='EMAIL_ATTACHMENT' AND NOT EXISTS (
  SELECT 1 FROM email_attachments WHERE company_id=NEW.company_id AND id=NEW.source_id
 ) THEN RAISE EXCEPTION 'Missing tenant email attachment' USING ERRCODE='23503'; END IF;
 RETURN NEW;
END;
$$;
