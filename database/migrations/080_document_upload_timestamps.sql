-- migrate:up

-- Add document timestamps required by the
-- PostgreSQL-backed Documents API.
--
-- Requires review by the Database Engineer
-- before applying to the shared database.

ALTER TABLE documents
    ADD COLUMN created_at TIMESTAMPTZ
        NOT NULL DEFAULT now(),
    ADD COLUMN updated_at TIMESTAMPTZ
        NOT NULL DEFAULT now();

CREATE INDEX ix_documents_company_created
    ON documents(
        company_id,
        created_at DESC,
        id DESC
    );


-- migrate:down

DROP INDEX IF EXISTS ix_documents_company_created;

ALTER TABLE documents
    DROP COLUMN updated_at,
    DROP COLUMN created_at;