-- migrate:up

CREATE TABLE processing_jobs (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 document_id UUID NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('EXTRACT','REPROCESS')),
 status TEXT NOT NULL DEFAULT 'QUEUED' CHECK(status IN ('QUEUED','RUNNING','SUCCEEDED','FAILED','DEAD')),
 attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts>=0),
 max_attempts INTEGER NOT NULL DEFAULT 3 CHECK(max_attempts>0),
 run_after TIMESTAMPTZ NOT NULL DEFAULT now(),
 locked_by TEXT,
 locked_at TIMESTAMPTZ,
 last_error TEXT CHECK(last_error IS NULL OR length(last_error)<=500),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 finished_at TIMESTAMPTZ,
 FOREIGN KEY(company_id,document_id) REFERENCES documents(company_id,id),
 UNIQUE(company_id,id),
 CONSTRAINT ck_jobs_locked CHECK(status <> 'RUNNING' OR (locked_by IS NOT NULL AND locked_at IS NOT NULL))
);
CREATE INDEX ix_processing_jobs_due ON processing_jobs(run_after) WHERE status='QUEUED';
CREATE INDEX ix_processing_jobs_tenant_doc ON processing_jobs(company_id,document_id,created_at DESC);

-- migrate:down

DROP TABLE processing_jobs;
