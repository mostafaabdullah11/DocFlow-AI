"""QA-02-D — RBAC matrix generated from the live OpenAPI document.

Every route the production (PostgreSQL) application mounts is called as an
anonymous caller and as OWNER, ADMIN, MANAGER and EMPLOYEE of the same
company. Path parameters are random UUIDs, bodies are empty, so no business
data changes. The observed outcome class per role is compared with the
reviewed matrix in ``rbac_matrix.json``:

* ``401`` – authentication required and missing,
* ``403`` – authenticated but the role is denied,
* ``422`` – input validation answered first (the permission check, if any,
  lives in the handler and is proven by the behavioural tests in
  ``test_rbac_behaviour.py`` with valid bodies),
* ``pass`` – the request got past authorisation (2xx, 404, 409 …).

A route that exists in the application but not in the matrix file fails the
test, so a new endpoint cannot ship without an explicit RBAC decision.
``DOCFLOW_RBAC_RECORD=1`` rewrites the matrix file from the current
behaviour; the result must then be reviewed against the §6.2 policy checks
in ``test_matrix_respects_section_6_2_policy`` before it is committed.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from uuid import uuid4

import pytest

from qa_support import Tenant, client_from_new_address, login

MATRIX_FILE = Path(__file__).with_name("rbac_matrix.json")
ROLES = ("OWNER", "ADMIN", "MANAGER", "EMPLOYEE")
METHODS = ("get", "post", "put", "patch", "delete")
PUBLIC = {
    "GET /", "GET /health", "GET /ready",
    "POST /auth/register-company", "POST /auth/login",
    "POST /auth/mfa/verify-login", "POST /auth/login/mfa",
    "POST /auth/complete-temporary-password", "POST /auth/refresh",
}
# Calls that end the caller's own session; each one gets a throwaway token.
SELF_REVOKING = {"POST /auth/logout", "POST /auth/logout-all"}
# Not callable with a random body without side effects outside the company.
SKIPPED = {"POST /dev/fixtures"}


def _routes(app) -> list[str]:
    spec = app.openapi()
    keys = []
    for path, item in spec["paths"].items():
        for method in METHODS:
            if method in item:
                keys.append(f"{method.upper()} {path}")
    return sorted(keys)


def _concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", lambda _: str(uuid4()), path)


def _outcome(status: int) -> str:
    if status == 401:
        return "401"
    if status == 403:
        return "403"
    if status == 422:
        return "422"
    assert status < 500, f"server error {status}"
    return "pass"


def _call(client, key: str, headers: dict | None) -> int:
    method, path = key.split(" ", 1)
    kwargs = {"headers": headers or {}}
    if method in ("POST", "PUT", "PATCH"):
        kwargs["json"] = {}
    return client.request(method, _concrete(path), **kwargs).status_code


@pytest.fixture(scope="module")
def role_headers(client):
    tenant = Tenant(client, "Rbac")
    tokens = {"OWNER": tenant.token}
    users = {
        "ADMIN": tenant.create_user("ADMIN"),
        "MANAGER": tenant.create_user("MANAGER", approval_limit="10000.00"),
        "EMPLOYEE": tenant.create_user("EMPLOYEE"),
    }
    tokens.update({role: user["token"] for role, user in users.items()})
    emails = {"OWNER": tenant.email, **{r: u["email"] for r, u in users.items()}}
    return tenant, tokens, emails


def _checked_outcome(key, role, status):
    if status >= 500:
        return f"SERVER_ERROR_{status}"
    return _outcome(status)



def _observe(client, role_headers) -> dict:
    tenant, tokens, emails = role_headers
    observed = {}
    # Session-ending calls run last: logout-all revokes every session of the
    # user, including the tokens used for the rest of the matrix.
    keys = [k for k in _routes(client.app) if k not in SELF_REVOKING]
    keys += [k for k in _routes(client.app) if k in SELF_REVOKING]
    for key in keys:
        if key in SKIPPED:
            continue
        row = {"anonymous": _checked_outcome(key, "anonymous", _call(client, key, None))}
        for role in ROLES:
            if key in SELF_REVOKING:
                token = login(client, emails[role])
            else:
                token = tokens[role]
            peer = client_from_new_address(client)
            row[role] = _checked_outcome(key, role, _call(peer, key, {"Authorization": f"Bearer {token}"}))
        observed[key] = row
    errors = {
        key: {role: outcome for role, outcome in row.items()
              if outcome.startswith("SERVER_ERROR_")}
        for key, row in observed.items()
    }
    errors = {key: row for key, row in errors.items() if row}
    assert not errors, (
        "ALL RBAC SERVER ERRORS (fix together):\\n"
        + "\\n".join(f"{key}: {row}" for key, row in errors.items())
    )
    return observed


def test_every_route_matches_reviewed_rbac_matrix(client, role_headers):
    observed = _observe(client, role_headers)
    if os.environ.get("DOCFLOW_RBAC_RECORD") == "1":
        MATRIX_FILE.write_text(json.dumps(observed, indent=1, sort_keys=True) + "\n",
                               encoding="utf-8")
        pytest.skip("matrix recorded; review it before committing")
    expected = json.loads(MATRIX_FILE.read_text(encoding="utf-8"))
    missing = sorted(set(observed) - set(expected))
    assert not missing, f"routes without an RBAC decision in rbac_matrix.json: {missing}"
    stale = sorted(set(expected) - set(observed) - SKIPPED)
    assert not stale, f"matrix lists routes the application no longer mounts: {stale}"
    drift = {k: (expected[k], v) for k, v in observed.items() if expected[k] != v}
    assert not drift, f"RBAC behaviour changed (expected, observed): {drift}"


def test_every_non_public_route_requires_authentication():
    matrix = json.loads(MATRIX_FILE.read_text(encoding="utf-8"))
    unauthenticated = [k for k, row in matrix.items()
                       if k not in PUBLIC | SELF_REVOKING and row["anonymous"] != "401"]
    assert not unauthenticated, unauthenticated


# §6.2: route prefixes and the roles that must be denied (403).
POLICY = [
    (r"^(GET|POST) /audit-logs", {"MANAGER", "EMPLOYEE"}, "audit:*"),
    (r"^GET /analytics/", {"EMPLOYEE"}, "analytics:view"),
    (r"^GET /reports/", {"EMPLOYEE"}, "reports:view"),
    (r"^POST /exports$", {"EMPLOYEE"}, "exports:create"),
    (r"^POST /users$", {"MANAGER", "EMPLOYEE"}, "users:manage"),
    (r"^POST /users/invite$", {"MANAGER", "EMPLOYEE"}, "users:manage"),
    (r"^POST /users/\{user_id\}/(deactivate|reactivate|reset-password)$",
     {"MANAGER", "EMPLOYEE"}, "users:manage"),
    (r"^(PUT|PATCH) /company/settings$", {"MANAGER", "EMPLOYEE"}, "company:settings"),
    (r"^POST /company/transfer-ownership$", {"ADMIN", "MANAGER", "EMPLOYEE"},
     "company:transfer_ownership"),
    (r"^POST /documents/\{document_id\}/(approve|reject)$", {"EMPLOYEE"},
     "documents:approve/reject"),
    (r"^POST /documents/\{document_id\}/(archive|restore)$", {"EMPLOYEE"},
     "documents:archive/restore"),
    (r"^POST /(anomalies|duplicate-flags)/\{flag_id\}/resolve$", {"EMPLOYEE"},
     "flags:resolve"),
]


def test_matrix_respects_section_6_2_policy():
    matrix = json.loads(MATRIX_FILE.read_text(encoding="utf-8"))
    violations = []
    for pattern, denied_roles, permission in POLICY:
        matched = [k for k in matrix if re.search(pattern, k)]
        for key in matched:
            for role in denied_roles:
                if matrix[key][role] not in ("403", "422"):
                    violations.append(f"{key}: {role} is {matrix[key][role]!r}, "
                                      f"expected 403 ({permission})")
    assert not violations, "\n".join(violations)
