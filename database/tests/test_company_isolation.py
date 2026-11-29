from conftest import mkdoc,mkinvoice,mkpo,require_failure


def test_tenant_a_cannot_reference_tenant_b_resources(db,tenants):
    docb=mkdoc(db,tenants['b'],tenants['ub'])
    require_failure(db,'INSERT INTO invoices(company_id,document_id) VALUES (%s,%s)',(tenants['a'],docb),'23503')
    doca=mkdoc(db,tenants['a'],tenants['ua'])
    inva=mkinvoice(db,tenants['a'],doca)
    require_failure(db,'INSERT INTO invoice_items(company_id,invoice_id,line_no) VALUES (%s,%s,1)',(tenants['b'],inva),'23503')


def test_operators_must_filter_reads_by_company(db,tenants):
    docb=mkdoc(db,tenants['b'],tenants['ub'])
    assert db.execute('SELECT count(*) FROM documents WHERE company_id=%s',(tenants['a'],)).fetchone()[0]==0
    assert db.execute('SELECT count(*) FROM documents WHERE company_id=%s',(tenants['b'],)).fetchone()[0]==1
    # Note: FK isolation does NOT provide read isolation. Backend must filter and authorize,
    # or enable RLS with careful role configuration. Deliberately documented as out of scope.
