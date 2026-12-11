-- migrate:up

ALTER TABLE documents ADD COLUMN risk_score SMALLINT CHECK(risk_score BETWEEN 0 AND 100),
 ADD COLUMN risk_level TEXT CHECK(risk_level IN ('LOW','MEDIUM','HIGH','CRITICAL'));
CREATE TABLE anomaly_flags (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 document_id UUID NOT NULL,
 code TEXT NOT NULL CHECK(code ~ '^A[1-8]$'),
 severity TEXT NOT NULL CHECK(severity IN ('LOW','MEDIUM','HIGH','CRITICAL')),
 explanation TEXT NOT NULL CHECK(btrim(explanation)<>''),
 evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
 status TEXT NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN','RESOLVED','DISMISSED')),
 resolution_note TEXT,
 resolved_by UUID,
 resolved_at TIMESTAMPTZ,
 detected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 FOREIGN KEY(company_id,document_id) REFERENCES documents(company_id,id),
 FOREIGN KEY(company_id,resolved_by) REFERENCES users(company_id,id),
 CONSTRAINT ck_anomaly_resolution CHECK(status='OPEN' OR (resolved_by IS NOT NULL AND resolved_at IS NOT NULL))
);
CREATE UNIQUE INDEX ux_anomaly_open_code ON anomaly_flags(document_id,code) WHERE status='OPEN';
CREATE INDEX ix_anomaly_company_status ON anomaly_flags(company_id,status,severity,detected_at DESC);
SELECT docflow_secure_tenant_table('public.anomaly_flags'::regclass);

-- migrate:down

DROP TABLE anomaly_flags;
ALTER TABLE documents DROP COLUMN risk_level,DROP COLUMN risk_score;
