-- migrate:up

CREATE TABLE suppliers (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 display_name TEXT NOT NULL CHECK(btrim(display_name)<>''),
 normalized_key TEXT NOT NULL CHECK(btrim(normalized_key)<>''),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id), UNIQUE(company_id,normalized_key)
);
ALTER TABLE invoices ADD COLUMN supplier_id UUID,
 ADD CONSTRAINT fk_invoices_supplier FOREIGN KEY(company_id,supplier_id) REFERENCES suppliers(company_id,id);
ALTER TABLE purchase_orders ADD COLUMN supplier_id UUID,
 ADD CONSTRAINT fk_purchase_orders_supplier FOREIGN KEY(company_id,supplier_id) REFERENCES suppliers(company_id,id);
-- Conservative exact normalized matching, no fuzzy merging of potentially different suppliers.
INSERT INTO suppliers(company_id,display_name,normalized_key)
SELECT company_id,min(supplier_name),lower(btrim(supplier_name))
FROM (
 SELECT company_id,supplier_name FROM invoices WHERE btrim(coalesce(supplier_name,''))<>''
 UNION ALL
 SELECT company_id,supplier_name FROM purchase_orders WHERE btrim(coalesce(supplier_name,''))<>''
) s GROUP BY company_id,lower(btrim(supplier_name));
UPDATE invoices i SET supplier_id=s.id FROM suppliers s
WHERE i.company_id=s.company_id AND lower(btrim(i.supplier_name))=s.normalized_key;
UPDATE purchase_orders p SET supplier_id=s.id FROM suppliers s
WHERE p.company_id=s.company_id AND lower(btrim(p.supplier_name))=s.normalized_key;
SELECT docflow_secure_tenant_table('public.suppliers'::regclass);

-- migrate:down

ALTER TABLE invoices DROP CONSTRAINT fk_invoices_supplier, DROP COLUMN supplier_id;
ALTER TABLE purchase_orders DROP CONSTRAINT fk_purchase_orders_supplier, DROP COLUMN supplier_id;
DROP TABLE suppliers;
