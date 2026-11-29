from conftest import mkdoc, mkinvoice, require_failure, unique


def test_valid_invoice_and_item(db,tenants):
    invoice=mkinvoice(db,tenants['a'],mkdoc(db,tenants['a'],tenants['ua']))
    db.execute("INSERT INTO invoice_items(company_id,invoice_id,line_no,description,quantity,unit_price,line_total) VALUES(%s,%s,1,'Item',2,50,100)",(tenants['a'],invoice))
    assert db.execute('SELECT count(*) FROM invoice_items WHERE invoice_id=%s',(invoice,)).fetchone()[0]==1


def test_duplicate_invoice_number_is_allowed(db,tenants):
    for _ in range(2):
        mkinvoice(db,tenants['a'],mkdoc(db,tenants['a'],tenants['ua']),invoice_number='DUP-25',supplier_name='Same')
    assert db.execute("SELECT count(*) FROM invoices WHERE invoice_number='DUP-25'").fetchone()[0]==2


def test_duplicate_line_rejected(db,tenants):
    inv=mkinvoice(db,tenants['a'],mkdoc(db,tenants['a'],tenants['ua']))
    db.execute('INSERT INTO invoice_items(company_id,invoice_id,line_no) VALUES(%s,%s,1)',(tenants['a'],inv))
    require_failure(db,'INSERT INTO invoice_items(company_id,invoice_id,line_no) VALUES(%s,%s,1)',(tenants['a'],inv),'23505')


def test_bad_parent_and_tenant(db,tenants):
    doc=mkdoc(db,tenants['a'],tenants['ua'])
    require_failure(db,'INSERT INTO invoices(company_id,document_id) VALUES(%s,%s)',(tenants['b'],doc),'23503')
    require_failure(db,'INSERT INTO invoice_items(company_id,invoice_id,line_no) VALUES(%s,%s,1)',(tenants['a'],unique()),'23503')
    inv=mkinvoice(db,tenants['a'],doc)
    require_failure(db,'INSERT INTO invoice_items(company_id,invoice_id,line_no) VALUES(%s,%s,1)',(tenants['b'],inv),'23503')


def test_invoice_cannot_use_po_document(db,tenants):
    doc=mkdoc(db,tenants['a'],tenants['ua'],kind='PO')
    require_failure(db,'INSERT INTO invoices(company_id,document_id) VALUES(%s,%s)',(tenants['a'],doc),'23514')


def test_financial_mismatch_is_storable(db,tenants):
    inv=mkinvoice(db,tenants['a'],mkdoc(db,tenants['a'],tenants['ua']),subtotal='100.00',tax_amount='14',total_amount='999')
    assert db.execute('SELECT total_amount FROM invoices WHERE id=%s',(inv,)).fetchone()[0]==999
