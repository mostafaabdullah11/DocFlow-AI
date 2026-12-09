-- migrate:up

-- Cross-tenant foreign keys for legacy invoice line identities.
ALTER TABLE invoice_items ADD CONSTRAINT uq_invoice_items_company_id UNIQUE(company_id,id);
CREATE TABLE matching_candidates (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 invoice_id UUID NOT NULL,
 po_version_id UUID NOT NULL,
 model_version TEXT NOT NULL,
 rule_features JSONB NOT NULL DEFAULT '{}'::jsonb,
 semantic_features JSONB NOT NULL DEFAULT '{}'::jsonb,
 calibrated_score NUMERIC(4,3) NOT NULL CHECK(calibrated_score BETWEEN 0 AND 1),
 runner_up_gap NUMERIC(4,3) CHECK(runner_up_gap BETWEEN 0 AND 1),
 conflict_flags TEXT[] NOT NULL DEFAULT '{}',
 immutable_evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id),
 FOREIGN KEY(company_id,invoice_id) REFERENCES invoices(company_id,id),
 FOREIGN KEY(company_id,po_version_id) REFERENCES po_versions(company_id,id)
);
CREATE TABLE matching_decisions (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 candidate_id UUID,
 invoice_id UUID NOT NULL,
 po_version_id UUID NOT NULL,
 decision TEXT NOT NULL CHECK(decision IN ('CONFIRM','REJECT','MANUAL')),
 actor_user_id UUID NOT NULL,
 document_revision INTEGER NOT NULL CHECK(document_revision>0),
 note TEXT,
 idempotency_key TEXT NOT NULL,
 decided_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id), UNIQUE(company_id,idempotency_key),
 FOREIGN KEY(company_id,candidate_id) REFERENCES matching_candidates(company_id,id),
 FOREIGN KEY(company_id,invoice_id) REFERENCES invoices(company_id,id),
 FOREIGN KEY(company_id,po_version_id) REFERENCES po_versions(company_id,id),
 FOREIGN KEY(company_id,actor_user_id) REFERENCES users(company_id,id)
);
CREATE TABLE credit_notes (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 document_id UUID NOT NULL,
 source_invoice_id UUID,
 credit_number TEXT,
 currency CHAR(3) NOT NULL CHECK(currency ~ '^[A-Z]{3}$'),
 total_amount NUMERIC(14,2) NOT NULL CHECK(total_amount>=0),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id), UNIQUE(company_id,document_id),
 FOREIGN KEY(company_id,document_id) REFERENCES documents(company_id,id),
 FOREIGN KEY(company_id,source_invoice_id) REFERENCES invoices(company_id,id)
);
CREATE TABLE credit_note_lines (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 credit_note_id UUID NOT NULL,
 line_no INTEGER NOT NULL CHECK(line_no>0),
 description TEXT,
 quantity NUMERIC(18,3) NOT NULL CHECK(quantity>=0),
 net_amount NUMERIC(14,2) NOT NULL CHECK(net_amount>=0),
 tax_amount NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK(tax_amount>=0),
 UNIQUE(company_id,id),UNIQUE(company_id,credit_note_id,line_no),
 FOREIGN KEY(company_id,credit_note_id) REFERENCES credit_notes(company_id,id)
);
CREATE TABLE invoice_po_line_allocations (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 invoice_item_id UUID,
 credit_note_line_id UUID,
 po_version_line_id UUID NOT NULL,
 matching_decision_id UUID,
 state TEXT NOT NULL DEFAULT 'DRAFT' CHECK(state IN ('DRAFT','POSTED','SUPERSEDED')),
 quantity NUMERIC(18,3) NOT NULL CHECK(quantity>0),
 uom TEXT NOT NULL,
 net_amount NUMERIC(14,2) NOT NULL CHECK(net_amount>=0),
 discount_amount NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK(discount_amount>=0),
 tax_amount NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK(tax_amount>=0),
 gross_amount NUMERIC(14,2) NOT NULL,
 currency CHAR(3) NOT NULL CHECK(currency ~ '^[A-Z]{3}$'),
 authorized_by UUID,
 authorized_at TIMESTAMPTZ,
 idempotency_key TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id), UNIQUE(company_id,idempotency_key),
 FOREIGN KEY(company_id,invoice_item_id) REFERENCES invoice_items(company_id,id),
 FOREIGN KEY(company_id,credit_note_line_id) REFERENCES credit_note_lines(company_id,id),
 FOREIGN KEY(company_id,po_version_line_id) REFERENCES po_version_lines(company_id,id),
 FOREIGN KEY(company_id,matching_decision_id) REFERENCES matching_decisions(company_id,id),
 FOREIGN KEY(company_id,authorized_by) REFERENCES users(company_id,id),
 CONSTRAINT ck_allocation_one_source CHECK((invoice_item_id IS NOT NULL) <> (credit_note_line_id IS NOT NULL)),
 CONSTRAINT ck_allocation_money CHECK(gross_amount=net_amount-discount_amount+tax_amount),
 CONSTRAINT ck_allocation_authorized CHECK(state<>'POSTED' OR (authorized_by IS NOT NULL AND authorized_at IS NOT NULL AND matching_decision_id IS NOT NULL))
);
CREATE UNIQUE INDEX ux_allocation_posted_invoice_pair ON invoice_po_line_allocations(company_id,invoice_item_id,po_version_line_id) WHERE state='POSTED' AND invoice_item_id IS NOT NULL;
CREATE UNIQUE INDEX ux_allocation_posted_credit_pair ON invoice_po_line_allocations(company_id,credit_note_line_id,po_version_line_id) WHERE state='POSTED' AND credit_note_line_id IS NOT NULL;
CREATE INDEX ix_allocation_po_line ON invoice_po_line_allocations(company_id,po_version_line_id,state);
CREATE INDEX ix_allocation_invoice_line ON invoice_po_line_allocations(company_id,invoice_item_id,state);
-- Posting is a human-authorized operation. Validate currency, version and decision.
CREATE FUNCTION docflow_allocation_post_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE v_currency TEXT;
    v_effective BOOLEAN;
    v_decision TEXT;
BEGIN
 IF NEW.state='POSTED' THEN
  SELECT v.currency,v.is_effective INTO v_currency,v_effective
  FROM po_version_lines l JOIN po_versions v ON v.company_id=l.company_id AND v.id=l.po_version_id
  WHERE l.company_id=NEW.company_id AND l.id=NEW.po_version_line_id FOR UPDATE OF v;
  IF NOT FOUND OR NOT v_effective OR v_currency<>NEW.currency THEN
   RAISE EXCEPTION 'Allocation requires matching active PO version/currency' USING ERRCODE='23514';
  END IF;
  SELECT decision INTO v_decision FROM matching_decisions
   WHERE company_id=NEW.company_id AND id=NEW.matching_decision_id;
  IF v_decision NOT IN ('CONFIRM','MANUAL') OR v_decision IS NULL THEN
   RAISE EXCEPTION 'A human confirmation is required' USING ERRCODE='23514';
  END IF;
 END IF;
 RETURN NEW;
END;
$$;
CREATE TRIGGER trg_allocation_post_guard BEFORE INSERT OR UPDATE ON invoice_po_line_allocations
FOR EACH ROW EXECUTE FUNCTION docflow_allocation_post_guard();
SELECT docflow_secure_tenant_table('public.matching_candidates'::regclass);
SELECT docflow_secure_tenant_table('public.matching_decisions'::regclass);
SELECT docflow_secure_tenant_table('public.credit_notes'::regclass);
SELECT docflow_secure_tenant_table('public.credit_note_lines'::regclass);
SELECT docflow_secure_tenant_table('public.invoice_po_line_allocations'::regclass);

-- migrate:down

DROP TABLE invoice_po_line_allocations;
DROP FUNCTION docflow_allocation_post_guard();
DROP TABLE matching_decisions;
DROP TABLE matching_candidates;
DROP TABLE credit_note_lines;
DROP TABLE credit_notes;
ALTER TABLE invoice_items DROP CONSTRAINT uq_invoice_items_company_id;
