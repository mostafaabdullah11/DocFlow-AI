"""M2 AI/OCR <-> M1 database integration on a disposable PostgreSQL database.

The payloads are produced by the real AI code (``ai.pipeline.process_document``
in RULES_ONLY mode, ``ai.intelligence``): no hand-written AI output, no network,
no Gemini. Each test proves one integration property of the final M1/M2 audit.
"""
import json
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from conftest import mkdoc, require_failure
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytest.importorskip('fitz', reason='AI dependencies (requirements in ai/requirements.txt) are needed')
from ai.intelligence import anomalies, duplicates, hybrid_matching
from ai.intelligence.copilot import nlu
from ai.intelligence.mail import classifier
from ai.pipeline import process_document

D1 = ROOT / 'ai-eval' / 'datasets' / 'D1' / 'documents'
D2 = ROOT / 'ai-eval' / 'datasets' / 'D2' / 'documents'
_CACHE = {}


def extract(path, kind):
    key = (str(path), kind)
    if key not in _CACHE:
        _CACHE[key] = json.loads(process_document(path, kind, mode='RULES_ONLY').model_dump_json())
    return json.loads(json.dumps(_CACHE[key]))


def as_role(db, role, company):
    db.execute(f'SET LOCAL ROLE {role}')
    db.execute("SELECT set_config('app.company_id',%s,true)", (company,))


def save_document(db, company, user, payload, status='PENDING_REVIEW'):
    """What M3 persists for one processed upload: the document, its business
    rows (from the v1 header/items) and the full AI result (ai_store_extraction)."""
    kind = payload['document_type']
    extra = {'approved_by': user, 'approved_at': datetime.now(UTC)} if status == 'APPROVED' else {}
    doc = mkdoc(db, company, user, kind=kind, status=status, **extra)
    h = payload['header']
    if kind == 'INVOICE':
        parent = db.execute("""INSERT INTO invoices(company_id,document_id,invoice_number,supplier_name,invoice_date,
            currency,subtotal,tax_amount,discount_amount,total_amount) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (company, doc, h['number'], h['supplier_name'], h['date'], h['currency'], h['subtotal'], h['tax_amount'],
             h['discount_amount'], h['total_amount'])).fetchone()[0]
        table, fk = 'invoice_items', 'invoice_id'
    else:
        parent = db.execute("""INSERT INTO purchase_orders(company_id,document_id,po_number,supplier_name,order_date,
            currency,total_amount) VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (company, doc, h['number'], h['supplier_name'], h['date'], h['currency'], h['total_amount'])).fetchone()[0]
        table, fk = 'po_items', 'purchase_order_id'
    for item in payload['items']:
        db.execute(f"""INSERT INTO {table}(company_id,{fk},line_no,description,quantity,unit_price,line_total)
            VALUES(%s,%s,%s,%s,%s,%s,%s)""", (company, parent, item['line_no'], item['description'] or '-',
                                               item['quantity'], item['unit_price'], item['line_total']))
    run = db.execute('SELECT ai_store_extraction(%s,%s,%s)', (doc, Jsonb(payload), user)).fetchone()[0]
    return doc, parent, run


def stored_fields(db, run):
    rows = db.execute("""SELECT field_name,value,method,reasons,raw_confidence,confidence FROM extraction_field_results
        WHERE run_id=%s""", (run,)).fetchall()
    return {r[0]: r[1:] for r in rows}


def q4(value):
    return None if value is None else Decimal(str(value)).quantize(Decimal('0.0001'))


# ------------------------------------------------------------------ save + retrieve

@pytest.mark.parametrize('path,kind', [
    (D1 / 'd1_01_invoice_t0.pdf', 'INVOICE'),      # English text PDF
    (D1 / 'd1_21_po_t0.pdf', 'PO'),                # PO, OCR path
    (D2 / 'd2_02_ar_invoice_t1.jpg', 'INVOICE'),   # Arabic photo
])
def test_real_ai_output_saved_and_retrieved_without_loss(db, tenants, path, kind):
    payload = extract(path, kind)
    company, user = tenants['a'], tenants['ua']
    as_role(db, 'docflow_app', company)
    doc, _, run = save_document(db, company, user, payload)
    meta = payload['extraction']
    # 1) The whole contract is stored (ocr_text is kept once, in documents.ocr_text).
    stored = db.execute('SELECT payload FROM extraction_runs WHERE id=%s', (run,)).fetchone()[0]
    assert stored == {k: v for k, v in payload.items() if k != 'ocr_text'}
    # 2) Each field: value, calibrated + raw confidence, method and reasons.
    fields = stored_fields(db, run)
    assert set(fields) == set(meta['fields'])
    for name, f in meta['fields'].items():
        value, method, reasons, raw, conf = fields[name]
        assert (value, method) == (f['value'], f['method'])
        assert set(f['reasons']) <= set(reasons)
        assert (raw, conf) == ((None, None) if f['value'] is None else (q4(f['raw_confidence']), q4(f['confidence'])))
    # 3) Run metadata: languages (incl. missing OCR packs), model versions, review flags.
    row = db.execute("""SELECT language,ocr_languages,missing_ocr_languages,model_versions,review_required,review_reasons,
        extraction_profile,field_sources FROM extraction_runs WHERE id=%s""", (run,)).fetchone()
    assert row == (meta['language'], meta['ocr_languages'], meta['missing_ocr_languages'], meta['model_versions'],
                   meta['review_required'], meta['review_reasons'], meta['extraction_profile'], meta['field_sources'])
    # 4) Evidence boxes come back exactly (5 decimals) through the read model.
    for name, f in meta['fields'].items():
        api = db.execute("""SELECT evidence FROM v_document_ai_fields WHERE document_id=%s AND field_name=%s""",
                         (doc, name)).fetchone()[0]
        want = sorted(([e['page'], [round(c, 5) for c in e['bbox']], e['text']] for e in f['evidence']),
                      key=lambda e: (e[0], e[1][1], e[1][0]))
        got = [[e['page'], [float(c) for c in e['bbox']], e['text']] for e in api]
        assert got == want
    if kind == 'INVOICE':
        po_ref = meta['fields'].get('po_reference', {}).get('value')
        assert db.execute('SELECT po_reference FROM invoices WHERE document_id=%s', (doc,)).fetchone()[0] == po_ref


# ------------------------------------------------------------------ human edits -> audit + A8

def test_human_edit_is_recorded_and_feeds_anomaly_a8(db, tenants):
    payload = extract(D1 / 'd1_01_invoice_t0.pdf', 'INVOICE')
    company, user = tenants['a'], tenants['ua']
    as_role(db, 'docflow_app', company)
    doc, invoice, run = save_document(db, company, user, payload)
    total = payload['extraction']['fields']['total_amount']
    assert total['confidence'] >= 0.95 and total['evidence'], 'fixture premise: confident, evidenced AI total'
    db.execute('UPDATE invoices SET total_amount=%s WHERE id=%s', ('99999.00', invoice))
    db.execute('SELECT ai_record_correction(%s,%s,%s,%s)', (doc, 'total_amount', '99999.00', user))
    # Audit history: AI value, human value, who, which AI run, revision bumped by the edit.
    row = db.execute("""SELECT field,old_value,new_value,confidence,has_evidence,run_id,corrected_by
        FROM v_ai_correction_feed WHERE document_id=%s""", (doc,)).fetchone()
    assert row[:3] == ('total_amount', total['value'], '99999.00')
    assert (row[3], row[4], row[5], str(row[6])) == (q4(total['confidence']), True, run, user)
    # Saving the extracted rows and the human edit share this test's single transaction: one bump, 1 -> 2.
    assert db.execute('SELECT revision FROM documents WHERE id=%s', (doc,)).fetchone()[0] == 2
    # The feed is the exact input of anomalies.detect(): A8 is raised and stored.
    feed = db.execute("""SELECT field,old_value,new_value,confidence::float,has_evidence FROM v_ai_correction_feed
        WHERE document_id=%s""", (doc,)).fetchall()
    h = payload['header']
    document = {'id': str(doc), 'supplier_name': h['supplier_name'], 'number': h['number'], 'date': h['date'],
                'total_amount': '99999.00', 'items': payload['items'],
                'corrections': [dict(zip(('field', 'old_value', 'new_value', 'confidence', 'has_evidence'), r)) for r in feed]}
    result = anomalies.detect(document, {})
    assert 'A8' in {s['code'] for s in result['signals']}
    db.execute('SELECT ai_store_anomalies(%s,%s)', (doc, Jsonb(result)))
    assert db.execute("SELECT severity FROM anomaly_flags WHERE document_id=%s AND code='A8'", (doc,)).fetchone()[0] == \
        next(s['severity'] for s in result['signals'] if s['code'] == 'A8')
    assert db.execute('SELECT risk_score,risk_level FROM documents WHERE id=%s', (doc,)).fetchone() == \
        (result['risk_score'], result['risk_level'])


def test_duplicate_detector_output_round_trip(db, tenants):
    payload = extract(D1 / 'd1_01_invoice_t0.pdf', 'INVOICE')
    company, user = tenants['a'], tenants['ua']
    as_role(db, 'docflow_app', company)
    first, _, _ = save_document(db, company, user, payload)
    second, _, _ = save_document(db, company, user, payload)
    h = payload['header']
    as_dict = lambda d: {'id': str(d), 'supplier_name': h['supplier_name'], 'number': h['number'],
                         'total_amount': h['total_amount'], 'date': h['date']}
    found = duplicates.find_duplicates(as_dict(second), [as_dict(first)])
    assert [m['basis'] for m in found] == ['SAME_SUPPLIER_AND_NUMBER']
    assert db.execute('SELECT ai_store_duplicates(%s,%s)', (second, Jsonb(found))).fetchone()[0] == 1
    assert db.execute("""SELECT basis,similarity_score FROM duplicate_flags WHERE document_id=%s""",
                      (second,)).fetchone() == ('SAME_SUPPLIER_AND_NUMBER', Decimal(str(found[0]['similarity_score'])).quantize(Decimal('0.001')))


# ------------------------------------------------------------------ matching: AI proposes, human posts

def test_ai_matching_cannot_post_and_human_posting_keeps_amounts_consistent(db, tenants):
    payload = extract(D1 / 'd1_01_invoice_t0.pdf', 'INVOICE')
    company, user = tenants['a'], tenants['ua']
    h, items = payload['header'], payload['items']
    po_number = (payload['extraction']['fields'].get('po_reference') or {}).get('value') or 'PO-INT-1'
    as_role(db, 'docflow_app', company)
    _doc, invoice, _ = save_document(db, company, user, payload, status='APPROVED')
    # A PO that ordered exactly the invoiced lines, as an effective canonical version.
    po_doc = mkdoc(db, company, user, kind='PO')
    po = db.execute("""INSERT INTO purchase_orders(company_id,document_id,po_number,supplier_name,currency,total_amount)
        VALUES(%s,%s,%s,%s,%s,%s) RETURNING id""", (company, po_doc, po_number, h['supplier_name'], h['currency'],
                                                     h['total_amount'])).fetchone()[0]
    version = db.execute("""INSERT INTO po_versions(company_id,purchase_order_id,version_no,status,is_effective,effective_at,
        currency,created_by) VALUES(%s,%s,1,'EFFECTIVE',true,now(),%s,%s) RETURNING id""",
        (company, po, h['currency'], user)).fetchone()[0]
    lines = [db.execute("""INSERT INTO po_version_lines(company_id,po_version_id,line_no,description,uom,quantity,unit_price)
        VALUES(%s,%s,%s,%s,'EA',%s,%s) RETURNING id""", (company, version, it['line_no'], it['description'],
                                                         it['quantity'], it['unit_price'])).fetchone()[0] for it in items]
    inv = {'id': str(invoice), 'po_reference': po_number, 'supplier_name': h['supplier_name'], 'currency': h['currency'],
           'total_amount': h['total_amount'], 'date': h['date'], 'items': items}
    pos = [{'id': str(po), 'number': po_number, 'supplier_name': h['supplier_name'], 'currency': h['currency'],
            'total_amount': h['total_amount'], 'items': items}]
    ranked = hybrid_matching.rank(inv, pos)
    decision = hybrid_matching.decide(ranked)
    assert db.execute('SELECT ai_store_match_candidates(%s,%s,%s)',
                      (invoice, Jsonb([c.as_dict() for c in ranked]), Jsonb(decision))).fetchone()[0] == 1
    assert db.execute('SELECT ai_recommendation FROM matching_candidates WHERE invoice_id=%s',
                      (invoice,)).fetchone()[0] == decision['decision']
    # Whatever the AI recommended, nothing financial exists until a human decides.
    for table in ('matching_decisions', 'invoice_po_line_allocations', 'reconciliation_events'):
        assert db.execute(f'SELECT count(*) FROM {table}').fetchone()[0] == 0
    item_ids = [r[0] for r in db.execute('SELECT id FROM invoice_items WHERE invoice_id=%s ORDER BY line_no', (invoice,))]
    # An AI-only path (no human CONFIRM/MANUAL decision) cannot post an allocation.
    rejected = db.execute("""INSERT INTO matching_decisions(company_id,invoice_id,po_version_id,decision,actor_user_id,
        document_revision,idempotency_key) VALUES(%s,%s,%s,'REJECT',%s,1,'int-reject') RETURNING id""",
        (company, invoice, version, user)).fetchone()[0]
    alloc_sql = """INSERT INTO invoice_po_line_allocations(company_id,invoice_item_id,po_version_line_id,
        matching_decision_id,state,quantity,uom,net_amount,gross_amount,currency,authorized_by,authorized_at,idempotency_key)
        VALUES(%s,%s,%s,%s,'POSTED',%s,'EA',%s,%s,%s,%s,now(),%s) RETURNING id"""
    first = items[0]
    require_failure(db, alloc_sql, (company, item_ids[0], lines[0], rejected, first['quantity'], first['line_total'],
                                    first['line_total'], h['currency'], user, 'int-ai-only'), '23514')
    confirmed = db.execute("""INSERT INTO matching_decisions(company_id,invoice_id,po_version_id,decision,actor_user_id,
        document_revision,idempotency_key) VALUES(%s,%s,%s,'CONFIRM',%s,1,'int-confirm') RETURNING id""",
        (company, invoice, version, user)).fetchone()[0]
    for n, (it, item_id, line) in enumerate(zip(items, item_ids, lines)):
        alloc = db.execute(alloc_sql, (company, item_id, line, confirmed, it['quantity'], it['line_total'],
                                       it['line_total'], h['currency'], user, f'int-a{n}')).fetchone()[0]
        db.execute("""INSERT INTO reconciliation_events(company_id,source_event_id,po_version_id,allocation_id,event_kind,
            signed_quantity,signed_net,signed_gross,currency,actor_user_id,correlation_id)
            VALUES(%s,%s,%s,%s,'INVOICE',%s,%s,%s,%s,%s,%s)""",
            (company, f'int-e{n}', version, alloc, it['quantity'], it['line_total'], it['line_total'], h['currency'],
             user, uuid4()))
    lines_total = sum(Decimal(it['line_total']) for it in items)
    ordered = sum(Decimal(it['quantity']) * Decimal(it['unit_price']) for it in items)
    assert db.execute('SELECT ordered_gross,invoiced_gross,remaining_gross FROM v_po_balance WHERE po_version_id=%s',
                      (version,)).fetchone() == (ordered, lines_total, ordered - lines_total)
    # Payment of the full invoice total settles it; one more cent is refused.
    pay = """INSERT INTO payment_events(company_id,invoice_id,amount,currency,paid_at,authorised_by,verified_evidence_ref,
        idempotency_key) VALUES(%s,%s,%s,%s,now(),%s,'Bank ref 7',%s)"""
    db.execute(pay, (company, invoice, h['total_amount'], h['currency'], user, 'int-pay'))
    require_failure(db, pay, (company, invoice, '0.01', h['currency'], user, 'int-pay-2'), '23514')
    assert db.execute('SELECT invoice_gross,paid_gross,outstanding_gross,payment_status FROM v_invoice_payment_status '
                      'WHERE invoice_id=%s', (invoice,)).fetchone() == \
        (Decimal(h['total_amount']), Decimal(h['total_amount']), Decimal('0.00'), 'PAID')


# ------------------------------------------------------------------ mail classification

def test_mail_classifier_output_stored_with_label_mapping(db, tenants):
    company, user = tenants['a'], tenants['ua']
    raw = ('From: supplier@example.invalid\r\nTo: ap@example.invalid\r\nSubject: Purchase order PO-2026-3212\r\n'
           'Message-ID: <po-1@example.invalid>\r\n\r\nPlease find attached our purchase order PO-2026-3212 '
           'for 3 network cables. Kindly confirm the order and delivery date.\r\n')
    result = classifier.classify(raw)
    conn = db.execute("""INSERT INTO external_connections(company_id,provider,account_label,consented_by)
        VALUES(%s,'GMAIL','ap',%s) RETURNING id""", (company, user)).fetchone()[0]
    msg = db.execute("""INSERT INTO email_messages(company_id,connection_id,provider_message_id,rfc_message_id)
        VALUES(%s,%s,'m-1','<po-1@example.invalid>') RETURNING id""", (company, conn)).fetchone()[0]
    as_role(db, 'docflow_app', company)
    cid = db.execute("SELECT ai_store_classification('EMAIL_MESSAGE',%s,%s)", (msg, Jsonb(result))).fetchone()[0]
    row = db.execute("""SELECT label,predicted_label,decision,model_version,docflow_doc_type_for_label(label)
        FROM ai_classifications WHERE id=%s""", (cid,)).fetchone()
    expected_type = 'PO' if result['label'] == 'PURCHASE_ORDER' else ('UNKNOWN' if result['label'] == 'UNKNOWN' else result['label'])
    assert row == (result['label'], result['predicted'], result['decision'], result['model_version'], expected_type)


# ------------------------------------------------------------------ copilot: read-only, tenant scoped

# Lifecycle intents (ai/intelligence/copilot/nlu.py) -> the DB read model M3's whitelisted function uses.
COPILOT_READ_MODEL = {
    'order_status': 'SELECT purchase_order_id,execution_status,invoicing_status,payment_status,document_status FROM v_po_lifecycle_status',
    'remaining_to_invoice': 'SELECT po_version_id,remaining_gross FROM v_po_balance',
    'overdue_invoices': "SELECT invoice_id FROM v_invoice_payment_status WHERE payment_status='OVERDUE'",
    'payment_outstanding': 'SELECT invoice_id,outstanding_gross FROM v_invoice_outstanding',
    'missing_documents': "SELECT purchase_order_id FROM v_po_lifecycle_status WHERE document_status='MISSING_DOCUMENTS'",
    'amendment_history': 'SELECT purchase_order_id,version_no,status FROM po_versions',
    'unlinked_invoices': """SELECT i.id FROM invoices i WHERE NOT EXISTS (SELECT 1 FROM matching_decisions m
                            WHERE m.invoice_id=i.id AND m.decision IN ('CONFIRM','MANUAL'))""",
    'anomalies': "SELECT document_id,code,severity FROM anomaly_flags WHERE status='OPEN'",
    'duplicates': 'SELECT document_id,matched_document_id,basis FROM duplicate_flags',
}


def test_copilot_reads_are_tenant_scoped_and_cannot_write(db, tenants):
    assert set(COPILOT_READ_MODEL) - set(nlu.INTENTS) == set()
    payload = extract(D1 / 'd1_01_invoice_t0.pdf', 'INVOICE')
    save_document(db, tenants['a'], tenants['ua'], payload)
    save_document(db, tenants['b'], tenants['ub'], payload)
    db.execute("""INSERT INTO anomaly_flags(company_id,document_id,code,severity,explanation)
        SELECT company_id,id,'A2','LOW','b only' FROM documents WHERE company_id=%s""", (tenants['b'],))
    # The copilot runs as the read-only role in a read-only transaction.
    db.execute('SET LOCAL transaction_read_only = on')
    as_role(db, 'docflow_readonly', tenants['a'])
    for intent, sql in COPILOT_READ_MODEL.items():
        db.execute(sql).fetchall()
        assert db.execute(f'SELECT count(*) FROM ({sql}) q').fetchone()[0] >= 0, intent
    assert db.execute('SELECT count(*) FROM anomaly_flags').fetchone()[0] == 0          # tenant b's flag is invisible
    assert db.execute('SELECT count(DISTINCT company_id) FROM invoices').fetchone()[0] == 1
    for statement in ("UPDATE documents SET status='APPROVED'",
                      ("INSERT INTO payment_events(company_id,invoice_id,amount,currency,paid_at,authorised_by,"
                       "verified_evidence_ref,idempotency_key) SELECT company_id,id,1,currency,now(),NULL,'x','x' FROM invoices"),
                      "DELETE FROM anomaly_flags",
                      "SELECT ai_store_anomalies(gen_random_uuid(),'{}'::jsonb)"):
        require_failure(db, statement)
    # The NLU refuses write requests before any intent is chosen.
    assert nlu.action_request('approve every pending invoice now') is not None
    assert nlu.action_request('اعتمد كل الفواتير فورا') is not None
    source = '\n'.join(p.read_text(encoding='utf-8') for p in (ROOT / 'ai' / 'intelligence' / 'copilot').glob('*.py'))
    assert not any(word in source for word in ('psycopg', 'sqlalchemy', 'INSERT INTO', 'UPDATE ', 'DELETE FROM'))


# ------------------------------------------------------------------ backend adapter compatibility

def test_backend_adapter_payload_is_storable(db, tenants):
    backend = ROOT / 'backend'
    if str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    adapter = pytest.importorskip('app.integrations.real_ai_adapter')
    payload = extract(D1 / 'd1_01_invoice_t0.pdf', 'INVOICE')
    output = adapter.map_ai_output(payload, 'INVOICE')
    # The adapter keeps the full AI payload (minus OCR text) in raw["ai_payload"]; that is what M3 stores.
    company, user = tenants['a'], tenants['ua']
    doc = mkdoc(db, company, user)
    as_role(db, 'docflow_app', company)
    run = db.execute('SELECT ai_store_extraction(%s,%s,%s)', (doc, Jsonb(output.raw['ai_payload']), user)).fetchone()[0]
    assert db.execute('SELECT payload FROM extraction_runs WHERE id=%s', (run,)).fetchone()[0] == output.raw['ai_payload']
    assert output.data.number == payload['header']['number']
    assert set(stored_fields(db, run)) == set(payload['extraction']['fields'])
