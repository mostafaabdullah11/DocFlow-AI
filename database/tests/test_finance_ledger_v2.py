"""Exact decimal PO/credit/partial invoicing financial invariants."""
from decimal import Decimal
from uuid import uuid4
from datetime import datetime, timezone

from conftest import mkdoc, mkinvoice, mkpo, require_failure


def build_po(db, tenants):
    company, user = tenants['a'], tenants['ua']
    doc = mkdoc(db, company, user, kind='PO')
    po = mkpo(db, company, doc, total_amount='500000.00')
    ver = db.execute("""INSERT INTO po_versions
      (company_id,purchase_order_id,version_no,status,is_effective,effective_at,currency,created_by)
      VALUES(%s,%s,1,'EFFECTIVE',true,now(),'EGP',%s) RETURNING id""",
      (company,po,user)).fetchone()[0]
    line = db.execute("""INSERT INTO po_version_lines
      (company_id,po_version_id,line_no,description,uom,quantity,unit_price)
      VALUES(%s,%s,1,'Steel gates','EA',5,100000) RETURNING id""",
      (company,ver)).fetchone()[0]
    return company,user,po,ver,line


def post_invoice(db, company, user, version, po_line, amount, idempotency):
    doc = mkdoc(db,company,user,status='APPROVED',approved_by=user,
                approved_at=datetime.now(timezone.utc))
    invoice = mkinvoice(db,company,doc,total_amount=str(amount),currency='EGP')
    item = db.execute("""INSERT INTO invoice_items
      (company_id,invoice_id,line_no,description,quantity,unit_price,line_total)
      VALUES(%s,%s,1,'Steel gates',%s,100000,%s) RETURNING id""",
      (company,invoice,Decimal(str(amount))/Decimal('100000'),amount)).fetchone()[0]
    decision = db.execute("""INSERT INTO matching_decisions
      (company_id,invoice_id,po_version_id,decision,actor_user_id,document_revision,idempotency_key)
      VALUES(%s,%s,%s,'CONFIRM',%s,1,%s) RETURNING id""",
      (company,invoice,version,user,idempotency+'-decision')).fetchone()[0]
    alloc = db.execute("""INSERT INTO invoice_po_line_allocations
      (company_id,invoice_item_id,po_version_line_id,matching_decision_id,state,quantity,uom,
       net_amount,gross_amount,currency,authorized_by,authorized_at,idempotency_key)
      VALUES(%s,%s,%s,%s,'POSTED',%s,'EA',%s,%s,'EGP',%s,now(),%s) RETURNING id""",
      (company,item,po_line,decision,Decimal(str(amount))/Decimal('100000'),amount,amount,user,idempotency+'-alloc')).fetchone()[0]
    params = (company,idempotency+'-event',version,alloc,Decimal(str(amount))/Decimal('100000'),amount,amount,user,uuid4())
    sql = """INSERT INTO reconciliation_events
      (company_id,source_event_id,po_version_id,allocation_id,event_kind,signed_quantity,
       signed_net,signed_gross,currency,actor_user_id,correlation_id)
      VALUES(%s,%s,%s,%s,'INVOICE',%s,%s,%s,'EGP',%s,%s)"""
    db.execute(sql,params)
    return invoice,sql,params


def test_split_invoice_po_balances_and_duplicate_replay(db, tenants):
    c,u,po,v,line = build_po(db,tenants)
    _,sql,params = post_invoice(db,c,u,v,line,Decimal('150000.00'),'split1')
    post_invoice(db,c,u,v,line,Decimal('200000.00'),'split2')
    ordered,invoiced,remaining,progress = db.execute(
        'SELECT ordered_gross,invoiced_gross,remaining_gross,invoicing_progress FROM v_po_balance WHERE po_version_id=%s', (v,)).fetchone()
    assert (ordered,invoiced,remaining,progress)==(Decimal('500000.00'),Decimal('350000.00'),Decimal('150000.00'),Decimal('0.7000'))
    require_failure(db,sql,params,'23505')


def test_ledger_immutable_and_overinvoice_visibility(db, tenants):
    c,u,po,v,line = build_po(db,tenants)
    post_invoice(db,c,u,v,line,Decimal('600000.00'),'overinvoice')
    assert db.execute('SELECT remaining_gross FROM v_po_balance WHERE po_version_id=%s', (v,)).fetchone()[0] == Decimal('-100000.00')
    require_failure(db,"DELETE FROM reconciliation_events WHERE company_id=%s",(c,), '23514')


def test_credit_reduces_posted_po_amount(db, tenants):
    c,u,po,v,line=build_po(db,tenants)
    invoice,_,_ = post_invoice(db,c,u,v,line,Decimal('200000.00'),'credit-base')
    doc = mkdoc(db,c,u,kind='CREDIT_NOTE',status='APPROVED',approved_by=u,approved_at=datetime.now(timezone.utc))
    credit = db.execute("INSERT INTO credit_notes(company_id,document_id,source_invoice_id,currency,total_amount) VALUES(%s,%s,%s,'EGP',50000) RETURNING id",(c,doc,invoice)).fetchone()[0]
    cline = db.execute("INSERT INTO credit_note_lines(company_id,credit_note_id,line_no,quantity,net_amount) VALUES(%s,%s,1,0.5,50000) RETURNING id",(c,credit)).fetchone()[0]
    decision = db.execute("INSERT INTO matching_decisions(company_id,invoice_id,po_version_id,decision,actor_user_id,document_revision,idempotency_key) VALUES(%s,%s,%s,'CONFIRM',%s,1,'credit-decision') RETURNING id",(c,invoice,v,u)).fetchone()[0]
    allocation = db.execute("""INSERT INTO invoice_po_line_allocations(company_id,credit_note_line_id,po_version_line_id,matching_decision_id,state,quantity,uom,net_amount,gross_amount,currency,authorized_by,authorized_at,idempotency_key)
      VALUES(%s,%s,%s,%s,'POSTED',0.5,'EA',50000,50000,'EGP',%s,now(),'credit-allocation') RETURNING id""",
      (c,cline,line,decision,u)).fetchone()[0]
    db.execute("""INSERT INTO reconciliation_events(company_id,source_event_id,po_version_id,allocation_id,event_kind,signed_quantity,signed_net,signed_gross,currency,actor_user_id,correlation_id)
      VALUES(%s,'credit-event',%s,%s,'CREDIT',-0.5,-50000,-50000,'EGP',%s,%s)""",
      (c,v,allocation,u,uuid4()))
    assert db.execute('SELECT invoiced_gross FROM v_po_balance WHERE po_version_id=%s',(v,)).fetchone()[0]==Decimal('150000.00')
    assert db.execute('SELECT outstanding_gross FROM v_invoice_outstanding WHERE invoice_id=%s',(invoice,)).fetchone()[0]==Decimal('150000.00')


def test_payment_reduces_outstanding_only_with_evidence(db, tenants):
    c,u,po,v,line=build_po(db,tenants)
    invoice,_,_ = post_invoice(db,c,u,v,line,Decimal('150000.00'),'paid-case')
    require_failure(db,"INSERT INTO payment_events(company_id,invoice_id,amount,currency,paid_at,authorised_by,verified_evidence_ref,idempotency_key) VALUES(%s,%s,20000,'USD',now(),%s,'Bank verified','payment-wrong')", (c,invoice,u),'23514')
    db.execute("INSERT INTO payment_events(company_id,invoice_id,amount,currency,paid_at,authorised_by,verified_evidence_ref,idempotency_key) VALUES(%s,%s,20000,'EGP',now(),%s,'Bank statement reference','payment-valid')", (c,invoice,u))
    assert db.execute('SELECT outstanding_gross FROM v_invoice_outstanding WHERE invoice_id=%s',(invoice,)).fetchone()[0]==Decimal('130000.00')
