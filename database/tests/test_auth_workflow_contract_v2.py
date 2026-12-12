"""Migrations 139/140: schema contract required by the backend.

Covers the objects the backend reads and writes (db/session.py lists "139"
and "140" in REQUIRED_MIGRATIONS): TOTP enrollment state, MFA challenges,
per-IP throttling, the approval analysis gate and policy digest, worker tenant
discovery, verified invoice due dates and purchase-order document links.
"""
import hashlib
from datetime import date

from conftest import mkdoc, mkinvoice, mkpo, require_failure, unique


def _hash(value='token'):
    return hashlib.sha256(f'{value}-{unique()}'.encode()).hexdigest()


def _as_app(db, company):
    db.execute('SET LOCAL ROLE docflow_app')
    db.execute("SELECT set_config('app.company_id', %s, true)", (company,))


def _challenge(db, company, user, purpose='LOGIN', secret=None):
    return db.execute(
        "INSERT INTO auth_mfa_challenges(company_id,user_id,token_hash,purpose,"
        "pending_secret_encrypted,account_role,expires_at) "
        "VALUES(%s,%s,%s,%s,%s,'ADMIN',now()+interval '5 minutes') RETURNING id",
        (company, user, _hash(), purpose, secret)).fetchone()[0]


def test_user_totp_columns_defaults_and_bounds(db, tenants):
    row = db.execute('SELECT mfa_setup_expires_at, mfa_last_step FROM users WHERE id=%s',
                     (tenants['ua'],)).fetchone()
    assert row == (None, -1)
    require_failure(db, 'UPDATE users SET mfa_last_step=-2 WHERE id=%s', (tenants['ua'],), '23514')


def test_mfa_challenge_constraints(db, tenants):
    a, ua = tenants['a'], tenants['ua']
    _challenge(db, a, ua, 'ENROLL', b'encrypted-secret')
    require_failure(db, "INSERT INTO auth_mfa_challenges(company_id,user_id,token_hash,purpose,"
                        "account_role,expires_at) VALUES(%s,%s,%s,'RESET','ADMIN',now())",
                    (a, ua, _hash()), '23514')
    # only enrollment challenges may carry a pending secret
    require_failure(db, "INSERT INTO auth_mfa_challenges(company_id,user_id,token_hash,purpose,"
                        "pending_secret_encrypted,account_role,expires_at) "
                        "VALUES(%s,%s,%s,'LOGIN','\\x01','ADMIN',now())",
                    (a, ua, _hash()), '23514')
    require_failure(db, "INSERT INTO auth_mfa_challenges(company_id,user_id,token_hash,purpose,"
                        "account_role,expires_at) VALUES(%s,%s,'not-a-sha256','LOGIN','ADMIN',now())",
                    (a, ua), '23514')
    # a challenge cannot point at another tenant's user
    require_failure(db, "INSERT INTO auth_mfa_challenges(company_id,user_id,token_hash,purpose,"
                        "account_role,expires_at) VALUES(%s,%s,%s,'LOGIN','ADMIN',now())",
                    (a, tenants['ub'], _hash()), '23503')


def test_mfa_challenges_are_tenant_isolated_and_not_deletable(db, tenants):
    challenge = _challenge(db, tenants['a'], tenants['ua'])
    _challenge(db, tenants['b'], tenants['ub'])
    _as_app(db, tenants['a'])
    assert [r[0] for r in db.execute('SELECT id FROM auth_mfa_challenges').fetchall()] == [challenge]
    db.execute('UPDATE auth_mfa_challenges SET attempts=attempts+1, consumed_at=clock_timestamp(), '
               'pending_secret_encrypted=NULL WHERE id=%s', (challenge,))
    require_failure(db, 'DELETE FROM auth_mfa_challenges WHERE id=%s', (challenge,), '42501')


def test_ip_attempt_counter_is_callable_by_app_without_tenant(db):
    ip = f'198.18.{unique().__hash__() % 250}.7'
    for succeeded in (False, True, False):
        db.execute('SELECT login_attempts_record(%s,%s::inet,%s)', (f'{unique()}@example.invalid', ip, succeeded))
    db.execute('SET LOCAL ROLE docflow_app')
    count = db.execute("SELECT auth_ip_attempts_recent(%s::inet, now()-interval '1 minute')", (ip,)).fetchone()[0]
    assert count >= 3          # every attempt from the address counts, successful or not


def test_document_analysis_status_and_policy_digest(db, tenants):
    a, ua = tenants['a'], tenants['ua']
    doc = mkdoc(db, a, ua)
    assert db.execute('SELECT analysis_status FROM documents WHERE id=%s', (doc,)).fetchone()[0] == 'NOT_RUN'
    db.execute("UPDATE documents SET analysis_status='READY' WHERE id=%s", (doc,))
    require_failure(db, "UPDATE documents SET analysis_status='DONE' WHERE id=%s", (doc,), '23514')
    digest = hashlib.sha256(b'policy').hexdigest()
    db.execute("UPDATE documents SET status='REVIEWED' WHERE id=%s", (doc,))
    db.execute("INSERT INTO approval_steps(company_id,document_id,step_number,decision,decided_by,"
               "decided_role,document_revision,policy_digest) VALUES(%s,%s,1,'APPROVE',%s,'ADMIN',1,%s)",
               (a, doc, ua, digest))
    require_failure(db, "INSERT INTO approval_steps(company_id,document_id,step_number,decision,decided_by,"
                        "decided_role,document_revision,policy_digest) VALUES(%s,%s,2,'APPROVE',%s,'ADMIN',1,'x')",
                    (a, doc, ua), '23514')


def test_worker_discovers_every_company_through_definer_function(db, tenants):
    db.execute('SET LOCAL ROLE docflow_worker')
    found = {str(r[0]) for r in db.execute('SELECT company_id FROM docflow_worker_companies()').fetchall()}
    assert {tenants['a'], tenants['b']} <= found
    # the worker role has no direct table access
    require_failure(db, 'SELECT id FROM companies', (), '42501')


def test_invoice_due_dates_upsert_and_tenant_keys(db, tenants):
    a, ua = tenants['a'], tenants['ua']
    invoice = mkinvoice(db, a, mkdoc(db, a, ua))
    evidence = mkdoc(db, a, ua)
    upsert = ("INSERT INTO invoice_due_dates(company_id,invoice_id,due_date,evidence_document_id,verified_by) "
              "VALUES(%s,%s,%s,%s,%s) ON CONFLICT(company_id,invoice_id) DO UPDATE SET "
              "due_date=EXCLUDED.due_date, verified_at=now()")
    _as_app(db, a)
    db.execute(upsert, (a, invoice, date(2027, 1, 31), evidence, ua))
    db.execute(upsert, (a, invoice, date(2027, 2, 28), evidence, ua))
    assert db.execute('SELECT due_date FROM invoice_due_dates WHERE invoice_id=%s',
                      (invoice,)).fetchall() == [(date(2027, 2, 28),)]
    require_failure(db, 'DELETE FROM invoice_due_dates WHERE invoice_id=%s', (invoice,), '42501')


def test_invoice_due_date_cannot_reference_other_tenant(db, tenants):
    a, ua = tenants['a'], tenants['ua']
    invoice = mkinvoice(db, a, mkdoc(db, a, ua))
    foreign_evidence = mkdoc(db, tenants['b'], tenants['ub'])
    require_failure(db, "INSERT INTO invoice_due_dates(company_id,invoice_id,due_date,evidence_document_id,"
                        "verified_by) VALUES(%s,%s,'2027-01-01',%s,%s)",
                    (a, invoice, foreign_evidence, ua), '23503')


def test_order_document_links_are_idempotent_and_isolated(db, tenants):
    a, ua = tenants['a'], tenants['ua']
    order = mkpo(db, a, mkdoc(db, a, ua, kind='PO'))
    doc = mkdoc(db, a, ua)
    link = ("INSERT INTO order_document_links(company_id,purchase_order_id,document_id,linked_by) "
            "VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING document_id")
    _as_app(db, a)
    assert db.execute(link, (a, order, doc, ua)).fetchone() is not None
    assert db.execute(link, (a, order, doc, ua)).fetchone() is None
    require_failure(db, 'UPDATE order_document_links SET linked_by=linked_by', (), '42501')
    db.execute("SELECT set_config('app.company_id', %s, true)", (tenants['b'],))
    assert db.execute('SELECT count(*) FROM order_document_links').fetchone()[0] == 0
