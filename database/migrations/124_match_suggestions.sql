-- migrate:up

CREATE TABLE po_match_suggestions (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 invoice_document_id UUID NOT NULL,
 po_document_id UUID NOT NULL,
 rank INTEGER NOT NULL CHECK(rank>0),
 score NUMERIC(4,3) NOT NULL CHECK(score BETWEEN 0 AND 1),
 breakdown JSONB NOT NULL DEFAULT '{}'::jsonb,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 dismissed_at TIMESTAMPTZ,
 FOREIGN KEY(company_id,invoice_document_id) REFERENCES documents(company_id,id),
 FOREIGN KEY(company_id,po_document_id) REFERENCES documents(company_id,id),
 UNIQUE(invoice_document_id,po_document_id,rank),
 CONSTRAINT ck_suggestions_not_self CHECK(invoice_document_id<>po_document_id)
);
CREATE INDEX ix_suggestions_invoice ON po_match_suggestions(company_id,invoice_document_id,rank);
SELECT docflow_secure_tenant_table('public.po_match_suggestions'::regclass);

-- migrate:down

DROP TABLE po_match_suggestions;
