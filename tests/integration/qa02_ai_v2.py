"""QA-02-C tranche 5: real offline extraction, then API/DB persistence.

D2 train fixtures are smoke cases, NOT held-out research evidence. Integrated
cases require an isolated migrated DB, restricted login and exclusive queue.
"""
from decimal import Decimal
import json

import pytest

from qa02_auth_v2 import api, owner, v2_environment, auth, expect
from qa02_processing_v2 import (
    exclusive_queue, queue_owner, jobs, worker, wait_job, tenant_db, status,
)
from qa_support import ROOT, sha256

DATASET = ROOT / 'ai-eval/datasets/D2'
ARABIC = 'd2_13_ar_invoice_t2'
MIXED = 'd2_33_bi_invoice_t2'


def fixture_document(case):
    manifest = json.loads((DATASET / 'manifest.json').read_text(encoding='utf-8'))
    entry = next(e for e in manifest['entries'] if e['id'] == case)
    assert entry['split'] == 'train', 'Never use held-out data in integration smoke tests'
    path = DATASET / entry['document']
    truth_path = DATASET / entry['ground_truth']
    assert sha256(path.read_bytes()) == entry['sha256']
    # Train JSON was generated on Windows; Git may normalize CRLF to LF.
    raw = truth_path.read_bytes()
    lf = raw.replace(b'\r\n', b'\n')
    assert entry['ground_truth_sha256'] in {sha256(raw), sha256(lf), sha256(lf.replace(b'\n', b'\r\n'))}
    return path, json.loads(truth_path.read_text(encoding='utf-8')), entry


@pytest.fixture(scope='module', params=[ARABIC, MIXED], ids=['arabic-scan', 'bilingual-pdf'])
def extracted(request):
    from ai.pipeline import process_document
    from ai.extraction_v2 import to_contract_v2
    path, truth, entry = fixture_document(request.param)
    # Explicit offline mode; calibration profile is restored after the call.
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv('DOCFLOW_ENABLE_LLM', '0')
        mp.setenv('DOCFLOW_EXTRACTION_PROFILE', 'rules+ranker+calibration')
        mp.delenv('GEMINI_API_KEY', raising=False)
        result = to_contract_v2(process_document(path, 'INVOICE', mode='RULES_ONLY'))
    return path, truth, entry, result


def check_box(evidence, pages):
    assert isinstance(evidence['page'], int) and 1 <= evidence['page'] <= pages
    x0, y0, x1, y1 = evidence['bbox']
    assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1
    assert isinstance(evidence['text'], str) and evidence['text'].strip()


def test_language_and_real_ocr(extracted):
    _, truth, entry, result = extracted
    assert result['contract_version'] == 2
    assert result['language'] == truth['language']
    if entry['format'] == 'scan_pdf':
        engine = result['ocr_engine']
        assert engine['name'] == 'tesseract'
        assert 'ara' in engine['languages'].split('+')
        assert not result['extraction'].get('missing_ocr_languages')
        assert result['fields']['total_amount']['method'] in {'OCR_RULE', 'OCR_RANKER'}


def test_header_values_and_po_reference(extracted):
    _, truth, _, result = extracted
    fields = result['fields']
    for name in ('number', 'supplier_name'):
        assert fields[name]['value'] == truth['header'][name]
    assert Decimal(fields['total_amount']['value']) == Decimal(truth['header']['total_amount'])
    assert fields['po_reference']['value'] == truth['extra']['po_reference']


def test_currency_matches_ground_truth(extracted):
    _, truth, _, result = extracted
    assert result['fields']['currency']['value'] == truth['header']['currency']


def test_date_matches_ground_truth(extracted):
    _, truth, _, result = extracted
    assert result['fields']['date']['value'] == truth['header']['date']


def test_confidence_and_explainability_contract(extracted):
    import pymupdf
    from ai.schemas import REASON_CODES
    path, _, _, result = extracted
    with pymupdf.open(path) as pdf:
        pages = len(pdf)
    assert result['extraction']['extraction_profile'] == 'rules+ranker+calibration'
    assert result['extraction']['model_versions'].get('calibration'), 'Calibration model not loaded'
    fields = result['fields']
    for key in ('number', 'total_amount', 'po_reference'):
        assert fields[key]['evidence'], f'{key}: known printed value lacks evidence'
    for key, field in fields.items():
        assert set(field['reasons']) <= set(REASON_CODES), key
        if field['value'] is None:
            continue
        for score in ('confidence', 'raw_confidence'):
            assert isinstance(field[score], (int, float)) and 0 <= field[score] <= 1, (key, score)
        assert bool(field['evidence']) != ('NO_EVIDENCE' in field['reasons']), key
        for evidence in field['evidence']:
            check_box(evidence, pages)
    assert result['line_items'], 'No extracted rows to verify'
    for row in result['line_items']:
        assert set(row['reasons']) <= set(REASON_CODES)
        assert bool(row['evidence']) != ('NO_EVIDENCE' in row['reasons'])
        for evidence in row['evidence']:
            check_box(evidence, pages)


@pytest.fixture(params=[ARABIC, MIXED], ids=['arabic-scan', 'bilingual-pdf'])
def processed_document(request, api, db, queue_owner, monkeypatch):
    path, truth, _ = fixture_document(request.param)
    actor = queue_owner
    monkeypatch.setenv('DOCFLOW_EXTRACTION_PROFILE', 'rules+ranker+calibration')
    response = expect(api.post('/documents', headers=auth(actor[1]),
                               data={'document_type': 'INVOICE'},
                               files={'file': (path.name, path.read_bytes(), 'application/pdf')}), 201)
    doc = response.json()['document_id']
    rows = jobs(db, actor[2], doc)
    assert len(rows) == 1 and rows[0][2] == 'QUEUED'
    with worker() as process:
        wait_job(db, actor[2], doc, rows[0][0], 'SUCCEEDED', process)
    assert status(api, actor, doc) == 'PENDING_REVIEW'
    return doc, actor, truth


def test_api_and_database_persist_v2_extraction(api, db, processed_document):
    doc, actor, truth = processed_document
    detail = expect(api.get(f'/documents/{doc}', headers=auth(actor[1])), 200).json()
    assert detail['extraction']['outcome'] in {'SUCCESS', 'PARTIAL'}
    # BE-02-J defines this route; final H-03 must confirm the response shape.
    response = expect(api.get(f'/documents/{doc}/evidence', headers=auth(actor[1])), 200).json()
    assert response, 'Evidence endpoint returned no evidence'
    preview = expect(api.get(f'/documents/{doc}/preview/1', headers=auth(actor[1])), 200)
    assert preview.content and preview.headers['content-type'].startswith('image/')
    with tenant_db(db, actor[2]) as conn:
        stored = conn.execute('SELECT d.language, i.invoice_number, i.total_amount, i.po_reference '
                              'FROM documents d JOIN invoices i ON i.document_id=d.id '
                              'WHERE d.id=%s', (doc,)).fetchone()
        evidence = conn.execute('SELECT target, field_name, page, bbox_x0, bbox_y0, bbox_x1, bbox_y1, '
                                'source_text, confidence, raw_confidence, reasons '
                                'FROM extraction_evidence WHERE document_id=%s', (doc,)).fetchall()
    assert stored == (truth['language'], truth['header']['number'],
                      Decimal(truth['header']['total_amount']), truth['extra']['po_reference'])
    assert any(row[0] == 'FIELD' and row[1] == 'total_amount' for row in evidence)
    assert any(row[0] == 'LINE_ITEM' for row in evidence)
    for target, name, page, x0, y0, x1, y1, text, calibrated, raw, reasons in evidence:
        assert page == 1 and 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1
        assert text and reasons, (target, name)
        if target == 'FIELD':
            assert calibrated is not None and raw is not None
            assert 0 <= calibrated <= 1 and 0 <= raw <= 1
