-- migrate:up

ALTER TABLE documents ADD COLUMN language TEXT,
 ADD CONSTRAINT ck_documents_language CHECK(language IS NULL OR language IN ('en','ar','mixed'));
ALTER TABLE invoices ADD COLUMN po_reference TEXT;
CREATE TABLE extraction_evidence (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 document_id UUID NOT NULL,
 target TEXT NOT NULL CHECK(target IN ('FIELD','LINE_ITEM')),
 field_name TEXT NOT NULL CHECK(btrim(field_name)<>''),
 line_item_id UUID,
 page INTEGER NOT NULL CHECK(page>0),
 bbox_x0 NUMERIC(6,5) NOT NULL,
 bbox_y0 NUMERIC(6,5) NOT NULL,
 bbox_x1 NUMERIC(6,5) NOT NULL,
 bbox_y1 NUMERIC(6,5) NOT NULL,
 source_text TEXT,
 method TEXT,
 confidence NUMERIC(4,3) CHECK(confidence BETWEEN 0 AND 1),
 raw_confidence NUMERIC(4,3) CHECK(raw_confidence BETWEEN 0 AND 1),
 reasons TEXT[] NOT NULL DEFAULT '{}',
 extraction_run INTEGER NOT NULL DEFAULT 1 CHECK(extraction_run>0),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id),
 FOREIGN KEY(company_id,document_id) REFERENCES documents(company_id,id),
 CONSTRAINT ck_evidence_bbox CHECK(bbox_x0>=0 AND bbox_x0<bbox_x1 AND bbox_x1<=1
 AND bbox_y0>=0 AND bbox_y0<bbox_y1 AND bbox_y1<=1)
);
CREATE INDEX ix_evidence_doc ON extraction_evidence(company_id,document_id,field_name,extraction_run);
CREATE TABLE field_corrections (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 document_id UUID NOT NULL,
 field_name TEXT NOT NULL CHECK(btrim(field_name)<>''),
 ai_value JSONB,
 ai_confidence NUMERIC(4,3) CHECK(ai_confidence BETWEEN 0 AND 1),
 human_value JSONB,
 corrected_by UUID NOT NULL,
 corrected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 FOREIGN KEY(company_id,document_id) REFERENCES documents(company_id,id),
 FOREIGN KEY(company_id,corrected_by) REFERENCES users(company_id,id)
);
CREATE INDEX ix_field_corrections_doc ON field_corrections(company_id,document_id,field_name);
SELECT docflow_secure_tenant_table('public.extraction_evidence'::regclass);
SELECT docflow_secure_tenant_table('public.field_corrections'::regclass);

-- migrate:down

DROP TABLE field_corrections;
DROP TABLE extraction_evidence;
ALTER TABLE invoices DROP COLUMN po_reference;
ALTER TABLE documents DROP CONSTRAINT ck_documents_language, DROP COLUMN language;
