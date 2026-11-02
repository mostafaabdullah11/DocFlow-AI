"""Integration tests: never run against development or production databases."""
import hashlib
import os
from urllib.parse import urlparse, unquote
from uuid import uuid4

import pytest

try:
    import psycopg
except ImportError:
    psycopg = None


def unique():
    return str(uuid4())


@pytest.fixture
def db():
    if psycopg is None:
        pytest.skip('Install requirements-dev.txt to run DB integration tests')
    url = os.environ.get('DOCFLOW_TEST_DATABASE_URL')
    if not url:
        pytest.skip('Set DOCFLOW_TEST_DATABASE_URL to an isolated migrated PostgreSQL database ending _test')
    dbname = unquote(urlparse(url).path.rsplit('/', 1)[-1])
    if not dbname.endswith('_test'):
        pytest.fail('Safety: DOCFLOW_TEST_DATABASE_URL database name must end with _test')
    with psycopg.connect(url, connect_timeout=5) as con:
        actual = con.execute('SELECT current_database()').fetchone()[0]
        if actual != dbname or not actual.endswith('_test'):
            pytest.fail('Safety: connected to an unexpected database')
        con.execute('SELECT 1 FROM schema_migrations LIMIT 1')
        try:
            yield con
        finally:
            con.rollback()


def require_failure(con, statement, params=(), sqlstate=None):
    """Verify a rejected write without poisoning test transaction."""
    con.execute('SAVEPOINT docflow_expected_error')
    try:
        con.execute(statement, params)
    except psycopg.Error as exc:
        con.execute('ROLLBACK TO SAVEPOINT docflow_expected_error')
        con.execute('RELEASE SAVEPOINT docflow_expected_error')
        if sqlstate is not None:
            assert exc.sqlstate == sqlstate, f'Expected {sqlstate}, got {exc.sqlstate}: {exc}'
        return
    else:
        con.execute('ROLLBACK TO SAVEPOINT docflow_expected_error')
        con.execute('RELEASE SAVEPOINT docflow_expected_error')
        pytest.fail(f'Expected rejection but statement was accepted: {statement}')


@pytest.fixture
def tenants(db):
    a, b, ua, ub = (unique() for _ in range(4))
    db.execute("INSERT INTO companies(id,name) VALUES (%s,'Tenant Alpha'),(%s,'Tenant Beta')", (a,b))
    db.execute("""INSERT INTO users(id,company_id,email,full_name,password_hash,role)
                VALUES (%s,%s,%s,'A Tester','fake-test-only-hash','ADMIN'),
                       (%s,%s,%s,'B Tester','fake-test-only-hash','EMPLOYEE')""",
               (ua,a, f'{ua}@example.invalid', ub,b, f'{ub}@example.invalid'))
    return {'a':a,'b':b,'ua':ua,'ub':ub}


def mkdoc(db, company, uploader, kind='INVOICE', status='UPLOADED', **changes):
    blob = b'%PDF-1.4\nfixture ' + uuid4().bytes
    values = dict(id=unique(),company_id=company, uploaded_by=uploader,
                  doc_type=kind,status=status,original_filename='test.pdf',
                  mime_type='application/pdf',size_bytes=len(blob),
                  sha256=hashlib.sha256(blob).hexdigest(), file_data=blob)
    values.update(changes)
    names = list(values)
    db.execute(f"INSERT INTO documents ({', '.join(names)}) VALUES ({', '.join(['%s']*len(names))})",list(values.values()))
    return values['id']


def mkinvoice(db, company, doc, **changes):
    values = dict(id=unique(), company_id=company, document_id=doc,
                  invoice_number='INV-X', supplier_name='Tester', currency='EGP',total_amount='100.00')
    values.update(changes)
    cols=list(values)
    db.execute(f"INSERT INTO invoices ({','.join(cols)}) VALUES ({','.join(['%s']*len(cols))})",list(values.values()))
    return values['id']


def mkpo(db, company, doc, **changes):
    values = dict(id=unique(),company_id=company,document_id=doc,
                  po_number='PO-X',currency='EGP',total_amount='100.00')
    values.update(changes)
    cols=list(values)
    db.execute(f"INSERT INTO purchase_orders ({','.join(cols)}) VALUES ({','.join(['%s']*len(cols))})",list(values.values()))
    return values['id']
