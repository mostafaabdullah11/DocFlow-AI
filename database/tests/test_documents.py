import hashlib
from conftest import mkdoc, require_failure, unique


def test_valid_file_and_bytes(db,tenants):
    doc=mkdoc(db,tenants['a'],tenants['ua'])
    data=db.execute('SELECT size_bytes,octet_length(file_data),length(sha256) FROM documents WHERE id=%s',(doc,)).fetchone()
    assert data[0] == data[1] and data[2] == 64


def test_invalid_type_and_status(db,tenants):
    for extra in ({'doc_type':'RECEIPT'}, {'status':'FAILED'}):
        require_failure(db,"""INSERT INTO documents(company_id,uploaded_by,doc_type,status,original_filename,mime_type,size_bytes,sha256,file_data)
                         VALUES(%s,%s,%s,%s,'a.pdf','application/pdf',3,%s,%s)""",
                        (tenants['a'],tenants['ua'],extra.get('doc_type','INVOICE'),extra.get('status','UPLOADED'),
                         hashlib.sha256(b'abc').hexdigest(),b'abc'),'23514')


def test_invalid_mime_and_size(db,tenants):
    for mime,size,blob in [('text/plain',3,b'abc'),('application/pdf',4,b'abc'),('application/pdf',10485761,b'x'*10485761)]:
        require_failure(db,"""INSERT INTO documents(company_id,uploaded_by,doc_type,original_filename,mime_type,size_bytes,sha256,file_data)
                            VALUES(%s,%s,'PO','test',%s,%s,%s,%s)""",
                        (tenants['a'],tenants['ua'],mime,size,hashlib.sha256(blob).hexdigest(),blob),'23514')


def test_bad_sha_and_null_sha(db,tenants):
    for bad in ['abc',None]:
        require_failure(db,"""INSERT INTO documents(company_id,uploaded_by,doc_type,original_filename,mime_type,size_bytes,sha256,file_data)
                            VALUES(%s,%s,'PO','test','application/pdf',3,%s,%s)""",
                        (tenants['a'],tenants['ua'],bad,b'abc'),'23514' if bad else '23502')


def test_approved_without_identity(db,tenants):
    require_failure(db,"""INSERT INTO documents(company_id,uploaded_by,doc_type,status,original_filename,mime_type,size_bytes,sha256,file_data)
                        VALUES (%s,%s,'INVOICE','APPROVED','test','application/pdf',3,%s,%s)""",
                    (tenants['a'],tenants['ua'],hashlib.sha256(b'abc').hexdigest(),b'abc'),'23514')


def test_cross_company_uploader(db,tenants):
    blob=b'abc'
    require_failure(db,"""INSERT INTO documents(company_id,uploaded_by,doc_type,original_filename,mime_type,size_bytes,sha256,file_data)
                        VALUES(%s,%s,'INVOICE','x','application/pdf',3,%s,%s)""",
                    (tenants['a'],tenants['ub'],hashlib.sha256(blob).hexdigest(),blob),'23503')


def test_approved_with_proper_approver(db,tenants):
    from datetime import datetime, timezone
    d=mkdoc(db,tenants['a'],tenants['ua'],status='APPROVED', approved_by=tenants['ua'],approved_at=datetime.now(timezone.utc))
    assert db.execute('SELECT approved_by IS NOT NULL FROM documents WHERE id=%s',(d,)).fetchone()[0]
