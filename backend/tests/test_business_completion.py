from datetime import date, timedelta
from decimal import Decimal as D
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from openpyxl import load_workbook

from app.api import business_completion as api
from app.api import financial_operations as ops
from app.core.exceptions import AppException
from app.services.approval_policy import ApprovalPolicy, decide
from app.services.financial_ledger import Ledger, Line, sample_ledger
from app.services.notification_service import emit
from test_financial_regressions import scenario, action, view  # noqa: F401


def test_approval_policy():
    actor = SimpleNamespace(id=uuid4(), role='MANAGER', approval_limit=D('100000'))
    owner = SimpleNamespace(id=uuid4(), role='OWNER')
    policy = ApprovalPolicy()
    uploader, reviewer = uuid4(), uuid4()
    assert decide(policy, actor, D('50000'), 'EGP', 'LOW', uploader, reviewer, [])[2] is None
    assert decide(policy, actor, D('50000'), 'EGP', 'LOW', uploader, reviewer, [owner.id])[2] == 'ADMIN_REQUIRED_FINAL_STEP'
    assert decide(policy, actor, D('100'), 'USD', 'LOW', uploader, reviewer, [])[2] == 'ADMIN_REQUIRED_FOREIGN_CURRENCY'
    assert decide(policy, actor, D('100'), 'EGP', 'HIGH', uploader, reviewer, [])[2] == 'ADMIN_REQUIRED_HIGH_RISK'
    actor.approval_limit = D(0)
    assert decide(policy, actor, D('1'), 'EGP', 'LOW', uploader, reviewer, [])[2] == 'LIMIT_EXCEEDED'
    assert decide(policy, owner, D('10'), 'EGP', 'LOW', owner.id, reviewer, [])[2] == 'SOD_UPLOADER'


def test_notifications_preferences_and_security(scenario):
    s = scenario
    path = '/operations/notification-preferences'
    assert s.client.put(path, json={'disabled': ['N9']}).status_code == 422
    assert s.client.put(path, json={'disabled': ['N3', 'N7']}).status_code == 200
    state = ops.company(s.reviewer)
    emit(state, [s.reviewer.id], s.doc.document_id, 'N3', 'Muted', 'one')
    emit(state, [s.reviewer.id], s.doc.document_id, 'N9', 'Security notice', 'two')
    emit(state, [s.reviewer.id], s.doc.document_id, 'N9', 'Security notice', 'two')
    assert s.client.get('/operations/notifications').json()['unread'] == 1
    s.client.put(path, json={'disabled': []})
    emit(state, [s.reviewer.id], s.doc.document_id, 'N3', 'Muted before', 'one')
    assert s.client.get('/operations/notifications').json()['total'] == 1
    s.current.user = s.outsider
    assert s.client.get('/operations/notifications').json()['items'] == []


def test_work_queue_comments_and_bulk(scenario):
    s = scenario
    path = '/operations/work-queue'
    assert s.client.get(path, params={'sort': 'AMOUNT'}).status_code == 422
    assert s.client.get(path, params={'amount_min': 10, 'amount_max': 1}).status_code == 422
    assert s.client.get(path, params={'size': 1}).json()['total'] == 3
    assert len(s.client.get(path, params={'search': 'review-invoice'}).json()['items']) == 1
    created = action(s, 'comment', 'Original comment').json()
    comment = created['comments'][0]
    body = {'document_id': str(s.doc.document_id), 'revision': created['revision'], 'text': 'Edited comment'}
    endpoint = '/operations/comments/' + comment['id']
    s.current.user = s.admin
    assert s.client.patch(endpoint, json=body).status_code == 403
    s.current.user = s.reviewer
    edited = s.client.patch(endpoint, json=body).json()
    assert edited['comments'][0]['body'] == 'Edited comment'
    assert s.client.request('DELETE', endpoint, json={**body, 'revision': edited['revision']}).json()['comments'] == []
    s.current.user = s.admin
    response = s.client.post(path + '/bulk', json={'action': 'archive', 'reason': 'Reviewed archival request', 'items': [
        {'id': str(s.doc.document_id), 'revision': view(s)['revision']}, {'id': str(uuid4()), 'revision': '0' * 64}]})
    assert response.status_code == 200, response.text
    assert [x['ok'] for x in response.json()['results']] == [True, False]
    assert s.client.get(path, params={'archive': 'ARCHIVED'}).json()['total'] == 1


def test_reports_and_forecast(scenario):
    s = scenario
    path = '/operations'
    assert s.client.get(path + '/reports/monthly-spend').status_code == 403
    s.current.user = s.admin
    assert s.client.post(path + '/financial/fixtures').status_code == 200
    result = s.client.get(path + '/analytics/overview').json()
    assert result['balances_as_of_now']['EGP']['invoiced'] == '350000'
    assert s.client.get(path + '/analytics/forecast', params={'currency': 'EGP'}).json()['status'] == 'INSUFFICIENT_DATA'
    assert s.client.get(path + '/reconciliation').json()['balanced']
    for kind in ('spend-by-supplier', 'monthly-spend', 'approval-turnaround', 'extraction-quality', 'anomalies', 'po-matching'):
        response = s.client.get(path + '/reports/' + kind)
        assert response.status_code == 200, response.text
        assert 'rows' in response.json()
    csv = s.client.get(path + '/reports/monthly-spend', params={'format': 'csv'})
    assert b'350000' in csv.content
    xlsx = s.client.get(path + '/reports/monthly-spend', params={'format': 'xlsx'})
    assert load_workbook(BytesIO(xlsx.content)).active['B1'].value == 'SYNTHETIC_LEDGER'
    source = {'source': 'WORKSPACE_DOCUMENTS', 'date_basis': 'document_date', 'rows': [{'supplier': '=HYPERLINK("x")'}]}
    raw, _ = api.export_rows(source, 'xlsx')
    assert load_workbook(BytesIO(raw)).active['A4'].value.startswith("'=")
    raw, _ = api.export_rows(source, 'csv')
    assert b"'=HYPERLINK" in raw
    s.current.user = s.outsider
    assert s.client.get(path + '/analytics/overview').status_code == 409


def test_real_nlu_read_only_and_permissions(scenario, monkeypatch):
    s = scenario
    monkeypatch.setattr(api, 'rate', {})
    path = '/operations/copilot/query'
    s.current.user = s.admin
    s.client.post('/operations/financial/fixtures')
    result = s.client.post(path, json={'question': 'How much did we spend this year?'}).json()
    assert result['intent'] == 'total_spend', result
    assert result['data'][0]['gross'] == '350000'
    denied = s.client.post(path, json={'question': 'Approve invoice INV-001'}).json()
    assert denied['intent'] == 'UNSUPPORTED'
    s.current.user = s.reviewer
    assert s.client.post(path, json={'question': 'How much did we spend this year?'}).status_code == 403
    for _ in range(29):
        assert s.client.post(path, json={'question': 'Approve invoice INV-001'}).status_code == 200
    assert s.client.post(path, json={'question': 'Approve invoice INV-001'}).status_code == 429


def test_canonical_cross_source_components_and_verification(scenario):
    s = scenario
    s.current.user = s.admin
    s.client.post('/operations/financial/fixtures')
    ledger = ops.company(s.admin).ledger
    base = {'supplier': 'Reviewed supplier', 'tax_identity': 'TAX-123', 'currency': 'EGP', 'uom': 'EA',
            'quantity': '10', 'net': '900', 'tax': '100', 'discount': '50', 'gross': '1000', 'line_no': 1,
            'reason': 'Synthetic reviewed identity', 'source_type': 'MANUAL'}
    path = '/operations/financial/canonical-fixtures'
    po = {**base, 'id': 'POT', 'number': 'PO-T', 'kind': 'PO', 'source_id': 'source-po'}
    inv = {**base, 'id': 'INVT', 'number': 'INV-T', 'kind': 'INVOICE', 'source_id': 'source-inv', 'due_date': (date.today() - timedelta(days=1)).isoformat()}
    assert s.client.post(path, json=po).status_code == 200
    assert s.client.post(path, json=inv).status_code == 200
    for provider in ('EMAIL', 'ETA'):
        response = s.client.post(path, json={**inv, 'id': provider, 'source_type': provider, 'source_id': provider + '-ref'})
        assert response.json()['canonical_id'] == 'INVT', response.text
    assert len(ledger.sources['INVT']) == 3
    assert 'EMAIL' not in ledger.invoices
    assert s.client.post(path, json={**inv, 'id': 'other', 'source_id': 'bad', 'tax': '99'}).status_code == 422
    assert s.client.post(path, json={**inv, 'id': 'other', 'source_id': 'bad', 'discount': '51'}).status_code == 409

    with pytest.raises(AppException) as exc:
        ledger.post('admin', 'tax-post', 'INVT', 'POT', D(5), D(500), 'Reviewed allocation')

    assert exc.value.code == 'DECISION_REQUIRED'
    revision = ledger.matching_revision('INVT', 'POT')
    ledger.review_match('decision', 'CONFIRM', 'admin', 'INVT', 'POT', D(5), D(500), 'Reviewed allocation', revision)
    posting = ledger.post('admin', 'tax-post', 'INVT', 'POT', D(5), D(500), 'Reviewed allocation', decision_id='decision')
    assert posting.components() == (D(450), D(50), D(25))
    assert ledger.balance('POT')['remaining_tax'] == D(50)
    path = '/operations/financial/verified-fixtures'
    payment = {'key': str(uuid4()), 'kind': 'PAYMENT', 'target': 'INVT', 'amount': '300', 'evidence': 'fixture-bank-1', 'reason': 'Synthetic payment reviewed'}
    first = s.client.post(path, json=payment)
    assert first.status_code == 200, first.text
    assert s.client.post(path, json=payment).json() == first.json()
    assert s.client.post(path, json={**payment, 'key': str(uuid4())}).status_code == 409
    assert ledger.invoice_outstanding('INVT')['outstanding'] == D(700)
    delivery = {'key': str(uuid4()), 'kind': 'DELIVERY', 'target': 'POT', 'amount': '4', 'evidence': 'fixture-delivery-1', 'reason': 'Synthetic delivery reviewed'}
    assert s.client.post(path, json=delivery).status_code == 200
    assert ledger.balance('POT')['execution_status'] == 'PARTIALLY_DELIVERED'
    assert ledger.balance('POT')['payment_status'] == 'LINKED_INVOICES_PARTIALLY_PAID'


def test_financial_components_credit_and_reversal():
    ledger = Ledger()
    po = Line('po', 'po', D(10), D(1000), kind='PO', net=D(900), tax=D(100), discount=D(50), tax_identity='X')
    invoice = Line('inv', 'inv', D(10), D(1000), net=D(900), tax=D(100), discount=D(50), tax_identity='X')
    credit = Line('credit', 'credit', D(2), D(200), kind='CREDIT', net=D(180), tax=D(20), discount=D(10), tax_identity='X')
    for line in (po, invoice, credit):
        ledger.register_line(line, line.id)
    ledger.review_match('d1', 'CONFIRM', 'a', 'inv', 'po', D(10), D(1000), 'Full invoice', ledger.matching_revision('inv', 'po'))
    ledger.post('a', 'p', 'inv', 'po', D(10), D(1000), 'Full invoice', decision_id='d1')
    ledger.review_match('d2', 'CONFIRM', 'a', 'credit', 'po', D(2), D(200), 'Credit note', ledger.matching_revision('credit', 'po'), 'p')
    ledger.post('a', 'c', 'credit', 'po', D(2), D(200), 'Credit note', 'p', 'd2')
    assert ledger.balance('po')['remaining_tax'] == D(20)
    assert ledger.invoice_outstanding('inv')['outstanding'] == D(800)
    ledger.reverse('a', 'r', 'c', 'Reverse credit')
    assert ledger.balance('po')['remaining_tax'] == D(0)
    assert ledger.invoice_outstanding('inv')['outstanding'] == D(1000)
    assert sample_ledger().balance('PO-001')['remaining'] == D(150000)


def test_matching_preview_decision_and_idempotency(scenario):
    s = scenario
    s.current.user = s.admin
    s.client.post('/operations/financial/fixtures')
    base = '/operations/financial'
    payload = {'invoice': 'INV-003', 'order': 'PO-001', 'quantity': '5', 'gross': '50000', 'reason': 'Reviewed manual match'}
    before = s.client.get('/operations').json()['financial']
    preview = s.client.post(base + '/match-preview', json=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()['after']['remaining'] == '100000'
    assert s.client.get('/operations').json()['financial'] == before
    decision = {'key': str(uuid4()), 'revision': preview.json()['revision'], 'action': 'CONFIRM', **payload}
    first = s.client.post(base + '/match-decisions', json=decision)
    assert first.status_code == 200, first.text
    assert s.client.post(base + '/match-decisions', json=decision).json() == first.json()
    allocation = {**payload, 'key': str(uuid4()), 'decision_id': decision['key']}
    posted = s.client.post(base + '/allocations', json=allocation)
    assert posted.status_code == 200, posted.text
    assert s.client.post(base + '/allocations', json=allocation).json() == posted.json()
    assert s.client.post(base + '/allocations', json={**allocation, 'key': str(uuid4())}).status_code == 409
    assert s.client.post(base + '/match-decisions', json={**decision, 'key': str(uuid4())}).status_code == 409
    s.current.user = s.outsider
    assert s.client.post(base + '/allocations', json=allocation).status_code == 409


@pytest.mark.parametrize('intent', ['total_spend', 'top_suppliers', 'monthly_trend', 'forecast', 'compare_periods',
    'supplier_profile', 'price_change', 'anomalies', 'duplicates', 'unmatched_invoices', 'documents_by_status',
    'find_documents', 'my_tasks', 'order_status', 'remaining_to_invoice', 'overdue_invoices', 'unlinked_invoices',
    'missing_documents', 'amendment_history', 'payment_outstanding'])
def test_intent_execution_whitelist(scenario, monkeypatch, intent):
    s = scenario
    s.current.user = s.admin
    s.client.post('/operations/financial/fixtures')
    api.intel.ai_modules()
    from ai.intelligence.copilot import nlu
    monkeypatch.setattr(api, 'rate', {})
    slots = {'period': {'start': '2000-01-01', 'end': '2000-01-31', 'label': 'January',
                        'compare_to': {'start': '2000-02-01', 'end': '2000-02-29', 'label': 'February'}}} if intent == 'compare_periods' else {}
    monkeypatch.setattr(nlu, 'parse', lambda *_: nlu.CopilotQuery('en', intent, .99, slots, permission=nlu.PERMISSIONS[intent]))
    result = s.client.post('/operations/copilot/query', json={'question': 'Fixture query'})
    assert result.status_code == 200, result.text
    assert result.json()['intent'] == intent
    assert 'citations' in result.json()
    assert result.json()['source'] in ('SYNTHETIC_LEDGER', 'FIXTURE_DOCUMENTS', 'UNAVAILABLE')


def test_filtered_work_queue_and_report_boundaries(scenario):
    s = scenario
    base = '/operations/work-queue'
    assert s.client.get(base, params={'start': '2026-12-31', 'end': '2026-01-01'}).status_code == 422
    assert s.client.get(base, params={'fixture': False}).json()['total'] == 0
    assert s.client.get(base, params={'status': 'APPROVED', 'sort': 'STATUS'}).json()['total'] == 1
    assert s.client.get(base, params={'currency': 'USD'}).json()['total'] == 0
    assert s.client.get(base, params={'supplier': 'Absent'}).json()['total'] == 0
    assert s.client.get(base, params={'amount_min': 1000, 'sort': 'AMOUNT', 'currency': 'EGP'}).json()['total'] == 0
    assert s.client.get(base, params={'sort': 'AMOUNT', 'currency': 'EGP'}).json()['total'] == 3
    assert s.client.get(base, params={'mine': True}).json()['total'] == 0
    assert action(s, 'review').status_code == 200
    s.current.user = s.admin
    assert action(s, 'approve').status_code == 200
    data = s.client.get('/operations/reports/approval-turnaround').json()
    assert len(data['rows']) == 1
    assert data['rows'][0]['review_to_approval_seconds'] >= 0
    assert s.client.get('/operations/reports/extraction-quality', params={'currency': 'USD'}).json()['rows'] == []
    s.client.post('/operations/financial/fixtures')
    for filters in ({'currency': 'USD'}, {'supplier': 'Absent'}, {'end': '2000-01-01'}):
        assert s.client.get('/operations/reports/monthly-spend', params=filters).json()['rows'] == []


def test_bulk_conflicts_and_comment_stale_revision(scenario):
    s = scenario
    doc = action(s, 'comment', 'New comment').json()
    endpoint = '/operations/comments/' + doc['comments'][0]['id']
    body = {'document_id': str(s.doc.document_id), 'revision': '0' * 64, 'text': 'Changed'}
    assert s.client.patch(endpoint, json=body).status_code == 409
    assert s.client.patch(endpoint, json={**body, 'revision': doc['revision'], 'text': None}).status_code == 422
    assert s.client.patch('/operations/comments/' + str(uuid4()), json={**body, 'revision': doc['revision']}).status_code == 404
    s.current.user = s.admin
    item = {'id': str(s.doc.document_id), 'revision': '0' * 64}
    bulk = {'action': 'archive', 'items': [item], 'reason': 'Reviewed archive request'}
    assert s.client.post('/operations/work-queue/bulk', json={**bulk, 'items': [item, item]}).status_code == 422
    assert s.client.post('/operations/work-queue/bulk', json=bulk).json()['results'][0]['code'] == 'CONFLICT'
    assert action(s, 'archive').status_code == 200
    s.current.user = s.reviewer
    assert s.client.patch(endpoint, json={**body, 'revision': view(s)['revision']}).status_code == 409


def test_risk_alerts_are_deduplicated(scenario, monkeypatch):
    s = scenario
    s.current.user = s.admin
    monkeypatch.setattr(api.intel, 'report', lambda *_: {'duplicates': [{'candidate_id': 'x'}], 'decisions': [],
        'risk_level': 'HIGH', 'signals': [{'severity': 'HIGH', 'resolved': False}], 'evidence': 'stable'})
    path = f'/operations/intelligence/documents/{s.doc.document_id}/notify'
    assert s.client.post(path).json()['created'] == 3
    assert s.client.post(path).json()['created'] == 0
    assert s.client.get('/operations/notifications', params={'code': 'N8'}).json()['total'] == 1
    s.current.user = s.reviewer
    assert s.client.get('/operations/notifications', params={'code': 'N7'}).json()['total'] == 1
    assert s.client.post(path).status_code == 403


def test_high_risk_blocks_approval_until_reviewed(scenario, monkeypatch):
    s = scenario
    evidence = {'risk_level': 'HIGH', 'revision': 'one', 'signals': [{'severity': 'HIGH', 'resolved': False}]}
    monkeypatch.setattr(api.intel, 'report', lambda *_: evidence)
    assert action(s, 'review').status_code == 200
    s.current.user = s.admin
    assert view(s)['denial'] == 'RISK_REVIEW_REQUIRED'
    assert action(s, 'approve').status_code == 403
    evidence['signals'][0]['resolved'] = True
    evidence['revision'] = 'two'
    assert action(s, 'approve').status_code == 200


def test_bad_source_and_payment_evidence():
    ledger = Ledger()
    line = Line('inv', 'INV', D(10), D(1000), tax_identity='TAX')
    for invalid, source, code in ((Line('x', 'INV', D(10), D(1000)), 'ref', 'IDENTITY_REQUIRED'),
                                  (Line('x', 'INV', D(10), D(1000), tax_identity='TAX', kind='OTHER'), 'ref', 'INVALID_KIND')):
        with pytest.raises(AppException) as exc:
            ledger.register_line(invalid, source)
        assert exc.value.code == code

    ledger.register_line(line, 'ref')
    assert ledger.register_line(line, 'ref') == 'inv'

    with pytest.raises(AppException) as exc:
        ledger.register_line(Line('x', 'OTHER', D(10), D(1000), tax_identity='TAX'), 'ref')

    assert exc.value.code == 'SOURCE_CONFLICT'

    with pytest.raises(AppException) as exc:
        ledger.register_line(Line('inv', 'OTHER', D(10), D(1000), tax_identity='TAX'), 'ref2')

    assert exc.value.code == 'IDENTITY_CONFLICT'

    for amount in (D(0), D(1001)):
        with pytest.raises(AppException):
            ledger.verify('p', 'PAYMENT', 'inv', amount, 'evidence', 'actor', 'Reviewed fixture payment')

    with pytest.raises(AppException) as exc:
        ledger.invoice_outstanding('unknown')

    assert exc.value.code == 'NOT_FOUND'
    ledger.verify('p', 'PAYMENT', 'inv', D(1000), 'evidence', 'actor', 'Reviewed fixture payment')

    with pytest.raises(AppException) as exc:
        ledger.verify('p', 'PAYMENT', 'inv', D(1), 'evidence', 'actor', 'Reviewed fixture payment')

    assert exc.value.code == 'IDEMPOTENCY_CONFLICT'
    assert ledger.invoice_outstanding('inv')['outstanding'] == 0


def test_forecast_minimum_history_and_negative_months():
    from app.services.business_reporting import forecast_rows
    history = [{'date': f'2026-{m:02d}-01', 'currency': 'EGP', 'gross': D(m * 100)} for m in range(1, 7)]
    assert len(forecast_rows(history, 'EGP')['forecast']) == 3
    history[0]['gross'] = D(-1)
    assert forecast_rows(history, 'EGP')['status'] == 'INSUFFICIENT_DATA'


def test_copilot_rate_expiry_and_suggestions(scenario, monkeypatch):
    s = scenario
    monkeypatch.setattr(api, 'rate', {})
    times = iter([0, 30, 61, 120])
    monkeypatch.setattr(api, 'monotonic', lambda: next(times))

    for _ in range(4):
        api.limit(s.reviewer)

    assert len(api.rate[(s.reviewer.company_id, s.reviewer.id)]) == 2
    suggestions = s.client.get('/operations/copilot/suggestions').json()
    assert 'total_spend' not in [x['intent'] for x in suggestions]
    s.current.user = s.admin
    assert len(s.client.get('/operations/copilot/suggestions').json()) == 20


def test_copilot_filters_and_unavailable_states(scenario, monkeypatch):
    s = scenario
    s.current.user = s.admin
    s.client.post('/operations/financial/fixtures')
    api.intel.ai_modules()

    from ai.intelligence.copilot import nlu

    monkeypatch.setattr(api, 'rate', {})

    def query(intent, slots, language='en'):
        monkeypatch.setattr(nlu, 'parse', lambda *_: nlu.CopilotQuery(language, intent, .99, slots, permission=nlu.PERMISSIONS.get(intent)))
        result = s.client.post('/operations/copilot/query', json={'question': 'Fixture query'})
        assert result.status_code == 200, result.text
        return result.json()

    assert query('find_documents', {'currency': 'USD'})['data'] == []
    assert query('find_documents', {'document_number': 'NOT-FOUND'})['data'] == []
    assert query('find_documents', {'amount_min': 1000})['data'] == []
    assert query('find_documents', {'amount_max': 10})['data'] == []
    assert len(query('documents_by_status', {'status': 'APPROVED'})['data']) == 1
    assert action(s, 'archive').status_code == 200
    assert len(query('find_documents', {})['data']) == 2
    assert query('total_spend', {'amount_min': 100})['source'] == 'UNAVAILABLE'
    assert query('total_spend', {'amount_min': 100}, 'ar')['source'] == 'UNAVAILABLE'
    period = {'start': '2000-01-01', 'end': '2000-02-01', 'label': 'history'}
    assert query('order_status', {'period': period})['source'] == 'UNAVAILABLE'
    assert query('order_status', {'period': period}, 'ar')['source'] == 'UNAVAILABLE'
    assert query('compare_periods', {})['source'] == 'UNAVAILABLE'
    s.store.add(s.admin.company_id, s.admin.id, 'PO', 'po.png', 'image/png', b'po', fixture=True)
    monkeypatch.setattr(api.reports, 'risk_report', lambda *_: {'risk_score': 80, 'risk_level': 'HIGH', 'signals': [{'code': 'A2', 'resolved': False}]})
    assert query('anomalies', {'risk_level': 'HIGH'})['data'][0]['risk_score'] == 80
    assert query('price_change', {})['data'][0]['price_signals']


def test_risk_dependency_failure_blocks_instead_of_approving(scenario, monkeypatch):
    s = scenario
    assert action(s, 'review').status_code == 200
    s.current.user = s.admin

    def unavailable(*_):
        raise AppException('AI_UNAVAILABLE', 'No analysis available', 503)

    monkeypatch.setattr(api.intel, 'report', unavailable)
    assert view(s)['denial'] == 'RISK_REVIEW_REQUIRED'
    assert action(s, 'approve').status_code == 403

    def unexpected(*_):
        raise AppException('STORAGE_UNAVAILABLE', 'Storage unavailable', 503)

    monkeypatch.setattr(api.intel, 'report', unexpected)
    assert s.client.get('/operations').status_code == 503


def test_risk_reports_not_evaluated_and_errors(scenario, monkeypatch):
    s = scenario
    s.current.user = s.admin

    def invalid(*_):
        raise AppException('INVALID_EVIDENCE', 'No evidence', 422)

    monkeypatch.setattr(api.intel, 'report', invalid)
    assert api.reports.risk_report(s.admin, s.doc)['risk_level'] == 'NOT_EVALUATED'

    def unavailable(*_):
        raise AppException('STORAGE_UNAVAILABLE', 'No storage', 503)

    monkeypatch.setattr(api.intel, 'report', unavailable)
    assert s.client.get('/operations/reports/anomalies').status_code == 503


def test_match_rejection_conflicts_and_stale_decision():
    ledger = sample_ledger()
    revision = ledger.matching_revision('INV-003', 'PO-001')
    args = ('a', 'INV-003', 'PO-001', D(5), D(50000), 'Reviewed allocation', revision)

    with pytest.raises(AppException) as exc:
        ledger.matching_revision('missing', 'PO-001')

    assert exc.value.code == 'NOT_FOUND'

    with pytest.raises(AppException):
        ledger.review_match('wrong', 'OTHER', *args)

    ledger.review_match('reject', 'REJECT', *args)

    with pytest.raises(AppException) as exc:
        ledger.review_match('reject', 'CONFIRM', *args)

    assert exc.value.code == 'IDEMPOTENCY_CONFLICT'

    with pytest.raises(AppException) as exc:
        ledger.post('a', 'post', 'INV-003', 'PO-001', D(5), D(50000), 'Reviewed allocation', decision_id='reject')

    assert exc.value.code == 'INVALID_DECISION'
    ledger.review_match('first', 'CONFIRM', *args)
    ledger.review_match('second', 'CONFIRM', *args)
    ledger.post('a', 'post', 'INV-003', 'PO-001', D(5), D(50000), 'Reviewed allocation', decision_id='first')

    with pytest.raises(AppException) as exc:
        ledger.post('a', 'post2', 'INV-003', 'PO-001', D(5), D(50000), 'Reviewed allocation', decision_id='second')

    assert exc.value.code == 'CONFLICT'


def test_component_rounding_and_delivery_limit():
    ledger = Ledger()
    po = Line('po', 'PO', D(2), D('.02'), kind='PO', net=D('.01'), tax=D('.01'), tax_identity='A')
    inv = Line('inv', 'INV', D(2), D('.02'), net=D('.01'), tax=D('.01'), tax_identity='A')
    ledger.register_line(po, 'PO')
    ledger.register_line(inv, 'INV')

    with pytest.raises(AppException) as exc:
        ledger.preview_allocation('a', 'inv', 'po', D(1), D('.01'), 'Reviewed fixture allocation')

    assert exc.value.code == 'COMPONENT_ROUNDING_CONFLICT'

    with pytest.raises(AppException) as exc:
        ledger.change_order('po', ledger.balance('po')['revision'], 'AMEND', D('.03'), D(3), 'a', 'Reviewed amendment')

    assert exc.value.code == 'COMPONENTS_REQUIRED'

    with pytest.raises(AppException) as exc:
        ledger.verify('x', 'DELIVERY', 'po', D(3), 'e', 'a', 'Reviewed delivery evidence')

    assert exc.value.code == 'DELIVERY_LIMIT'

    with pytest.raises(AppException) as exc:
        ledger.verify('x', 'INVALID', 'po', D(1), 'e', 'a', 'Reviewed delivery evidence')

    assert exc.value.code == 'INVALID_EVIDENCE'
    ledger.register_line(Line('other', 'OTHER', D(2), D('.02'), tax_identity='B'), 'other')

    with pytest.raises(AppException) as exc:
        ledger.preview_allocation('a', 'other', 'po', D(2), D('.02'), 'Reviewed fixture allocation')

    assert exc.value.code == 'INCOMPATIBLE_LINES'


def test_notification_contract_and_rate_expiry(scenario, monkeypatch):
    s = scenario
    state = ops.company(s.reviewer)

    with pytest.raises(ValueError):
        emit(state, [s.reviewer.id], s.doc.document_id, 'INVALID', 'Bad', 'one')

    monkeypatch.setattr(api, 'rate', {})
    times = iter([0, 61])
    monkeypatch.setattr(api, 'monotonic', lambda: next(times))
    api.limit(s.reviewer)
    api.limit(s.admin)
    assert (s.reviewer.company_id, s.reviewer.id) not in api.rate