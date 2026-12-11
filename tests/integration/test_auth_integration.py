"""QA-01 §G/§H — registration, login, JWT and user management through the real app."""
from uuid import uuid4

from qa_support import PASSWORD, Tenant, complete_employee_password, login


def registrant_role(db) -> str:
    """M1 schema v2 (migration 100, DB-02-A) makes the first admin of a company its
    OWNER through trigger trg_db02_first_admin; schema v1 keeps ADMIN."""
    v2 = db.execute("SELECT to_regprocedure('db02_promote_first_admin()') IS NOT NULL").fetchone()[0]
    return "OWNER" if v2 else "ADMIN"


def test_tc_auth_01_registration_creates_company_and_admin(client, db):
    tenant = Tenant(client, "Reg")
    row = db.execute(
        "SELECT u.role, u.is_active, u.password_hash, c.default_currency "
        "FROM users u JOIN companies c ON c.id = u.company_id WHERE u.id = %s",
        (tenant.admin_id,),
    ).fetchone()
    role, active, password_hash, currency = row
    assert (role, active, currency) == (registrant_role(db), True, "EGP")
    assert PASSWORD not in password_hash and password_hash.startswith("$argon2")


def test_tc_auth_02_duplicate_email_is_conflict_regardless_of_case(client, tenant):
    response = client.post("/auth/register-company", json={
        "company_name": "QA Duplicate", "admin_full_name": "QA Dup",
        "email": tenant.email.upper(), "password": PASSWORD})
    assert response.status_code == 409
    assert response.json()["error"]["code"]


def test_tc_auth_03_invalid_registration_input_is_422(client):
    response = client.post("/auth/register-company", json={
        "company_name": "", "admin_full_name": "QA", "email": "not-an-email", "password": "x"})
    assert response.status_code == 422
    assert "error" in response.json()


def test_tc_auth_04_login_and_current_user(client, tenant):
    me = client.get("/auth/me", headers=tenant.headers)
    assert me.status_code == 200
    assert me.json()["email"] == tenant.email
    assert me.json()["company_id"] == tenant.company_id


def test_tc_auth_05_wrong_password_and_unknown_email_are_401(client, tenant):
    errors = []
    for email, password in ((tenant.email, "Wrong-Passw0rd!"),
                            (f"nobody-{uuid4().hex}@example.com", PASSWORD)):
        response = client.post("/auth/login", json={"email": email, "password": password})
        assert response.status_code == 401
        errors.append(response.json()["error"])
    # identical error for both, so accounts cannot be enumerated
    assert errors[0] == errors[1]


def test_tc_auth_06_admin_creates_employee_and_lists_only_own_company(client, db, tenant, other_tenant):
    _ = tenant.employee_headers                       # creates one employee
    listed = client.get("/users", headers=tenant.headers)
    assert listed.status_code == 200
    companies = {user["company_id"] for user in listed.json()["items"]}
    assert companies == {tenant.company_id}
    roles = sorted(user["role"] for user in listed.json()["items"])
    assert roles == sorted([registrant_role(db), "EMPLOYEE"])


def test_tc_auth_07_employee_cannot_use_admin_routes(client, tenant):
    response = client.post("/users", headers=tenant.employee_headers, json={
        "full_name": "Nope", "email": f"x-{uuid4().hex}@example.com"})
    assert response.status_code == 403
    assert client.get("/users", headers=tenant.employee_headers).status_code == 403


def test_tc_auth_08_inactive_account_cannot_log_in(client, tenant, db):
    email = f"qa-inactive-{uuid4().hex[:8]}@example.com"
    created = client.post("/users", headers=tenant.headers, json={
        "full_name": "Inactive", "email": email})
    assert created.status_code == 201
    complete_employee_password(client, created)
    token = login(client, email)
    db.execute("UPDATE users SET is_active = false WHERE id = %s", (created.json()["id"],))
    assert client.post("/auth/login", json={"email": email, "password": PASSWORD}).status_code in (401, 403)
    # an already issued token stops working too
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code in (401, 403)
