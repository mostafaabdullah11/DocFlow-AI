-- migrate:up
CREATE TABLE po_items (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id         UUID NOT NULL,
    purchase_order_id  UUID NOT NULL,
    line_no            INTEGER NOT NULL,
    description        TEXT,
    quantity           NUMERIC(18,3),
    unit_price         NUMERIC(14,4),
    line_total         NUMERIC(14,2),
    CONSTRAINT fk_po_items_company FOREIGN KEY (company_id)
        REFERENCES companies(id),
    CONSTRAINT fk_po_items_purchase_order FOREIGN KEY (company_id, purchase_order_id)
        REFERENCES purchase_orders(company_id, id),
    CONSTRAINT uq_po_items_line UNIQUE (purchase_order_id, line_no),
    CONSTRAINT ck_po_items_line_no CHECK (line_no > 0)
);

-- migrate:down
DROP TABLE po_items;
