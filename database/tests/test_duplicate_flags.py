from conftest import mkdoc,require_failure,unique


def docs(db,t):
    return (mkdoc(db,t['a'],t['ua']),mkdoc(db,t['a'],t['ua']))


def test_valid_unresolved_and_confirmed(db,tenants):
    a,b=docs(db,tenants)
    db.execute("INSERT INTO duplicate_flags(company_id,document_id,matched_document_id,basis) VALUES(%s,%s,%s,'SAME_FILE')",(tenants['a'],a,b))
    assert db.execute('SELECT resolution FROM duplicate_flags WHERE document_id=%s',(a,)).fetchone()[0]=='UNRESOLVED'
    db.execute("UPDATE duplicate_flags SET resolution='CONFIRMED',resolved_by=%s,resolved_at=now() WHERE document_id=%s",(tenants['ua'],a))


def test_self_reverse_and_bad_basis(db,tenants):
    a,b=docs(db,tenants)
    require_failure(db,"INSERT INTO duplicate_flags(company_id,document_id,matched_document_id,basis) VALUES(%s,%s,%s,'SAME_FILE')",(tenants['a'],a,a),'23514')
    require_failure(db,"INSERT INTO duplicate_flags(company_id,document_id,matched_document_id,basis) VALUES(%s,%s,%s,'UNKNOWN')",(tenants['a'],a,b),'23514')
    db.execute("INSERT INTO duplicate_flags(company_id,document_id,matched_document_id,basis) VALUES(%s,%s,%s,'SAME_FILE')",(tenants['a'],a,b))
    require_failure(db,"INSERT INTO duplicate_flags(company_id,document_id,matched_document_id,basis) VALUES(%s,%s,%s,'SAME_FILE')",(tenants['a'],b,a),'23505')


def test_bad_resolution_and_missing_resolver(db,tenants):
    a,b=docs(db,tenants)
    for res in ('UNKNOWN','CONFIRMED','DISMISSED'):
        require_failure(db,"INSERT INTO duplicate_flags(company_id,document_id,matched_document_id,basis,resolution) VALUES (%s,%s,%s,'SAME_FILE',%s)",(tenants['a'],a,b,res),'23514')


def test_cross_tenant_documents(db,tenants):
    a=mkdoc(db,tenants['a'],tenants['ua'])
    b=mkdoc(db,tenants['b'],tenants['ub'])
    require_failure(db,"INSERT INTO duplicate_flags(company_id,document_id,matched_document_id,basis) VALUES(%s,%s,%s,'SAME_FILE')",(tenants['a'],a,b),'23503')
