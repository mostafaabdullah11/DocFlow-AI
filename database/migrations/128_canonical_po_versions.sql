-- migrate:up

ALTER TABLE documents DROP CONSTRAINT ck_documents_type;
ALTER TABLE documents ADD CONSTRAINT ck_documents_type CHECK(doc_type IN (
 'INVOICE','PO','CREDIT_NOTE','CONTRACT','QUOTATION','DELIVERY_NOTE','PO_AMENDMENT',
 'PO_CANCELLATION','PAYMENT_CONFIRMATION','OTHER'
));
ALTER TABLE documents ADD COLUMN source_version INTEGER NOT NULL DEFAULT 1 CHECK(source_version>0),
 ADD COLUMN source_part JSONB;
ALTER TABLE documents DROP CONSTRAINT ck_documents_mime;
ALTER TABLE documents ADD CONSTRAINT ck_documents_mime CHECK (mime_type IN (
 'application/pdf','image/jpeg','image/png',
 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
 'application/vnd.ms-excel','message/rfc822'
));
CREATE TABLE projects (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 project_code TEXT NOT NULL,
 name TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id), UNIQUE(company_id,project_code)
);
CREATE TABLE counterparties (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 kind TEXT NOT NULL CHECK(kind IN ('SUPPLIER','CUSTOMER','BOTH')),
 display_name TEXT NOT NULL,
 tax_id TEXT,
 normalized_key TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id), UNIQUE(company_id,normalized_key)
);
ALTER TABLE documents ADD COLUMN project_id UUID,
 ADD COLUMN counterparty_id UUID,
 ADD CONSTRAINT fk_documents_project FOREIGN KEY(company_id,project_id) REFERENCES projects(company_id,id),
 ADD CONSTRAINT fk_documents_counterparty FOREIGN KEY(company_id,counterparty_id) REFERENCES counterparties(company_id,id);
CREATE TABLE po_versions (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 purchase_order_id UUID NOT NULL,
 version_no INTEGER NOT NULL CHECK(version_no>0),
 source_document_id UUID,
 parent_version_id UUID,
 status TEXT NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','EFFECTIVE','SUPERSEDED','CANCELLED')),
 is_effective BOOLEAN NOT NULL DEFAULT FALSE,
 effective_at TIMESTAMPTZ,
 currency CHAR(3) NOT NULL CHECK(currency ~ '^[A-Z]{3}$'),
 change_reason TEXT,
 created_by UUID NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id),
 UNIQUE(company_id,purchase_order_id,version_no),
 FOREIGN KEY(company_id,purchase_order_id) REFERENCES purchase_orders(company_id,id),
 FOREIGN KEY(company_id,source_document_id) REFERENCES documents(company_id,id),
 FOREIGN KEY(company_id,parent_version_id) REFERENCES po_versions(company_id,id),
 FOREIGN KEY(company_id,created_by) REFERENCES users(company_id,id),
 CONSTRAINT ck_po_version_effective CHECK (NOT is_effective OR (status='EFFECTIVE' AND effective_at IS NOT NULL))
);
CREATE UNIQUE INDEX ux_po_one_effective_version ON po_versions(company_id,purchase_order_id) WHERE is_effective;
CREATE TABLE po_version_lines (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 po_version_id UUID NOT NULL,
 line_no INTEGER NOT NULL CHECK(line_no>0),
 item_code TEXT,
 description TEXT NOT NULL,
 uom TEXT NOT NULL DEFAULT 'EA',
 quantity NUMERIC(18,3) NOT NULL CHECK(quantity>=0),
 unit_price NUMERIC(14,4) NOT NULL CHECK(unit_price>=0),
 discount_amount NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK(discount_amount>=0),
 tax_amount NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK(tax_amount>=0),
 delivery_terms TEXT,
 deadline DATE,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id), UNIQUE(company_id,po_version_id,line_no),
 FOREIGN KEY(company_id,po_version_id) REFERENCES po_versions(company_id,id)
);
-- Version content is immutable. Only an effective-state transition is allowed.
CREATE FUNCTION docflow_protect_po_version() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'PO history is immutable' USING ERRCODE='23514'; END IF;
 IF (to_jsonb(NEW)-'is_effective'-'status') IS DISTINCT FROM
    (to_jsonb(OLD)-'is_effective'-'status')
 THEN RAISE EXCEPTION 'PO version content is immutable' USING ERRCODE='23514'; END IF;
 IF OLD.status IN ('SUPERSEDED','CANCELLED') AND NEW.status<>OLD.status THEN
  RAISE EXCEPTION 'Historical PO version cannot reactivate' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END;
$$;
CREATE TRIGGER trg_po_versions_guard BEFORE UPDATE OR DELETE ON po_versions
 FOR EACH ROW EXECUTE FUNCTION docflow_protect_po_version();
CREATE FUNCTION docflow_protect_po_version_line() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 RAISE EXCEPTION 'PO version lines are immutable' USING ERRCODE='23514';
END;
$$;
CREATE TRIGGER trg_po_version_lines_guard BEFORE UPDATE OR DELETE ON po_version_lines
 FOR EACH ROW EXECUTE FUNCTION docflow_protect_po_version_line();
SELECT docflow_secure_tenant_table('public.projects'::regclass);
SELECT docflow_secure_tenant_table('public.counterparties'::regclass);
SELECT docflow_secure_tenant_table('public.po_versions'::regclass);
SELECT docflow_secure_tenant_table('public.po_version_lines'::regclass);

-- migrate:down

DROP TRIGGER trg_po_version_lines_guard ON po_version_lines;
DROP FUNCTION docflow_protect_po_version_line();
DROP TRIGGER trg_po_versions_guard ON po_versions;
DROP FUNCTION docflow_protect_po_version();
DROP TABLE po_version_lines;
DROP TABLE po_versions;
ALTER TABLE documents DROP CONSTRAINT fk_documents_project,
 DROP CONSTRAINT fk_documents_counterparty,
 DROP COLUMN project_id, DROP COLUMN counterparty_id;
DROP TABLE counterparties;
DROP TABLE projects;
ALTER TABLE documents DROP COLUMN source_part, DROP COLUMN source_version;
-- Invalid newer types must be reclassified explicitly before schema downgrade.
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM documents WHERE doc_type NOT IN ('INVOICE','PO')
   OR mime_type NOT IN ('application/pdf','image/jpeg','image/png')) THEN
   RAISE EXCEPTION 'Cannot roll back document-type expansion while newer documents exist: migrate/export first';
 END IF;
END $$;
ALTER TABLE documents DROP CONSTRAINT ck_documents_type;
ALTER TABLE documents ADD CONSTRAINT ck_documents_type CHECK(doc_type IN ('INVOICE','PO'));
ALTER TABLE documents DROP CONSTRAINT ck_documents_mime;
ALTER TABLE documents ADD CONSTRAINT ck_documents_mime CHECK(mime_type IN ('application/pdf','image/jpeg','image/png'));
