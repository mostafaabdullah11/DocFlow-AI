-- migrate:up
CREATE TABLE purchase_orders (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id           UUID NOT NULL,
    document_id          UUID NOT NULL UNIQUE,
    po_number            TEXT,
    supplier_name        TEXT,
    order_date           DATE,
    currency             VARCHAR(3),
    total_amount         NUMERIC(14,2),
    field_confidence     JSONB,
    normalized_number    TEXT,
    normalized_supplier  TEXT,
    CONSTRAINT fk_purchase_orders_company FOREIGN KEY (company_id)
        REFERENCES companies(id),
    CONSTRAINT uq_purchase_orders_company_id UNIQUE (company_id, id),
    CONSTRAINT fk_purchase_orders_document FOREIGN KEY (company_id, document_id)
        REFERENCES documents(company_id, id),
    CONSTRAINT ck_purchase_orders_currency CHECK (
        currency IS NULL OR currency ~ '^[A-Z]{3}$'
    )
);

-- migrate:down
DROP TABLE purchase_orders;
