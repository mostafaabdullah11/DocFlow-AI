"""Helpers shared by the QA integration and security suites (M6).

Imported by test modules (``from qa_support import ...``); fixtures live in
``tests/conftest.py``.
"""
from __future__ import annotations

import hashlib
import itertools
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = ROOT / "ai-eval" / "documents"
PASSWORD = "Qa-Fixture-Passw0rd!"


class Tenant:
    """One fictional company: its registering OWNER, plus lazily created users.

    The registrant uploads and reviews. Approval is performed by a separate
    ADMIN, so the tests also pass when a company enables separation of duties
    (company_settings enforce_separation_of_duties, opt-in since migration
    147), which forbids the uploader and the reviewer from approving the same
    document (reason SOD_UPLOADER/SOD_REVIEWER).
    """

    def __init__(self, client, label: str):
        self.client = client
        tag = uuid4().hex[:10]
        self.email = f"qa-admin-{tag}@example.com"
        response = client.post("/auth/register-company", json={
            "company_name": f"QA {label} {tag}",
            "admin_full_name": f"QA Admin {label}",
            "email": self.email,
            "password": PASSWORD,
        })
        assert response.status_code == 201, response.text
        body = response.json()
        self.company_id = body["company"]["id"]
        self.admin_id = body["admin_user"]["id"]
        self.token = login(client, self.email)
        self._employee_token = None
        self._approver = None

    @property
    def headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"}

    def create_user(self, role="EMPLOYEE", approval_limit=None, full_name=None) -> dict:
        """Create a user the way an administrator does and sign it in.

        The API generates a temporary password shown once (must_change_password);
        the new user replaces it via /auth/complete-temporary-password.
        """
        email = f"qa-{role.lower()}-{uuid4().hex[:10]}@example.com"
        body = {"full_name": full_name or f"QA {role.title()}", "email": email, "role": role}
        if approval_limit is not None:
            body["approval_limit"] = approval_limit
        response = self.client.post("/users", headers=self.headers, json=body)
        assert response.status_code == 201, response.text
        created = response.json()
        completed = self.client.post("/auth/complete-temporary-password", json={
            "email": email,
            "temporary_password": created["temporary_password"],
            "new_password": PASSWORD,
        })
        assert completed.status_code == 204, completed.text
        token = login(self.client, email)
        return {"id": created["id"], "email": email, "token": token,
                "headers": {"Authorization": f"Bearer {token}"}}

    @property
    def employee_headers(self) -> dict:
        if self._employee_token is None:
            self._employee_token = self.create_user("EMPLOYEE")["token"]
        return {"Authorization": f"Bearer {self._employee_token}"}

    @property
    def approver(self) -> dict:
        if self._approver is None:
            self._approver = self.create_user("ADMIN", full_name="QA Approver")
        return self._approver

    @property
    def approver_headers(self) -> dict:
        return self.approver["headers"]

    # documents --------------------------------------------------------------

    def upload(self, name_or_bytes, kind="INVOICE", filename=None, mime=None, headers=None):
        if isinstance(name_or_bytes, bytes):
            content = name_or_bytes
            filename = filename or "upload.pdf"
        else:
            path = DOCUMENTS / name_or_bytes
            content = path.read_bytes()
            filename = filename or path.name
        mime = mime or mime_for(filename)
        response = self.client.post(
            "/documents",
            headers=headers or self.headers,
            data={"document_type": kind},
            files={"file": (filename, content, mime)},
        )
        if response.status_code == 201:
            self.drain_jobs()
        return response

    def reprocess(self, document_id, headers=None):
        response = self.client.post(f"/documents/{document_id}/reprocess",
                                    headers=headers or self.headers)
        if response.status_code == 202:
            self.drain_jobs()
        return response

    def drain_jobs(self) -> int:
        """Run the durable processing queue of this company to completion.

        Uploads are persisted with a processing_jobs row and extracted by the
        background worker (app.worker). The suite runs that worker's real
        claim / lease / extraction / finalisation code in-process so a test
        observes the same end state a deployed worker would produce.
        """
        worker = processing_worker()
        handled = 0
        for _ in range(20):
            while worker.run_once(self.company_id):
                handled += 1
            # Failed attempts are retried with exponential backoff (30 s, 2 min,
            # 10 min) before the job is DEAD and the document becomes
            # reviewable. Simulate the delay elapsing instead of sleeping.
            if not _fast_forward_backoff(self.company_id):
                break
        return handled

    def upload_ok(self, *args, **kwargs) -> dict:
        response = self.upload(*args, **kwargs)
        assert response.status_code == 201, response.text
        return self.get(response.json()["document_id"])

    def get(self, document_id) -> dict:
        response = self.client.get(f"/documents/{document_id}", headers=self.headers)
        assert response.status_code == 200, response.text
        return response.json()

    def save(self, document_id, data: dict, headers=None):
        current = self.get(document_id)
        return self.client.put(
            f"/documents/{document_id}/data",
            headers=headers or self.headers,
            json={"revision": current["updated_at"], "data": data, "note": "QA correction"},
        )

    def save_ok(self, document_id, data: dict) -> dict:
        response = self.save(document_id, data)
        assert response.status_code == 200, response.text
        return response.json()

    def review(self, document_id, headers=None):
        current = self.get(document_id)
        return self.client.post(f"/documents/{document_id}/review",
                                headers=headers or self.headers,
                                json={"revision": current["updated_at"]})

    def approve(self, document_id, headers=None):
        current = self.get(document_id)
        return self.client.post(f"/documents/{document_id}/approve",
                                headers=headers or self.approver_headers,
                                json={"revision": current["updated_at"]})

    def checks(self, document_id) -> dict:
        response = self.client.get(f"/documents/{document_id}/checks", headers=self.headers)
        assert response.status_code == 200, response.text
        return response.json()

    def export(self, fmt="csv", **filters):
        return self.client.post("/exports", headers=self.headers, json={"format": fmt, **filters})


class _Capture:
    """Stands in for the worker's child-process pipe end."""

    def __init__(self):
        self.message = None

    def send(self, message):
        self.message = message

    def close(self):
        pass


_WORKER = None


def _fast_forward_backoff(company_id) -> int:
    """Make this company's delayed retries due now (disposable test DB only)."""
    import os

    import psycopg

    with psycopg.connect(os.environ["DOCFLOW_TEST_DATABASE_URL"], autocommit=True) as connection:
        return connection.execute(
            "UPDATE processing_jobs SET run_after = now() "
            "WHERE company_id = %s AND status = 'QUEUED' AND run_after > now()",
            (company_id,),
        ).rowcount


def processing_worker():
    """The production ReleaseProcessingWorker, extracting in-process.

    Only the process boundary is removed: the production child entry point
    app.worker.extraction_process runs unchanged in this process, and its
    result goes through the same success/failure handling as the real worker.
    """
    global _WORKER
    if _WORKER is None:
        from app.worker import ReleaseProcessingWorker, extraction_process

        class InProcessReleaseWorker(ReleaseProcessingWorker):
            def extract(self, row):
                pipe = _Capture()
                extraction_process(pipe, row)
                outcome, result = pipe.message
                if outcome != "success":
                    raise RuntimeError("Document extraction failed.")
                return result

        _WORKER = InProcessReleaseWorker(timeout_seconds=120, lease_seconds=600)
    return _WORKER


# TOTP secrets returned at enrollment and the last accepted step per account,
# so later logins of the same account can answer the MFA challenge without
# replaying a used time step (the backend rejects step <= users.mfa_last_step).
_MFA_SECRETS: dict[str, str] = {}
_MFA_LAST_STEP: dict[str, int] = {}
_ADDRESS_COUNTER = itertools.count(1)


def client_from_new_address(client):
    """A client for the same app whose requests come from a fresh address.

    The backend throttles authentication per client IP (20 per minute). Every
    simulated login uses its own address from the 198.18.0.0/15 benchmarking
    range, exactly as distinct real users would; the throttle itself stays on
    and is asserted by test_tc_sec_14.
    """
    from fastapi.testclient import TestClient

    n = next(_ADDRESS_COUNTER)
    address = f"198.{18 + (n >> 16) % 2}.{(n >> 8) % 256}.{n % 256}"
    return TestClient(client.app, base_url=str(client.base_url), client=(address, 50000))


def _totp_answer(email: str) -> str:
    from app.services.mfa_service import totp

    secret = _MFA_SECRETS[email]
    while True:
        current = int(time.time() // 30)
        for step in (current, current + 1):
            if step > _MFA_LAST_STEP.get(email, -1):
                _MFA_LAST_STEP[email] = step
                return totp(secret, timestamp=step * 30)
        time.sleep(1)


def login(client, email: str) -> str:
    peer = client_from_new_address(client)
    response = peer.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    body = response.json()
    if body.get("mfa_required"):
        if body.get("secret"):
            _MFA_SECRETS[email] = body["secret"]
            _MFA_LAST_STEP.pop(email, None)
        assert email in _MFA_SECRETS, "MFA challenge for an account without a known secret"
        response = peer.post("/auth/mfa/verify-login", json={
            "challenge_token": body["challenge_token"], "code": _totp_answer(email)})
        assert response.status_code == 200, response.text
        body = response.json()
    return body["access_token"]


def mime_for(filename: str) -> str:
    suffix = filename.rsplit(".", 1)[-1].lower()
    return {"pdf": "application/pdf", "png": "image/png",
            "jpg": "image/jpeg", "jpeg": "image/jpeg"}.get(suffix, "application/octet-stream")


def invoice_data(**changes) -> dict:
    """A complete, arithmetically consistent fictional invoice (3 items)."""

    data = {
        "number": f"INV-QA-{uuid4().hex[:6].upper()}",
        "supplier_name": "QA Fictional Supplies",
        "business_date": "2026-10-20",
        "currency": "EGP",
        "subtotal": "3000.00",
        "tax_amount": "420.00",
        "discount_amount": "0.00",
        "total_amount": "3420.00",
        "items": [
            {"description": "Product A", "quantity": "10", "unit_price": "100.00", "line_total": "1000.00"},
            {"description": "Product B", "quantity": "5", "unit_price": "200.00", "line_total": "1000.00"},
            {"description": "Product C", "quantity": "4", "unit_price": "250.00", "line_total": "1000.00"},
        ],
    }
    data.update(changes)
    return data


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def rules(issues: list[dict]) -> set[str]:
    """Rule codes of the issues that are still open (not acknowledged)."""

    return {issue["rule_code"] for issue in issues if not issue["acknowledged"]}
