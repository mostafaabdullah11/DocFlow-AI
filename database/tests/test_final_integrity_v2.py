"""Migration 138: final M1 audit corrections (settings, jobs, ledger, payments,
lifecycles, purge) and lossless storage of AI/OCR output.

Every expected number is computed by hand in the comment next to it.
"""
import copy
import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from conftest import mkdoc, mkinvoice, require_failure
from psycopg.types.json import Jsonb
from test_finance_ledger_v2 import build_po, post_invoice

SAMPLES = Path(__file__).resolve().parents[2] / 'docs' / 'ai' / 'samples' / 'v2'


def sample(name):
    return json.loads((SAMPLES / f'{name}.json').read_text(encoding='utf-8'))['response']


def as_app(db, company):
    db.execute('SET LOCAL ROLE docflow_app')
    db.execute("SELECT set_config('app.company_id',%s,true)", (company,))


def invoice_doc(db, tenants, company_key='a', **doc):
    company, user = tenants[company_key], tenants['u' + company_key]
    document = mkdoc(db, company, user, **doc)
    invoice = mkinvoice(db, company, document)
    return company, user, document, invoice


def store(db, document, payload, actor=None):
    return db.execute('SELECT ai_store_extraction(%s,%s,%s)', (document, Jsonb(payload), actor)).fetchone()[0]


def drawable(evidence):
    page, (x0, y0, x1, y1) = evidence['page'], evidence['bbox']
    return page >= 1 and 0 <= round(x0, 5) < round(x1, 5) <= 1 and 0 <= round(y0, 5) < round(y1, 5) <= 1


# ---------------------------------------------------------------- settings / types

def test_unknown_document_type_and_label_mapping(db, tenants):
    mkdoc(db, tenants['a'], tenants['ua'], kind='UNKNOWN')
    rows = db.execute("""SELECT docflow_doc_type_for_label('PURCHASE_ORDER'), docflow_doc_type_for_label('INVOICE'),
                         docflow_doc_type_for_label('OTHER'), docflow_doc_type_for_label('SOMETHING_ELSE'),
                         docflow_doc_type_for_label(NULL)""").fetchone()
    assert rows == ('PO', 'INVOICE', 'OTHER', 'UNKNOWN', 'UNKNOWN')
    doc = mkdoc(db, tenants['a'], tenants['ua'])
    require_failure(db, "UPDATE documents SET doc_type='NOT_A_TYPE' WHERE id=%s", (doc,), '23514')


# ---------------------------------------------------------------- durable worker

def _job(db, company, user, **changes):
    doc = mkdoc(db, company, user)
    cols = {'company_id': company, 'document_id': doc, 'kind': 'EXTRACT', 'run_after': datetime(2000, 1, 1, tzinfo=UTC)}
    cols.update(changes)
    names = list(cols)
    return db.execute(f"INSERT INTO processing_jobs({','.join(names)}) VALUES({','.join(['%s'] * len(names))}) RETURNING id",
                      list(cols.values())).fetchone()[0]


def test_worker_claims_across_tenants_only_without_context(db, tenants):
    ja = _job(db, tenants['a'], tenants['ua'], created_at=datetime(2000, 1, 1, 0, 0, 1, tzinfo=UTC))
    jb = _job(db, tenants['b'], tenants['ub'], created_at=datetime(2000, 1, 1, 0, 0, 2, tzinfo=UTC))
    # A tenant-scoped request never sees the other tenant's job.
    db.execute("SELECT set_config('app.company_id',%s,true)", (tenants['b'],))
    assert db.execute("SELECT job_id FROM jobs_claim_next('api')").fetchone()[0] == jb
    assert db.execute("SELECT job_id FROM jobs_claim_next('api')").fetchone() is None
    # The worker has no tenant yet: it claims the oldest job of any tenant and learns company_id.
    db.execute("SELECT set_config('app.company_id','',true)")
    db.execute('SET LOCAL ROLE docflow_app')
    job_id, company_id, _ = db.execute("SELECT * FROM jobs_claim_next('worker-1')").fetchone()
    assert (job_id, str(company_id)) == (ja, tenants['a'])


def test_job_failure_backoff_then_dead_and_completion(db, tenants):
    job = _job(db, tenants['a'], tenants['ua'], max_attempts=2)
    db.execute("SELECT set_config('app.company_id',%s,true)", (tenants['a'],))
    assert db.execute("SELECT job_id FROM jobs_claim_next('w')").fetchone()[0] == job
    assert db.execute("SELECT jobs_fail(%s,%s)", (job, 'OCR timeout')).fetchone()[0] == 'QUEUED'
    status, attempts, delay, error = db.execute(
        "SELECT status,attempts,run_after-now(),last_error FROM processing_jobs WHERE id=%s", (job,)).fetchone()
    # attempts=1 -> backoff 2^1 = 2 minutes.
    assert (status, attempts, error) == ('QUEUED', 1, 'OCR timeout') and timedelta(minutes=1) < delay <= timedelta(minutes=2)
    # Backoff is respected: the job is not claimable before run_after.
    assert db.execute("SELECT * FROM jobs_claim_next('w')").fetchone() is None
    db.execute("UPDATE processing_jobs SET run_after=now()-interval '1 second' WHERE id=%s", (job,))
    assert db.execute("SELECT job_id FROM jobs_claim_next('w')").fetchone()[0] == job
    assert db.execute("SELECT jobs_fail(%s,%s)", (job, 'x' * 900)).fetchone()[0] == 'DEAD'
    status, attempts, err_len, finished = db.execute(
        "SELECT status,attempts,length(last_error),finished_at IS NOT NULL FROM processing_jobs WHERE id=%s", (job,)).fetchone()
    assert (status, attempts, err_len, finished) == ('DEAD', 2, 500, True)
    other = _job(db, tenants['a'], tenants['ua'])
    assert db.execute("SELECT job_id FROM jobs_claim_next('w')").fetchone()[0] == other
    assert db.execute('SELECT jobs_complete(%s)', (other,)).fetchone()[0] is True
    assert db.execute('SELECT jobs_complete(%s)', (other,)).fetchone()[0] is False


def test_exhausted_queued_job_moves_to_dead_on_claim(db, tenants):
    job = _job(db, tenants['a'], tenants['ua'], max_attempts=1, attempts=1)
    db.execute("SELECT set_config('app.company_id',%s,true)", (tenants['a'],))
    assert db.execute("SELECT job_id FROM jobs_claim_next('w')").fetchone() is None
    assert db.execute('SELECT status FROM processing_jobs WHERE id=%s', (job,)).fetchone()[0] == 'DEAD'


# ---------------------------------------------------------------- AI extraction storage

def test_store_nested_v2_extraction_without_loss(db, tenants):
    payload = sample('en_pdf')
    _company, user, document, _invoice = invoice_doc(db, tenants)
    run = store(db, document, payload, user)
    meta = payload['extraction']
    stored = {k: v for k, v in payload.items() if k != 'ocr_text'}
    row = db.execute("""SELECT run_no,contract_version,document_type,outcome,language,text_source,ocr_languages,
        missing_ocr_languages,extraction_profile,model_versions,review_required,review_reasons,field_sources,
        payload,payload_sha256,created_by FROM extraction_runs WHERE id=%s""", (run,)).fetchone()
    assert row[:6] == (1, 2, 'INVOICE', payload['outcome'], meta['language'], meta['document']['text_source'])
    assert row[6:12] == (meta['ocr_languages'], meta['missing_ocr_languages'], meta['extraction_profile'],
                         meta['model_versions'], meta['review_required'], meta['review_reasons'])
    assert row[12] == meta['field_sources'] and row[13] == stored and str(row[15]) == user
    # The hash is of the stored JSON as PostgreSQL renders it.
    rendered = db.execute('SELECT payload::text FROM extraction_runs WHERE id=%s', (run,)).fetchone()[0]
    assert row[14] == hashlib.sha256(rendered.encode('utf-8')).hexdigest()
    results = {r[0]: r[1:] for r in db.execute("""SELECT field_name,value,confidence,raw_confidence,method,reasons,
        evidence_count FROM extraction_field_results WHERE run_id=%s""", (run,))}
    assert set(results) == set(meta['fields'])
    for name, field in meta['fields'].items():
        value, conf, raw, method, reasons, count = results[name]
        assert value == field['value'] and method == field['method']
        if field['value'] is None:
            assert conf is None and raw is None and count == 0
        else:
            assert conf == Decimal(str(field['confidence'])).quantize(Decimal('0.0001'))
            assert raw == Decimal(str(field['raw_confidence'])).quantize(Decimal('0.0001'))
            assert count == sum(drawable(e) for e in field['evidence'])
            assert set(field['reasons']) <= set(reasons)
    boxes = db.execute("SELECT count(*) FROM extraction_evidence WHERE run_id=%s AND target='FIELD'", (run,)).fetchone()[0]
    assert boxes == sum(drawable(e) for f in meta['fields'].values() for e in f['evidence'])
    lines = db.execute("SELECT count(*) FROM extraction_evidence WHERE run_id=%s AND target='LINE_ITEM'", (run,)).fetchone()[0]
    assert lines == sum(drawable(e) for le in meta['line_evidence'] for e in le['evidence'])
    language, po_reference = db.execute("""SELECT d.language,i.po_reference FROM documents d JOIN invoices i
        ON i.document_id=d.id WHERE d.id=%s""", (document,)).fetchone()
    assert language == meta['language'] and po_reference == meta['fields']['po_reference']['value']
    # Read model: latest value + drawable evidence for the review UI.
    api = db.execute("""SELECT value,method,jsonb_array_length(evidence) FROM v_document_ai_fields
        WHERE document_id=%s AND field_name='total_amount'""", (document,)).fetchone()
    total = meta['fields']['total_amount']
    assert api == (total['value'], total['method'], sum(drawable(e) for e in total['evidence']))


def test_reprocessing_keeps_history_and_runs_are_immutable(db, tenants):
    payload = sample('en_pdf')
    _, _, document, _ = invoice_doc(db, tenants)
    first = store(db, document, payload)
    second = store(db, document, payload)
    assert db.execute('SELECT array_agg(run_no ORDER BY run_no) FROM extraction_runs WHERE document_id=%s',
                      (document,)).fetchone()[0] == [1, 2]
    assert db.execute('SELECT count(DISTINCT run_no) FROM v_document_ai_fields WHERE document_id=%s',
                      (document,)).fetchone()[0] == 1
    require_failure(db, "UPDATE extraction_runs SET outcome='FAILED' WHERE id=%s", (first,), '23514')
    require_failure(db, "UPDATE extraction_field_results SET value='x' WHERE run_id=%s", (second,), '23514')
    # The application role can only append: no UPDATE/DELETE privilege at all.
    as_app(db, tenants['a'])
    require_failure(db, 'DELETE FROM extraction_field_results WHERE run_id=%s', (second,), '42501')
    require_failure(db, 'DELETE FROM extraction_runs WHERE id=%s', (first,), '42501')
    require_failure(db, 'DELETE FROM field_corrections WHERE document_id=%s', (document,), '42501')


def test_store_arabic_scan_with_missing_ocr_language(db, tenants):
    payload = sample('ar_scan')
    _, _, document, _ = invoice_doc(db, tenants)
    run = store(db, document, payload)
    missing, review, reasons = db.execute(
        'SELECT missing_ocr_languages,review_required,review_reasons FROM extraction_runs WHERE id=%s', (run,)).fetchone()
    meta = payload['extraction']
    assert missing == meta['missing_ocr_languages'] == ['ara']
    assert review is True and reasons == meta['review_reasons']
    # Missing fields are explicit: no value, no confidence, no box.
    assert db.execute("""SELECT count(*) FROM extraction_field_results WHERE run_id=%s AND value IS NULL
        AND method='MISSING' AND confidence IS NULL AND evidence_count=0""", (run,)).fetchone()[0] == \
        sum(1 for f in meta['fields'].values() if f['value'] is None)


def test_store_failed_result_flat_v2_and_v1_shapes(db, tenants):
    failed = sample('failed')
    _, _, doc1, _ = invoice_doc(db, tenants)
    run = store(db, doc1, failed)
    assert db.execute('SELECT outcome,contract_version FROM extraction_runs WHERE id=%s', (run,)).fetchone() == ('FAILED', 2)
    assert db.execute('SELECT count(*) FROM extraction_field_results WHERE run_id=%s', (run,)).fetchone()[0] == 0

    flat = {'document_type': 'INVOICE', 'outcome': 'SUCCESS', 'contract_version': 2, 'language': 'ar',
            'fields': {'number': {'value': 'ف-77', 'confidence': 0.91, 'raw_confidence': 0.8, 'method': 'OCR_RULE',
                                  'reasons': ['LABEL_MATCH_NUMBER'],
                                  'evidence': [{'page': 1, 'bbox': [0.6, 0.1, 0.8, 0.12], 'text': 'ف-77'}]}},
            'line_items': [{'line_no': 1, 'evidence': [{'page': 1, 'bbox': [0.1, 0.4, 0.9, 0.42], 'text': 'row'}],
                            'reasons': ['TABLE_ROW']}]}
    _, _, doc2, _ = invoice_doc(db, tenants)
    run = store(db, doc2, flat)
    assert db.execute("SELECT value,method,evidence_count FROM extraction_field_results WHERE run_id=%s",
                      (run,)).fetchone() == ('ف-77', 'OCR_RULE', 1)
    assert db.execute("SELECT line_no,reasons FROM extraction_evidence WHERE run_id=%s AND target='LINE_ITEM'",
                      (run,)).fetchone() == (1, ['TABLE_ROW'])
    assert db.execute('SELECT language FROM documents WHERE id=%s', (doc2,)).fetchone()[0] == 'ar'

    v1 = {'document_type': 'INVOICE', 'outcome': 'PARTIAL', 'header': {'number': 'INV-1', 'total_amount': '10.00'},
          'field_confidence': {'header.number': 0.9}, 'items': [], 'warnings': ['MISSING_DATE']}
    _, _, doc3, _ = invoice_doc(db, tenants)
    run = store(db, doc3, v1)
    rows = dict(db.execute("SELECT field_name,(value,confidence,method)::text FROM extraction_field_results WHERE run_id=%s",
                           (run,)).fetchall())
    assert db.execute('SELECT contract_version,warnings FROM extraction_runs WHERE id=%s', (run,)).fetchone() == (1, ['MISSING_DATE'])
    assert rows['number'] == '(INV-1,0.9000,UNSPECIFIED)'
    assert rows['total_amount'] == '(10.00,,UNSPECIFIED)' and rows['date'] == '(,,MISSING)' and len(rows) == 8


def test_invalid_evidence_is_counted_never_stored_as_box(db, tenants):
    payload = {'document_type': 'INVOICE', 'outcome': 'SUCCESS', 'contract_version': 2,
               'fields': {'total_amount': {'value': '50.00', 'confidence': 0.7, 'raw_confidence': 0.6,
                                           'method': 'PDF_TEXT_RULE', 'reasons': ['PATTERN_MATCH'],
                                           'evidence': [{'page': 1, 'bbox': [0.5, 0.1, 0.4, 0.2], 'text': 'bad'},
                                                        {'page': 0, 'bbox': [0.1, 0.1, 0.2, 0.2], 'text': 'bad'},
                                                        {'page': 1, 'bbox': ['x', 0, 1, 1], 'text': 'bad'}]}}}
    _, _, document, _ = invoice_doc(db, tenants)
    run = store(db, document, payload)
    assert db.execute('SELECT invalid_evidence_count FROM extraction_runs WHERE id=%s', (run,)).fetchone()[0] == 3
    count, reasons = db.execute('SELECT evidence_count,reasons FROM extraction_field_results WHERE run_id=%s', (run,)).fetchone()
    assert count == 0 and reasons == ['PATTERN_MATCH', 'NO_EVIDENCE']
    assert db.execute('SELECT count(*) FROM extraction_evidence WHERE run_id=%s', (run,)).fetchone()[0] == 0


def test_document_type_mismatch_and_bad_payload_rejected(db, tenants):
    _, _, document, _ = invoice_doc(db, tenants)
    bad = copy.deepcopy(sample('en_pdf'))
    bad['document_type'] = 'PO'
    require_failure(db, 'SELECT ai_store_extraction(%s,%s,NULL)', (document, Jsonb(bad)), '23514')
    require_failure(db, 'SELECT ai_store_extraction(%s,%s,NULL)', (document, Jsonb([1, 2])), '22023')
    require_failure(db, 'SELECT ai_store_extraction(%s,%s,NULL)', (str(uuid4()), Jsonb(sample('en_pdf'))), '23503')


# ---------------------------------------------------------------- human corrections

def test_corrections_keep_ai_value_and_are_not_duplicated(db, tenants):
    payload = sample('en_pdf')
    company, user, document, _ = invoice_doc(db, tenants)
    run = store(db, document, payload)
    ai_total = payload['extraction']['fields']['total_amount']['value']
    # Same amount written differently is not a correction ("1500" == "1500.00").
    same = str(Decimal(ai_total).normalize()) if '.' in ai_total else ai_total + '.00'
    assert db.execute('SELECT ai_record_correction(%s,%s,%s,%s)', (document, 'total_amount', same, user)).fetchone()[0] is None
    cid = db.execute('SELECT ai_record_correction(%s,%s,%s,%s)', (document, 'total_amount', '1.00', user)).fetchone()[0]
    row = db.execute("""SELECT ai_value,human_value,run_id,ai_method,ai_had_evidence,corrected_by
        FROM field_corrections WHERE id=%s""", (cid,)).fetchone()
    total = payload['extraction']['fields']['total_amount']
    assert row == (ai_total, '1.00', run, total['method'], any(drawable(e) for e in total['evidence']), user) or \
        (row[0], row[1], row[2], row[3], row[4], str(row[5])) == (ai_total, '1.00', run, total['method'],
                                                                 any(drawable(e) for e in total['evidence']), user)
    assert db.execute('SELECT ai_record_correction(%s,%s,%s,%s)', (document, 'total_amount', '1.00', user)).fetchone()[0] is None
    require_failure(db, "UPDATE field_corrections SET human_value='\"2\"' WHERE id=%s", (cid,), '23514')
    corrected = db.execute("""SELECT sum(corrected_count) FROM v_extraction_quality
        WHERE company_id=%s AND field_name='total_amount'""", (company,)).fetchone()[0]
    assert corrected == 1
    # Without an AI run there is nothing to correct (manual entry).
    _, _, manual, _ = invoice_doc(db, tenants)
    assert db.execute('SELECT ai_record_correction(%s,%s,%s,%s)', (manual, 'number', 'X', user)).fetchone()[0] is None
    require_failure(db, 'SELECT ai_record_correction(%s,%s,%s,NULL)', (document, 'number', 'X'), '23502')


def test_human_po_reference_is_not_overwritten_by_reprocessing(db, tenants):
    payload = sample('en_pdf')
    _, user, document, invoice = invoice_doc(db, tenants)
    store(db, document, payload)
    db.execute("UPDATE invoices SET po_reference='PO-HUMAN-1' WHERE id=%s", (invoice,))
    db.execute('SELECT ai_record_correction(%s,%s,%s,%s)', (document, 'po_reference', 'PO-HUMAN-1', user))
    store(db, document, payload)
    assert db.execute('SELECT po_reference FROM invoices WHERE id=%s', (invoice,)).fetchone()[0] == 'PO-HUMAN-1'


def test_business_edit_bumps_revision_once_and_stales_approvals(db, tenants):
    company, user, document, invoice = invoice_doc(db, tenants, status='PENDING_REVIEW')
    before = db.execute('SELECT revision FROM documents WHERE id=%s', (document,)).fetchone()[0]
    db.execute("""INSERT INTO approval_steps(company_id,document_id,step_number,decision,decided_by,decided_role,document_revision)
                  VALUES(%s,%s,1,'APPROVE',%s,'ADMIN',%s)""", (company, document, user, before))
    assert db.execute('SELECT is_current FROM v_current_approval_steps WHERE document_id=%s', (document,)).fetchone()[0] is True
    db.execute("UPDATE invoices SET total_amount=200 WHERE id=%s", (invoice,))
    db.execute("UPDATE invoices SET total_amount=300 WHERE id=%s", (invoice,))
    db.execute("""INSERT INTO invoice_items(company_id,invoice_id,line_no,description,quantity,unit_price,line_total)
                  VALUES(%s,%s,1,'x',1,300,300)""", (company, invoice))
    # Three edits in one transaction = one new revision.
    assert db.execute('SELECT revision FROM documents WHERE id=%s', (document,)).fetchone()[0] == before + 1
    assert db.execute('SELECT is_current FROM v_current_approval_steps WHERE document_id=%s', (document,)).fetchone()[0] is False


# ---------------------------------------------------------------- classification

def _mail(db, company, user):
    conn = db.execute("""INSERT INTO external_connections(company_id,provider,account_label,consented_by,credential_envelope_ref)
        VALUES(%s,'GMAIL','ap@example.invalid',%s,'vault://env/1') RETURNING id""", (company, user)).fetchone()[0]
    thread = db.execute("""INSERT INTO email_threads(company_id,connection_id,provider_thread_id,subject)
        VALUES(%s,%s,%s,'Invoice 77') RETURNING id""", (company, conn, str(uuid4()))).fetchone()[0]
    msg = db.execute("""INSERT INTO email_messages(company_id,connection_id,thread_id,provider_message_id,sender_address,
        recipient_addresses,subject,body_storage_ref,body_digest)
        VALUES(%s,%s,%s,%s,'s@example.invalid',ARRAY['ap@example.invalid'],'Invoice 77','blob://b/1',%s) RETURNING id""",
        (company, conn, thread, str(uuid4()), 'd' * 64)).fetchone()[0]
    att = db.execute("""INSERT INTO email_attachments(company_id,email_message_id,provider_attachment_id,source_sha256,
        normalized_filename,content_storage_ref) VALUES(%s,%s,'a1',%s,'invoice-77.pdf','blob://a/1') RETURNING id""",
        (company, msg, 'e' * 64)).fetchone()[0]
    db.execute("""INSERT INTO sync_cursors(company_id,connection_id,mailbox,cursor_value)
        VALUES(%s,%s,'ap@example.invalid','h-123')""", (company, conn))
    return conn, thread, msg, att


def test_classification_results_stored_and_review_enforced(db, tenants):
    company, user = tenants['a'], tenants['ua']
    _, thread, msg, att = _mail(db, company, user)
    review = {'label': 'UNKNOWN', 'predicted': 'INVOICE', 'confidence': 0.41, 'probabilities': {'INVOICE': 0.41},
              'decision': 'REVIEW_REQUIRED', 'flags': ['LOW_CONFIDENCE'], 'evidence': [{'token': 'invoice'}],
              'model_version': 'mail-nb-1'}
    cid = db.execute("SELECT ai_store_classification('EMAIL_MESSAGE',%s,%s)", (msg, Jsonb(review))).fetchone()[0]
    assert db.execute('SELECT label,predicted_label,decision,flags FROM ai_classifications WHERE id=%s',
                      (cid,)).fetchone() == ('UNKNOWN', 'INVOICE', 'REVIEW_REQUIRED', ['LOW_CONFIDENCE'])
    auto = dict(review, label='PURCHASE_ORDER', predicted='PURCHASE_ORDER', confidence=0.97, decision='AUTO', flags=[])
    db.execute("SELECT ai_store_classification('EMAIL_ATTACHMENT',%s,%s)", (att, Jsonb(auto)))
    db.execute("SELECT ai_store_classification('EMAIL_THREAD',%s,%s)", (thread, Jsonb(auto)))
    # Review required can never carry an automatic business label.
    require_failure(db, "SELECT ai_store_classification('EMAIL_MESSAGE',%s,%s)",
                    (msg, Jsonb(dict(review, label='INVOICE'))), '23514')
    require_failure(db, "SELECT ai_store_classification('EMAIL_MESSAGE',%s,%s)", (str(uuid4()), Jsonb(review)))
    require_failure(db, "UPDATE ai_classifications SET label='INVOICE', decision='AUTO' WHERE id=%s", (cid,), '23514')
    db.execute("UPDATE ai_classifications SET reviewed_label='INVOICE',reviewed_by=%s,reviewed_at=now() WHERE id=%s",
               (user, cid))
    # Another tenant's subject is rejected under RLS context.
    _, _, msg_b, _ = _mail(db, tenants['b'], tenants['ub'])
    as_app(db, company)
    require_failure(db, "SELECT ai_store_classification('EMAIL_MESSAGE',%s,%s)", (msg_b, Jsonb(review)), '23503')


# ---------------------------------------------------------------- anomalies / duplicates

def test_anomaly_and_duplicate_outputs_stored_idempotently(db, tenants):
    company, user = tenants['a'], tenants['ua']
    doc = mkdoc(db, company, user)
    other = mkdoc(db, company, user)
    result = {'risk_score': 72, 'risk_level': 'HIGH', 'signals': [
        {'code': 'A1', 'name': 'AMOUNT_OUTLIER', 'severity': 'HIGH', 'explanation': 'Total far above usual', 'values': {'z': 9.1}},
        {'code': 'A2', 'name': 'PRICE_INCREASE', 'severity': 'MEDIUM', 'explanation': 'Price +40%', 'values': {}, 'resolved': True}]}
    assert db.execute('SELECT ai_store_anomalies(%s,%s)', (doc, Jsonb(result))).fetchone()[0] == 1
    assert db.execute('SELECT ai_store_anomalies(%s,%s)', (doc, Jsonb(result))).fetchone()[0] == 0
    assert db.execute('SELECT risk_score,risk_level FROM documents WHERE id=%s', (doc,)).fetchone() == (72, 'HIGH')
    flag = db.execute("SELECT id FROM anomaly_flags WHERE document_id=%s AND code='A1'", (doc,)).fetchone()[0]
    require_failure(db, "UPDATE anomaly_flags SET status='RESOLVED',resolved_by=%s,resolved_at=now() WHERE id=%s",
                    (user, flag), '23514')
    db.execute("""UPDATE anomaly_flags SET status='RESOLVED',resolved_by=%s,resolved_at=now(),
                  resolution_note='Supplier confirmed re-issue' WHERE id=%s""", (user, flag))
    matches = [{'candidate_id': other, 'basis': 'SAME_SUPPLIER_AND_NUMBER', 'similarity_score': 0.96,
                'explanation': {'supplier': 0.96}}]
    assert db.execute('SELECT ai_store_duplicates(%s,%s)', (doc, Jsonb(matches))).fetchone()[0] == 1
    reverse = [dict(matches[0], candidate_id=doc)]
    assert db.execute('SELECT ai_store_duplicates(%s,%s)', (other, Jsonb(reverse))).fetchone()[0] == 0
    assert db.execute('SELECT similarity_score FROM duplicate_flags WHERE document_id=%s', (doc,)).fetchone()[0] == Decimal('0.960')


# ---------------------------------------------------------------- matching candidates

def test_ai_candidates_never_create_decisions_or_postings(db, tenants):
    company, _user, po, version, _line = build_po(db, tenants)
    _, _, _, invoice = invoice_doc(db, tenants)
    candidates = [{'po_id': po, 'candidate_score': 0.9123, 'calibrated_confidence': 0.951, 'ambiguity_margin': 0.4,
                   'matching_model_version': 'match-1', 'reasons': ['PO_REFERENCE_EXACT'], 'conflicts': [],
                   'anchors': ['po_reference'], 'evidence': [{'field': 'po_reference'}],
                   'proposed_line_links': [{'invoice_line': 1, 'po_line': 1}], 'breakdown': {'reference': 1.0}}]
    n = db.execute('SELECT ai_store_match_candidates(%s,%s,%s)',
                   (invoice, Jsonb(candidates), Jsonb({'decision': 'AUTO_ASSOCIATE', 'po_id': po}))).fetchone()[0]
    assert n == 1
    row = db.execute("""SELECT po_version_id,calibrated_score,raw_score,candidate_rank,ai_recommendation,anchors,
        proposed_line_links FROM matching_candidates WHERE invoice_id=%s""", (invoice,)).fetchone()
    assert row == (version, Decimal('0.951'), Decimal('0.9123'), 1, 'AUTO_ASSOCIATE', ['po_reference'],
                   [{'invoice_line': 1, 'po_line': 1}])
    # "AUTO_ASSOCIATE" is advice only: no decision, allocation or ledger row exists.
    for table in ('matching_decisions', 'invoice_po_line_allocations', 'reconciliation_events'):
        assert db.execute(f'SELECT count(*) FROM {table} WHERE company_id=%s', (company,)).fetchone()[0] == 0
    require_failure(db, 'UPDATE matching_candidates SET calibrated_score=1 WHERE invoice_id=%s', (invoice,), '23514')
    require_failure(db, 'SELECT ai_store_match_candidates(%s,%s,NULL)',
                    (invoice, Jsonb([dict(candidates[0], po_id=str(uuid4()))])), '23503')


# ---------------------------------------------------------------- allocations / ledger

def _item(db, invoice):
    return db.execute('SELECT id FROM invoice_items WHERE invoice_id=%s', (invoice,)).fetchone()[0]


def _decision(db, company, invoice, version, user, key):
    return db.execute("""INSERT INTO matching_decisions(company_id,invoice_id,po_version_id,decision,actor_user_id,
        document_revision,idempotency_key) VALUES(%s,%s,%s,'CONFIRM',%s,1,%s) RETURNING id""",
        (company, invoice, version, user, key)).fetchone()[0]


ALLOC = """INSERT INTO invoice_po_line_allocations(company_id,invoice_item_id,po_version_line_id,matching_decision_id,
  state,quantity,uom,net_amount,gross_amount,currency,authorized_by,authorized_at,idempotency_key)
  VALUES(%s,%s,%s,%s,'POSTED',%s,'EA',%s,%s,'EGP',%s,now(),%s) RETURNING id"""
EVENT = """INSERT INTO reconciliation_events(company_id,source_event_id,po_version_id,allocation_id,event_kind,
  signed_quantity,signed_net,signed_gross,currency,actor_user_id,correlation_id)
  VALUES(%s,%s,%s,%s,%s,%s,%s,%s,'EGP',%s,%s)"""


def test_invoice_line_cannot_be_allocated_twice(db, tenants):
    c, u, _, v, line = build_po(db, tenants)
    invoice, _, _ = post_invoice(db, c, u, v, line, Decimal('150000.00'), 'over-a')
    item = _item(db, invoice)
    d2 = _decision(db, c, invoice, v, u, 'over-a-d2')
    # The 150,000 line is fully allocated; another 100,000 from it would count money twice.
    require_failure(db, ALLOC, (c, item, line, d2, 1, 100000, 100000, u, 'over-a-2'), '23514')
    # Splitting a fresh line in parts is allowed up to exactly its amount: 1.0 + 0.5 = 1.5 units.
    _invoice2, _, _ = post_invoice(db, c, u, v, line, Decimal('50000.00'), 'over-b')
    assert db.execute('SELECT invoiced_gross FROM v_po_balance WHERE po_version_id=%s', (v,)).fetchone()[0] == Decimal('200000.00')


def test_reversal_mirrors_posting_once_and_corrections_stay_in_bounds(db, tenants):
    c, u, _, v, line = build_po(db, tenants)
    post_invoice(db, c, u, v, line, Decimal('150000.00'), 'rev')
    alloc = db.execute("SELECT id FROM invoice_po_line_allocations WHERE idempotency_key='rev-alloc'").fetchone()[0]
    # Second INVOICE posting of the same allocation (new source id) would double count.
    require_failure(db, EVENT, (c, 'rev-dup', v, alloc, 'INVOICE', 1.5, 150000, 150000, u, uuid4()), '23505')
    # Correction up to the authorised amount only: 150,000 + 10,000 > 150,000.
    require_failure(db, EVENT, (c, 'rev-c1', v, alloc, 'CORRECTION', 0, 10000, 10000, u, uuid4()), '23514')
    db.execute(EVENT, (c, 'rev-c2', v, alloc, 'CORRECTION', 0, -10000, -10000, u, uuid4()))
    assert db.execute('SELECT invoiced_gross FROM v_po_balance WHERE po_version_id=%s', (v,)).fetchone()[0] == Decimal('140000.00')
    require_failure(db, EVENT, (c, 'rev-r1', v, alloc, 'REVERSAL', -1.5, -100000, -100000, u, uuid4()), '23514')
    db.execute(EVENT, (c, 'rev-r2', v, alloc, 'REVERSAL', -1.5, -150000, -150000, u, uuid4()))
    require_failure(db, EVENT, (c, 'rev-r3', v, alloc, 'REVERSAL', -1.5, -150000, -150000, u, uuid4()), '23505')
    require_failure(db, EVENT, (c, 'rev-c3', v, alloc, 'CORRECTION', 0, 10000, 10000, u, uuid4()), '23514')
    # 150,000 - 10,000 - 150,000 = -10,000: the earlier correction must itself be reversed by a human,
    # the ledger exposes it instead of hiding it.
    assert db.execute('SELECT invoiced_gross FROM v_po_balance WHERE po_version_id=%s', (v,)).fetchone()[0] == Decimal('-10000.00')


# ---------------------------------------------------------------- payments / lifecycles

PAY = """INSERT INTO payment_events(company_id,invoice_id,amount,currency,paid_at,authorised_by,verified_evidence_ref,
  idempotency_key) VALUES(%s,%s,%s,'EGP',now(),%s,'Bank statement 42',%s)"""


def test_payments_require_approval_and_never_exceed_outstanding(db, tenants):
    c, u, _, v, line = build_po(db, tenants)
    _, _, _, pending = invoice_doc(db, tenants, status='PENDING_REVIEW')
    require_failure(db, PAY, (c, pending, 10, u, 'pay-pending'), '23514')
    invoice, _, _ = post_invoice(db, c, u, v, line, Decimal('200000.00'), 'pay')
    doc = mkdoc(db, c, u, kind='CREDIT_NOTE', status='APPROVED', approved_by=u, approved_at=datetime.now(UTC))
    credit = db.execute("INSERT INTO credit_notes(company_id,document_id,source_invoice_id,currency,total_amount) "
                        "VALUES(%s,%s,%s,'EGP',50000) RETURNING id", (c, doc, invoice)).fetchone()[0]
    cline = db.execute("INSERT INTO credit_note_lines(company_id,credit_note_id,line_no,quantity,net_amount) "
                       "VALUES(%s,%s,1,0.5,50000) RETURNING id", (c, credit)).fetchone()[0]
    d = _decision(db, c, invoice, v, u, 'pay-credit-d')
    alloc = db.execute("""INSERT INTO invoice_po_line_allocations(company_id,credit_note_line_id,po_version_line_id,
        matching_decision_id,state,quantity,uom,net_amount,gross_amount,currency,authorized_by,authorized_at,idempotency_key)
        VALUES(%s,%s,%s,%s,'POSTED',0.5,'EA',50000,50000,'EGP',%s,now(),'pay-credit-a') RETURNING id""",
        (c, cline, line, d, u)).fetchone()[0]
    db.execute(EVENT, (c, 'pay-credit-e', v, alloc, 'CREDIT', -0.5, -50000, -50000, u, uuid4()))
    # Credit line already fully allocated: a second 0.1 unit is rejected.
    d2 = _decision(db, c, invoice, v, u, 'pay-credit-d2')
    require_failure(db, """INSERT INTO invoice_po_line_allocations(company_id,credit_note_line_id,po_version_line_id,
        matching_decision_id,state,quantity,uom,net_amount,gross_amount,currency,authorized_by,authorized_at,idempotency_key)
        VALUES(%s,%s,%s,%s,'POSTED',0.1,'EA',10000,10000,'EGP',%s,now(),'pay-credit-a2')""", (c, cline, line, d2, u), '23514')
    # Owed = 200,000 - 50,000 credit = 150,000.
    db.execute(PAY, (c, invoice, 100000, u, 'pay-1'))
    require_failure(db, PAY, (c, invoice, Decimal('50000.01'), u, 'pay-2'), '23514')
    db.execute(PAY, (c, invoice, 50000, u, 'pay-3'))
    assert db.execute('SELECT outstanding_gross,payment_status FROM v_invoice_payment_status WHERE invoice_id=%s',
                      (invoice,)).fetchone() == (Decimal('0.00'), 'PAID')


def test_four_independent_po_lifecycles(db, tenants):
    c, u, po, v, line = build_po(db, tenants)
    invoice, _, _ = post_invoice(db, c, u, v, line, Decimal('200000.00'), 'life')
    status = lambda: db.execute("""SELECT execution_status,invoicing_status,payment_status,document_status,
        ordered_gross,invoiced_gross,remaining_gross FROM v_po_lifecycle_status WHERE purchase_order_id=%s""", (po,)).fetchone()
    assert status() == ('PENDING', 'PARTIALLY_INVOICED', 'UNPAID', 'COMPLETE',
                        Decimal('500000.00'), Decimal('200000.00'), Decimal('300000.00'))
    db.execute("""INSERT INTO fulfilment_events(company_id,po_version_line_id,quantity,uom,occurred_at,verified_evidence_ref,
        authorized_by,idempotency_key) VALUES(%s,%s,2,'EA',now(),'GRN-1',%s,'life-f1')""", (c, line, u))
    db.execute(PAY, (c, invoice, 50000, u, 'life-p1'))
    assert status()[:3] == ('PARTIALLY_COMPLETED', 'PARTIALLY_INVOICED', 'PARTIALLY_PAID')
    # Overdue is independent of execution: due date passed with 150,000 still owed.
    db.execute('UPDATE invoices SET due_date=%s, invoice_date=%s WHERE id=%s',
               (date.today() - timedelta(days=1), date.today() - timedelta(days=30), invoice))
    assert db.execute('SELECT payment_status FROM v_invoice_payment_status WHERE invoice_id=%s', (invoice,)).fetchone()[0] == 'OVERDUE'
    assert status()[2] == 'OVERDUE'
    db.execute("""INSERT INTO fulfilment_events(company_id,po_version_line_id,quantity,uom,occurred_at,verified_evidence_ref,
        authorized_by,idempotency_key) VALUES(%s,%s,3,'EA',now(),'GRN-2',%s,'life-f2')""", (c, line, u))
    post_invoice(db, c, u, v, line, Decimal('300000.00'), 'life2')
    assert status()[:2] == ('COMPLETED', 'FULLY_INVOICED')
    db.execute("""INSERT INTO document_requirements(company_id,document_type,required_for,is_required)
        VALUES(%s,'DELIVERY_NOTE','EXECUTION',true)""", (c,))
    assert status()[3] == 'MISSING_DOCUMENTS'
    # A delivery note of another project does not satisfy this PO; one of the PO's project does.
    project = db.execute("INSERT INTO projects(company_id,project_code,name) VALUES(%s,'P-1','Tower') RETURNING id",
                         (c,)).fetchone()[0]
    db.execute('UPDATE documents SET project_id=%s WHERE id=(SELECT document_id FROM purchase_orders WHERE id=%s)',
               (project, po))
    mkdoc(db, c, u, kind='DELIVERY_NOTE')
    assert status()[3] == 'MISSING_DOCUMENTS'
    mkdoc(db, c, u, kind='DELIVERY_NOTE', project_id=project)
    assert status()[3] == 'COMPLETE'
    require_failure(db, 'UPDATE invoices SET due_date=%s WHERE id=%s', (date.today() - timedelta(days=60), invoice), '23514')


def test_cancelled_po_execution_status(db, tenants):
    c, u, po, v, _ = build_po(db, tenants)
    db.execute("""INSERT INTO po_status_events(company_id,purchase_order_id,po_version_id,lifecycle,status,change_reason,
        actor_user_id,idempotency_key) VALUES(%s,%s,%s,'EXECUTION','CANCELLED','Supplier withdrew',%s,'cancel-1')""",
        (c, po, v, u))
    assert db.execute('SELECT execution_status,invoicing_status FROM v_po_lifecycle_status WHERE purchase_order_id=%s',
                      (po,)).fetchone() == ('CANCELLED', 'NOT_INVOICED')


# ---------------------------------------------------------------- purge

def test_connection_purge_removes_content_keeps_identity_and_audits(db, tenants):
    company, user = tenants['a'], tenants['ua']
    conn, thread, msg, att = _mail(db, company, user)
    require_failure(db, 'SELECT connection_purge_content(%s,%s,%s)', (conn, user, ' '), '23514')
    counts = db.execute('SELECT connection_purge_content(%s,%s,%s)', (conn, user, 'Mailbox disconnected')).fetchone()[0]
    assert counts == {'messages': 1, 'attachments': 1, 'threads': 1, 'cursors': 1}
    assert db.execute("""SELECT subject,sender_address,recipient_addresses,body_storage_ref,body_digest,
        provider_message_id IS NOT NULL,deleted_at IS NOT NULL FROM email_messages WHERE id=%s""", (msg,)).fetchone() == \
        (None, None, None, None, 'd' * 64, True, True)
    assert db.execute('SELECT content_storage_ref,normalized_filename,source_sha256 FROM email_attachments WHERE id=%s',
                      (att,)).fetchone() == (None, '[redacted]', 'e' * 64)
    assert db.execute('SELECT subject FROM email_threads WHERE id=%s', (thread,)).fetchone()[0] is None
    assert db.execute("""SELECT credential_envelope_ref,disconnected_at IS NOT NULL FROM external_connections
        WHERE id=%s""", (conn,)).fetchone() == (None, True)
    audit = db.execute("""SELECT details->>'reason' FROM audit_logs WHERE action='connection.purge'
        AND entity_id=%s""", (conn,)).fetchone()[0]
    assert audit == 'Mailbox disconnected'
    # Idempotent: a second purge finds nothing left to redact in attachments.
    assert db.execute('SELECT connection_purge_content(%s,%s,%s)', (conn, user, 'again')).fetchone()[0]['attachments'] == 0


# ---------------------------------------------------------------- RLS on new objects

def test_new_ai_tables_are_tenant_isolated_and_append_only_for_app(db, tenants):
    payload = sample('en_pdf')
    _, user, document, _ = invoice_doc(db, tenants)
    _, _user_b, doc_b, _ = invoice_doc(db, tenants, company_key='b')
    as_app(db, tenants['a'])
    run = store(db, document, payload, user)
    assert db.execute('SELECT count(*) FROM extraction_field_results WHERE run_id=%s', (run,)).fetchone()[0] == \
        len(payload['extraction']['fields'])
    # Another tenant's document is invisible, so it cannot be written to.
    require_failure(db, 'SELECT ai_store_extraction(%s,%s,NULL)', (doc_b, Jsonb(payload)), '23503')
    require_failure(db, 'UPDATE extraction_runs SET outcome=outcome WHERE id=%s', (run,), '42501')
    db.execute("SELECT set_config('app.company_id',%s,true)", (tenants['b'],))
    for view in ('extraction_runs', 'extraction_field_results', 'v_document_ai_fields', 'v_extraction_quality'):
        assert db.execute(f'SELECT count(*) FROM {view} WHERE company_id=%s', (tenants['a'],)).fetchone()[0] == 0
    db.execute("SELECT set_config('app.company_id','',true)")
    assert db.execute('SELECT count(*) FROM extraction_runs').fetchone()[0] == 0
