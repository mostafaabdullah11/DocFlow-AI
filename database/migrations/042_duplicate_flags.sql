-- migrate:up
CREATE TABLE duplicate_flags (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id           UUID NOT NULL,
    document_id          UUID NOT NULL,
    matched_document_id  UUID NOT NULL,
    basis                TEXT NOT NULL,
    resolution           TEXT NOT NULL DEFAULT 'UNRESOLVED',
    resolved_by          UUID,
    resolved_at          TIMESTAMPTZ,
    CONSTRAINT fk_duplicate_flags_company FOREIGN KEY (company_id)
        REFERENCES companies(id),
    CONSTRAINT fk_duplicate_flags_document FOREIGN KEY (company_id, document_id)
        REFERENCES documents(company_id, id),
    CONSTRAINT fk_duplicate_flags_matched_document
        FOREIGN KEY (company_id, matched_document_id)
        REFERENCES documents(company_id, id),
    CONSTRAINT fk_duplicate_flags_resolver FOREIGN KEY (company_id, resolved_by)
        REFERENCES users(company_id, id),
    CONSTRAINT ck_duplicate_flags_basis CHECK (basis IN ('SAME_SUPPLIER_AND_NUMBER', 'SAME_FILE')),
    CONSTRAINT ck_duplicate_flags_resolution CHECK (resolution IN ('UNRESOLVED', 'CONFIRMED', 'DISMISSED')),
    CONSTRAINT ck_duplicate_flags_not_self CHECK (
        document_id <> matched_document_id
    ),
    CONSTRAINT ck_duplicate_flags_resolution_has_user_time CHECK (
        (resolution = 'UNRESOLVED' AND resolved_by IS NULL AND resolved_at IS NULL) OR
        (resolution IN ('CONFIRMED', 'DISMISSED')
          AND resolved_by IS NOT NULL AND resolved_at IS NOT NULL)
    )
);

CREATE UNIQUE INDEX uq_duplicate_flags_undirected_pair ON duplicate_flags (
    company_id, LEAST(document_id, matched_document_id), GREATEST(document_id, matched_document_id)
);

-- migrate:down
DROP TABLE duplicate_flags;
