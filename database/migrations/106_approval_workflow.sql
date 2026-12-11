-- migrate:up

ALTER TABLE documents DROP CONSTRAINT ck_documents_status;
ALTER TABLE documents ADD CONSTRAINT ck_documents_status CHECK (
  status IN ('UPLOADED','PROCESSING','PENDING_REVIEW','REVIEWED','APPROVED','DUPLICATE','REJECTED')
);
ALTER TABLE documents ADD COLUMN rejected_by UUID,
  ADD COLUMN rejected_at TIMESTAMPTZ,
  ADD COLUMN rejection_reason TEXT,
  ADD COLUMN revision INTEGER NOT NULL DEFAULT 1,
  ADD CONSTRAINT ck_documents_revision CHECK (revision > 0),
  ADD CONSTRAINT fk_document_rejector FOREIGN KEY(company_id,rejected_by) REFERENCES users(company_id,id),
  ADD CONSTRAINT ck_document_rejection CHECK (
    status <> 'REJECTED' OR (rejected_by IS NOT NULL AND rejected_at IS NOT NULL AND
      length(btrim(rejection_reason)) >= 10)
  );
CREATE TABLE approval_steps (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id UUID NOT NULL REFERENCES companies(id),
  document_id UUID NOT NULL,
  step_number INTEGER NOT NULL CHECK(step_number > 0),
  decision TEXT NOT NULL CHECK(decision IN ('APPROVE','REJECT')),
  decided_by UUID NOT NULL,
  decided_role TEXT NOT NULL CHECK(decided_role IN ('OWNER','ADMIN','MANAGER')),
  document_revision INTEGER NOT NULL CHECK(document_revision > 0),
  comment TEXT,
  decided_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  FOREIGN KEY(company_id,document_id) REFERENCES documents(company_id,id),
  FOREIGN KEY(company_id,decided_by) REFERENCES users(company_id,id),
  UNIQUE(company_id,id),
  UNIQUE(document_id,document_revision,step_number),
  UNIQUE(document_id,document_revision,decided_by)
);
CREATE INDEX ix_approval_steps_company_doc ON approval_steps(company_id,document_id,decided_at DESC);

-- migrate:down

DROP TABLE approval_steps;
ALTER TABLE documents DROP CONSTRAINT ck_document_rejection,
 DROP CONSTRAINT fk_document_rejector,
 DROP CONSTRAINT ck_documents_revision,
 DROP COLUMN revision,
 DROP COLUMN rejected_by,
 DROP COLUMN rejected_at,
 DROP COLUMN rejection_reason;
-- Preserve historical rejection decisions by mapping to PENDING_REVIEW before restoring v1 check.
UPDATE documents SET status='PENDING_REVIEW' WHERE status='REJECTED';
ALTER TABLE documents DROP CONSTRAINT ck_documents_status;
ALTER TABLE documents ADD CONSTRAINT ck_documents_status CHECK (
  status IN ('UPLOADED','PROCESSING','PENDING_REVIEW','REVIEWED','APPROVED','DUPLICATE')
);
