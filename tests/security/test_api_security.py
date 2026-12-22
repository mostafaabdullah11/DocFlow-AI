"""QA-01 §H/§W — authentication, authorization, company isolation and input security.

Controlled, non-destructive negative tests against the real application and
an isolated *_test database. Never run these against production.
"""
import base64
import json
import os
from uuid import uuid4

import jwt
import pytest

from qa_support import PASSWORD, client_from_new_address, invoice_data


# --------------------------------------------------------------------------
# JWT handling
# --------------------------------------------------------------------------

def _claims(token):
    return jwt.decode(token, options={"verify_signature": False})


def test_tc_sec_01_missing_and_malformed_tokens_are_401(client):
    for headers in ({}, {"Authorization": "Bearer"}, {"Authorization": "Bearer not.a.jwt"},
                    {"Authorization": "Basic abc"}):
        for path in ("/auth/me", "/documents", "/dashboard"):
            response = client.get(path, headers=headers)
            assert response.status_code == 401, (path, headers, response.text)
            assert set(response.json()) == {"error"}


def test_tc_sec_02_expired_token_is_401(client, tenant):
    claims = _claims(tenant.token)
    claims.update(iat=claims["iat"] - 10 * 3600, nbf=claims["nbf"] - 10 * 3600, exp=claims["iat"] - 3600)
    expired = jwt.encode(claims, os.environ["JWT_SECRET"], algorithm="HS256")
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_tc_sec_03_access_token_lifetime_is_seven_days(tenant):
    # Access tokens must expire seven days after successful login.
    # Every access token must be bound to a server-side session.
    claims = _claims(tenant.token)

    expected_lifetime = 7 * 24 * 60 * 60
    actual_lifetime = claims["exp"] - claims["iat"]

    assert abs(actual_lifetime - expected_lifetime) < 1, (
        f"Expected a lifetime of {expected_lifetime} seconds, "
        f"but received {actual_lifetime} seconds."
    )

    assert claims.get("sid"), "Access token must contain a session ID."

def test_tc_sec_04_tampered_role_and_foreign_key_signature_are_401(client, tenant):
    header, payload, signature = tenant.token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    claims["role"] = "ADMIN"
    claims["company_id"] = str(uuid4())
    forged_payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    forged = f"{header}.{forged_payload}.{signature}"
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401

    resigned = jwt.encode(_claims(tenant.token), "attacker-secret-" + "x" * 32, algorithm="HS256")
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {resigned}"}).status_code == 401

    unsigned = jwt.encode(_claims(tenant.token), None, algorithm="none")
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {unsigned}"}).status_code == 401


# --------------------------------------------------------------------------
# Role-based access
# --------------------------------------------------------------------------

def test_tc_sec_05_employee_cannot_approve(tenant):
    document = tenant.upload_ok("invoice_with_items_01.pdf")
    tenant.save_ok(document["document_id"], invoice_data())
    assert tenant.review(document["document_id"]).status_code == 200
    response = tenant.approve(document["document_id"], headers=tenant.employee_headers)
    assert response.status_code == 403
    assert tenant.get(document["document_id"])["status"] == "REVIEWED"


# --------------------------------------------------------------------------
# Company isolation: Company B must not read or change Company A's data.
# --------------------------------------------------------------------------

@pytest.fixture
def victim(tenant):
    """Company A with an invoice that has a duplicate flag and a validation issue."""

    first = tenant.upload_ok("invoice_with_items_01.pdf")
    second = tenant.upload_ok("invoice_with_items_01.pdf")
    tenant.save_ok(second["document_id"], invoice_data(total_amount="1.00"))
    checks = tenant.checks(second["document_id"])
    po = tenant.upload_ok("po_01.pdf", kind="PO")
    return {
        "doc": second["document_id"], "first": first["document_id"], "po": po["document_id"],
        "issue": checks["issues"][0]["id"], "flag": checks["duplicates"][0]["id"],
        "revision": tenant.get(second["document_id"])["updated_at"],
    }


def test_tc_iso_01_reads_of_another_company_are_404(other_tenant, victim):
    client, headers = other_tenant.client, other_tenant.headers
    doc = victim["doc"]
    for path in (f"/documents/{doc}", f"/documents/{doc}/file", f"/documents/{doc}/status",
                 f"/documents/{doc}/ocr-text", f"/documents/{doc}/issues", f"/documents/{doc}/checks",
                 f"/documents/{doc}/duplicate-flags", f"/documents/{doc}/preview/1",
                 f"/documents/{doc}/po-candidates", f"/documents/{doc}/matches"):
        response = client.get(path, headers=headers)
        assert response.status_code == 404, (path, response.status_code)
        assert doc not in response.text
    listed = client.get("/documents", headers=headers, params={"search": "invoice"}).json()
    assert all(item["company_id"] == other_tenant.company_id for item in listed["items"])


def test_tc_iso_02_writes_to_another_company_are_rejected(tenant, other_tenant, victim):
    client, headers = other_tenant.client, other_tenant.headers
    doc, revision = victim["doc"], victim["revision"]
    attempts = [
        client.put(f"/documents/{doc}/data", headers=headers,
                   json={"revision": revision, "data": invoice_data(), "note": "x"}),
        client.post(f"/documents/{doc}/review", headers=headers, json={"revision": revision}),
        client.post(f"/documents/{doc}/approve", headers=headers, json={"revision": revision}),
        client.post(f"/documents/{doc}/reprocess", headers=headers),
        client.post(f"/issues/{victim['issue']}/acknowledge", headers=headers, json={"note": "x"}),
        client.post(f"/duplicate-flags/{victim['flag']}/resolve", headers=headers,
                    json={"resolution": "DISMISSED", "note": "x"}),
        client.post("/matches", headers=headers, json={
            "revision": revision, "invoice_document_id": doc, "po_document_id": victim["po"]}),
    ]
    assert [r.status_code for r in attempts] == [404] * len(attempts)
    # nothing changed for the owner
    after = tenant.get(doc)
    assert after["updated_at"] == revision and after["status"] == "PENDING_REVIEW"
    assert not any(i["acknowledged"] for i in tenant.checks(doc)["issues"])
    assert all(f["resolution"] == "UNRESOLVED" for f in tenant.checks(doc)["duplicates"])


def test_tc_iso_03_users_dashboard_and_export_are_company_scoped(tenant, other_tenant, victim):
    users = other_tenant.client.get("/users", headers=other_tenant.headers).json()["items"]
    assert {u["company_id"] for u in users} == {other_tenant.company_id}
    dashboard = other_tenant.client.get("/dashboard", headers=other_tenant.headers).json()
    assert dashboard["uploaded"] == 0
    export = other_tenant.export("csv")
    assert export.status_code == 200 and victim["doc"] not in export.text


# --------------------------------------------------------------------------
# Upload security
# --------------------------------------------------------------------------

def _pdf(pages):
    import pymupdf

    with pymupdf.open() as pdf:
        for _ in range(pages):
            pdf.new_page().insert_text((72, 72), "QA page")
        return pdf.tobytes()


@pytest.mark.parametrize("content, filename, mime, expected", [
    (b"MZ\x90\x00" + b"\x00" * 200, "invoice.pdf", "application/pdf", (415, 422)),       # exe renamed
    (b"MZ\x90\x00" + b"\x00" * 200, "virus.exe", "application/x-msdownload", (415, 422)),
    (b"%PDF-1.4\n%broken" + b"\x00" * 50, "broken.pdf", "application/pdf", (415, 422)),  # corrupt
    (b"\x89PNG\r\n\x1a\n" + b"\x00" * 40, "broken.png", "image/png", (415, 422)),         # corrupt
    (b"plain text", "notes.txt", "text/plain", (415, 422)),
], ids=["exe-as-pdf", "exe", "corrupt-pdf", "corrupt-png", "text"])
def test_tc_sec_06_spoofed_and_corrupt_files_are_rejected(tenant, db, content, filename, mime, expected):
    before = db.execute("SELECT count(*) FROM documents WHERE company_id = %s",
                        (tenant.company_id,)).fetchone()[0]
    response = tenant.upload(content, filename=filename, mime=mime)
    assert response.status_code in expected, response.text
    assert set(response.json()) == {"error"}
    after = db.execute("SELECT count(*) FROM documents WHERE company_id = %s",
                       (tenant.company_id,)).fetchone()[0]
    assert after == before                                   # no record created


def test_tc_sec_07_oversized_file_is_413(tenant):
    big = _pdf(1) + b"\n%" + b"0" * (10 * 1024 * 1024)
    assert tenant.upload(big, filename="big.pdf").status_code == 413


def test_tc_sec_08_pdf_over_ten_pages_is_rejected(tenant):
    response = tenant.upload(_pdf(11), filename="eleven.pdf")
    assert response.status_code in (413, 422), response.text
    assert tenant.upload(_pdf(10), filename="ten.pdf").status_code == 201


def test_tc_sec_09_invalid_type_missing_file_and_no_auth(tenant):
    content = _pdf(1)
    assert tenant.upload(content, kind="RECEIPT", filename="a.pdf").status_code == 422
    missing = tenant.client.post("/documents", headers=tenant.headers, data={"document_type": "INVOICE"})
    assert missing.status_code == 422
    anonymous = tenant.client.post("/documents", data={"document_type": "INVOICE"},
                                   files={"file": ("a.pdf", content, "application/pdf")})
    assert anonymous.status_code == 401


# --------------------------------------------------------------------------
# Input handling
# --------------------------------------------------------------------------

def test_tc_sec_10_sql_injection_strings_are_treated_as_text(tenant, db):
    tenant.upload_ok("invoice_with_items_01.pdf")
    for probe in ("' OR '1'='1", "x'; DROP TABLE documents; --", "%' UNION SELECT NULL--"):
        response = tenant.client.get("/documents", headers=tenant.headers, params={"search": probe})
        assert response.status_code == 200
        assert response.json()["total"] == 0
    assert db.execute("SELECT to_regclass('public.documents') IS NOT NULL").fetchone()[0]


def test_tc_sec_11_invalid_uuid_and_unexpected_json_are_422(tenant):
    assert tenant.client.get("/documents/not-a-uuid", headers=tenant.headers).status_code == 422
    response = tenant.client.post("/exports", headers=tenant.headers, json=["not", "an", "object"])
    assert response.status_code == 422
    body = response.json()
    assert set(body) == {"error"} and "Traceback" not in response.text


def test_tc_sec_12_overlong_and_invalid_numbers_are_rejected(tenant):
    document = tenant.upload_ok("invoice_with_items_01.pdf")
    assert tenant.save(document["document_id"], invoice_data(supplier_name="S" * 5000)).status_code == 422
    assert tenant.save(document["document_id"], invoice_data(total_amount="12abc")).status_code == 422
    assert tenant.save(document["document_id"], invoice_data(business_date="2026-02-30")).status_code == 422


def test_tc_sec_13_errors_do_not_leak_internals(client, tenant):
    for response in (
        client.get(f"/documents/{uuid4()}", headers=tenant.headers),
        client.post("/auth/login", json={"email": tenant.email, "password": "wrong-Passw0rd!"}),
    ):
        text = response.text.lower()
        for secret in ("traceback", "sqlalchemy", "psycopg", "postgres", os.environ["JWT_SECRET"].lower()):
            assert secret not in text


def test_tc_sec_14_per_ip_authentication_limit(client, tenant):
    """F-13: at most 20 authentication requests per client IP per minute."""
    attacker = client_from_new_address(client)
    for _ in range(20):
        response = attacker.post("/auth/login", json={
            "email": f"nobody-{uuid4().hex}@example.com", "password": "Wrong-Passw0rd!"})
        assert response.status_code == 401
    blocked = attacker.post("/auth/login", json={"email": tenant.email, "password": "Wrong-Passw0rd!"})
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after") == "60"
    # the limit is per address: another client is unaffected
    other = client_from_new_address(client).post("/auth/login", json={
        "email": f"nobody-{uuid4().hex}@example.com", "password": "Wrong-Passw0rd!"})
    assert other.status_code == 401


def test_tc_sec_15_privileged_login_requires_totp(client, tenant):
    """OWNER/ADMIN sign-in needs a TOTP code; a wrong code is refused."""
    peer = client_from_new_address(client)
    first = peer.post("/auth/login", json={"email": tenant.email, "password": PASSWORD})
    assert first.status_code == 200
    body = first.json()
    assert body.get("mfa_required") is True and "access_token" not in body
    refused = peer.post("/auth/mfa/verify-login", json={
        "challenge_token": body["challenge_token"], "code": "000000"})
    assert refused.status_code == 401
