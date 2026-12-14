"""QA-02-C tranche 1: final auth/session contracts, real PostgreSQL only.

Explicit invocation until the v2 backend and migration handoff is merged:
    python -m pytest tests/integration/qa02_auth_v2.py -q -rs
No fake repository, dependency overrides, or network LLM calls.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import struct
import time
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest

from qa_support import PASSWORD

# The master contract does not prescribe the refresh cookie name. The draft
# uses docflow_refresh; override only if H-03 final chooses another name.
REFRESH_COOKIE = os.environ.get("QA02_REFRESH_COOKIE", "docflow_refresh")


@pytest.fixture(scope="session")
def v2_environment(db):
    # A privileged connection would make RLS tests meaningless. Migration 110
    # defines a NOLOGIN group role; a restricted inheriting login is acceptable.
    role, superuser, bypass, member = db.execute(
        "SELECT current_user, rolsuper, rolbypassrls, "
        "CASE WHEN to_regrole('docflow_app') IS NULL THEN false "
        "ELSE pg_has_role(current_user, 'docflow_app', 'USAGE') END "
        "FROM pg_roles WHERE rolname=current_user"
    ).fetchone()
    assert not superuser and not bypass and member, (
        f"Use a restricted docflow_app connection, not {role}"
    )
    flags = db.execute(
        "SELECT relrowsecurity, relforcerowsecurity, "
        "pg_has_role(current_user, relowner, 'USAGE') "
        "FROM pg_class WHERE oid=to_regclass('public.user_sessions')"
    ).fetchone()
    assert flags == (True, True, False), "Apply v2 RLS migrations; app must not own sessions"


@pytest.fixture
def api(v2_environment, client):
    # One simulated client per independent test; the existing app lifespan
    # remains open in the session fixture. Keep the same IP within each test.
    from qa_support import client_from_new_address
    peer = client_from_new_address(client)
    peer.base_url = "https://testserver"
    try:
        yield peer
    finally:
        peer.cookies.clear()
        peer.close()


def expect(response, status):
    # Do not print response bodies: they can contain credentials/recovery codes.
    assert response.status_code == status, f"{response.request.method} {response.request.url.path}: expected {status}, got {response.status_code}"
    return response


def register(api, password=PASSWORD):
    tag = uuid4().hex
    email = f"qa-v2-{tag}@example.com"
    body = {"company_name": f"QA v2 {tag}", "admin_full_name": "QA Owner",
            "email": email, "password": password}
    return email, api.post("/auth/register-company", json=body)


_QA_MFA_SECRETS = {}
_QA_MFA_LAST_STEP = {}


def raw_login(api, email, password=PASSWORD):
    return expect(api.post("/auth/login", json={"email": email, "password": password}), 200).json()


def login(api, email, password=PASSWORD):
    """Complete ordinary successful logins, including mandatory MFA enrollment.

    Explicit challenge/negative tests use raw_login or direct HTTP requests.
    Use the same HTTPS client for both steps so session/CSRF cookies survive.
    """
    body = raw_login(api, email, password)
    if not body.get("mfa_required"):
        return body
    if body.get("secret"):
        _QA_MFA_SECRETS[email] = body["secret"]
        _QA_MFA_LAST_STEP.pop(email, None)
    assert email in _QA_MFA_SECRETS, "MFA enrollment secret unavailable for test actor"
    assert not body.get("access_token"), "Access token issued before required MFA"
    assert body.get("challenge_token"), "MFA challenge token missing"
    # Independent TOTP oracle already defined in this module. Do not replay
    # accepted steps; the documented adjacent-step window permits current+1.
    deadline = time.monotonic() + 35
    while True:
        current = int(time.time() // 30)
        step = max(current, _QA_MFA_LAST_STEP.get(email, -1) + 1)
        if step <= current + 1:
            break
        assert time.monotonic() < deadline, "No unused TOTP step available"
        time.sleep(0.5)
    response = expect(api.post("/auth/mfa/verify-login", json={
        "challenge_token": body["challenge_token"],
        "code": totp(_QA_MFA_SECRETS[email], step * 30),
    }), 200)
    _QA_MFA_LAST_STEP[email] = step
    result = response.json()
    assert result.get("access_token"), "MFA completion did not issue access token"
    return result


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def owner(api):
    email, registered = register(api)
    body = expect(registered, 201).json()
    token = login(api, email)["access_token"]
    return email, token, body["company"]["id"], body["admin_user"]["id"]


def claims(token):
    # Inspect claim content only. /auth/me independently verifies the JWT.
    import jwt
    return jwt.decode(token, options={"verify_signature": False})


def csrf(api):
    value = api.cookies.get("docflow_csrf")
    assert value, "Missing csrf_token cookie (final contract §6.5)"
    return {"X-CSRF-Token": value}


def test_owner_registration_and_persistence(api, owner, db):
    _, token, company_id, user_id = owner
    me = expect(api.get("/auth/me", headers=auth(token)), 200).json()
    assert me["role"] == "OWNER" and me["company_id"] == company_id
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (company_id,))
        rows = db.execute("SELECT id, password_hash FROM users WHERE company_id=%s AND role='OWNER' AND is_active", (company_id,)).fetchall()
    assert len(rows) == 1 and str(rows[0][0]) == user_id
    assert rows[0][1].startswith("$argon2") and PASSWORD not in rows[0][1]


@pytest.mark.parametrize("password", ["Abcdef1!xyz", "password1234"])
def test_password_policy_rejects_short_or_common(api, password):
    _, response = register(api, password)
    expect(response, 422)


def test_access_token_and_persisted_session(api, owner, db):
    _, token, company_id, user_id = owner
    expect(api.get("/auth/me", headers=auth(token)), 200)
    data = claims(token)
    assert data["exp"] - data["iat"] == 900
    assert str(data["sub"]) == user_id and str(data["company_id"]) == company_id
    assert data["role"] == "OWNER" and data.get("sid")
    refresh = api.cookies.get(REFRESH_COOKIE)
    assert refresh, "Missing configured refresh cookie"
    with db.transaction():
        db.execute("SELECT set_config('app.company_id', %s, true)", (company_id,))
        row = db.execute("SELECT refresh_token_hash, extract(epoch FROM idle_expires_at-created_at), extract(epoch FROM absolute_expires_at-created_at), revoked_at FROM user_sessions WHERE id=%s AND user_id=%s", (data["sid"], user_id)).fetchone()
    assert row is not None, "JWT sid has no persistent session"
    assert row[0] and row[0] != refresh and row[3] is None
    assert 1795 <= row[1] <= 1805 and 28795 <= row[2] <= 28805


def test_refresh_cookie_attributes(api, owner):
    response = expect(api.post("/auth/login", json={"email": owner[0], "password": PASSWORD}), 200)
    cookies = response.headers.get_list("set-cookie")
    refresh = next((c.lower() for c in cookies if c.startswith(REFRESH_COOKIE + "=")), "")
    assert refresh
    flags = {part.strip() for part in refresh.split(";")[1:]}
    assert {"httponly", "secure", "samesite=strict", "path=/auth"} <= flags
    assert api.cookies.get("docflow_csrf")


def test_refresh_rotation_and_csrf(api, owner):
    old = api.cookies.get(REFRESH_COOKIE)
    assert old
    expect(api.post("/auth/refresh"), 403)
    expect(api.post("/auth/refresh", headers={"X-CSRF-Token": "wrong"}), 403)
    fresh = expect(api.post("/auth/refresh", headers=csrf(api)), 200).json()["access_token"]
    assert api.cookies.get(REFRESH_COOKIE) != old
    expect(api.get("/auth/me", headers=auth(fresh)), 200)


def test_logout_revokes_still_valid_access_token(api, owner):
    token = owner[1]
    expect(api.post("/auth/logout", headers=csrf(api)), 204)
    expect(api.get("/auth/me", headers=auth(token)), 401)


def test_logout_all_revokes_two_sessions(api, owner):
    first = owner[1]
    api.cookies.clear()
    second = login(api, owner[0])["access_token"]
    assert claims(first)["sid"] != claims(second)["sid"]
    expect(api.get("/auth/me", headers=auth(first)), 200)
    expect(api.get("/auth/me", headers=auth(second)), 200)
    expect(api.post("/auth/logout-all", headers={**auth(second), **csrf(api)}), 204)
    for token in (first, second):
        expect(api.get("/auth/me", headers=auth(token)), 401)


def totp(secret, timestamp):
    """Independent RFC 6238 oracle; not imported from application code."""
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", int(timestamp // 30)), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return f"{(int.from_bytes(digest[offset:offset+4], 'big') & 0x7fffffff) % 1000000:06d}"


def test_totp_reference_vector():
    # RFC 6238 SHA-1 example 94287082 at t=59, truncated to six digits.
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert totp(secret, 59) == "287082"


def enroll(api, owner):
    setup = expect(api.post("/auth/mfa/setup", headers=auth(owner[1])), 200).json()
    secret = parse_qs(urlparse(setup["otpauth_uri"]).query)["secret"][0]
    assert setup.get("qr_svg")
    # Previous step is permitted by the ±1 window. Current step can then be
    # used for login without waiting 30 seconds or replaying the setup code.
    enabled = expect(api.post("/auth/mfa/enable", headers=auth(owner[1]),
                              json={"code": totp(secret, time.time()-30)}), 200).json()
    codes = enabled["recovery_codes"]
    assert len(codes) == len(set(codes)) == 10
    return secret, codes


def challenge(api, email):
    api.cookies.clear()
    body = raw_login(api, email)
    assert body.get("mfa_required") is True and "access_token" not in body
    assert not api.cookies.get(REFRESH_COOKIE)
    return body["mfa_token"]


def test_mfa_two_step_login_and_challenge_single_use(api, owner):
    secret, _ = enroll(api, owner)
    mfa = challenge(api, owner[0])
    payload = {"mfa_token": mfa, "code": totp(secret, time.time())}
    token = expect(api.post("/auth/login/mfa", json=payload), 200).json()["access_token"]
    expect(api.get("/auth/me", headers=auth(token)), 200)
    expect(api.post("/auth/login/mfa", json=payload), 401)


def test_mfa_recovery_code_is_single_use(api, owner):
    _, codes = enroll(api, owner)
    first = {"mfa_token": challenge(api, owner[0]), "recovery_code": codes[0]}
    token = expect(api.post("/auth/login/mfa", json=first), 200).json()["access_token"]
    expect(api.get("/auth/me", headers=auth(token)), 200)
    second = {"mfa_token": challenge(api, owner[0]), "recovery_code": codes[0]}
    expect(api.post("/auth/login/mfa", json=second), 401)


def test_mfa_disable_returns_to_password_login(api, owner):
    secret, codes = enroll(api, owner)
    payload = {"mfa_token": challenge(api, owner[0]), "recovery_code": codes[0]}
    token = expect(api.post("/auth/login/mfa", json=payload), 200).json()["access_token"]
    response = api.post("/auth/mfa/disable", headers=auth(token),
                        json={"password": PASSWORD, "code": totp(secret, time.time())})
    expect(response, 204)
    api.cookies.clear()
    assert raw_login(api, owner[0]).get("access_token")
