from conftest import mkdoc,unique


def test_dashboard_empty_company_and_tenant_scope(db,tenants):
    rows=db.execute('SELECT company_id,total_uploaded_documents,approved_documents FROM v_dashboard_counts WHERE company_id IN (%s,%s)',(tenants['a'],tenants['b'])).fetchall()
    assert len(rows)==2
    assert all(row[1:]==(0,0) for row in rows)


def test_dashboard_no_double_count(db,tenants):
    a=mkdoc(db,tenants['a'],tenants['ua'],status='PENDING_REVIEW')
    approved=mkdoc(db,tenants['a'],tenants['ua'],status='APPROVED',approved_by=tenants['ua'],approved_at='2026-10-27T12:00:00+00:00')
    duplicate=mkdoc(db,tenants['a'],tenants['ua'],status='DUPLICATE')
    for code in ('W1','W2'):
        db.execute("INSERT INTO validation_issues(company_id,document_id,rule_code,severity,message) VALUES(%s,%s,%s,'WARNING','Warning')",(tenants['a'],a,code))
    for target in [a,approved]:
        db.execute("INSERT INTO duplicate_flags(company_id,document_id,matched_document_id,basis) VALUES(%s,%s,%s,'SAME_FILE')",(tenants['a'],duplicate,target))
    result=db.execute("""SELECT total_uploaded_documents,total_processed_documents,awaiting_review_documents,
                        approved_documents,potential_duplicate_documents,documents_with_validation_warnings
                        FROM v_dashboard_counts WHERE company_id=%s""",(tenants['a'],)).fetchone()
    assert result==(3,3,1,1,1,1)
    b=db.execute('SELECT total_uploaded_documents FROM v_dashboard_counts WHERE company_id=%s',(tenants['b'],)).fetchone()
    assert b[0]==0
