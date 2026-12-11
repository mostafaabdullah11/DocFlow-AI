"""QA-02-C tranche 4: real durable queue; dedicated disposable test DB only.

Run explicitly with QA02_QUEUE_EXCLUSIVE=1 after DB/worker integration.
Stop all external workers first. This suite starts/stops its own subprocesses.
"""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

import pytest

from qa02_auth_v2 import api, owner, v2_environment, auth, expect
from qa02_approval_v2 import data_for, save
from qa_support import DOCUMENTS, ROOT


@pytest.fixture(scope='session')
def exclusive_queue(database_url):
    if os.environ.get('QA02_QUEUE_EXCLUSIVE') != '1':
        pytest.skip('NOT RUN: dedicated test DB with no external workers required')
    assert (ROOT / 'backend/app/worker.py').is_file() or (
        ROOT / 'backend/app/worker/__main__.py').is_file(), 'BE-02-K worker not integrated'


@pytest.fixture
def queue_owner(exclusive_queue, owner):
    return owner


@contextmanager
def tenant_db(db, company):
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (company,))
        yield db


def jobs(db, company, doc):
    with tenant_db(db, company) as conn:
        return conn.execute('SELECT id::text, kind, status, attempts, max_attempts, '
                            'locked_by, finished_at FROM processing_jobs '
                            'WHERE document_id=%s ORDER BY created_at, id', (doc,)).fetchall()


def upload(api, actor):
    filename = 'invoice_with_items_01.pdf'
    response = expect(api.post('/documents', headers=auth(actor[1]),
                               data={'document_type': 'INVOICE'},
                               files={'file': (filename, (DOCUMENTS / filename).read_bytes(),
                                               'application/pdf')}), 201)
    return response.json()['document_id']


def status(api, actor, doc):
    return expect(api.get(f'/documents/{doc}/status', headers=auth(actor[1])), 200).json()['status']


@contextmanager
def worker():
    env = dict(os.environ)
    # client fixture sets the backend DATABASE_URL to the safe test database.
    env.update(WORKER_CONCURRENCY='1', DOCFLOW_ENABLE_LLM='0', GEMINI_API_KEY='',
               PYTHONPATH=os.pathsep.join([str(ROOT), str(ROOT / 'backend')]))
    assert env.get('APP_ENV') == 'testing' and env.get('DATABASE_URL')
    process = subprocess.Popen([sys.executable, '-m', 'app.worker'],
                               cwd=ROOT / 'backend', env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)


def wait_job(db, company, doc, job_id, target, process, timeout=150):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        assert process.poll() is None, 'Worker exited before finishing the job'
        row = next((r for r in jobs(db, company, doc) if r[0] == job_id), None)
        assert row is not None, 'Persisted job disappeared'
        if row[2] == target:
            assert row[6] is not None, 'Terminal job lacks finished_at'
            return row
        assert row[2] not in {'DEAD', 'SUCCEEDED'}, f'Unexpected terminal status: {row[2]}'
        time.sleep(0.5)
    pytest.fail(f'Job did not reach {target} within {timeout}s')


def queued(api, db, actor):
    doc = upload(api, actor)
    rows = jobs(db, actor[2], doc)
    assert len(rows) == 1, 'Upload must persist one job before any worker runs'
    row = rows[0]
    assert row[1:5] == ('EXTRACT', 'QUEUED', 0, 3)
    assert status(api, actor, doc) in {'UPLOADED', 'PROCESSING'}
    return doc, row[0]


def test_upload_persists_job_and_worker_finishes(api, db, queue_owner):
    actor = queue_owner
    doc, job = queued(api, db, actor)
    with worker() as process:
        row = wait_job(db, actor[2], doc, job, 'SUCCEEDED', process)
        assert row[3] == 1
        assert status(api, actor, doc) == 'PENDING_REVIEW'
    detail = expect(api.get(f'/documents/{doc}', headers=auth(actor[1])), 200).json()
    assert detail['extraction']['outcome'] == 'SUCCESS'


def test_reprocess_creates_separate_job(api, db, queue_owner):
    actor = queue_owner
    doc, first = queued(api, db, actor)
    with worker() as process:
        wait_job(db, actor[2], doc, first, 'SUCCEEDED', process)
    expect(api.post(f'/documents/{doc}/reprocess', headers=auth(actor[1])), 202)
    rows = jobs(db, actor[2], doc)
    assert len(rows) == 2
    second = next(r for r in rows if r[0] != first)
    assert second[1:4] == ('REPROCESS', 'QUEUED', 0)
    with worker() as process:
        wait_job(db, actor[2], doc, second[0], 'SUCCEEDED', process)
    assert status(api, actor, doc) == 'PENDING_REVIEW'


def test_claim_is_exclusive_across_connections(api, db, database_url, queue_owner):
    import psycopg
    actor = queue_owner
    doc, job = queued(api, db, actor)
    with psycopg.connect(database_url, autocommit=True) as other:
        with tenant_db(db, actor[2]) as first:
            claimed = first.execute('SELECT job_id::text FROM jobs_claim_next(%s)',
                                    ('qa-' + uuid4().hex,)).fetchone()
            assert claimed == (job,)
            with tenant_db(other, actor[2]) as second:
                second.execute("SET LOCAL statement_timeout = '3s'")
                assert second.execute('SELECT job_id FROM jobs_claim_next(%s)',
                                      ('qa-other-' + uuid4().hex,)).fetchone() is None
    row = jobs(db, actor[2], doc)[0]
    assert row[2:4] == ('RUNNING', 1)
    # Recover the intentionally abandoned claim so no test job is left running.
    stale(db, actor[2], job, 1)
    with worker() as process:
        wait_job(db, actor[2], doc, job, 'SUCCEEDED', process)


def stale(db, company, job, attempts):
    # Fault injection in fictional test data: simulate a crashed worker's lease.
    with tenant_db(db, company) as conn:
        conn.execute("UPDATE processing_jobs SET status='RUNNING', attempts=%s, "
                     "locked_by='qa-crashed-worker', locked_at=now()-interval '11 minutes' "
                     "WHERE id=%s", (attempts, job))


def test_worker_startup_recovers_stale_job(api, db, queue_owner):
    actor = queue_owner
    doc, job = queued(api, db, actor)
    stale(db, actor[2], job, 1)
    with worker() as process:
        row = wait_job(db, actor[2], doc, job, 'SUCCEEDED', process)
    assert row[3] == 2
    assert len(jobs(db, actor[2], doc)) == 1
    assert status(api, actor, doc) == 'PENDING_REVIEW'


def test_exhausted_stale_job_is_dead_and_manual_entry_works(api, db, queue_owner):
    actor = queue_owner
    doc, job = queued(api, db, actor)
    stale(db, actor[2], job, 3)
    with worker() as process:
        row = wait_job(db, actor[2], doc, job, 'DEAD', process)
    assert row[3] == row[4] == 3
    assert status(api, actor, doc) == 'PENDING_REVIEW'
    detail = expect(api.get(f'/documents/{doc}', headers=auth(actor[1])), 200).json()
    assert detail['extraction']['outcome'] == 'FAILED'
    save(api, doc, (actor[3], actor[1]), data_for('1000'))
    updated = expect(api.get(f'/documents/{doc}', headers=auth(actor[1])), 200).json()
    assert float(updated['extraction']['invoice']['total_amount']) == 1000
