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
* ``disabled`` – an explicitly disabled staged feature returned its exact
  documented 503 error, not an unexpected service or database failure.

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
from types import SimpleNamespace
from uuid import uuid4

import pytest
from httpx import Response

from qa_support import Tenant, client_from_new_address, login

MATRIX_FILE = Path(__file__).with_name("rbac_matrix.json")
ROLES = ("OWNER", "ADMIN", "MANAGER", "EMPLOYEE")
METHODS = ("get", "post", "put", "patch", "delete")
PUBLIC = {
    "GET /", "GET /health", "GET /ready",
    "POST /auth/register-company", "POST /auth/login",
    "POST /auth/mfa/verify-login", "POST /auth/login/mfa",
    "POST /auth/complete-temporary-password", "POST /auth/refresh",
    "GET /auth/legal/documents", "GET /auth/registration-options",
    "GET /legal/terms",
    "GET /legal/privacy-policy",
    "POST /auth/email/verify",
}
# Calls that end the caller's own session; each one gets a throwaway token.
SELF_REVOKING = {"POST /auth/logout", "POST /auth/logout-all"}
# Not callable with a random body without side effects outside the company.
SKIPPED = {"POST /dev/fixtures"}

# Only explicitly disabled features may return
# their documented 503 response in this QA profile.

FEATURE_DISABLED = {
    "DELETE /auth/devices/{device_id}": (
        "AUTH_TRUSTED_DEVICES_ENABLED",
        "Trusted devices are unavailable."
    ),

    "GET /auth/devices": (
        "AUTH_TRUSTED_DEVICES_ENABLED",
        "Trusted devices are unavailable."
    ),

    "GET /auth/legal/documents": (
        "AUTH_EMAIL_VERIFICATION_REQUIRED",
        "Staged registration is unavailable."
    ),

    "GET /legal/terms": (
        "AUTH_EMAIL_VERIFICATION_REQUIRED",
        "Legal consent is unavailable."
    ),

    "GET /legal/privacy-policy": (
        "AUTH_EMAIL_VERIFICATION_REQUIRED",
        "Legal consent is unavailable."
    ),

    "GET /legal/consent-status": (
        "AUTH_EMAIL_VERIFICATION_REQUIRED",
        "Legal consent is unavailable."
    ),

    "GET /users/me/avatar": (
        "AUTH_EMAIL_VERIFICATION_REQUIRED",
        "Profile avatars require staged PostgreSQL authentication."
    ),

    "DELETE /users/me/avatar": (
        "AUTH_EMAIL_VERIFICATION_REQUIRED",
        "Profile avatars require staged PostgreSQL authentication."
    ),

    "POST /auth/mfa/reset/setup": (
        "AUTH_EMAIL_VERIFICATION_REQUIRED",
        "Staged MFA reset is unavailable."
    ),
}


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


def _outcome(response, key: str, actor: str, settings) -> str:

    status = response.status_code

    if status in (401, 403, 422):
        return str(status)

    if status == 503 and key in FEATURE_DISABLED:

        flag, message = FEATURE_DISABLED[key]

        error = response.json().get("error", {})

        assert settings.AUTH_STORAGE == "postgres"

        assert getattr(settings, flag) is False, (
            f"{key}: enabled feature returned 503 for {actor}"
        )

        assert error.get("code") == "SERVICE_UNAVAILABLE"

        assert error.get("message") == message, (
            f"{key}: unexpected 503 for {actor}"
        )

        return "disabled"

    assert status < 500, (
        f"{key}: server error {status} for {actor}"
    )

    return "pass"


def _call(client, key: str, headers: dict | None):

    method, path = key.split(" ", 1)

    kwargs = {"headers": headers or {}}

    if method in ("POST", "PUT", "PATCH"):
        kwargs["json"] = {}

    return client.request(
        method,
        _concrete(path),
        **kwargs
    )


def test_disabled_feature_does_not_accept_unexpected_server_errors():

    settings = SimpleNamespace(
        AUTH_STORAGE="postgres",
        AUTH_TRUSTED_DEVICES_ENABLED=False,
    )

    key = "GET /auth/devices"

    expected = Response(
        503,
        json={
            "error": {
                "code": "SERVICE_UNAVAILABLE",
                "message": "Trusted devices are unavailable.",
            }
        }
    )

    assert _outcome(
        expected, key, "OWNER", settings
    ) == "disabled"

    wrong_error = Response(
        503,
        json={
            "error": {
                "code": "DATABASE_UNAVAILABLE",
                "message": "Database is unavailable.",
            }
        }
    )

    with pytest.raises(AssertionError):
        _outcome(wrong_error, key, "OWNER", settings)

    with pytest.raises(AssertionError):
        _outcome(expected, "GET /auth/me", "OWNER", settings)

    settings.AUTH_TRUSTED_DEVICES_ENABLED = True

    with pytest.raises(AssertionError):
        _outcome(expected, key, "OWNER", settings)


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


def _observe(client, role_headers) -> dict:
    from app.core.config import get_settings

    settings = get_settings()

    assert not settings.AUTH_EMAIL_VERIFICATION_REQUIRED
    assert not settings.AUTH_TRUSTED_DEVICES_ENABLED

    tenant, tokens, emails = role_headers
    observed = {}
    # Session-ending calls run last: logout-all revokes every session of the
    # user, including the tokens used for the rest of the matrix.
    keys = [k for k in _routes(client.app) if k not in SELF_REVOKING]
    keys += [k for k in _routes(client.app) if k in SELF_REVOKING]
    for key in keys:
        if key in SKIPPED:
            continue
        row = {"anonymous": _outcome(
            _call(client, key, None),
            key,
            "anonymous",
            settings
        )}
        for role in ROLES:
            if key in SELF_REVOKING:
                token = login(client, emails[role])
            else:
                token = tokens[role]
            peer = client_from_new_address(client)
            row[role] = _outcome(
                _call(peer, key, {"Authorization": f"Bearer {token}"}),
                key,
                role,
                settings,
            )
        observed[key] = row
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
    (r"^(GET|POST|PATCH|DELETE) /platform/", set(ROLES), "platform account"),
    (r"^GET /admin/dashboard$", {"MANAGER", "EMPLOYEE"}, "users:manage"),
    (r"^(GET|POST) /audit-logs", {"MANAGER", "EMPLOYEE"}, "audit:*"),
    (r"^GET /analytics/", {"EMPLOYEE"}, "analytics:view"),
    (r"^GET /operations/live/dashboard$", {"EMPLOYEE"}, "analytics:view"),
    (r"^GET /reports/", {"EMPLOYEE"}, "reports:view"),
    (r"^POST /exports$", {"EMPLOYEE"}, "exports:create"),
    (r"^POST /users$", {"MANAGER", "EMPLOYEE"}, "users:manage"),
    (r"^POST /users/invite$", {"MANAGER", "EMPLOYEE"}, "users:manage"),
    (r"^POST /users/\{user_id\}/(deactivate|reactivate|reset-password)$",
     {"MANAGER", "EMPLOYEE"}, "users:manage"),
    (r"^(GET|PUT|PATCH) /company/settings$", {"MANAGER", "EMPLOYEE"}, "company:settings"),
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
