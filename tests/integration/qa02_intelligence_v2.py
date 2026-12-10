"""QA-02-C tranche 6: offline component checks plus real API/DB scenarios.

Component fixtures are fictional and independent of frozen research datasets.
Integrated scenarios require the BE-02-L/DB-02-G and exclusive worker handoffs.
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from ai.intelligence import anomalies, duplicates, matching, suppliers
from qa02_auth_v2 import api, owner, v2_environment, auth, expect
from qa02_approval_v2 import save, data_for
from qa02_processing_v2 import exclusive_queue, queue_owner, jobs, worker, wait_job, tenant_db
from qa_support import DOCUMENTS


@pytest.mark.parametrize('basis,new,old', [
    ('SAME_FILE', {'sha256': 'a' * 64}, {'sha256': 'a' * 64}),
    ('SAME_SUPPLIER_AND_NUMBER', {'supplier_name': 'Delta Office LLC', 'number': 'INV-١٢٣'},
     {'supplier_name': 'Delta Office', 'number': 'inv 123'}),
    ('SAME_CONTENT', {'dhash': 0}, {'dhash': 63}),
    ('SAME_CONTENT', {'text': 'fictional sample paper pens ink desks chairs labels folders'},
     {'text': 'fictional sample paper pens ink desks chairs labels folders'}),
    ('PROBABLE_DUPLICATE', {'supplier_name': 'Delta Office LLC', 'number': 'I1', 'date': '2026-11-10', 'total_amount': '321.01'},
     {'supplier_name': 'Delta Office', 'number': 'I2', 'date': '2026-11-13', 'total_amount': '321.00'}),
], ids=['sha256', 'normalized-number', 'rescan-hash', 'text', 'probable'])
def test_duplicate_basis(basis, new, old):
    result = duplicates.find_duplicates(dict(new, id='new'), [dict(old, id='old')], window_days=3)
    assert len(result) == 1
    match = result[0]
    assert match['candidate_id'] == 'old' and match['basis'] == basis
    assert 0 < match['similarity_score'] <= 1 and match['explanation']


@pytest.mark.parametrize('change', [
    {'date': '2026-11-14'}, {'total_amount': '321.02'}, {'supplier_name': 'Unrelated Bakery'},
], ids=['outside-window', 'outside-amount', 'different-supplier'])
def test_probable_duplicate_negative(change):
    new = {'id': 'n', 'supplier_name': 'Delta Office', 'number': 'X1', 'total_amount': '321.00', 'date': '2026-11-10'}
    old = {**new, 'id': 'o', 'number': 'X2', **change}
    assert duplicates.find_duplicates(new, [old], window_days=3) == []


def test_duplicate_hash_boundary_and_self():
    new = {'id': 'n', 'dhash': 0, 'sha256': 'h'}
    candidates = [new, {'id': 'far', 'dhash': 127}, {'id': 'near', 'dhash': 63}, {'id': 'same', 'sha256': 'h', 'dhash': 0}]
    matches = duplicates.find_duplicates(new, candidates)
    assert [(r['candidate_id'], r['basis']) for r in matches] == [('same', 'SAME_FILE'), ('near', 'SAME_CONTENT')]


# Each scenario independently varies a single input relative to its clean control.
@pytest.mark.parametrize('code,severity,document,context,control', [
    ('A1', 'HIGH', {'total_amount': '9000'}, {'supplier_totals': [950, 980, 1000, 1020, 1050]}, {'total_amount': '1001'}),
    ('A2', 'MEDIUM', {'items': [{'description': 'Paper', 'unit_price': '120'}]}, {'last_prices': {'desc:paper': '100'}}, {'items': [{'description': 'Paper', 'unit_price': '119.99'}]}),
    ('A3', 'HIGH', {'id': 'n', 'supplier_name': 'Delta Office', 'date': '2026-11-10', 'total_amount': '6000'},
     {'approver_limit': '10000', 'recent_invoices': [{'id': 'o', 'supplier_name': 'Delta Office', 'date': '2026-11-03', 'total_amount': '5000'}]}, {'total_amount': '5000'}),
    ('A4', 'LOW', {'total_amount': '2000', 'items': []}, {}, {'items': [{'description': 'Paper'}]}),
    ('A5', 'MEDIUM', {'date': '2026-12-01'}, {}, {'date': '2026-11-30'}),
    ('A6', 'MEDIUM', {'total_amount': '901'}, {'supplier_document_count': 0, 'company_totals': [100, 200, 300, 400, 500]}, {'total_amount': '100'}),
    ('A7', 'LOW', {'subtotal': '100', 'tax_amount': '16'}, {'supplier_tax_rates': [.14, .14, .14]}, {'tax_amount': '14'}),
    ('A8', 'MEDIUM', {'corrections': [{'field': 'total_amount', 'old_value': '10', 'new_value': '11', 'confidence': .95, 'has_evidence': True}]}, {},
     {'corrections': [{'field': 'total_amount', 'old_value': '10', 'new_value': '11', 'confidence': .95, 'has_evidence': False}]}),
], ids=[f'A{i}' for i in range(1, 9)])
def test_anomaly_signal_with_clean_control(code, severity, document, context, control):
    context = {'today': '2026-11-30', **context}
    found = [s for s in anomalies.detect(document, context)['signals'] if s['code'] == code]
    assert len(found) == 1
    signal = found[0]
    assert signal['severity'] == severity and signal['explanation'] and signal['values']
    assert signal['resolved'] is False
    assert code not in {s['code'] for s in anomalies.detect({**document, **control}, context)['signals']}


def test_matched_po_price_increase_contract():
    # Section 6.9: >=20% vs history OR above the matched PO price.
    doc = {'items': [{'description': 'Paper', 'unit_price': '101'}]}
    result = anomalies.detect(doc, {'po_prices': {'desc:paper': '100'}, 'today': '2026-11-30'})
    assert 'A2' in {s['code'] for s in result['signals']}


@pytest.mark.parametrize('severities,expected', [
    ([], (0, 'LOW')), (['MEDIUM'], (20, 'LOW')), (['MEDIUM', 'LOW'], (30, 'MEDIUM')),
    (['HIGH', 'MEDIUM'], (60, 'HIGH')), (['HIGH'] * 3, (100, 'HIGH')),
])
def test_risk_levels_and_resolved_exclusion(severities, expected):
    signals = [{'severity': s, 'resolved': False} for s in severities]
    signals.append({'severity': 'HIGH', 'resolved': True})
    assert anomalies.risk(signals) == expected


def test_supplier_resolution_and_po_ranking():
    known = [{'id': 's1', 'name': 'Delta Office LLC'}]
    resolved = suppliers.resolve_supplier('DELTA Office Co.', known)
    assert resolved.supplier_id == 's1' and resolved.similarity >= .92 and not resolved.is_new
    assert suppliers.resolve_supplier('Unrelated Bakery', known).is_new
    rows = [{'description': 'Paper', 'quantity': '2', 'unit_price': '50'}, {'description': 'Ink', 'quantity': '1', 'unit_price': '100'}]
    invoice = {'id': 'inv', 'po_reference': 'PO-١٢٣', 'supplier_name': 'Delta Office', 'total_amount': '200', 'date': '2026-11-10', 'items': rows}
    po = {'id': 'correct', 'number': 'po 123', 'supplier_name': 'Delta Office LLC', 'total_amount': '200', 'date': '2026-11-01', 'items': rows[::-1]}
    candidates = [dict(po, id=f'd{i}', number=f'PO-{i}') for i in range(3)] + [po]
    suggestions = matching.suggest(invoice, candidates)
    assert len(suggestions) == 3 and suggestions[0]['po_id'] == 'correct'
    first = suggestions[0]
    assert first['score'] == 1 and first['strong'] and first['gap_to_next'] >= .15
    assert first['breakdown'] == {'po_reference': 1, 'supplier': 1, 'amount': 1, 'date': 1, 'lines': 1}
    assert {(p['invoice_line'], p['po_line']) for p in first['lines']['aligned']} == {(0, 1), (1, 0)}
    assert not first['lines']['unmatched_invoice_lines'] and not first['lines']['unmatched_po_lines']


def test_ambiguous_po_not_strong():
    doc = {'po_reference': 'P1', 'supplier_name': 'Delta Office', 'total_amount': '100', 'date': '2026-11-10', 'items': [{'description': 'Paper', 'quantity': '1', 'unit_price': '100'}]}
    po = {**doc, 'number': 'P1'}
    first, second = matching.suggest(doc, [dict(po, id='one'), dict(po, id='two')])
    assert first['score'] == second['score'] == 1 and not first['strong']


def processed(api, db, actor, filename, kind='INVOICE'):
    response = expect(api.post('/documents', headers=auth(actor[1]), data={'document_type': kind},
                               files={'file': (filename, (DOCUMENTS / filename).read_bytes(), 'application/pdf')}), 201)
    doc = response.json()['document_id']
    rows = jobs(db, actor[2], doc)
    assert len(rows) == 1
    with worker() as process:
        wait_job(db, actor[2], doc, rows[0][0], 'SUCCEEDED', process)
    return doc


def test_integrated_same_file_persisted(api, db, queue_owner):
    actor = queue_owner
    first = processed(api, db, actor, 'invoice_with_items_01.pdf')
    second = processed(api, db, actor, 'invoice_with_items_01.pdf')
    flags = expect(api.get(f'/documents/{second}/duplicate-flags', headers=auth(actor[1])), 200).json()
    assert any(f['matched_document_id'] == first and 'SAME_FILE' in f['basis'] for f in flags)
    with tenant_db(db, actor[2]) as conn:
        row = conn.execute('SELECT basis, similarity_score, explanation FROM duplicate_flags WHERE '
                           '(document_id=%s AND matched_document_id=%s) OR (document_id=%s AND matched_document_id=%s)',
                           (first, second, second, first)).fetchone()
    assert row and row[0] == 'SAME_FILE' and row[1] == 1 and row[2]


def test_integrated_anomaly_resolve_updates_risk(api, db, queue_owner):
    actor = queue_owner
    doc = processed(api, db, actor, 'invoice_with_items_01.pdf')
    save(api, doc, (actor[3], actor[1]), data_for('321', business_date=(date.today()+timedelta(days=1)).isoformat()))
    flags = expect(api.get(f'/documents/{doc}/anomalies', headers=auth(actor[1])), 200).json()
    flag = next(f for f in flags if f['code'] == 'A5' and f['status'] == 'OPEN')
    with tenant_db(db, actor[2]) as conn:
        before = conn.execute('SELECT risk_score FROM documents WHERE id=%s', (doc,)).fetchone()[0]
    assert before >= 20
    expect(api.post(f"/anomalies/{flag['id']}/resolve", headers=auth(actor[1]),
                    json={'status': 'DISMISSED', 'note': 'QA fictional date verified'}), 200)
    with tenant_db(db, actor[2]) as conn:
        row = conn.execute('SELECT status, resolution_note, resolved_by::text FROM anomaly_flags WHERE id=%s', (flag['id'],)).fetchone()
        after = conn.execute('SELECT risk_score FROM documents WHERE id=%s', (doc,)).fetchone()[0]
    assert row == ('DISMISSED', 'QA fictional date verified', actor[3])
    assert after == before - 20


def test_integrated_po_accept_creates_match(api, db, queue_owner):
    actor = queue_owner
    po = processed(api, db, actor, 'po_01.pdf', 'PO')
    today = date.today().isoformat()
    items = [{'description': 'QA Paper', 'quantity': '2', 'unit_price': '50', 'line_total': '100'}]
    save(api, po, (actor[3], actor[1]), {'number': 'PO-QA-123', 'supplier_name': 'QA Delta Office', 'business_date': today,
                                          'currency': 'EGP', 'total_amount': '100', 'items': items})
    inv = processed(api, db, actor, 'invoice_discount_04.pdf')
    save(api, inv, (actor[3], actor[1]), data_for('100', supplier_name='QA Delta Office', po_reference='PO-QA-123', items=items))
    suggestions = expect(api.get(f'/documents/{inv}/po-suggestions', headers=auth(actor[1])), 200).json()
    with tenant_db(db, actor[2]) as conn:
        row = conn.execute('SELECT id::text, score, breakdown FROM po_match_suggestions WHERE invoice_document_id=%s AND po_document_id=%s AND rank=1', (inv, po)).fetchone()
        count = conn.execute('SELECT count(*) FROM po_matches m JOIN invoices i ON i.id=m.invoice_id WHERE i.document_id=%s', (inv,)).fetchone()[0]
    assert row and row[1] >= Decimal('0.90') and row[2] and count == 0
    assert any(s['id'] == row[0] for s in suggestions)
    expect(api.post(f'/po-suggestions/{row[0]}/accept', headers=auth(actor[1])), 200)
    with tenant_db(db, actor[2]) as conn:
        match = conn.execute('SELECT m.created_by::text FROM po_matches m JOIN invoices i ON i.id=m.invoice_id JOIN purchase_orders p ON p.id=m.purchase_order_id WHERE i.document_id=%s AND p.document_id=%s', (inv, po)).fetchone()
    assert match == (actor[3],)
