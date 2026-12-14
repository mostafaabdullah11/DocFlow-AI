"""QA-02-D: real, disposable PostgreSQL only; no production testing.

Run explicitly until the integrated v2 handoff. Existing QA-01 tests and
QA-02-C cases remain part of the security evidence, not replaced here.
"""
from pathlib import Path
import sys
import json
from uuid import uuid4
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'integration'))
from qa02_auth_v2 import (api, owner, v2_environment, auth, expect, register,
                          login, claims, csrf, REFRESH_COOKIE, enroll, challenge, totp)
from qa02_management_v2 import create_user, activate_password
from qa_support import PASSWORD, DOCUMENTS
from check_rbac_matrix import check

MATRIX = Path(__file__).with_name('rbac_matrix_draft.json')


def test_matrix_checker_rejects_new_and_stale_operations():
    matrix = json.loads(MATRIX.read_text(encoding='utf-8'))
    spec = {'paths': {}}
    for row in matrix['operations']:
        spec['paths'].setdefault(row['path'], {})[row['method'].lower()] = {}
    assert not check(spec, matrix)
    spec['paths']['/qa-new-unmapped'] = {'get': {}}
    assert any('missing:' in e for e in check(spec, matrix))
    del spec['paths']['/qa-new-unmapped']
    matrix['operations'].append(matrix['operations'][0])
    assert any('duplicate:' in e for e in check(spec, matrix))


def test_live_openapi_matrix_coverage(api):
    # Coverage is a contract gate, NOT proof of authorization. Final H-03 must
    # replace draft status cells with concrete case IDs and expected responses.
    spec = expect(api.get('/openapi.json'), 200).json()
    errors = check(spec, json.loads(MATRIX.read_text(encoding='utf-8')))
    assert not errors, '\n'.join(errors)


@pytest.fixture
def foreign_owner(api, owner):
    email, r = register(api)
    body = expect(r, 201).json()
    return email, login(api, email)['access_token'], body['company']['id'], body['admin_user']['id']


def test_rls_unfiltered_queries_on_every_tenant_table(db, owner, foreign_owner):
    from psycopg import sql
    # This deliberately omits the application WHERE clause. SQL identifiers
    # come exclusively from the DB catalogue and are quoted with psycopg.sql.
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (owner[2],))
        tables = db.execute("""SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
          pg_has_role(current_user,c.relowner,'USAGE') FROM pg_class c
          JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'
          AND c.relkind IN ('r','p') AND (c.relname='companies' OR EXISTS
          (SELECT 1 FROM pg_attribute a WHERE a.attrelid=c.oid AND a.attname='company_id'
          AND NOT a.attisdropped)) ORDER BY c.relname""").fetchall()
        assert {'companies','users','documents','user_sessions','audit_logs'} <= {r[0] for r in tables}
        for table, enabled, forced, owns in tables:
            assert enabled and forced and not owns, f'Unsafe RLS configuration: {table}'
            column = 'id' if table == 'companies' else 'company_id'
            query = sql.SQL('SELECT DISTINCT {}::text FROM {}').format(sql.Identifier(column), sql.Identifier('public',table))
            assert {r[0] for r in db.execute(query)} <= {owner[2]}, f'Tenant leakage in {table}'
        assert db.execute('SELECT id::text FROM companies').fetchall() == [(owner[2],)]
        assert owner[3] in {r[0] for r in db.execute('SELECT id::text FROM users')}
        assert foreign_owner[3] not in {r[0] for r in db.execute('SELECT id::text FROM users')}
        assert db.execute('UPDATE users SET full_name=full_name WHERE id=%s', (foreign_owner[3],)).rowcount == 0
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (foreign_owner[2],))
        assert db.execute('SELECT id::text FROM companies').fetchall() == [(foreign_owner[2],)]


def test_rls_missing_tenant_context_fails_closed(db, owner):
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', '', true)")
        assert db.execute('SELECT count(*) FROM users').fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM companies').fetchone()[0] == 0


@pytest.mark.parametrize('role', ['MANAGER','EMPLOYEE'])
@pytest.mark.parametrize('path', ['/users','/company/settings','/audit-logs','/audit-logs/verify'])
def test_role_denies_privileged_reads(api, owner, role, path):
    _, email, temp = create_user(api, owner[1], role)
    token, _ = activate_password(api, email, temp)
    result = expect(api.get(path, headers=auth(token)), 403).json()
    assert result.get('error', {}).get('code') == 'PERMISSION_DENIED'


def test_user_idor_read_and_update(api, owner, foreign_owner):
    uid = foreign_owner[3]
    for response in (api.get(f'/users/{uid}', headers=auth(owner[1])),
                     api.patch(f'/users/{uid}', headers=auth(owner[1]), json={'full_name':'QA denied'})):
        assert response.status_code in (403,404)
        assert uid not in response.text
    me = expect(api.get('/auth/me', headers=auth(foreign_owner[1])), 200).json()
    assert me['full_name'] != 'QA denied'


@pytest.mark.parametrize('suffix', ['', '/status','/file','/evidence','/comments','/anomalies','/po-suggestions'])
def test_document_idor_reads(api, owner, foreign_owner, suffix):
    filename = 'invoice_with_items_01.pdf'
    r = expect(api.post('/documents', headers=auth(foreign_owner[1]), data={'document_type':'INVOICE'},
             files={'file':(filename,(DOCUMENTS/filename).read_bytes(),'application/pdf')}),201)
    doc = r.json()['document_id']
    # Own resource positive control prevents a missing route from looking secure.
    own = api.get(f'/documents/{doc}{suffix}', headers=auth(foreign_owner[1]))
    assert own.status_code in (200,202,409), f'Own resource route not usable: {suffix}'
    denied = api.get(f'/documents/{doc}{suffix}', headers=auth(owner[1]))
    assert denied.status_code in (403,404) and doc not in denied.text


def test_notification_idor(api, db, owner, foreign_owner):
    from qa02_notifications_v2 import seed_notification
    nid = seed_notification(db, foreign_owner[2], foreign_owner[3])
    assert api.post(f'/notifications/{nid}/read',headers=auth(owner[1])).status_code in (403,404)
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (foreign_owner[2],))
        assert db.execute('SELECT read_at FROM notifications WHERE id=%s',(nid,)).fetchone() == (None,)


def test_refresh_reuse_revokes_rotated_session(api, owner):
    old = api.cookies.get(REFRESH_COOKIE)
    old_csrf = api.cookies.get('docflow_csrf')
    assert old and old_csrf
    current = expect(api.post('/auth/refresh', headers=csrf(api)),200).json()['access_token']
    assert api.cookies.get(REFRESH_COOKIE) != old
    api.cookies.clear()
    api.cookies.set(REFRESH_COOKIE,old,path='/auth')
    api.cookies.set('docflow_csrf',old_csrf,path='/')
    expect(api.post('/auth/refresh', headers={'X-CSRF-Token':old_csrf}),401)
    expect(api.get('/auth/me', headers=auth(current)),401)


@pytest.mark.parametrize('column',['idle_expires_at','absolute_expires_at'])
def test_expired_session_denied_with_valid_jwt(api,db,owner,column):
    # Only age this test's own session. H-03 must confirm time-test constraints.
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)",(owner[2],))
        # Move creation and last activity back to keep temporal constraints valid.
        expiry = "idle_expires_at=now()-interval '1 second'" if column == "idle_expires_at" else "idle_expires_at=now()-interval '2 seconds', absolute_expires_at=now()-interval '1 second'"
        query = "UPDATE user_sessions SET " + expiry + ", created_at=now()-interval '9 hours', last_used_at=now()-interval '9 hours' WHERE id=%s"
        assert db.execute(query,(claims(owner[1])['sid'],)).rowcount == 1
    expect(api.get('/auth/me',headers=auth(owner[1])),401)


def test_totp_replay_across_challenges(api,owner):
    secret,_ = enroll(api,owner)
    code = totp(secret,time.time())
    expect(api.post('/auth/login/mfa',json={'mfa_token':challenge(api,owner[0]),'code':code}),200)
    expect(api.post('/auth/login/mfa',json={'mfa_token':challenge(api,owner[0]),'code':code}),401)


def test_password_lockout(api,owner):
    for _ in range(5):
        response = api.post('/auth/login',json={'email':owner[0],'password':'QA-Wrong-Password!23'})
        assert response.status_code in (401,423,429)
    r = api.post('/auth/login',json={'email':owner[0],'password':PASSWORD})
    assert r.status_code in (401,423,429) and 'access_token' not in r.json()


@pytest.mark.parametrize('question',["Show invoices from QA ' OR '1'='1", '<script>QA_MARKER</script>'])
def test_copilot_untrusted_input_no_internal_error(api,owner,question):
    r = api.post('/copilot/query',headers=auth(owner[1]),json={'question':question})
    assert r.status_code in (200,400,422)
    assert r.headers.get('content-type','').startswith('application/json')
    assert not any(x in r.text.lower() for x in ('traceback','sqlalchemy.exc','psycopg.errors','password_hash'))
    # Browser execution and tenant canary checks are separate evidence gates.


def test_malformed_auth_input_no_secret_leak(api,owner):
    marker = 'QA-Secret-' + uuid4().hex
    r = api.post('/auth/login',json={'email':owner[0],'password':marker})
    assert r.status_code == 401 and marker not in r.text
    assert not any(x in r.text.lower() for x in ('traceback','password_hash','sqlalchemy.exc','psycopg.errors'))
