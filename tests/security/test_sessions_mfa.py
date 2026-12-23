"""QA-02-D (sessions, 2FA) and QA-02-C (auth v2) — sessions, refresh rotation, CSRF and MFA abuse cases.

Runs against the persistent (PostgreSQL) authentication path. Cookies are
sent explicitly in a ``Cookie`` header because the deployed cookies carry the
``Secure`` attribute, which an HTTP test transport would otherwise drop.
"""
from __future__ import annotations

import pytest

import qa_support
from qa_support import PASSWORD, client_from_new_address, login

REFRESH = "docflow_refresh"
CSRF = "docflow_csrf"


def _password_session(client, email):
    peer = client_from_new_address(client)
    response = peer.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    body = response.json()
    assert not body.get("mfa_required"), "with the company's MFA policy off, a password is enough"
    session = {"access": body["access_token"],
               "refresh": response.cookies.get(REFRESH),
               "csrf": response.cookies.get(CSRF)}
    assert session["refresh"] and session["csrf"], "login must set refresh and CSRF cookies"
    return session


def _call(client, path, session, csrf_header="same"):
    peer = client_from_new_address(client)
    headers = {"Cookie": f"{REFRESH}={session['refresh']}; {CSRF}={session['csrf']}"}
    if csrf_header == "same":
        headers["X-CSRF-Token"] = session["csrf"]
    elif csrf_header is not None:
        headers["X-CSRF-Token"] = csrf_header
    return peer.post(path, headers=headers), peer


def _me(client, access):
    return client.get("/auth/me", headers={"Authorization": f"Bearer {access}"})


def _password_only_policy(tenant):
    """Turn the company's two-step verification policy off.

    The policy covers every role (employees included), so session mechanics
    are exercised on an account of a company that does not require MFA.
    """
    current = tenant.client.get("/company/settings", headers=tenant.headers).json()
    keys = ("default_currency", "dual_approval_threshold", "enforce_separation_of_duties",
            "require_2fa_for_privileged", "duplicate_window_days")
    body = {k: current[k] for k in keys} | {"require_2fa_for_privileged": False}
    response = tenant.client.patch("/company/settings", headers=tenant.headers, json=body)
    assert response.status_code == 200, response.text


@pytest.fixture
def employee(tenant):
    _password_only_policy(tenant)
    return tenant.create_user("EMPLOYEE")


def test_refresh_rotates_and_reuse_revokes_the_whole_family(client, tenant, employee, db):
    first = _password_session(client, employee["email"])
    rotated, _ = _call(client, "/auth/refresh", first)
    assert rotated.status_code == 200, rotated.text
    second = {"access": rotated.json()["access_token"],
              "refresh": rotated.cookies.get(REFRESH), "csrf": first["csrf"]}
    assert second["refresh"] and second["refresh"] != first["refresh"]
    assert _me(client, second["access"]).status_code == 200

    replay, _ = _call(client, "/auth/refresh", first)
    assert replay.status_code == 401, "a rotated refresh token must not be accepted twice"

    descendant, _ = _call(client, "/auth/refresh", second)
    assert descendant.status_code == 401, "reuse must revoke every token of the family"
    assert _me(client, second["access"]).status_code == 401
    assert db.execute(
        "SELECT count(*) FROM audit_logs WHERE company_id=%s AND actor_user_id=%s "
        "AND action='auth.refresh_reuse' AND outcome='DENIED'",
        (tenant.company_id, employee["id"])).fetchone()[0] == 1


@pytest.mark.parametrize("header", [None, "forged-token-value"])
def test_refresh_and_logout_require_matching_csrf_token(client, employee, header):
    session = _password_session(client, employee["email"])
    for path in ("/auth/refresh", "/auth/logout"):
        response, _ = _call(client, path, session, csrf_header=header)
        assert response.status_code == 403, (path, response.text)
    # The rejected attempts consumed nothing: the genuine session still works.
    assert _me(client, session["access"]).status_code == 200
    ok, _ = _call(client, "/auth/refresh", session)
    assert ok.status_code == 200, ok.text


def test_logout_revokes_access_and_refresh(client, employee):
    session = _password_session(client, employee["email"])
    response, _ = _call(client, "/auth/logout", session)
    assert response.status_code == 204, response.text
    assert _me(client, session["access"]).status_code == 401
    again, _ = _call(client, "/auth/refresh", session)
    assert again.status_code == 401


def test_logout_all_revokes_every_session_of_the_user(client, employee):
    one = _password_session(client, employee["email"])
    two = _password_session(client, employee["email"])
    response = client.post("/auth/logout-all", headers={"Authorization": f"Bearer {one['access']}"})
    assert response.status_code == 204, response.text
    assert _me(client, one["access"]).status_code == 401
    assert _me(client, two["access"]).status_code == 401
    assert _call(client, "/auth/refresh", two)[0].status_code == 401


def test_admin_revoking_sessions_signs_the_user_out(client, tenant, employee):
    session = _password_session(client, employee["email"])
    response = client.post(f"/users/{employee['id']}/revoke-sessions", headers=tenant.headers)
    assert response.status_code in (200, 204), response.text
    assert _me(client, session["access"]).status_code == 401


def _challenge(client, email):
    peer = client_from_new_address(client)
    response = peer.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body.get("mfa_required") and body.get("challenge_token"), body
    assert not body.get("secret"), "an enrolled account must not be shown its secret again"
    return peer, body["challenge_token"]


def _code_for_step(email, step):
    from app.services.mfa_service import totp

    return totp(qa_support._MFA_SECRETS[email], timestamp=step * 30)


def test_privileged_login_without_valid_totp_gets_no_token(client, tenant):
    admin = tenant.create_user("ADMIN")
    peer, challenge = _challenge(client, admin["email"])
    for wrong in ("000000", "123456", "999999"):
        response = peer.post("/auth/mfa/verify-login",
                             json={"challenge_token": challenge, "code": wrong})
        assert response.status_code == 401
        assert "access_token" not in response.text


def test_mfa_challenge_is_burned_after_five_wrong_codes(client, tenant, db):
    admin = tenant.create_user("ADMIN")
    peer, challenge = _challenge(client, admin["email"])
    for _ in range(5):
        response = peer.post("/auth/mfa/verify-login",
                             json={"challenge_token": challenge, "code": "000000"})
        assert response.status_code == 401
    genuine = peer.post("/auth/mfa/verify-login", json={
        "challenge_token": challenge, "code": qa_support._totp_answer(admin["email"])})
    assert genuine.status_code == 401, "a burned challenge must refuse even a valid code"
    lockouts = db.execute(
        "SELECT count(*) FROM audit_logs WHERE company_id=%s AND actor_user_id=%s "
        "AND action='auth.lockout'", (tenant.company_id, admin["id"])).fetchone()[0]
    assert lockouts >= 1, "five failed factors must lock the account and be audited"


def test_consumed_challenge_and_replayed_totp_step_are_rejected(client, tenant):
    admin = tenant.create_user("ADMIN")
    email = admin["email"]
    peer, challenge = _challenge(client, email)
    code = qa_support._totp_answer(email)
    used_step = qa_support._MFA_LAST_STEP[email]
    assert peer.post("/auth/mfa/verify-login",
                     json={"challenge_token": challenge, "code": code}).status_code == 200

    reuse = peer.post("/auth/mfa/verify-login",
                      json={"challenge_token": challenge, "code": qa_support._totp_answer(email)})
    assert reuse.status_code == 401, "a consumed challenge must not issue a second session"

    peer2, fresh = _challenge(client, email)
    replay = peer2.post("/auth/mfa/verify-login",
                        json={"challenge_token": fresh, "code": _code_for_step(email, used_step)})
    assert replay.status_code == 401, "a TOTP step that was already accepted must not be replayed"
    assert login(client, email)  # the account recovers with a fresh step


def test_recovery_code_signs_in_once_and_is_then_rejected(client, tenant):
    """F-12.2: a recovery code replaces TOTP for one login only."""
    regenerated = client.post("/auth/mfa/recovery-codes", headers=tenant.headers,
                              json={"code": qa_support._totp_answer(tenant.email), "password": PASSWORD})
    assert regenerated.status_code == 200, regenerated.text
    codes = regenerated.json()["recovery_codes"]
    assert len(codes) >= 5 and len(set(codes)) == len(codes)

    def challenge():
        peer = client_from_new_address(client)
        response = peer.post("/auth/login", json={"email": tenant.email, "password": PASSWORD})
        assert response.status_code == 200 and response.json()["mfa_required"], response.text
        return peer, response.json()["challenge_token"]

    peer, token = challenge()
    first = peer.post("/auth/mfa/verify-login", json={"challenge_token": token, "code": codes[0]})
    assert first.status_code == 200, first.text
    assert first.json()["access_token"]

    peer, token = challenge()
    reused = peer.post("/auth/mfa/verify-login", json={"challenge_token": token, "code": codes[0]})
    assert reused.status_code in (400, 401), reused.text
    assert "access_token" not in reused.text

    peer, token = challenge()
    other = peer.post("/auth/mfa/verify-login", json={"challenge_token": token, "code": codes[1]})
    assert other.status_code == 200, other.text
    tenant.token = login(client, tenant.email)
