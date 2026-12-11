"""DB-02 security, workflow and audit integration tests."""
from decimal import Decimal
from uuid import uuid4

import psycopg
import pytest
from conftest import mkdoc, require_failure


def test_company_settings_created_for_new_tenants(db, tenants):
    for company_id in (tenants['a'], tenants['b']):
        row = db.execute('SELECT default_currency, duplicate_window_days, dual_approval_threshold '
                         'FROM company_settings WHERE company_id=%s', (company_id,)).fetchone()
        # Section 6.4 defaults (corrected by migration 138; 104 had 90 days / 100,000).
        assert row == ('EGP', 3, Decimal('50000.00'))


def test_login_attempts_record_and_count(db):
    email = f'{uuid4()}@example.invalid'
    db.execute('SELECT login_attempts_record(%s,%s::inet,false)', (email.upper(), '127.0.0.1'))
    db.execute('SELECT login_attempts_record(%s,%s::inet,true)', (email.upper(), '127.0.0.1'))
    assert db.execute("SELECT login_attempts_recent(%s, now()-interval '1 day')", (email,)).fetchone()[0] == 1


def test_login_attempt_purge_does_not_delete_fresh(db):
    email = f'{uuid4()}@example.invalid'
    db.execute("INSERT INTO login_attempts(email_normalized,ip_address,succeeded,attempted_at) VALUES(%s,'127.0.0.1',false,now()-interval '40 days')", (email,))
    db.execute("INSERT INTO login_attempts(email_normalized,ip_address,succeeded) VALUES(%s,'127.0.0.1',false)", (email,))
    db.execute('SELECT login_attempts_purge_old()')
    assert db.execute('SELECT count(*) FROM login_attempts WHERE email_normalized=%s', (email,)).fetchone()[0] == 1


def test_audit_hash_chain_and_append_only(db, tenants):
    a = tenants['a']
    for i in range(4):
        db.execute("INSERT INTO audit_logs(company_id,actor_user_id,actor_role,action,entity_type,outcome,details) VALUES(%s,%s,'OWNER',%s,'document','SUCCESS',%s::jsonb)",
                   (a, tenants['ua'], f'document.check.{i}', '{"safe":true}'))
    valid, broken, checked = db.execute('SELECT * FROM verify_audit_chain(%s)', (a,)).fetchone()
    assert valid is True and broken is None and checked >= 4
    require_failure(db, "UPDATE audit_logs SET action='tampered' WHERE company_id=%s", (a,), '23514')
    require_failure(db, 'DELETE FROM audit_logs WHERE company_id=%s', (a,), '23514')


def test_reject_requires_reason_and_actor(db, tenants):
    doc = mkdoc(db, tenants['a'], tenants['ua'])
    require_failure(db, "UPDATE documents SET status='REJECTED' WHERE id=%s", (doc,), '23514')
    db.execute("UPDATE documents SET status='REJECTED',rejected_by=%s,rejected_at=now(),rejection_reason='Document cannot be accepted' WHERE id=%s", (tenants['ua'], doc))
    assert db.execute('SELECT status FROM documents WHERE id=%s', (doc,)).fetchone()[0] == 'REJECTED'


def test_approval_step_one_decision_per_user_revision(db, tenants):
    doc = mkdoc(db, tenants['a'], tenants['ua'])
    query = "INSERT INTO approval_steps(company_id,document_id,step_number,decision,decided_by,decided_role,document_revision) VALUES(%s,%s,%s,'APPROVE',%s,'OWNER',1)"
    db.execute(query, (tenants['a'], doc, 1, tenants['ua']))
    require_failure(db, query, (tenants['a'], doc, 2, tenants['ua']), '23505')


def test_job_claim_is_idempotent_and_tenant_scoped(db, tenants):
    doc = mkdoc(db, tenants['a'], tenants['ua'])
    job_id = db.execute("INSERT INTO processing_jobs(company_id,document_id,kind) VALUES(%s,%s,'EXTRACT') RETURNING id", (tenants['a'], doc)).fetchone()[0]
    db.execute("SELECT set_config('app.company_id',%s,true)", (tenants['a'],))
    claimed = db.execute("SELECT * FROM jobs_claim_next('test-worker')").fetchone()
    assert claimed is not None and claimed[0] == job_id
    assert db.execute("SELECT * FROM jobs_claim_next('test-worker')").fetchone() is None
    db.execute("UPDATE processing_jobs SET locked_at=now()-interval '2 hours' WHERE id=%s", (job_id,))
    assert db.execute("SELECT jobs_requeue_stuck(interval '1 hour')").fetchone()[0] == 1
    assert db.execute('SELECT status FROM processing_jobs WHERE id=%s', (job_id,)).fetchone()[0] == 'QUEUED'


def test_rls_fail_closed_and_cross_tenant_write(db, tenants):
    a, b = tenants['a'], tenants['b']
    # Local CI needs a migration superuser (e.g. postgres) to SET ROLE.
    db.execute('SET LOCAL ROLE docflow_app')
    assert db.execute('SELECT count(*) FROM companies WHERE id IN (%s,%s)', (a,b)).fetchone()[0] == 0
    db.execute("SELECT set_config('app.company_id',%s,true)", (a,))
    assert db.execute('SELECT count(*) FROM companies WHERE id IN (%s,%s)', (a,b)).fetchone()[0] == 1
    assert db.execute('SELECT count(*) FROM users WHERE company_id=%s', (b,)).fetchone()[0] == 0
    require_failure(db, "INSERT INTO users(company_id,email,full_name,password_hash,role) VALUES(%s,%s,'Bad Tenant','hash','EMPLOYEE')",
                    (b, f'{uuid4()}@example.invalid'), '42501')


def test_rls_auth_lookup_has_minimal_columns(db, tenants):
    db.execute('SET LOCAL ROLE docflow_app')
    email = f"{tenants['ua']}@example.invalid"
    row = db.execute('SELECT * FROM auth_find_user_by_email(%s)', (email,)).fetchone()
    assert row and str(row[0]) == tenants['ua'] and len(row) == 8
    with pytest.raises(psycopg.Error):
        db.execute('SELECT * FROM login_attempts LIMIT 1')
