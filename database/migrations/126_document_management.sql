-- migrate:up

ALTER TABLE documents ADD COLUMN archived_at TIMESTAMPTZ,
 ADD COLUMN archived_by UUID,
 ADD CONSTRAINT fk_documents_archiver FOREIGN KEY(company_id,archived_by) REFERENCES users(company_id,id),
 ADD CONSTRAINT ck_documents_archive_approved CHECK(archived_at IS NULL OR status<>'APPROVED'),
 ADD CONSTRAINT ck_documents_archive_pair CHECK ((archived_at IS NULL)=(archived_by IS NULL));
CREATE TABLE document_comments (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 document_id UUID NOT NULL,
 author_id UUID NOT NULL,
 body TEXT NOT NULL CHECK(length(btrim(body)) BETWEEN 1 AND 2000),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 edited_at TIMESTAMPTZ,
 deleted_at TIMESTAMPTZ,
 FOREIGN KEY(company_id,document_id) REFERENCES documents(company_id,id),
 FOREIGN KEY(company_id,author_id) REFERENCES users(company_id,id)
);
CREATE INDEX ix_doc_comments_doc ON document_comments(company_id,document_id,created_at DESC);
SELECT docflow_secure_tenant_table('public.document_comments'::regclass);

-- migrate:down

DROP TABLE document_comments;
ALTER TABLE documents DROP CONSTRAINT ck_documents_archive_pair,
 DROP CONSTRAINT ck_documents_archive_approved,
 DROP CONSTRAINT fk_documents_archiver,
 DROP COLUMN archived_by, DROP COLUMN archived_at;
