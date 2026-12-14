"""QA-02-C tranche 10: audit persistence, chain and API (no mocks).

Use only a disposable migrated *_test database with a restricted app login.
The rollback-only tamper test additionally requires explicit opt-in and a
privileged connection to the same disposable database; never run on staging.
"""
from concurrent.futures import ThreadPoolExecutor
import csv
import io
import os
from urllib.parse import urlparse, unquote
from uuid import uuid4

import pytest

from qa02_auth_v2 import api, owner, v2_environment, auth, expect, login, csrf
from qa02_management_v2 import create_user, activate_password, user_body
from qa02_processing_v2 import tenant_db
from qa_support import PASSWORD


# Draft action labels: reconcile with the final BE-02-D event catalogue.
LOGIN = 'auth.login'
CREATE = 'user.create'
UPDATE = 'user.update'
DENIED = 'access.denied'
LOGOUT = 'auth.logout'


def audit_rows(db, company):
    with tenant_db(db, company) as conn:
        return conn.execute(
            'SELECT id, actor_user_id::text, actor_role, action, entity_id::text, '
            'outcome, request_id, ip_address::text, user_agent, details '
            'FROM audit_logs WHERE company_id=%s ORDER BY id', (company,)
        ).fetchall()


def last_id(db, company):
    return max((r[0] for r in audit_rows(db, company)), default=0)


def event(db, company, since, action, outcome, actor=None, entity=None):
    rows = [r for r in audit_rows(db, company)
            if r[0] > since and r[3] == action and r[5] == outcome
            and (actor is None or r[1] == actor)
            and (entity is None or r[4] == entity)]
    assert len(rows) == 1, f'Expected exactly one {action}/{outcome}, found {len(rows)}'
    assert rows[0][6], 'Missing request ID'
    return rows[0]


def verify(db, company):
    with tenant_db(db, company) as conn:
        return conn.execute('SELECT valid,first_broken_id,checked FROM verify_audit_chain(%s)',
                            (company,)).fetchone()


def insert_probe(db, company, actor, marker):
    # Direct fictional rows isolate DB controls, not service event generation.
    with tenant_db(db, company) as conn:
        return conn.execute(
            "INSERT INTO audit_logs(company_id,actor_user_id,actor_role,action,entity_type,"
            "outcome,request_id,details) VALUES (%s,%s,'OWNER','qa.probe','qa',"
            "'SUCCESS',%s,'{}'::jsonb) RETURNING id", (company, actor, marker)
        ).fetchone()[0]


def test_successful_login_audited(api, db, owner):
    before = last_id(db, owner[2])
    api.cookies.clear()
    expect(api.post('/auth/login', json={'email': owner[0], 'password': PASSWORD},
                    headers={'User-Agent': 'DocFlow-QA-Audit'}), 200)
    row = event(db, owner[2], before, LOGIN, 'SUCCESS', owner[3])
    assert row[2] == 'OWNER' and row[7] and row[8] == 'DocFlow-QA-Audit'


def test_failed_known_login_audited(api, db, owner):
    before = last_id(db, owner[2])
    wrong = 'Wrong-QA-' + uuid4().hex
    expect(api.post('/auth/login', json={'email': owner[0], 'password': wrong}), 401)
    row = event(db, owner[2], before, LOGIN, 'FAILURE')
    assert wrong not in str(row[9])


def test_create_user_audited_once(api, db, owner):
    before = last_id(db, owner[2])
    uid, _, _ = create_user(api, owner[1], 'EMPLOYEE')
    event(db, owner[2], before, CREATE, 'SUCCESS', owner[3], uid)


def test_update_user_audited_once(api, db, owner):
    uid, _, _ = create_user(api, owner[1], 'EMPLOYEE')
    before = last_id(db, owner[2])
    expect(api.patch(f'/users/{uid}', headers=auth(owner[1]),
                     json={'full_name': 'QA Renamed'}), 200)
    event(db, owner[2], before, UPDATE, 'SUCCESS', owner[3], uid)


def test_denied_request_audited_once(api, db, owner):
    uid, email, temp = create_user(api, owner[1], 'EMPLOYEE')
    access, _ = activate_password(api, email, temp)
    before = last_id(db, owner[2])
    expect(api.post('/users', headers=auth(access), json=user_body('ADMIN')), 403)
    event(db, owner[2], before, DENIED, 'DENIED', uid)
    assert not any(r[0] > before and r[3] == CREATE and r[5] == 'SUCCESS'
                   for r in audit_rows(db, owner[2]))


def test_logout_audited_once(api, db, owner):
    before = last_id(db, owner[2])
    expect(api.post('/auth/logout', headers=csrf(api)), 204)
    event(db, owner[2], before, LOGOUT, 'SUCCESS', owner[3])


def test_credentials_not_stored_in_audit(api, db, owner):
    _, email, temp = create_user(api, owner[1], 'EMPLOYEE')
    access, replacement = activate_password(api, email, temp)
    forbidden_values = (PASSWORD, temp, access, replacement, owner[1])
    forbidden_keys = {'password', 'password_hash', 'temporary_password', 'access_token',
                      'refresh_token', 'totp_secret', 'recovery_codes', 'file_bytes', 'ocr_text'}

    def scan(value):
        if isinstance(value, dict):
            assert not forbidden_keys.intersection(k.lower() for k in value), 'Secret key in details'
            for item in value.values():
                scan(item)
        elif isinstance(value, list):
            for item in value:
                scan(item)
        elif isinstance(value, str):
            assert not any(secret in value for secret in forbidden_values), 'Secret value in details'

    rows = audit_rows(db, owner[2])
    assert rows, 'No audit data to inspect'
    for row in rows:
        scan(row[9])


@pytest.mark.parametrize('verb', ['UPDATE', 'DELETE', 'TRUNCATE'])
def test_app_role_cannot_mutate_audit(api, db, owner, verb):
    import psycopg
    marker = uuid4().hex
    row_id = insert_probe(db, owner[2], owner[3], marker)
    if verb == 'TRUNCATE':
        # Inspect grant instead of risking a destructive command.
        assert not db.execute("SELECT has_table_privilege('audit_logs','TRUNCATE')").fetchone()[0]
    else:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with tenant_db(db, owner[2]) as conn:
                if verb == 'UPDATE':
                    conn.execute("UPDATE audit_logs SET action='qa.changed' WHERE id=%s", (row_id,))
                else:
                    conn.execute('DELETE FROM audit_logs WHERE id=%s', (row_id,))
    assert any(r[0] == row_id and r[3] == 'qa.probe' for r in audit_rows(db, owner[2]))


def test_chain_and_rls_are_company_scoped(api, db, owner):
    from qa02_auth_v2 import register
    _, response = register(api)
    other = expect(response, 201).json()
    other_company, other_actor = other['company']['id'], other['admin_user']['id']
    own_id = insert_probe(db, owner[2], owner[3], uuid4().hex)
    other_id = insert_probe(db, other_company, other_actor, uuid4().hex)
    with tenant_db(db, owner[2]) as conn:
        # Deliberately omit application WHERE company_id filter.
        found = conn.execute('SELECT id FROM audit_logs WHERE id IN (%s,%s)',
                             (own_id, other_id)).fetchall()
    assert found == [(own_id,)]
    for company in (owner[2], other_company):
        valid, broken, checked = verify(db, company)
        assert valid and broken is None and checked == len(audit_rows(db, company))


def test_concurrent_appends_keep_chain_valid(api, db, owner, database_url):
    import psycopg
    before = len(audit_rows(db, owner[2]))

    def write(_):
        with psycopg.connect(database_url, autocommit=True) as conn:
            return insert_probe(conn, owner[2], owner[3], uuid4().hex)

    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = list(pool.map(write, range(16)))
    assert len(set(ids)) == 16
    valid, broken, checked = verify(db, owner[2])
    assert valid and broken is None and checked == before + 16


def test_verify_api_matches_database(api, db, owner):
    insert_probe(db, owner[2], owner[3], uuid4().hex)
    body = expect(api.get('/audit-logs/verify', headers=auth(owner[1])), 200).json()
    valid, broken, checked = verify(db, owner[2])
    assert valid and broken is None and checked > 0
    assert (body['valid'], body['first_broken_id'], body['checked']) == (valid, broken, checked)


def test_list_filter_and_csv_match_db(api, db, owner):
    marker = uuid4().hex
    own_id = insert_probe(db, owner[2], owner[3], marker)
    params = {'action': 'qa.probe', 'outcome': 'SUCCESS'}
    result = expect(api.get('/audit-logs', headers=auth(owner[1]), params=params), 200).json()
    items = result['items']  # provisional response envelope
    assert [int(item['id']) for item in items] == [own_id]
    response = expect(api.get('/audit-logs/export', headers=auth(owner[1]),
                              params={**params, 'format': 'csv'}), 200)
    assert 'text/csv' in response.headers.get('content-type', '')
    exported = list(csv.DictReader(io.StringIO(response.text.lstrip('\ufeff'))))
    assert [int(row['id']) for row in exported] == [own_id]
    assert exported[0]['action'] == 'qa.probe' and exported[0]['outcome'] == 'SUCCESS'


@pytest.mark.parametrize('role', ['ADMIN', 'MANAGER', 'EMPLOYEE'])
def test_audit_endpoint_role_permissions(api, owner, role):
    _, email, temporary = create_user(api, owner[1], role, **({'approval_limit': 1000} if role == 'MANAGER' else {}))
    access, _ = activate_password(api, email, temporary)
    status = 200 if role == 'ADMIN' else 403
    for path in ('/audit-logs', '/audit-logs/verify', '/audit-logs/export?format=csv'):
        expect(api.get(path, headers=auth(access)), status)


def test_tamper_detected_and_rolled_back(api, db, owner, database_url):
    import psycopg
    if os.getenv('QA02_AUDIT_TAMPER_OPT_IN') != '1':
        pytest.skip('NOT RUN: requires explicit disposable DB tamper opt-in')
    privileged = os.getenv('QA02_AUDIT_ADMIN_DATABASE_URL', '')
    if not privileged:
        pytest.skip('NOT RUN: privileged test-only connection not configured')
    target = urlparse(privileged)
    app = urlparse(database_url)
    assert (target.hostname, target.port, unquote(target.path)) == (app.hostname, app.port, unquote(app.path))
    assert unquote(target.path).endswith('_test')
    row_id = insert_probe(db, owner[2], owner[3], uuid4().hex)
    assert verify(db, owner[2])[0]
    with psycopg.connect(privileged, autocommit=True) as admin:
        with admin.transaction(force_rollback=True):
            admin.execute("SET LOCAL lock_timeout='5s'")
            assert admin.execute('SELECT current_database()').fetchone()[0] == unquote(target.path[1:])
            # The row must exist on this exact database before any DDL.
            assert admin.execute('SELECT id FROM audit_logs WHERE id=%s AND company_id=%s',
                                 (row_id, owner[2])).fetchone() == (row_id,)
            admin.execute('ALTER TABLE audit_logs DISABLE TRIGGER trg_audit_immutable')
            admin.execute("UPDATE audit_logs SET details='{\"qa_tampered\":true}'::jsonb WHERE id=%s AND company_id=%s",
                          (row_id, owner[2]))
            valid, broken, _ = admin.execute('SELECT * FROM verify_audit_chain(%s)', (owner[2],)).fetchone()
            assert not valid and broken == row_id
        # Both DDL and the changed row were rolled back.
    assert verify(db, owner[2])[0]


def test_audit_list_and_export_exclude_other_company(api, db, owner):
    from qa02_auth_v2 import register
    _, response = register(api)
    other = expect(response, 201).json()
    other_company, other_actor = other['company']['id'], other['admin_user']['id']
    own_id = insert_probe(db, owner[2], owner[3], uuid4().hex)
    foreign_id = insert_probe(db, other_company, other_actor, uuid4().hex)
    params = {'action': 'qa.probe'}
    items = expect(api.get('/audit-logs', headers=auth(owner[1]), params=params), 200).json()['items']
    assert {int(item['id']) for item in items} == {own_id}
    response = expect(api.get('/audit-logs/export', headers=auth(owner[1]),
                              params={**params, 'format': 'csv'}), 200)
    ids = {int(row['id']) for row in csv.DictReader(io.StringIO(response.text.lstrip('\ufeff')))}
    assert ids == {own_id} and foreign_id not in ids
