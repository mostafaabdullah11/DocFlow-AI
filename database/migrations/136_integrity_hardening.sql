-- migrate:up


-- Preserve posted allocations and prevent silently hiding financial history.
CREATE FUNCTION docflow_posted_allocation_immutable() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 IF OLD.state='POSTED' THEN
   RAISE EXCEPTION 'Posted allocation is immutable; create compensating ledger entry' USING ERRCODE='23514';
 END IF;
 RETURN COALESCE(NEW,OLD);
END;
$$;
CREATE TRIGGER trg_posted_allocation_immutable BEFORE UPDATE OR DELETE ON invoice_po_line_allocations
FOR EACH ROW EXECUTE FUNCTION docflow_posted_allocation_immutable();

CREATE FUNCTION docflow_po_version_financial_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE net_gross NUMERIC(18,2);
BEGIN
 IF OLD.is_effective AND NOT NEW.is_effective THEN
  SELECT coalesce(sum(signed_gross),0) INTO net_gross FROM reconciliation_events
   WHERE company_id=OLD.company_id AND po_version_id=OLD.id;
  IF net_gross<>0 THEN
   RAISE EXCEPTION 'Cannot supersede PO version with un-reversed ledger balance: %', net_gross USING ERRCODE='23514';
  END IF;
 END IF;
 RETURN NEW;
END;
$$;
CREATE TRIGGER trg_po_version_financial_guard BEFORE UPDATE OF is_effective ON po_versions
FOR EACH ROW EXECUTE FUNCTION docflow_po_version_financial_guard();

CREATE OR REPLACE FUNCTION docflow_allocation_post_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE v_currency TEXT;
    v_effective BOOLEAN;
    v_decision TEXT;
    v_invoice UUID;
    v_decision_invoice UUID;
    v_decision_po_version UUID;
    v_source_currency TEXT;
BEGIN
 IF NEW.state='POSTED' THEN
  SELECT v.currency,v.is_effective INTO v_currency,v_effective
  FROM po_version_lines l JOIN po_versions v ON v.company_id=l.company_id AND v.id=l.po_version_id
  WHERE l.company_id=NEW.company_id AND l.id=NEW.po_version_line_id FOR UPDATE OF v;
  IF NOT FOUND OR NOT v_effective OR v_currency<>NEW.currency THEN
   RAISE EXCEPTION 'Allocation requires active PO version and matching currency' USING ERRCODE='23514';
  END IF;
  IF NEW.invoice_item_id IS NOT NULL THEN
   SELECT i.id,i.currency INTO v_invoice,v_source_currency FROM invoice_items l
    JOIN invoices i ON i.company_id=l.company_id AND i.id=l.invoice_id
    WHERE l.company_id=NEW.company_id AND l.id=NEW.invoice_item_id;
  ELSE
   SELECT cn.source_invoice_id,cn.currency INTO v_invoice,v_source_currency
   FROM credit_note_lines cl JOIN credit_notes cn ON cn.company_id=cl.company_id AND cn.id=cl.credit_note_id
   WHERE cl.company_id=NEW.company_id AND cl.id=NEW.credit_note_line_id;
  END IF;
  IF v_source_currency IS DISTINCT FROM NEW.currency THEN
   RAISE EXCEPTION 'Source line currency mismatch' USING ERRCODE='23514';
  END IF;
  SELECT decision,invoice_id,po_version_id INTO v_decision,v_decision_invoice,v_decision_po_version
   FROM matching_decisions WHERE company_id=NEW.company_id AND id=NEW.matching_decision_id;
  IF v_decision NOT IN ('CONFIRM','MANUAL') OR v_decision IS NULL
     OR v_decision_invoice IS DISTINCT FROM v_invoice
     OR v_decision_po_version IS DISTINCT FROM
      (SELECT po_version_id FROM po_version_lines WHERE id=NEW.po_version_line_id AND company_id=NEW.company_id) THEN
   RAISE EXCEPTION 'Human matching decision must match source invoice and current PO version' USING ERRCODE='23514';
  END IF;
 END IF;
 RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION docflow_ledger_post_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE v_version UUID;
    v_currency CHAR(3);
    v_is_effective BOOLEAN;
    v_state TEXT;
    v_invoice_item UUID;
    v_credit_item UUID;
    v_net NUMERIC(14,2);
    v_discount NUMERIC(14,2);
    v_tax NUMERIC(14,2);
    v_gross NUMERIC(14,2);
    v_doc_status TEXT;
BEGIN
 SELECT pv.id,pv.currency,pv.is_effective,a.state,a.invoice_item_id,a.credit_note_line_id,
 a.net_amount,a.discount_amount,a.tax_amount,a.gross_amount
 INTO v_version,v_currency,v_is_effective,v_state,v_invoice_item,v_credit_item,
 v_net,v_discount,v_tax,v_gross
 FROM invoice_po_line_allocations a
 JOIN po_version_lines l ON l.company_id=a.company_id AND l.id=a.po_version_line_id
 JOIN po_versions pv ON pv.company_id=l.company_id AND pv.id=l.po_version_id
 WHERE a.company_id=NEW.company_id AND a.id=NEW.allocation_id
 FOR UPDATE OF pv;
 IF NOT FOUND OR v_version<>NEW.po_version_id OR v_currency<>NEW.currency
 OR NOT v_is_effective OR v_state<>'POSTED' THEN
  RAISE EXCEPTION 'Only authorised allocation on effective PO version can post' USING ERRCODE='23514';
 END IF;
 IF NEW.event_kind='INVOICE' THEN
  SELECT d.status INTO v_doc_status FROM invoice_items l
   JOIN invoices i ON i.company_id=l.company_id AND i.id=l.invoice_id
   JOIN documents d ON d.company_id=i.company_id AND d.id=i.document_id
   WHERE l.company_id=NEW.company_id AND l.id=v_invoice_item;
  IF v_invoice_item IS NULL OR v_doc_status IS DISTINCT FROM 'APPROVED'
   OR NEW.signed_net<>v_net OR NEW.signed_discount<>v_discount
   OR NEW.signed_tax<>v_tax OR NEW.signed_gross<>v_gross OR NEW.signed_quantity<0 THEN
    RAISE EXCEPTION 'Unapproved or inconsistent invoice posting' USING ERRCODE='23514';
  END IF;
 ELSIF NEW.event_kind='CREDIT' THEN
  SELECT d.status INTO v_doc_status FROM credit_note_lines l
   JOIN credit_notes cn ON cn.company_id=l.company_id AND cn.id=l.credit_note_id
   JOIN documents d ON d.company_id=cn.company_id AND d.id=cn.document_id
   WHERE l.company_id=NEW.company_id AND l.id=v_credit_item;
  IF v_credit_item IS NULL OR v_doc_status IS DISTINCT FROM 'APPROVED'
   OR NEW.signed_net<>-v_net OR NEW.signed_discount<>-v_discount
   OR NEW.signed_tax<>-v_tax OR NEW.signed_gross<>-v_gross OR NEW.signed_quantity>0 THEN
    RAISE EXCEPTION 'Unapproved or inconsistent credit posting' USING ERRCODE='23514';
  END IF;
 END IF;
 RETURN NEW;
END;
$$;

-- migrate:down

DROP TRIGGER trg_po_version_financial_guard ON po_versions;
DROP FUNCTION docflow_po_version_financial_guard();
DROP TRIGGER trg_posted_allocation_immutable ON invoice_po_line_allocations;
DROP FUNCTION docflow_posted_allocation_immutable();
-- Restore previous trigger contracts for true backwards-compatible rollback.
CREATE OR REPLACE FUNCTION docflow_allocation_post_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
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

CREATE OR REPLACE FUNCTION docflow_ledger_post_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE v_version UUID;
    v_currency CHAR(3);
    v_is_effective BOOLEAN;
    v_state TEXT;
BEGIN
 SELECT pv.id,pv.currency,pv.is_effective,a.state INTO v_version,v_currency,v_is_effective,v_state
 FROM invoice_po_line_allocations a
 JOIN po_version_lines l ON l.company_id=a.company_id AND l.id=a.po_version_line_id
 JOIN po_versions pv ON pv.company_id=l.company_id AND pv.id=l.po_version_id
 WHERE a.company_id=NEW.company_id AND a.id=NEW.allocation_id
 FOR UPDATE OF pv;
 IF NOT FOUND OR v_version<>NEW.po_version_id OR v_currency<>NEW.currency
   OR NOT v_is_effective OR v_state<>'POSTED' THEN
  RAISE EXCEPTION 'Ledger event requires authorised posted allocation on active version/currency' USING ERRCODE='23514';
 END IF;
 IF NEW.event_kind='INVOICE' AND (NEW.signed_net<0 OR NEW.signed_quantity<0) THEN
  RAISE EXCEPTION 'Invoice ledger event must be nonnegative' USING ERRCODE='23514';
 END IF;
 IF NEW.event_kind='CREDIT' AND (NEW.signed_net>0 OR NEW.signed_quantity>0) THEN
  RAISE EXCEPTION 'Credit ledger event must be nonpositive' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END;
$$;
