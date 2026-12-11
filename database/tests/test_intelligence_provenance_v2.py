"""Supplier, evidence, provenance and ETA contracts."""
from uuid import uuid4

from conftest import mkdoc, mkinvoice, require_failure


def test_tenant_supplier_link(db, tenants):
    a, b = tenants['a'], tenants['b']
    s = db.execute("INSERT INTO suppliers(company_id,display_name,normalized_key) VALUES(%s,'Vendor A','vendor a') RETURNING id", (a,)).fetchone()[0]
    doc = mkdoc(db, b, tenants['ub'])
    invoice = mkinvoice(db, b, doc)
    require_failure(db, 'UPDATE invoices SET supplier_id=%s WHERE id=%s', (s, invoice), '23503')


def test_evidence_bbox_range_rejected(db, tenants):
    doc = mkdoc(db, tenants['a'], tenants['ua'])
    require_failure(db, "INSERT INTO extraction_evidence(company_id,document_id,target,field_name,page,bbox_x0,bbox_y0,bbox_x1,bbox_y1) VALUES(%s,%s,'FIELD','total',1,0.9,0.1,0.1,0.8)",
                    (tenants['a'], doc), '23514')


def test_source_link_rejects_foreign_message(db, tenants):
    a, b = tenants['a'], tenants['b']
    con = db.execute("INSERT INTO external_connections(company_id,provider,account_label,consented_by) VALUES(%s,'GMAIL','test account',%s) RETURNING id", (a, tenants['ua'])).fetchone()[0]
    msg = db.execute("INSERT INTO email_messages(company_id,connection_id,provider_message_id) VALUES(%s,%s,'provider-id') RETURNING id", (a,con)).fetchone()[0]
    doc = mkdoc(db, b, tenants['ub'])
    require_failure(db, "INSERT INTO source_links(company_id,document_id,source_kind,source_id) VALUES(%s,%s,'EMAIL_MESSAGE',%s)", (b,doc,msg), '23503')


def test_email_message_retry_deduplicated(db, tenants):
    a = tenants['a']
    con = db.execute("INSERT INTO external_connections(company_id,provider,account_label,consented_by) VALUES(%s,'GMAIL','retry mailbox',%s) RETURNING id", (a, tenants['ua'])).fetchone()[0]
    insert = "INSERT INTO email_messages(company_id,connection_id,provider_message_id) VALUES(%s,%s,'message-42')"
    db.execute(insert, (a,con))
    require_failure(db, insert, (a,con), '23505')


def test_po_effective_version_is_unique(db, tenants):
    from conftest import mkpo
    a = tenants['a']; ua = tenants['ua']
    doc = mkdoc(db,a,ua,kind='PO'); po = mkpo(db,a,doc)
    statement = "INSERT INTO po_versions(company_id,purchase_order_id,version_no,status,is_effective,effective_at,currency,created_by) VALUES(%s,%s,%s,'EFFECTIVE',true,now(),'EGP',%s)"
    db.execute(statement, (a,po,1,ua))
    require_failure(db, statement, (a,po,2,ua), '23505')


def test_eta_external_status_idempotency(db, tenants):
    a = tenants['a']
    record = db.execute("INSERT INTO external_invoice_records(company_id,authority,official_uuid,reported_currency,record_type,external_status) VALUES(%s,'ETA',%s,'EGP','INVOICE','VALID') RETURNING id", (a,str(uuid4()))).fetchone()[0]
    insert = "INSERT INTO external_invoice_status_events(company_id,external_invoice_record_id,provider_event_key,new_status) VALUES(%s,%s,'status-v1','VALID')"
    db.execute(insert,(a,record))
    require_failure(db,insert,(a,record),'23505')
