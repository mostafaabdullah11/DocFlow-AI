from conftest import mkdoc, mkpo, require_failure, unique


def test_valid_purchase_order_and_item(db,tenants):
    po=mkpo(db,tenants['a'],mkdoc(db,tenants['a'],tenants['ua'],kind='PO'))
    db.execute("INSERT INTO po_items(company_id,purchase_order_id,line_no,description,quantity,unit_price,line_total) VALUES(%s,%s,1,'Widget',100,50,5000)",(tenants['a'],po))
    assert db.execute('SELECT count(*) FROM po_items WHERE purchase_order_id=%s',(po,)).fetchone()[0]==1


def test_duplicate_po_line(db,tenants):
    po=mkpo(db,tenants['a'],mkdoc(db,tenants['a'],tenants['ua'],kind='PO'))
    db.execute('INSERT INTO po_items(company_id,purchase_order_id,line_no) VALUES(%s,%s,1)',(tenants['a'],po))
    require_failure(db,'INSERT INTO po_items(company_id,purchase_order_id,line_no) VALUES(%s,%s,1)',(tenants['a'],po),'23505')


def test_po_wrong_type_and_cross_tenant(db,tenants):
    doc=mkdoc(db,tenants['a'],tenants['ua'])
    require_failure(db,'INSERT INTO purchase_orders(company_id,document_id) VALUES(%s,%s)',(tenants['a'],doc),'23514')
    good=mkdoc(db,tenants['a'],tenants['ua'],kind='PO')
    require_failure(db,'INSERT INTO purchase_orders(company_id,document_id) VALUES(%s,%s)',(tenants['b'],good),'23503')
    po=mkpo(db,tenants['a'],good)
    require_failure(db,'INSERT INTO po_items(company_id,purchase_order_id,line_no) VALUES(%s,%s,1)',(tenants['b'],po),'23503')
    require_failure(db,'INSERT INTO po_items(company_id,purchase_order_id,line_no) VALUES(%s,%s,1)',(tenants['a'],unique()),'23503')


def test_document_type_protected_after_insert(db,tenants):
    doc=mkdoc(db,tenants['a'],tenants['ua'],kind='PO')
    mkpo(db,tenants['a'],doc)
    require_failure(db,"UPDATE documents SET doc_type='INVOICE' WHERE id=%s",(doc,),'23514')
