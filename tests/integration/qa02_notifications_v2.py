"""QA-02-C tranche 9: real notifications, recipients, API and persistence.

Requires integrated BE-02-G, DB-02-E/H, auth/approval/worker and intelligence.
Use a dedicated *_test DB only. For document events set QA02_QUEUE_EXCLUSIVE=1
with no other workers. No direct notification inserts in event-trigger tests.
"""
from datetime import date, timedelta
from uuid import uuid4

import pytest

from qa02_auth_v2 import api, owner, v2_environment, auth, expect, register
from qa02_management_v2 import create_user, activate_password
from qa02_approval_v2 import actors, action, data_for, save, get_doc
from qa02_processing_v2 import (
    exclusive_queue, tenant_db, queued, stale, worker, wait_job,
)
from qa02_intelligence_v2 import processed
from qa02_analytics_v2 import seed_invoice


def rows(db, company, code=None, entity=None):
    with tenant_db(db, company) as conn:
        return conn.execute(
            'SELECT id::text,user_id::text,event_code,entity_id::text,read_at,title,body '
            'FROM notifications WHERE company_id=%s '
            'AND (%s::text IS NULL OR event_code=%s) '
            'AND (%s::uuid IS NULL OR entity_id=%s) ORDER BY created_at,id',
            (company, code, code, entity, entity),
        ).fetchall()


def assert_recipients(db, company, event, doc, expected):
    found = rows(db, company, event, doc)
    assert {r[1] for r in found} == set(expected), f'Wrong recipients for {event}'
    assert len(found) == len(set(expected)), f'Duplicate {event} notifications'
    assert all(r[4] is None and r[5] and r[6] for r in found)
    return found


def new_rows(db, company, event, before, expected):
    found = [r for r in rows(db, company, event) if r[0] not in before]
    assert found and {r[1] for r in found} == set(expected)
    return found


def actor_record(owner, actor):
    return ('', actor[1], owner[2], actor[0])


@pytest.fixture
def document_actors(exclusive_queue, actors):
    return actors


def prepare(api, db, owner, actors, amount='1000', currency='EGP', review=True, **changes):
    uploader = actor_record(owner, actors['uploader'])
    doc = processed(api, db, uploader, 'invoice_with_items_01.pdf')
    save(api, doc, actors['uploader'], data_for(amount, currency, **changes))
    if review:
        expect(action(api, doc, actors['reviewer'], 'review'), 200)
        assert get_doc(api, doc, actors['uploader'])['status'] == 'REVIEWED'
    return doc


def test_n1_processing_finished_only_uploader(api, db, owner, document_actors):
    actors = document_actors
    doc = processed(api, db, actor_record(owner, actors['uploader']), 'invoice_with_items_01.pdf')
    assert_recipients(db, owner[2], 'N1', doc, [actors['uploader'][0]])
    assert not rows(db, owner[2], 'N2', doc)


def test_n2_processing_failed_only_uploader(api, db, owner, document_actors):
    actors = document_actors
    uploader = actor_record(owner, actors['uploader'])
    doc, job = queued(api, db, uploader)
    stale(db, owner[2], job, 3)  # deterministic exhausted lease, not a real OCR failure
    with worker() as process:
        wait_job(db, owner[2], doc, job, 'DEAD', process)
    assert_recipients(db, owner[2], 'N2', doc, [uploader[3]])
    assert not rows(db, owner[2], 'N1', doc)


def test_n3_review_notifies_only_eligible_approvers(api, db, owner, document_actors):
    a = document_actors
    doc = prepare(api, db, owner, a)
    assert_recipients(db, owner[2], 'N3', doc, [a[k][0] for k in ('owner','admin','manager','senior')])


def test_n4_second_step_notifies_admin_and_owner(api, db, owner, document_actors):
    a = document_actors
    doc = prepare(api, db, owner, a, '50000')
    expect(action(api, doc, a['senior'], 'approve'), 200)
    assert get_doc(api, doc, a['owner'])['status'] == 'REVIEWED'
    assert_recipients(db, owner[2], 'N4', doc, [a['owner'][0], a['admin'][0]])
    assert not rows(db, owner[2], 'N5', doc), 'Premature approval notification'


def test_n5_final_approval_notifies_uploader_and_reviewer(api, db, owner, document_actors):
    a = document_actors
    doc = prepare(api, db, owner, a)
    expect(action(api, doc, a['admin'], 'approve'), 200)
    assert get_doc(api, doc, a['owner'])['status'] == 'APPROVED'
    assert_recipients(db, owner[2], 'N5', doc, [a['uploader'][0], a['reviewer'][0]])


def test_n6_rejection_reason_and_recipients(api, db, owner, document_actors):
    a = document_actors
    doc = prepare(api, db, owner, a)
    reason = 'QA fictional supplier correction required'
    expect(action(api, doc, a['admin'], 'reject', reason=reason), 200)
    assert get_doc(api, doc, a['owner'])['status'] == 'REJECTED'
    found = assert_recipients(db, owner[2], 'N6', doc, [a['uploader'][0], a['reviewer'][0]])
    assert all(reason in r[6] for r in found)


def test_n7_duplicate_notifies_uploader_and_managers(api, db, owner, document_actors):
    a = document_actors
    uploader = actor_record(owner, a['uploader'])
    first = processed(api, db, uploader, 'invoice_with_items_01.pdf')
    second = processed(api, db, uploader, 'invoice_with_items_01.pdf')
    assert first != second
    flags = expect(api.get(f'/documents/{second}/duplicate-flags', headers=auth(uploader[1])), 200).json()
    assert any(f['matched_document_id'] == first for f in flags)
    assert_recipients(db, owner[2], 'N7', second, [a[k][0] for k in ('uploader','reviewer','manager','senior')])


def test_n8_high_risk_notifies_admin_and_owner(api, db, owner, document_actors):
    a = document_actors
    # Seed five approved invoices with nonzero MAD. The real intelligence
    # service must evaluate a large outlier and future date (A1 + A5 = 60).
    for i, amount in enumerate((90, 95, 100, 105, 110)):
        seed_invoice(db, owner, amount, 'EGP', (date.today()-timedelta(days=20+i)).isoformat())
    doc = prepare(api, db, owner, a, '100000', review=False,
                  supplier_name='QA Analytics Supplier', business_date=(date.today()+timedelta(days=1)).isoformat())
    with tenant_db(db, owner[2]) as conn:
        risk = conn.execute('SELECT risk_level FROM documents WHERE id=%s', (doc,)).fetchone()
    assert risk == ('HIGH',), 'Real anomaly trigger did not reach HIGH; inspect history normalization'
    assert_recipients(db, owner[2], 'N8', doc, [a['admin'][0], a['owner'][0]])


def new_employee(api, owner, role='EMPLOYEE'):
    uid, email, temp = create_user(api, owner[1], role)
    token, password = activate_password(api, email, temp)
    return uid, token, email, password


def test_n9_password_change_notifies_only_affected_user(api, db, owner):
    uid, token, email, password = new_employee(api, owner)
    before = {r[0] for r in rows(db, owner[2], 'N9')}
    replacement = 'QA-Changed-' + uuid4().hex + '!'
    response = api.post('/auth/password', headers=auth(token), json={'current_password':password,'new_password':replacement})
    assert response.status_code in (200,204)
    found = new_rows(db, owner[2], 'N9', before, [uid])
    assert all(password not in r[6] and replacement not in r[6] for r in found)


@pytest.mark.parametrize('change', [{'role':'EMPLOYEE'}, {'approval_limit':4321}, 'reactivate'])
def test_n10_management_change_notifies_only_affected_user(api, db, owner, change):
    uid, token, email, password = new_employee(api, owner, 'MANAGER')
    if change == 'reactivate':
        assert api.post(f'/users/{uid}/deactivate', headers=auth(owner[1])).status_code in (200,204)
    before = {r[0] for r in rows(db, owner[2], 'N10')}
    if change == 'reactivate':
        response = api.post(f'/users/{uid}/reactivate', headers=auth(owner[1]))
    else:
        response = api.patch(f'/users/{uid}', headers=auth(owner[1]), json=change)
    assert response.status_code in (200,204)
    new_rows(db, owner[2], 'N10', before, [uid])


def seed_notification(db, company, user, code='N10', read=False):
    # API lifecycle fixtures only; never count these as event generation evidence.
    with tenant_db(db, company) as conn:
        return str(conn.execute('INSERT INTO notifications(company_id,user_id,event_code,title,body,read_at) '
            'VALUES (%s,%s,%s,%s,%s,CASE WHEN %s THEN now() END) RETURNING id',
            (company,user,code,'QA fictional title','QA fictional body',read)).fetchone()[0])


def listing(api, token, **params):
    # Draft envelope; confirm exact field names at H-09.
    return expect(api.get('/notifications', headers=auth(token), params=params),200).json()['items']


def unread(api, token):
    return expect(api.get('/notifications/unread-count', headers=auth(token)),200).json()['count']


def test_list_unread_and_mark_read_are_persistent(api, db, owner):
    company, uid, token = owner[2], owner[3], owner[1]
    baseline = unread(api, token)
    first = seed_notification(db, company, uid)
    second = seed_notification(db, company, uid, read=True)
    assert unread(api, token) == baseline+1
    assert {first,second} <= {r['id'] for r in listing(api,token,page=1)}
    ids = {r['id'] for r in listing(api,token,unread_only='true',page=1)}
    assert first in ids and second not in ids
    for _ in range(2):
        assert api.post(f'/notifications/{first}/read',headers=auth(token)).status_code in (200,204)
        assert unread(api,token)==baseline
    assert next(r for r in rows(db,company) if r[0]==first)[4] is not None


def test_mark_all_read_does_not_change_other_users(api, db, owner):
    uid, token, _, _ = new_employee(api, owner)
    other = seed_notification(db, owner[2], uid)
    own = seed_notification(db, owner[2], owner[3])
    assert api.post('/notifications/read-all',headers=auth(owner[1])).status_code in (200,204)
    assert unread(api,owner[1])==0
    assert {r['id'] for r in listing(api,token,page=1)} >= {other}
    data = {r[0]:r[4] for r in rows(db,owner[2])}
    assert data[own] is not None and data[other] is None


def test_other_user_and_other_company_notifications_are_private(api, db, owner):
    uid, token, _, _ = new_employee(api, owner)
    same_company = seed_notification(db,owner[2],uid)
    email, response = register(api)
    other = expect(response,201).json()
    cross_company = seed_notification(db,other['company']['id'],other['admin_user']['id'])
    ids = {r['id'] for r in listing(api,owner[1],page=1)}
    assert not ids & {same_company,cross_company}
    for nid in (same_company,cross_company):
        assert api.post(f'/notifications/{nid}/read',headers=auth(owner[1])).status_code in (403,404)
    assert next(r for r in rows(db,owner[2]) if r[0]==same_company)[4] is None
    assert next(r for r in rows(db,other['company']['id']) if r[0]==cross_company)[4] is None


def set_preference(api, token, code, enabled):
    # Provisional wire payload; H-09 must freeze this shape, not weaken assertions.
    return api.put('/me/notification-preferences',headers=auth(token),
                   json={'preferences':[{'event_code':code,'in_app_enabled':enabled}]})


def test_disabled_n10_preference_suppresses_event(api, db, owner):
    uid, token, _, _ = new_employee(api, owner, 'MANAGER')
    assert set_preference(api,token,'N10',False).status_code in (200,204)
    with tenant_db(db,owner[2]) as conn:
        assert conn.execute("SELECT in_app_enabled FROM user_notification_preferences WHERE user_id=%s AND event_code='N10'",(uid,)).fetchone()==(False,)
    before = {r[0] for r in rows(db,owner[2],'N10')}
    expect(api.patch(f'/users/{uid}',headers=auth(owner[1]),json={'approval_limit':4321}),200)
    assert not [r for r in rows(db,owner[2],'N10') if r[0] not in before and r[1]==uid]


def test_n9_security_preference_cannot_suppress_event(api, db, owner):
    uid, token, _, password = new_employee(api, owner)
    response = set_preference(api,token,'N9',False)
    assert response.status_code in (200,204,400,403,422)
    with tenant_db(db,owner[2]) as conn:
        row=conn.execute("SELECT in_app_enabled FROM user_notification_preferences WHERE user_id=%s AND event_code='N9'",(uid,)).fetchone()
    assert row is None or row==(True,)
    before={r[0] for r in rows(db,owner[2],'N9')}
    replacement='QA-Security-'+uuid4().hex+'!'
    assert api.post('/auth/password',headers=auth(token),json={'current_password':password,'new_password':replacement}).status_code in (200,204)
    new_rows(db,owner[2],'N9',before,[uid])


def test_denied_approval_does_not_emit_approval_notification(api, db, owner, document_actors):
    a = document_actors
    doc = prepare(api, db, owner, a)
    before = rows(db, owner[2], 'N5', doc)
    expect(action(api, doc, a['uploader'], 'approve'), 403)
    assert get_doc(api, doc, a['owner'])['status'] == 'REVIEWED'
    assert rows(db, owner[2], 'N5', doc) == before == []


def test_n9_mfa_enable_notifies_affected_user(api, db, owner):
    from qa02_auth_v2 import enroll
    before = {r[0] for r in rows(db, owner[2], 'N9')}
    secret, recovery = enroll(api, owner)
    found = new_rows(db, owner[2], 'N9', before, [owner[3]])
    assert all(secret not in r[6] and all(c not in r[6] for c in recovery) for r in found)
