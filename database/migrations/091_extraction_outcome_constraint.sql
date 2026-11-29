-- migrate:up

-- Align extraction outcome with the AI and Backend contract.

ALTER TABLE documents
    ADD CONSTRAINT ck_documents_extraction_outcome
    CHECK (
        extraction_outcome IS NULL
        OR extraction_outcome IN (
            'SUCCESS',
            'PARTIAL',
            'FAILED'
        )
    );


-- migrate:down

ALTER TABLE documents
    DROP CONSTRAINT ck_documents_extraction_outcome;
