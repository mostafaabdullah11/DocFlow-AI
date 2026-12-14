"""QA-02-C tranche 2: final management API contracts, real PostgreSQL only.

Run explicitly until H-09 integration. No mocked authorization or storage.
"""
from decimal import Decimal
from uuid import uuid4
import time

import pytest

from qa02_auth_v2 import (
    api, owner, v2_environment, auth, enroll, expect, login, totp,
)
from qa_support import PASSWORD


def user_body(role, **extra):
    return {"email": f"qa-mgmt-{uuid4().hex}@example.com",
            "full_name": "QA Fictional User", "role": role, **extra}


def create_user(api, actor, role, **extra):
    request = user_body(role, **extra)

    if role == "MANAGER":
        request.setdefault("approval_limit", 10000)

    result = expect(api.post("/users", headers=auth(actor), json=request), 201).json()
    # The master plan specifies semantics, not the response envelope. Confirm
    # these two supported envelope forms and the temporary_password key at H-03.
    user = result.get("user", result)
    temporary = result.get("temporary_password")
    assert isinstance(temporary, str) and len(temporary) >= 12, "No valid temporary password"
    assert user["role"] == role and user["email"] == request["email"]
    assert user["must_change_password"] is True
    return user["id"], request["email"], temporary


def assert_no_secret(obj, secret):
    assert secret not in str(obj), "Temporary password exposed again"
    if isinstance(obj, dict):
        assert not {"temporary_password", "password_hash", "password"} & obj.keys()
        for value in obj.values():
            assert_no_secret(value, secret)
    elif isinstance(obj, list):
        for value in obj:
            assert_no_secret(value, secret)


def db_user(db, company, user):
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (company,))
        return db.execute("SELECT role, is_active, must_change_password, password_hash, approval_limit "
                          "FROM users WHERE id=%s AND company_id=%s", (user, company)).fetchone()


def activate_password(api, email, temporary):
    api.cookies.clear()

    # Temporary credentials must not grant ordinary access.
    response = api.post(
        "/auth/login",
        json={
            "email": email,
            "password": temporary,
        },
    )

    expect(response, 403)
    assert "access_token" not in response.json()

    new_password = "Qa-Replacement-" + uuid4().hex + "!"

    expect(
        api.post(
            "/auth/complete-temporary-password",
            json={
                "email": email,
                "temporary_password": temporary,
                "new_password": new_password,
            },
        ),
        204,
    )

    # Old credentials must no longer work.
    expect(
        api.post(
            "/auth/login",
            json={
                "email": email,
                "password": temporary,
            },
        ),
        401,
    )

    api.cookies.clear()

    return login(
        api, email, new_password
    )["access_token"], new_password

def test_owner_creates_manager_and_searches_users(api, owner, db):
    _, token, company, _ = owner
    uid, email, temporary = create_user(api, token, "MANAGER", approval_limit=4321)
    row = db_user(db, company, uid)
    assert row[:3] == ("MANAGER", True, True) and row[4] == 4321
    assert row[3].startswith("$argon2") and temporary not in row[3]
    detail = expect(api.get(f"/users/{uid}", headers=auth(token)), 200).json()
    assert_no_secret(detail, temporary)
    items = expect(api.get("/users", headers=auth(token),
                           params={"search": email, "role": "MANAGER", "page": 1}), 200).json()["items"]
    assert [u["id"] for u in items] == [uid]
    assert_no_secret(items, temporary)


def test_forced_password_change(api, owner, db):
    uid, email, temporary = create_user(api, owner[1], "EMPLOYEE")
    token, _ = activate_password(api, email, temporary)
    assert db_user(db, owner[2], uid)[2] is False
    expect(api.get("/auth/me", headers=auth(token)), 200)
    expect(api.post("/auth/login", json={"email": email, "password": temporary}), 401)


def test_admin_hierarchy(api, owner):
    _, email, temporary = create_user(api, owner[1], "ADMIN")
    admin, _ = activate_password(api, email, temporary)
    manager_id, _, _ = create_user(api, admin, "MANAGER", approval_limit=1000)
    create_user(api, admin, "EMPLOYEE")
    expect(api.post("/users", headers=auth(admin), json=user_body("ADMIN")), 403)
    expect(api.patch(f"/users/{owner[3]}", headers=auth(admin), json={"full_name": "Denied edit"}), 403)
    result = expect(api.patch(f"/users/{manager_id}", headers=auth(admin), json={"approval_limit": 2000}), 200).json()
    assert Decimal(str(result.get("user", result)["approval_limit"])) == Decimal("2000")


@pytest.mark.parametrize("role", ["EMPLOYEE", "MANAGER"])
def test_unprivileged_roles_cannot_manage_users(api, owner, role):
    _, email, temporary = create_user(api, owner[1], role)
    token, _ = activate_password(api, email, temporary)
    expect(api.get("/users", headers=auth(token)), 403)
    expect(api.post("/users", headers=auth(token), json=user_body("EMPLOYEE")), 403)


def test_owner_cannot_change_own_role_or_deactivate(api, owner, db):
    _, token, company, uid = owner
    expect(api.patch(f"/users/{uid}", headers=auth(token), json={"role": "ADMIN"}), 403)
    expect(api.patch(
    f"/users/{uid}/status",
    headers=auth(token),
    json={"is_active": False}
), 403)
    assert db_user(db, company, uid)[:2] == ("OWNER", True)


def test_deactivation_and_reactivation(api, owner, db):
    uid, email, temporary = create_user(api, owner[1], "EMPLOYEE")
    token, password = activate_password(api, email, temporary)
    response = api.patch(
    f"/users/{uid}/status",
    headers=auth(owner[1]),
    json={"is_active": False}
)
    assert response.status_code in (200, 204)
    assert db_user(db, owner[2], uid)[1] is False
    expect(api.get("/auth/me", headers=auth(token)), 401)
    assert api.post("/auth/login", json={"email": email, "password": password}).status_code in (401, 403)
    response = api.patch(
    f"/users/{uid}/status",
    headers=auth(owner[1]),
    json={"is_active": True}
)
    assert response.status_code in (200, 204)
    assert db_user(db, owner[2], uid)[1] is True
    expect(api.get("/auth/me", headers=auth(token)), 401)
    assert login(api, email, password)["access_token"]


def test_reset_password_revokes_session_and_forces_change(api, owner, db):
    uid, email, temporary = create_user(api, owner[1], "EMPLOYEE")
    token, password = activate_password(api, email, temporary)
    result = expect(api.post(f"/users/{uid}/reset-password", headers=auth(owner[1])), 200).json()
    replacement = result["temporary_password"]
    assert replacement != password and len(replacement) >= 12
    assert db_user(db, owner[2], uid)[2] is True
    expect(api.get("/auth/me", headers=auth(token)), 401)
    expect(api.post("/auth/login", json={"email": email, "password": password}), 401)
    detail = expect(api.get(f"/users/{uid}", headers=auth(owner[1])), 200).json()
    assert_no_secret(detail, replacement)
    activate_password(api, email, replacement)
    assert db_user(db, owner[2], uid)[2] is False


@pytest.mark.parametrize("change", [{"role": "EMPLOYEE"}, {"approval_limit": 2222}])
def test_role_or_limit_change_revokes_sessions_and_notifies(api, owner, db, change):
    uid, email, temporary = create_user(api, owner[1], "MANAGER", approval_limit=1111)
    token, _ = activate_password(api, email, temporary)
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (owner[2],))
        before = db.execute("SELECT count(*) FROM notifications WHERE user_id=%s AND event_code='N10'", (uid,)).fetchone()[0]
    expect(api.patch(f"/users/{uid}", headers=auth(owner[1]), json=change), 200)
    expect(api.get("/auth/me", headers=auth(token)), 401)
    row = db_user(db, owner[2], uid)
    if "role" in change:
        assert row[0] == change["role"]
    else:
        assert row[4] == change["approval_limit"]
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (owner[2],))
        count = db.execute("SELECT count(*) FROM notifications WHERE user_id=%s AND event_code='N10'", (uid,)).fetchone()[0]
    assert count > before, "Missing new N10 notification for affected user"


def test_profile_persists(api, owner, db):
    token, company, uid = owner[1:]
    body = {"full_name": "QA Updated Owner", "phone": "+201000000000", "theme_preference": "DARK"}
    expect(api.patch("/account/profile", headers=auth(token), json=body), 200)
    result = expect(api.get("/account/profile", headers=auth(token)), 200).json()
    assert all(result[key] == value for key, value in body.items())
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (company,))
        row = db.execute("SELECT full_name, phone, theme_preference FROM users WHERE id=%s", (uid,)).fetchone()
    assert row == tuple(body.values())


def test_company_settings_persist(api, owner):
    token = owner[1]
    before = expect(api.get("/company/settings", headers=auth(token)), 200).json()
    assert before["dual_approval_threshold"] == 50000
    change = {"dual_approval_threshold": 41000, "duplicate_window_days": 5}
    expect(api.patch("/company/settings", headers=auth(token), json=change), 200)
    after = expect(api.get("/company/settings", headers=auth(token)), 200).json()
    assert all(after[key] == value for key, value in change.items())
    expect(api.patch("/company", headers=auth(token), json={"name": "QA Renamed Company"}), 200)
    assert expect(api.get("/company", headers=auth(token)), 200).json()["name"] == "QA Renamed Company"


def test_ownership_transfer_requires_password_and_mfa(api, owner, db):
    uid, email, temporary = create_user(api, owner[1], "ADMIN")
    _, _ = activate_password(api, email, temporary)
    secret, _ = enroll(api, owner)
    payload = {"new_owner_user_id": uid, "password": "Wrong-Password-123!", "code": totp(secret, time.time())}
    response = api.post("/company/transfer-ownership", headers=auth(owner[1]), json=payload)
    assert response.status_code in (401, 403)
    assert db_user(db, owner[2], owner[3])[0] == "OWNER"
    payload.update(password=PASSWORD, code="invalid")
    response = api.post("/company/transfer-ownership", headers=auth(owner[1]), json=payload)
    assert response.status_code in (401, 403, 422)
    assert db_user(db, owner[2], owner[3])[0] == "OWNER"
    payload["code"] = totp(secret, time.time())
    response = api.post("/company/transfer-ownership", headers=auth(owner[1]), json=payload)
    assert response.status_code in (200, 204)
    assert db_user(db, owner[2], owner[3])[0] == "ADMIN"
    assert db_user(db, owner[2], uid)[0] == "OWNER"
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (owner[2],))
        count = db.execute("SELECT count(*) FROM users WHERE company_id=%s AND role='OWNER' AND is_active", (owner[2],)).fetchone()[0]
    assert count == 1
    expect(api.get("/auth/me", headers=auth(owner[1])), 401)
