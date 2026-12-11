from uuid import uuid4
from test_financial_regressions import scenario, view  # noqa: F401


def test_approval_alias_and_stale_revision(scenario):
    s = scenario
    base = '/documents/' + str(s.doc.document_id)
    initial = s.client.get(base + '/approval').json()
    assert s.client.post(base + '/review', json={'revision': initial['revision']}).status_code == 200
    s.current.user = s.admin
    assert s.client.post(base + '/approve', json={'revision': initial['revision']}).status_code == 409
    response = s.client.get('/approvals/queue')
    assert response.status_code == 200, response.text
    assert any(d['id'] == str(s.doc.document_id) for d in response.json()['items'])
    assert s.client.post(base + '/approve', json={'revision': view(s)['revision']}).status_code == 200
    s.current.user = s.outsider
    assert s.client.get(base + '/approval').status_code == 404


def test_advanced_queue_and_bulk(scenario):
    s = scenario
    path = '/operations/extended/documents'
    response = s.client.get(path, params={'language': 'EN'})
    assert response.status_code == 200, response.text
    assert all(d['language'] == 'EN' for d in response.json()['items'])
    assert s.client.get(path, params={'sort': 'AMOUNT'}).status_code == 422
    body = {'action': 'reprocess', 'reason': 'Review extraction again', 'items': [{'id': str(s.doc.document_id), 'revision': view(s)['revision']}, {'id': str(uuid4()), 'revision': '0'*64}]}
    assert s.client.post(path + '/bulk', json=body).status_code == 403
    s.current.user = s.admin
    response = s.client.post(path + '/bulk', json=body)
    assert response.status_code == 200, response.text
    assert [r['ok'] for r in response.json()['results']] == [True, False]
    s.current.user = s.reviewer
    assert s.client.get('/operations/notifications/unread-count').json()['unread'] >= 1


def test_group_preview_apply_and_alerts(scenario):
    s = scenario
    path = '/operations/extended'
    assert s.client.get(path + '/orders').status_code == 403
    s.current.user = s.admin
    assert s.client.post('/operations/financial/fixtures').status_code == 200
    response = s.client.get(path + '/orders')
    assert response.status_code == 200, response.text
    group = next(r for r in response.json()['items'] if r['number'] == 'PO-001')
    assert group['remaining'] == '150000'
    endpoint = path + '/orders/' + group['id'] + '/change/'
    body = {'revision': group['revision'], 'reason': 'Reviewed price change', 'changes': {'PO-001': {'gross': '600000', 'net': '600000', 'tax': '0', 'discount': '0', 'quantity': '60'}}}
    response = s.client.post(endpoint + 'preview', json=body)
    assert response.status_code == 200, response.text
    assert response.json()['after']['remaining'] == '250000'
    assert s.client.post(endpoint + 'apply', json=body).status_code == 200
    assert s.client.post(endpoint + 'apply', json=body).status_code == 409
    assert s.client.get(path + '/metrics').json()['currencies']['EGP']['remaining'] == '350000'
    assert s.client.post(path + '/alerts/evaluate').status_code == 200
    assert s.client.post(path + '/alerts/evaluate').json()['created'] == 0
    assert s.client.get(path + '/suppliers', params={'currency': 'EGP'}).status_code == 200
    assert s.client.get(path + '/backfill-preview').json()['applied'] is False
    s.current.user = s.outsider
    assert s.client.get(path + '/orders/' + group['id']).status_code == 409


def test_save_reopens_rejected_document_and_invalidates_review(scenario):
    s = scenario
    base = '/documents/' + str(s.doc.document_id)
    current = s.client.get(base + '/approval').json()
    assert s.client.post(base + '/review', json={'revision': current['revision']}).status_code == 200
    s.current.user = s.admin
    assert s.client.post(base + '/reject', json={'revision': view(s)['revision'], 'reason': 'Incorrect document data'}).status_code == 200
    s.current.user = s.reviewer
    doc = s.store.entries[s.doc.document_id].document
    payload = {'revision': doc.updated_at.isoformat(), 'note': 'Correct invoice data', 'data': {'number': 'CORRECTED', 'supplier_name': 'New supplier', 'business_date': '2026-12-01', 'currency': 'EGP', 'total_amount': '100', 'subtotal': '100', 'tax_amount': '0', 'discount_amount': '0', 'items': [{'description': 'Item', 'quantity': '1', 'unit_price': '100', 'line_total': '100'}]}}
    response = s.client.put(base + '/data', json=payload)
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'PENDING_REVIEW'
    assert view(s)['completed_steps'] == 0
    assert s.client.put(base + '/data', json=payload).status_code == 409