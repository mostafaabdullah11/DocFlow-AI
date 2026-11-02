from conftest import mkdoc,mkinvoice,mkpo,require_failure,unique


def pair(db,t):
    inv=mkinvoice(db,t['a'],mkdoc(db,t['a'],t['ua']))
    po=mkpo(db,t['a'],mkdoc(db,t['a'],t['ua'],kind='PO'))
    return inv,po


def test_valid_match_with_json(db,tenants):
    inv,po=pair(db,tenants)
    db.execute("INSERT INTO po_matches(company_id,invoice_id,purchase_order_id,result,differences,created_by) VALUES (%s,%s,%s,'HAS_DIFFERENCES',%s::jsonb,%s)",(tenants['a'],inv,po,'{"price": 5}',tenants['ua']))
    assert db.execute('SELECT differences->>\'price\' FROM po_matches WHERE invoice_id=%s',(inv,)).fetchone()[0]=='5'


def test_duplicate_pair_and_bad_result(db,tenants):
    inv,po=pair(db,tenants)
    db.execute("INSERT INTO po_matches(company_id,invoice_id,purchase_order_id,result) VALUES (%s,%s,%s,'MATCHED')",(tenants['a'],inv,po))
    require_failure(db,"INSERT INTO po_matches(company_id,invoice_id,purchase_order_id,result) VALUES (%s,%s,%s,'MATCHED')",(tenants['a'],inv,po),'23505')
    require_failure(db,"INSERT INTO po_matches(company_id,invoice_id,purchase_order_id,result) VALUES (%s,%s,%s,'BAD')",(tenants['a'],inv,unique()),'23514')


def test_cross_tenant_and_missing_invoice(db,tenants):
    inv,po=pair(db,tenants)
    require_failure(db,"INSERT INTO po_matches(company_id,invoice_id,purchase_order_id,result) VALUES (%s,%s,%s,'MATCHED')",(tenants['b'],inv,po),'23503')
    require_failure(db,"INSERT INTO po_matches(company_id,invoice_id,purchase_order_id,result) VALUES (%s,%s,%s,'MATCHED')",(tenants['a'],unique(),po),'23503')
