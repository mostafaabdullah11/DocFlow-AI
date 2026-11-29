-- migrate:up
CREATE TABLE po_matches (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id         UUID NOT NULL,
    invoice_id         UUID NOT NULL,
    purchase_order_id  UUID NOT NULL,
    result             TEXT NOT NULL,
    differences        JSONB,
    created_by         UUID, -- nullable for system/automated matching
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_po_matches_company FOREIGN KEY (company_id)
        REFERENCES companies(id),
    CONSTRAINT fk_po_matches_invoice FOREIGN KEY (company_id, invoice_id)
        REFERENCES invoices(company_id, id),
    CONSTRAINT fk_po_matches_po FOREIGN KEY (company_id, purchase_order_id)
        REFERENCES purchase_orders(company_id, id),
    CONSTRAINT fk_po_matches_creator FOREIGN KEY (company_id, created_by)
        REFERENCES users(company_id, id),
    CONSTRAINT ck_po_matches_result CHECK (result IN ('MATCHED', 'HAS_DIFFERENCES')),
    CONSTRAINT uq_po_matches_pair UNIQUE (invoice_id, purchase_order_id)
);

-- migrate:down
DROP TABLE po_matches;
