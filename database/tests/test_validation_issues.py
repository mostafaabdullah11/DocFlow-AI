from conftest import mkdoc,require_failure,unique


def test_valid_and_bad_severity(db,tenants):
    doc=mkdoc(db,tenants['a'],tenants['ua'])
    db.execute("INSERT INTO validation_issues(company_id,document_id,rule_code,severity,message) VALUES (%s,%s,'VALUE','WARNING','Check')",(tenants['a'],doc))
    require_failure(db,"INSERT INTO validation_issues(company_id,document_id,rule_code,severity,message) VALUES (%s,%s,'VALUE','INFO','Check')",(tenants['a'],doc),'23514')


def test_acknowledged_needs_user_time(db,tenants):
    doc=mkdoc(db,tenants['a'],tenants['ua'])
    require_failure(db,"INSERT INTO validation_issues(company_id,document_id,rule_code,severity,message,is_acknowledged) VALUES (%s,%s,'X','ERROR','X',true)",(tenants['a'],doc),'23514')


def test_invalid_doc_and_cross_tenant(db,tenants):
    doc=mkdoc(db,tenants['a'],tenants['ua'])
    for tenant,ref in [(tenants['b'],doc),(tenants['a'],unique())]:
        require_failure(db,"INSERT INTO validation_issues(company_id,document_id,rule_code,severity,message) VALUES (%s,%s,'X','ERROR','X')",(tenant,ref),'23503')
