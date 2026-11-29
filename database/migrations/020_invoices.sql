-- migrate:up
CREATE TABLE invoices (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id           UUID NOT NULL,
    document_id          UUID NOT NULL UNIQUE,
    invoice_number       TEXT,
    supplier_name        TEXT,
    invoice_date         DATE,
    currency             VARCHAR(3),
    subtotal             NUMERIC(14,2),
    tax_amount           NUMERIC(14,2),
    discount_amount      NUMERIC(14,2),
    total_amount         NUMERIC(14,2),
    field_confidence     JSONB,
    normalized_number    TEXT,
    normalized_supplier  TEXT,
    CONSTRAINT fk_invoices_company FOREIGN KEY (company_id)
        REFERENCES companies(id),
    CONSTRAINT uq_invoices_company_id UNIQUE (company_id, id),
    CONSTRAINT fk_invoices_document FOREIGN KEY (company_id, document_id)
        REFERENCES documents(company_id, id),
    CONSTRAINT ck_invoices_currency CHECK (
        currency IS NULL OR currency ~ '^[A-Z]{3}$'
    )
);

-- migrate:down
DROP TABLE invoices;
