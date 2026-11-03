-- migrate:up
CREATE TABLE documents (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id          UUID NOT NULL,
    uploaded_by         UUID NOT NULL,
    doc_type            TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'UPLOADED',
    extraction_outcome  TEXT,
    original_filename   TEXT NOT NULL,
    mime_type           TEXT NOT NULL,
    size_bytes          BIGINT NOT NULL,
    sha256              TEXT NOT NULL,
    file_data           BYTEA NOT NULL,
    ocr_text            TEXT,
    ai_raw              JSONB,
    error_message       TEXT,
    reviewed_by         UUID,
    reviewed_at         TIMESTAMPTZ,
    approved_by         UUID,
    approved_at         TIMESTAMPTZ,
    CONSTRAINT fk_documents_company FOREIGN KEY (company_id)
        REFERENCES companies(id),
    CONSTRAINT uq_documents_company_id UNIQUE (company_id, id),
    CONSTRAINT fk_documents_uploader FOREIGN KEY (company_id, uploaded_by)
        REFERENCES users(company_id, id),
    CONSTRAINT fk_documents_reviewer FOREIGN KEY (company_id, reviewed_by)
        REFERENCES users(company_id, id),
    CONSTRAINT fk_documents_approver FOREIGN KEY (company_id, approved_by)
        REFERENCES users(company_id, id),
    CONSTRAINT ck_documents_type CHECK (doc_type IN ('INVOICE', 'PO')),
    CONSTRAINT ck_documents_status CHECK (
        status IN ('UPLOADED', 'PROCESSING', 'PENDING_REVIEW',
                   'REVIEWED', 'APPROVED', 'DUPLICATE')
    ),
    CONSTRAINT ck_documents_approved_has_approver CHECK (
        status <> 'APPROVED'
        OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)
    ),
    CONSTRAINT ck_documents_mime CHECK (
        mime_type IN ('application/pdf', 'image/jpeg', 'image/png')
    ),
    CONSTRAINT ck_documents_size CHECK (
        size_bytes > 0 AND size_bytes <= 10485760 -- 10 MiB
    ),
    CONSTRAINT ck_documents_file_bytes_match CHECK (
        size_bytes = octet_length(file_data)
    ),
    CONSTRAINT ck_documents_sha256_format CHECK (
        sha256 IS NULL OR sha256 ~ '^[0-9a-fA-F]{64}$'
    )
);

-- migrate:down
DROP TABLE documents;
