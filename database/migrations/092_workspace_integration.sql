-- migrate:up

ALTER TABLE documents
    ADD COLUMN page_count INTEGER,
    ADD CONSTRAINT ck_documents_page_count
        CHECK (page_count IS NULL OR page_count BETWEEN 1 AND 10);

ALTER TABLE validation_issues
    ADD COLUMN workspace_managed BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE duplicate_flags
    ADD COLUMN resolution_note TEXT,
    ADD COLUMN workspace_managed BOOLEAN NOT NULL DEFAULT FALSE;

-- migrate:down

ALTER TABLE duplicate_flags
    DROP COLUMN workspace_managed,
    DROP COLUMN resolution_note;

ALTER TABLE validation_issues
    DROP COLUMN workspace_managed;

ALTER TABLE documents
    DROP CONSTRAINT ck_documents_page_count,
    DROP COLUMN page_count;