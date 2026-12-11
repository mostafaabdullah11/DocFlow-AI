-- migrate:up

CREATE TABLE external_connections (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 provider TEXT NOT NULL CHECK(provider IN ('GMAIL','MICROSOFT365','IMAP','ETA')),
 account_label TEXT NOT NULL,
 consented_by UUID NOT NULL,
 credential_envelope_ref TEXT,
 scopes TEXT[] NOT NULL DEFAULT '{}',
 readiness TEXT NOT NULL DEFAULT 'EXTERNAL_ACCESS_PENDING' CHECK(readiness IN ('EXTERNAL_ACCESS_PENDING','MOCK_VERIFIED','SANDBOX_VERIFIED','LIVE_VERIFIED','FAILED')),
 last_error_category TEXT,
 connected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 disconnected_at TIMESTAMPTZ,
 UNIQUE(company_id,id),
 UNIQUE(company_id,provider,account_label),
 FOREIGN KEY(company_id,consented_by) REFERENCES users(company_id,id),
 CONSTRAINT ck_connection_reference CHECK(credential_envelope_ref IS NULL OR btrim(credential_envelope_ref)<>'')
);
CREATE TABLE sync_cursors (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 connection_id UUID NOT NULL,
 mailbox TEXT NOT NULL,
 folder_key TEXT NOT NULL DEFAULT 'INBOX',
 cursor_value TEXT,
 watermark_at TIMESTAMPTZ,
 history_start_at TIMESTAMPTZ,
 lease_owner TEXT,
 lease_until TIMESTAMPTZ,
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id),
 UNIQUE(company_id,connection_id,mailbox,folder_key),
 FOREIGN KEY(company_id,connection_id) REFERENCES external_connections(company_id,id)
);
CREATE INDEX ix_sync_cursors_due ON sync_cursors(company_id,lease_until);
CREATE TABLE email_threads (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 connection_id UUID NOT NULL,
 provider_thread_id TEXT NOT NULL,
 subject TEXT,
 last_message_at TIMESTAMPTZ,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id),
 UNIQUE(company_id,connection_id,provider_thread_id),
 FOREIGN KEY(company_id,connection_id) REFERENCES external_connections(company_id,id)
);
CREATE TABLE email_messages (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 connection_id UUID NOT NULL,
 thread_id UUID,
 provider_message_id TEXT NOT NULL,
 rfc_message_id TEXT,
 rfc_in_reply_to TEXT,
 rfc_references TEXT[],
 sender_address TEXT,
 recipient_addresses TEXT[],
 subject TEXT,
 direction TEXT NOT NULL DEFAULT 'INBOUND' CHECK(direction IN ('INBOUND','OUTBOUND')),
 classification TEXT,
 body_storage_ref TEXT,
 body_digest TEXT,
 received_at TIMESTAMPTZ,
 imported_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 deleted_at TIMESTAMPTZ,
 UNIQUE(company_id,id),
 UNIQUE(company_id,connection_id,provider_message_id),
 FOREIGN KEY(company_id,connection_id) REFERENCES external_connections(company_id,id),
 FOREIGN KEY(company_id,thread_id) REFERENCES email_threads(company_id,id)
);
CREATE INDEX ix_email_messages_received ON email_messages(company_id,received_at DESC);
CREATE TABLE email_attachments (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 email_message_id UUID NOT NULL,
 provider_attachment_id TEXT NOT NULL,
 source_sha256 TEXT NOT NULL CHECK(source_sha256 ~ '^[0-9a-fA-F]{64}$'),
 mime_type TEXT,
 size_bytes BIGINT CHECK(size_bytes>=0),
 normalized_filename TEXT NOT NULL,
 content_storage_ref TEXT,
 processing_result TEXT,
 imported_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id),
 UNIQUE(company_id,email_message_id,provider_attachment_id),
 FOREIGN KEY(company_id,email_message_id) REFERENCES email_messages(company_id,id)
);
CREATE TABLE source_links (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 document_id UUID NOT NULL,
 source_kind TEXT NOT NULL CHECK(source_kind IN ('EMAIL_MESSAGE','EMAIL_ATTACHMENT','ETA','MANUAL')),
 source_id UUID NOT NULL,
 source_version INTEGER NOT NULL DEFAULT 1 CHECK(source_version>0),
 evidence_ref TEXT,
 linked_by UUID,
 linked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id),
 UNIQUE(company_id,document_id,source_kind,source_id,source_version),
 FOREIGN KEY(company_id,document_id) REFERENCES documents(company_id,id),
 FOREIGN KEY(company_id,linked_by) REFERENCES users(company_id,id)
);
CREATE INDEX ix_source_links_provenance ON source_links(company_id,source_kind,source_id);
-- Enforce source identity for email imports. ETA identity is added in migration 129.
CREATE FUNCTION docflow_source_link_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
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
CREATE TRIGGER trg_source_link_guard BEFORE INSERT OR UPDATE OF source_kind,source_id,company_id ON source_links
FOR EACH ROW EXECUTE FUNCTION docflow_source_link_guard();
SELECT docflow_secure_tenant_table('public.external_connections'::regclass);
SELECT docflow_secure_tenant_table('public.sync_cursors'::regclass);
SELECT docflow_secure_tenant_table('public.email_threads'::regclass);
SELECT docflow_secure_tenant_table('public.email_messages'::regclass);
SELECT docflow_secure_tenant_table('public.email_attachments'::regclass);
SELECT docflow_secure_tenant_table('public.source_links'::regclass);

-- migrate:down

DROP TABLE source_links;
DROP FUNCTION docflow_source_link_guard();
DROP TABLE email_attachments;
DROP TABLE email_messages;
DROP TABLE email_threads;
DROP TABLE sync_cursors;
DROP TABLE external_connections;
