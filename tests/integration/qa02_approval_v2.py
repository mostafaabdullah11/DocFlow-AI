"""QA-02-C tranche 3: approval workflow against real API and PostgreSQL.

Run explicitly after H-09 and the v2 schema/worker handoffs. No mocked
permissions, OCR, or approval engine. Synthetic risk rows isolate policy tests;
intelligence signal generation is covered separately.
"""
from datetime import date
from decimal import Decimal
import time

import pytest

from qa02_auth_v2 import api, owner, v2_environment, auth, expect
from qa02_management_v2 import create_user, activate_password
from qa_support import DOCUMENTS, invoice_data


@pytest.fixture
def actors(api, owner):
    token = owner[1]

    current = expect(
        api.get('/company/settings', headers=auth(token)),
        200
    ).json()

    expect(api.put('/company/settings', headers=auth(token), json={
        'default_currency': 'EGP',
        'dual_approval_threshold': 50000,
        'enforce_separation_of_duties': True,
        'require_2fa_for_privileged': current['require_2fa_for_privileged'],
        'duplicate_window_days': current['duplicate_window_days'],
    }), 200)

    result = {'owner': (owner[3], token)}

    for label, role, extra in [
        ('uploader', 'EMPLOYEE', {}),
        ('reviewer', 'MANAGER', {'approval_limit': 100000}),
        ('manager', 'MANAGER', {'approval_limit': 10000}),
        ('senior', 'MANAGER', {'approval_limit': 100000}),
        ('admin', 'ADMIN', {}),
    ]:
        uid, email, temporary = create_user(api, token, role, **extra)
        access, _ = activate_password(api, email, temporary)
        result[label] = (uid, access)

    return result


def get_doc(api, doc, actor):
    return expect(api.get(f'/documents/{doc}', headers=auth(actor[1])), 200).json()


def revision(document):
    # v1 accepts updated_at; DB-02-D adds an integer revision in v2.
    # H-03/H-09 must confirm the final wire representation.
    return document['revision'] if 'revision' in document else document['updated_at']


def action(api, doc, actor, name, *, old_revision=None, **extra):
    rev = revision(get_doc(api, doc, actor)) if old_revision is None else old_revision
    return api.post(f'/documents/{doc}/{name}', headers=auth(actor[1]),
                    json={'revision': rev, **extra})


def save(api, doc, actor, data):
    return expect(api.put(f'/documents/{doc}/data', headers=auth(actor[1]), json={
        'revision': revision(get_doc(api, doc, actor)), 'data': data, 'note': 'QA fictional correction',
    }), 200)


def data_for(amount, currency='EGP', **changes):
    total = str(Decimal(amount).quantize(Decimal('0.01')))
    data = invoice_data(business_date=date.today().isoformat(), currency=currency,
                        subtotal=total, tax_amount='0.00', total_amount=total,
                        items=[{'description': 'QA Item', 'quantity': '1',
                                'unit_price': total, 'line_total': total}])
    data.update(changes)
    return data


def make_invoice(api, actors, amount='1000', currency='EGP', *, upload_by='uploader',
                 reviewed=True, changes=None):
    uploader = actors[upload_by]
    filename = 'invoice_with_items_01.pdf'
    upload = expect(api.post('/documents', headers=auth(uploader[1]),
                            data={'document_type': 'INVOICE'},
                            files={'file': (filename, (DOCUMENTS / filename).read_bytes(),
                                            'application/pdf')}), 201)
    doc = upload.json()['document_id']
    import os
    import sys
    import subprocess
    from pathlib import Path
    from urllib.parse import urlparse

    company = expect(api.get(
        "/auth/me", headers=auth(uploader[1])
    ), 200).json()["company_id"]

    url = os.environ["QA02_WORKER_DATABASE_URL"]
    target = urlparse(url)
    assert target.hostname == "127.0.0.1"
    assert target.port == 15433
    assert target.path == "/docflow_retest_test"
    assert target.username == "docflow_worker_login"

    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ)
    env["DATABASE_URL"] = url
    env["PYTHONPATH"] = os.pathsep.join(
        [str(root), str(root / "backend")]
    )

    worker = subprocess.Popen(
        [sys.executable, "-m", "app.worker",
         "--company", company, "--concurrency", "1"],
        cwd=root / "backend",
        env=env
    )
    try:
        # Real durable worker must be running with access to the same test storage.
        deadline = time.monotonic() + 90
        while True:
            state = get_doc(api, doc, uploader)['status']
            if state == 'PENDING_REVIEW':
                break
            assert state in ('UPLOADED', 'PROCESSING'), f'Unexpected processing status: {state}'
            assert time.monotonic() < deadline, 'Real test worker did not finish within 90s'
            time.sleep(1)
    finally:
        if worker.poll() is None:
            worker.terminate()
            try:
                worker.wait(timeout=15)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait()
    save(api, doc, uploader, data_for(amount, currency, **(changes or {})))
    if reviewed:
        expect(action(api, doc, actors['reviewer'], 'review'), 200)
        assert get_doc(api, doc, uploader)['status'] == 'REVIEWED'
    return doc


def steps(db, company, doc):
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (company,))
        return db.execute('SELECT step_number, decision, decided_by::text, decided_role, '
                          'document_revision FROM approval_steps WHERE document_id=%s '
                          'ORDER BY document_revision, step_number', (doc,)).fetchall()


def rejected(response, reason=None, statuses=(403, 409)):
    assert response.status_code in statuses, f'Expected policy denial, got {response.status_code}'
    if reason:
        body = response.json()
        details = body.get('details')
        # Final reason-code envelope is not yet frozen. Accept code directly or
        # in structured details; never accept generic free-text as evidence.
        codes = [body.get('code'), body.get('reason_code')]
        if isinstance(details, dict):
            codes.extend([details.get('code'), details.get('reason_code')])
        assert reason in codes, f'Missing required policy reason {reason}'


def denied_unchanged(api, db, company, doc, actor, reason=None, statuses=(403, 409)):
    before = get_doc(api, doc, actor)['status'], steps(db, company, doc)
    rejected(action(api, doc, actor, 'approve'), reason, statuses)
    assert (get_doc(api, doc, actor)['status'], steps(db, company, doc)) == before


def test_default_approval_policy(api, owner):
    policy = expect(api.get('/company/settings', headers=auth(owner[1])), 200).json()
    assert Decimal(str(policy['dual_approval_threshold'])) == 50000
    assert policy['enforce_separation_of_duties'] is True


@pytest.mark.parametrize('amount', ['9999.99', '10000'])
def test_manager_within_limit(api, db, owner, actors, amount):
    doc = make_invoice(api, actors, amount)
    expect(action(api, doc, actors['manager'], 'approve'), 200)
    assert get_doc(api, doc, actors['owner'])['status'] == 'APPROVED'
    rows = steps(db, owner[2], doc)
    assert len(rows) == 1 and rows[0][:4] == (1, 'APPROVE', actors['manager'][0], 'MANAGER')


def test_manager_above_limit(api, db, owner, actors):
    doc = make_invoice(api, actors, '10000.01')
    denied_unchanged(api, db, owner[2], doc, actors['manager'], 'LIMIT_EXCEEDED')
    expect(action(api, doc, actors['admin'], 'approve'), 200)
    assert get_doc(api, doc, actors['owner'])['status'] == 'APPROVED'


def test_dual_approval_boundary_and_distinct_final_admin(api, db, owner, actors):
    doc = make_invoice(api, actors, '50000')
    expect(action(api, doc, actors['senior'], 'approve'), 200)
    assert get_doc(api, doc, actors['owner'])['status'] == 'REVIEWED'
    first = steps(db, owner[2], doc)
    assert len(first) == 1 and first[0][:4] == (1, 'APPROVE', actors['senior'][0], 'MANAGER')
    denied_unchanged(api, db, owner[2], doc, actors['senior'])
    uid, email, temporary = create_user(api, actors['owner'][1], 'MANAGER', approval_limit=100000)
    access, _ = activate_password(api, email, temporary)
    # A distinct Manager with enough limit must still not be final approver.
    denied_unchanged(api, db, owner[2], doc, (uid, access))
    expect(action(api, doc, actors['admin'], 'approve'), 200)
    assert get_doc(api, doc, actors['owner'])['status'] == 'APPROVED'
    final = steps(db, owner[2], doc)
    assert len(final) == 2 and final[1][:4] == (2, 'APPROVE', actors['admin'][0], 'ADMIN')
    assert first[0][4] == final[1][4]
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (owner[2],))
        assert db.execute('SELECT approved_by::text FROM documents WHERE id=%s', (doc,)).fetchone()[0] == actors['admin'][0]


def test_same_admin_cannot_approve_twice(api, db, owner, actors):
    doc = make_invoice(api, actors, '50000')
    expect(action(api, doc, actors['admin'], 'approve'), 200)
    assert get_doc(api, doc, actors['owner'])['status'] == 'REVIEWED'
    denied_unchanged(api, db, owner[2], doc, actors['admin'], 'SECOND_APPROVER_MUST_DIFFER')
    expect(action(api, doc, actors['owner'], 'approve'), 200)
    assert get_doc(api, doc, actors['owner'])['status'] == 'APPROVED'


def test_separation_of_duties(api, db, owner, actors):
    doc = make_invoice(api, actors, upload_by='senior')
    denied_unchanged(api, db, owner[2], doc, actors['senior'], 'SOD_UPLOADER')
    denied_unchanged(api, db, owner[2], doc, actors['reviewer'], 'SOD_REVIEWER')
    denied_unchanged(api, db, owner[2], doc, actors['uploader'], statuses=(403,))
    expect(action(api, doc, actors['admin'], 'approve'), 200)
    assert get_doc(api, doc, actors['owner'])['status'] == 'APPROVED'


def test_foreign_currency_requires_admin(api, db, owner, actors):
    doc = make_invoice(api, actors, currency='USD')
    denied_unchanged(api, db, owner[2], doc, actors['manager'], 'ADMIN_REQUIRED_FOREIGN_CURRENCY')
    expect(action(api, doc, actors['admin'], 'approve'), 200)
    assert get_doc(api, doc, actors['owner'])['status'] == 'APPROVED'


def seed_risk(db, company, doc, flags, score):
    # Real tenant-scoped rows, deliberately NOT testing anomaly generation.
    # Seed after review to isolate the approval policy from OCR/ranking noise.
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (company,))
        db.execute('DELETE FROM anomaly_flags WHERE document_id=%s', (doc,))
        ids = []
        for code, severity in flags:
            ids.append(str(db.execute('INSERT INTO anomaly_flags(company_id,document_id,code,severity,explanation) '
                                      'VALUES (%s,%s,%s,%s,%s) RETURNING id',
                                      (company, doc, code, severity, 'QA synthetic risk fixture')).fetchone()[0]))
        db.execute("UPDATE documents SET risk_score=%s,risk_level='HIGH' WHERE id=%s", (score, doc))
    return ids


def test_high_risk_requires_admin(api, db, owner, actors):
    doc = make_invoice(api, actors)
    # Three MEDIUM signals = HIGH risk score 60, no unresolved HIGH signal.
    seed_risk(db, owner[2], doc, [('A2', 'MEDIUM'), ('A5', 'MEDIUM'), ('A6', 'MEDIUM')], 60)
    denied_unchanged(api, db, owner[2], doc, actors['manager'], 'ADMIN_REQUIRED_HIGH_RISK')
    expect(action(api, doc, actors['admin'], 'approve'), 200)
    assert get_doc(api, doc, actors['owner'])['status'] == 'APPROVED'


def test_unresolved_high_anomalies_block_even_admin(api, db, owner, actors):
    doc = make_invoice(api, actors)
    flags = seed_risk(db, owner[2], doc, [('A1', 'HIGH'), ('A3', 'HIGH')], 80)
    denied_unchanged(api, db, owner[2], doc, actors['admin'])
    for flag in flags:
        expect(api.post(f'/anomalies/{flag}/resolve', headers=auth(actors['admin'][1]),
                        json={'status': 'DISMISSED', 'note': 'QA verified fictional supplier history'}), 200)
    expect(action(api, doc, actors['admin'], 'approve'), 200)
    assert get_doc(api, doc, actors['owner'])['status'] == 'APPROVED'


def test_review_is_required(api, db, owner, actors):
    doc = make_invoice(api, actors, reviewed=False)
    denied_unchanged(api, db, owner[2], doc, actors['admin'], statuses=(409, 422))
    expect(action(api, doc, actors['reviewer'], 'review'), 200)
    expect(action(api, doc, actors['admin'], 'approve'), 200)


def test_unacknowledged_validation_error_blocks_approval(api, db, owner, actors):
    doc = make_invoice(api, actors, changes={'total_amount': '1100.00'})
    admin = actors['admin']
    issues = expect(api.get(f'/documents/{doc}/checks', headers=auth(admin[1])), 200).json()['issues']
    issue = next(i for i in issues if i['rule_code'] == 'R1' and not i['acknowledged'])
    denied_unchanged(api, db, owner[2], doc, admin, statuses=(409, 422))
    expect(api.post(f"/issues/{issue['id']}/acknowledge", headers=auth(admin[1]),
                    json={'note': 'QA verified fictional rounding discrepancy'}), 200)
    if get_doc(api, doc, admin)['status'] != 'REVIEWED':
        expect(action(api, doc, actors['reviewer'], 'review'), 200)
    expect(action(api, doc, admin, 'approve'), 200)
    assert get_doc(api, doc, admin)['status'] == 'APPROVED'


@pytest.mark.parametrize('recovery', ['reopen', 'edit'])
def test_rejection_requires_reason_and_can_recover(api, db, owner, actors, recovery):
    doc = make_invoice(api, actors)
    admin = actors['admin']
    rejected(action(api, doc, admin, 'reject', reason='123456789'), statuses=(400, 422))
    assert get_doc(api, doc, admin)['status'] == 'REVIEWED' and not steps(db, owner[2], doc)
    reason = 'QA supplier correction required'
    expect(action(api, doc, admin, 'reject', reason=reason), 200)
    assert get_doc(api, doc, admin)['status'] == 'REJECTED'
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (owner[2],))
        assert db.execute('SELECT rejected_by::text,rejection_reason FROM documents WHERE id=%s', (doc,)).fetchone() == (admin[0], reason)
    if recovery == 'reopen':
        expect(action(api, doc, admin, 'reopen'), 200)
    else:
        save(api, doc, actors['uploader'], data_for('1000'))
    assert get_doc(api, doc, admin)['status'] == 'PENDING_REVIEW'
    expect(action(api, doc, actors['reviewer'], 'review'), 200)
    # Use a different eligible user to avoid relying on rejection-step reuse.
    expect(action(api, doc, actors['owner'], 'approve'), 200)
    assert get_doc(api, doc, admin)['status'] == 'APPROVED'


def test_edit_invalidates_partial_approval_and_stale_revision(api, db, owner, actors):
    doc = make_invoice(api, actors, '50000')
    senior, admin = actors['senior'], actors['admin']
    expect(action(api, doc, senior, 'approve'), 200)
    old = revision(get_doc(api, doc, admin))
    old_steps = steps(db, owner[2], doc)
    assert len(old_steps) == 1
    save(api, doc, actors['uploader'], data_for('51000'))
    assert revision(get_doc(api, doc, admin)) != old
    assert action(api, doc, admin, 'approve', old_revision=old).status_code == 409
    if get_doc(api, doc, admin)['status'] == 'PENDING_REVIEW':
        expect(action(api, doc, actors['reviewer'], 'review'), 200)
    expect(action(api, doc, admin, 'approve'), 200)
    assert get_doc(api, doc, admin)['status'] == 'REVIEWED', 'Stale approval counted toward new revision'
    expect(action(api, doc, actors['owner'], 'approve'), 200)
    assert get_doc(api, doc, admin)['status'] == 'APPROVED'
    new = steps(db, owner[2], doc)
    current_revision = max(row[4] for row in new)
    assert current_revision > old_steps[0][4]
    assert [row[2] for row in new if row[4] == current_revision] == [admin[0], actors['owner'][0]]


def test_approval_queue_and_policy_detail(api, actors):
    doc = make_invoice(api, actors)
    manager = actors['manager']
    detail = expect(api.get(f'/documents/{doc}/approval', headers=auth(manager[1])), 200).json()
    assert detail['required_steps'] == 1 and 'MANAGER' in detail['next_step_roles']
    queue = expect(api.get('/approvals/queue', headers=auth(manager[1])), 200).json()
    items = queue['items'] if isinstance(queue, dict) else queue
    assert doc in [item['document_id'] for item in items]
    reviewer_queue = expect(api.get('/approvals/queue', headers=auth(actors['reviewer'][1])), 200).json()
    reviewer_items = reviewer_queue['items'] if isinstance(reviewer_queue, dict) else reviewer_queue
    assert doc not in [item['document_id'] for item in reviewer_items]
    expect(api.get('/approvals/queue', headers=auth(actors['uploader'][1])), 403)
    expect(action(api, doc, manager, 'approve'), 200)
    queue = expect(api.get('/approvals/queue', headers=auth(manager[1])), 200).json()
    items = queue['items'] if isinstance(queue, dict) else queue
    assert doc not in [item['document_id'] for item in items]
