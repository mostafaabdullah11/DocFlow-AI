-- migrate:up

ALTER TABLE duplicate_flags DROP CONSTRAINT ck_duplicate_flags_basis;
ALTER TABLE duplicate_flags ADD CONSTRAINT ck_duplicate_flags_basis
 CHECK(basis IN ('SAME_SUPPLIER_AND_NUMBER','SAME_FILE','SAME_CONTENT','PROBABLE_DUPLICATE'));
ALTER TABLE duplicate_flags ADD COLUMN similarity_score NUMERIC(4,3),
 ADD COLUMN explanation JSONB,
 ADD CONSTRAINT ck_duplicate_similarity CHECK(similarity_score IS NULL OR similarity_score BETWEEN 0 AND 1);

-- migrate:down

UPDATE duplicate_flags SET basis='SAME_FILE' WHERE basis IN ('SAME_CONTENT','PROBABLE_DUPLICATE');
ALTER TABLE duplicate_flags DROP CONSTRAINT ck_duplicate_similarity,
 DROP COLUMN similarity_score, DROP COLUMN explanation;
ALTER TABLE duplicate_flags DROP CONSTRAINT ck_duplicate_flags_basis;
ALTER TABLE duplicate_flags ADD CONSTRAINT ck_duplicate_flags_basis
 CHECK(basis IN ('SAME_SUPPLIER_AND_NUMBER','SAME_FILE'));
