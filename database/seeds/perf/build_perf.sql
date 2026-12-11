-- SYNTHETIC PERFORMANCE DATASET: 10 companies x 1000 docs = 10,000 documents.
-- Run only after migration 136 against a disposable performance database.
-- Re-running uses stable UUIDs and ON CONFLICT for reproducibility.
BEGIN;
INSERT INTO companies(id,name)
SELECT md5('perf-company:'||n)::uuid,'Perf Company '||n FROM generate_series(1,10) n
ON CONFLICT(id) DO NOTHING;
INSERT INTO users(id,company_id,email,full_name,password_hash,role)
SELECT md5('perf-user:'||n)::uuid,md5('perf-company:'||n)::uuid,
 'perf-'||n||'@example.invalid','Perf Owner '||n,'FAKE_DISABLED_PERF_HASH','OWNER'
FROM generate_series(1,10) n ON CONFLICT(id) DO NOTHING;
WITH n AS (
 SELECT c, d FROM generate_series(1,10) c CROSS JOIN generate_series(1,1000) d
), pdf AS (
 SELECT decode('255044462d312e340a2564656d6f0a','hex') AS data
)
INSERT INTO documents(id,company_id,uploaded_by,doc_type,status,original_filename,mime_type,size_bytes,sha256,file_data,created_at)
SELECT md5('perf-doc:'||c||':'||d)::uuid,md5('perf-company:'||c)::uuid,
 md5('perf-user:'||c)::uuid,'INVOICE','UPLOADED','perf.pdf',
 'application/pdf',octet_length(pdf.data),encode(digest(pdf.data,'sha256'),'hex'),pdf.data,
 TIMESTAMPTZ '2026-01-01 00:00:00+00' + (d||' minutes')::interval
FROM n CROSS JOIN pdf ON CONFLICT(id) DO NOTHING;
COMMIT;
