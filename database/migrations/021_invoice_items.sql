-- migrate:up
CREATE TABLE invoice_items (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id  UUID NOT NULL,
    invoice_id  UUID NOT NULL,
    line_no     INTEGER NOT NULL,
    description TEXT,
    quantity    NUMERIC(18,3),
    unit_price  NUMERIC(14,4),
    line_total  NUMERIC(14,2),
    CONSTRAINT fk_invoice_items_company FOREIGN KEY (company_id)
        REFERENCES companies(id),
    CONSTRAINT fk_invoice_items_invoice FOREIGN KEY (company_id, invoice_id)
        REFERENCES invoices(company_id, id),
    CONSTRAINT uq_invoice_items_line UNIQUE (invoice_id, line_no),
    CONSTRAINT ck_invoice_items_line_no CHECK (line_no > 0)
);

-- migrate:down
DROP TABLE invoice_items;
