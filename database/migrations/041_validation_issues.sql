-- migrate:up
CREATE TABLE validation_issues (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id       UUID NOT NULL,
    document_id      UUID NOT NULL,
    rule_code        TEXT NOT NULL,
    severity         TEXT NOT NULL,
    field_key        TEXT,
    line_no          INTEGER,
    message          TEXT NOT NULL,
    is_acknowledged  BOOLEAN NOT NULL DEFAULT FALSE,
    acknowledged_by  UUID,
    acknowledged_at  TIMESTAMPTZ,
    note             TEXT,
    CONSTRAINT fk_validation_issues_company FOREIGN KEY (company_id)
        REFERENCES companies(id),
    CONSTRAINT fk_validation_issues_document FOREIGN KEY (company_id, document_id)
        REFERENCES documents(company_id, id),
    CONSTRAINT fk_validation_issues_acknowledger FOREIGN KEY (company_id, acknowledged_by)
        REFERENCES users(company_id, id),
    CONSTRAINT ck_validation_issues_severity CHECK (severity IN ('ERROR', 'WARNING')),
    CONSTRAINT ck_validation_issues_line_no CHECK (
        line_no IS NULL OR line_no > 0
    ),
    CONSTRAINT ck_validation_issues_acknowledged_has_user_time CHECK (
        is_acknowledged = FALSE OR
        (acknowledged_by IS NOT NULL AND acknowledged_at IS NOT NULL)
    )
);

-- migrate:down
DROP TABLE validation_issues;
