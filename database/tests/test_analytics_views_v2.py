"""Analytics, workspace and collaboration objects of schema v2 (audit finding M1-18).

One small, fully known data set per test; every expected number is derived by
hand in the comment next to the assertion.
"""
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from conftest import mkdoc, mkinvoice, require_failure
from test_finance_ledger_v2 import build_po, post_invoice

NOW = datetime.now(UTC)
M0 = date.today().replace(day=1)                    # first day of this month
D2 = M0 + timedelta(days=1)                         # same month, one day later
PREV = (M0 - timedelta(days=1)).replace(day=10)     # previous month


def approved(db, company, user, **changes):
    return mkdoc(db, company, user, status='APPROVED', approved_by=user, approved_at=NOW, **changes)


def item(db, company, invoice, description, quantity, price):
    db.execute("""INSERT INTO invoice_items(company_id,invoice_id,line_no,description,quantity,unit_price,line_total)
                  VALUES(%s,%s,1,%s,%s,%s,%s)""", (company, invoice, description, quantity, price,
                                                    Decimal(quantity) * Decimal(price)))


def scenario(db, tenants):
    c, u = tenants['a'], tenants['ua']
    s1 = db.execute("INSERT INTO suppliers(company_id,display_name,normalized_key) VALUES(%s,'Nile Cables','nile cables') "
                    "RETURNING id", (c,)).fetchone()[0]
    doc1 = approved(db, c, u, reviewed_by=u, reviewed_at=NOW - timedelta(minutes=90))
    inv1 = mkinvoice(db, c, doc1, supplier_id=s1, total_amount='1000.00', invoice_date=M0, currency='EGP')
    item(db, c, inv1, ' Cable ', '2', '100.00')
    doc2 = approved(db, c, u)
    inv2 = mkinvoice(db, c, doc2, supplier_id=s1, total_amount='500.00', invoice_date=D2, currency='EGP')
    item(db, c, inv2, 'CABLE', '1', '120.00')
    doc3 = approved(db, c, u)
    mkinvoice(db, c, doc3, supplier_id=s1, total_amount='300.00', invoice_date=PREV, currency='EGP')
    doc4 = mkdoc(db, c, u, status='PENDING_REVIEW')
    mkinvoice(db, c, doc4, supplier_id=s1, total_amount='9999.00', invoice_date=M0)
    doc6 = approved(db, c, u)
    mkinvoice(db, c, doc6, total_amount='50.00', invoice_date=M0, currency='USD')
    po_doc = mkdoc(db, c, u, kind='PO')
    po = db.execute("INSERT INTO purchase_orders(company_id,document_id,po_number,currency,total_amount) "
                    "VALUES(%s,%s,'PO-77','EGP',1000) RETURNING id", (c, po_doc)).fetchone()[0]
    db.execute("INSERT INTO po_matches(company_id,invoice_id,purchase_order_id,result) VALUES(%s,%s,%s,'MATCHED')",
               (c, inv1, po))
    dup = mkdoc(db, c, u, status='DUPLICATE')
    db.execute("INSERT INTO duplicate_flags(company_id,document_id,matched_document_id,basis) "
               "VALUES(%s,%s,%s,'SAME_SUPPLIER_AND_NUMBER')", (c, doc3, dup))
    db.execute("INSERT INTO validation_issues(company_id,document_id,rule_code,severity,message) "
               "VALUES(%s,%s,'TOTAL_MISMATCH','ERROR','Total differs'),(%s,%s,'LOW_CONFIDENCE','WARNING','Check')",
               (c, doc2, c, doc4))
    db.execute("INSERT INTO anomaly_flags(company_id,document_id,code,severity,explanation) "
               "VALUES(%s,%s,'A1','HIGH','Amount outlier')", (c, doc1))
    db.execute("""INSERT INTO anomaly_flags(company_id,document_id,code,severity,explanation,status,resolution_note,
                  resolved_by,resolved_at) VALUES(%s,%s,'A2','MEDIUM','Price +20%%','RESOLVED','Agreed new price',%s,now())""",
               (c, doc2, u))
    mkdoc(db, c, u, status='REVIEWED')
    mkdoc(db, c, u, status='REJECTED', rejected_by=u, rejected_at=NOW, rejection_reason='Wrong company on invoice')
    mkdoc(db, c, u, archived_at=NOW, archived_by=u)
    db.execute("""INSERT INTO approval_steps(company_id,document_id,step_number,decision,decided_by,decided_role,
                  document_revision,decided_at) VALUES(%s,%s,1,'APPROVE',%s,'ADMIN',1,%s)""", (c, doc1, u, NOW))
    return c, s1, doc1


def test_dashboard_counts(db, tenants):
    c, _, _ = scenario(db, tenants)
    row = db.execute("""SELECT total_uploaded_documents,total_processed_documents,awaiting_review_documents,
        approved_documents,potential_duplicate_documents,documents_with_validation_warnings,rejected_documents,
        unacknowledged_validation_errors,low_confidence_warnings,pending_approvals,documents_with_open_anomalies
        FROM v_dashboard_counts WHERE company_id=%s""", (c,)).fetchone()
    # 10 documents, 1 archived -> 9; processed = 4 approved + pending + duplicate + reviewed + rejected = 8;
    # duplicates = status DUPLICATE + doc3 with an unresolved flag = 2; doc4 warning; doc2 error; doc1 anomaly.
    assert row == (9, 8, 1, 4, 2, 1, 1, 1, 1, 1, 1)


def test_monthly_spend_and_supplier_summary(db, tenants):
    c, s1, _ = scenario(db, tenants)
    spend = set(db.execute('SELECT currency,spend_month,approved_total,document_count FROM v_monthly_spend '
                           'WHERE company_id=%s', (c,)).fetchall())
    # Approved only: EGP this month 1000 + 500; EGP previous month 300; USD 50. Pending 9999 excluded.
    assert spend == {('EGP', M0, Decimal('1500.00'), 2), ('EGP', PREV.replace(day=1), Decimal('300.00'), 1),
                     ('USD', M0, Decimal('50.00'), 1)}
    row = db.execute("""SELECT supplier_name,spend_12m,invoice_count,average_invoice,last_invoice_date,po_match_rate,
        discrepancy_count,duplicate_count,open_anomaly_count FROM v_supplier_summary
        WHERE company_id=%s AND supplier_id=%s""", (c, s1)).fetchone()
    # 1800 / 3 = 600; 1 of 3 matched = 0.3333; doc2 error, doc3 duplicate, doc1 open anomaly.
    assert row == ('Nile Cables', Decimal('1800.00'), 3, Decimal('600.00'), D2, Decimal('0.3333'), 1, 1, 1)


def test_item_price_history_and_approval_turnaround(db, tenants):
    c, s1, doc1 = scenario(db, tenants)
    prices = db.execute("""SELECT unit_price,invoice_date FROM v_item_price_history WHERE company_id=%s
        AND supplier_id=%s AND normalized_description='cable' ORDER BY invoice_date""", (c, s1)).fetchall()
    assert prices == [(Decimal('100.00'), M0), (Decimal('120.00'), D2)]          # +20% price increase
    seconds = db.execute('SELECT seconds_from_review FROM v_approval_turnaround WHERE document_id=%s', (doc1,)).fetchone()[0]
    assert abs(seconds - Decimal(5400)) < 1                                     # 90 minutes


def test_anomaly_and_exception_summaries(db, tenants):
    c, _, _ = scenario(db, tenants)
    assert set(db.execute('SELECT code,severity,status,detected_month,flag_count FROM v_anomaly_summary '
                          'WHERE company_id=%s', (c,)).fetchall()) == {
        ('A1', 'HIGH', 'OPEN', date.today().replace(day=1), 1),
        ('A2', 'MEDIUM', 'RESOLVED', date.today().replace(day=1), 1)}
    db.execute("""INSERT INTO exception_cases(company_id,code,severity,status) VALUES
        (%s,'OVER_INVOICED','HIGH','OPEN'),(%s,'OVER_INVOICED','HIGH','OPEN'),(%s,'OVER_INVOICED','HIGH','RESOLVED')""",
               (c, c, c))
    assert set(db.execute('SELECT code,severity,status,case_count FROM v_business_exception_summary WHERE company_id=%s',
                          (c,)).fetchall()) == {('OVER_INVOICED', 'HIGH', 'OPEN', 2), ('OVER_INVOICED', 'HIGH', 'RESOLVED', 1)}


def test_order_workspace(db, tenants):
    c, u, po, v, line = build_po(db, tenants)
    post_invoice(db, c, u, v, line, Decimal('150000.00'), 'ws')
    db.execute("""INSERT INTO fulfilment_events(company_id,po_version_line_id,quantity,uom,occurred_at,verified_evidence_ref,
        authorized_by,idempotency_key) VALUES(%s,%s,2,'EA',now(),'GRN-9',%s,'ws-f')""", (c, line, u))
    db.execute("INSERT INTO exception_cases(company_id,purchase_order_id,code,severity) VALUES(%s,%s,'LATE_DELIVERY','LOW')",
               (c, po))
    row = db.execute("""SELECT po_number,ordered_gross,invoiced_gross,remaining_gross,invoicing_progress,fulfilled_quantity,
        open_exceptions FROM v_order_workspace WHERE purchase_order_id=%s""", (po,)).fetchone()
    # 5 x 100,000 ordered; 150,000 invoiced -> 350,000 left, 30%; 2 units delivered; 1 open exception.
    assert row == ('PO-X', Decimal('500000.00'), Decimal('150000.00'), Decimal('350000.00'), Decimal('0.3000'),
                   Decimal('2.000'), 1)


def test_source_timeline_and_link_guard(db, tenants):
    c, u = tenants['a'], tenants['ua']
    doc = mkdoc(db, c, u)
    db.execute("INSERT INTO source_links(company_id,document_id,source_kind,source_id,evidence_ref,linked_by) "
               "VALUES(%s,%s,'MANUAL',%s,'upload',%s)", (c, doc, str(uuid4()), u))
    require_failure(db, "INSERT INTO source_links(company_id,document_id,source_kind,source_id) "
                        "VALUES(%s,%s,'EMAIL_ATTACHMENT',%s)", (c, doc, str(uuid4())), '23503')
    assert db.execute('SELECT source_kind,source_version,evidence_ref FROM v_canonical_source_timeline WHERE document_id=%s',
                      (doc,)).fetchall() == [('MANUAL', 1, 'upload')]


def test_notifications_and_comments_are_private_to_the_tenant(db, tenants):
    a, b, ua, ub = tenants['a'], tenants['b'], tenants['ua'], tenants['ub']
    doc = mkdoc(db, a, ua)
    db.execute("INSERT INTO notifications(company_id,user_id,event_code,title,body) VALUES"
               "(%s,%s,'DOC_APPROVED','Approved','Invoice approved'),(%s,%s,'DOC_APPROVED','Approved','Other tenant')",
               (a, ua, b, ub))
    db.execute("INSERT INTO document_comments(company_id,document_id,author_id,body) VALUES(%s,%s,%s,'Checked totals')",
               (a, doc, ua))
    require_failure(db, "INSERT INTO document_comments(company_id,document_id,author_id,body) VALUES(%s,%s,%s,'  ')",
                    (a, doc, ua), '23514')
    require_failure(db, "INSERT INTO document_comments(company_id,document_id,author_id,body) VALUES(%s,%s,%s,%s)",
                    (a, doc, ua, 'x' * 2001), '23514')
    db.execute('SET LOCAL ROLE docflow_app')
    db.execute("SELECT set_config('app.company_id',%s,true)", (a,))
    assert db.execute('SELECT body FROM notifications').fetchall() == [('Invoice approved',)]
    assert db.execute('SELECT body FROM document_comments').fetchall() == [('Checked totals',)]
    db.execute('UPDATE notifications SET read_at=now()')
    assert db.execute('SELECT count(*) FROM notifications WHERE read_at IS NOT NULL').fetchone()[0] == 1
    require_failure(db, "INSERT INTO document_comments(company_id,document_id,author_id,body) VALUES(%s,%s,%s,'x')",
                    (b, doc, ub), '42501')


def test_every_tenant_table_has_forced_rls_and_the_tenant_policy(db):
    rows = db.execute("""SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
        EXISTS(SELECT 1 FROM pg_policy p WHERE p.polrelid=c.oid AND p.polname='docflow_tenant_scope'),
        pg_get_userbyid(c.relowner)
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='public' AND c.relkind='r'
          AND EXISTS(SELECT 1 FROM pg_attribute a WHERE a.attrelid=c.oid AND a.attname='company_id' AND NOT a.attisdropped)
        ORDER BY 1""").fetchall()
    assert len(rows) >= 50
    unsafe = [r for r in rows if r[1:] != (True, True, True, 'docflow_owner')]
    assert unsafe == []
