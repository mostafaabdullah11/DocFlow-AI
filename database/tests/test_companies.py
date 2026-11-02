from conftest import require_failure, unique


def test_valid_company(db):
    cid=unique()
    db.execute('INSERT INTO companies(id,name) VALUES (%s,%s)',(cid,'New Company'))
    assert db.execute('SELECT default_currency FROM companies WHERE id=%s',(cid,)).fetchone()[0]=='EGP'


def test_invalid_currency(db):
    require_failure(db,"INSERT INTO companies(name,default_currency) VALUES ('X','egp')",sqlstate='23514')


def test_missing_company_name(db):
    require_failure(db,"INSERT INTO companies(default_currency) VALUES ('EGP')",sqlstate='23502')
