-- migrate:up

-- Migration 140: verified invoice due dates and explicit purchase-order document
-- links used by the financial lifecycle API (api/final_business.py).
-- Purely additive: two new tenant-scoped tables with composite (company_id, id)
-- foreign keys so a row can never reference another tenant's records.

CREATE TABLE invoice_due_dates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id UUID NOT NULL REFERENCES companies(id),
    invoice_id UUID NOT NULL,
    due_date DATE NOT NULL,
    evidence_document_id UUID NOT NULL,
    verified_by UUID NOT NULL,
    verified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_invoice_due_dates_company_id UNIQUE (company_id, id),
    CONSTRAINT uq_invoice_due_dates_invoice UNIQUE (company_id, invoice_id),
    CONSTRAINT fk_invoice_due_dates_invoice
        FOREIGN KEY (company_id, invoice_id) REFERENCES invoices(company_id, id),
    CONSTRAINT fk_invoice_due_dates_evidence
        FOREIGN KEY (company_id, evidence_document_id) REFERENCES documents(company_id, id),
    CONSTRAINT fk_invoice_due_dates_verified_by
        FOREIGN KEY (company_id, verified_by) REFERENCES users(company_id, id)
);
CREATE INDEX ix_invoice_due_dates_due ON invoice_due_dates(company_id, due_date);
CREATE INDEX ix_invoice_due_dates_evidence
    ON invoice_due_dates(company_id, evidence_document_id);
SELECT docflow_secure_tenant_table('public.invoice_due_dates'::regclass);
-- A verified due date is replaced (upsert), never deleted by the application.
REVOKE DELETE ON invoice_due_dates FROM docflow_app;

CREATE TABLE order_document_links (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id UUID NOT NULL REFERENCES companies(id),
    purchase_order_id UUID NOT NULL,
    document_id UUID NOT NULL,
    linked_by UUID NOT NULL,
    linked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_order_document_links_company_id UNIQUE (company_id, id),
    CONSTRAINT uq_order_document_links_pair
        UNIQUE (company_id, purchase_order_id, document_id),
    CONSTRAINT fk_order_document_links_order
        FOREIGN KEY (company_id, purchase_order_id) REFERENCES purchase_orders(company_id, id),
    CONSTRAINT fk_order_document_links_document
        FOREIGN KEY (company_id, document_id) REFERENCES documents(company_id, id),
    CONSTRAINT fk_order_document_links_linked_by
        FOREIGN KEY (company_id, linked_by) REFERENCES users(company_id, id)
);
CREATE INDEX ix_order_document_links_document
    ON order_document_links(company_id, document_id);
SELECT docflow_secure_tenant_table('public.order_document_links'::regclass);
REVOKE UPDATE, DELETE ON order_document_links FROM docflow_app;

-- migrate:down

DROP TABLE order_document_links;
DROP TABLE invoice_due_dates;
