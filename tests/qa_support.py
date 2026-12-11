"""Helpers shared by the QA integration and security suites (M6).

Imported by test modules (``from qa_support import ...``); fixtures live in
``tests/conftest.py``.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from time import monotonic, sleep
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = ROOT / "ai-eval" / "documents"
PASSWORD = "Qa-Fixture-Passw0rd!"


class Tenant:
    """One fictional company with an ADMIN and (lazily) an EMPLOYEE."""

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

    @property
    def headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"}

    @property
    def employee_headers(self) -> dict:
        if self._employee_token is None:
            email = f"qa-emp-{uuid4().hex[:10]}@example.com"
            response = self.client.post("/users", headers=self.headers, json={
                "full_name": "QA Employee", "email": email})
            assert response.status_code == 201, response.text
            complete_employee_password(self.client, response)
            self._employee_token = login(self.client, email)
        return {"Authorization": f"Bearer {self._employee_token}"}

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
        return self.client.post(
            "/documents",
            headers=headers or self.headers,
            data={"document_type": kind},
            files={"file": (filename, content, mime)},
        )

    def upload_ok(self, *args, **kwargs) -> dict:
        response = self.upload(*args, **kwargs)
        assert response.status_code == 201, response.text
        return self.process_until_ready(response.json()["document_id"])

    def process_until_ready(self, document_id, timeout=180) -> dict:
        """Drive the real durable worker for this test tenant, including retries."""
        from app.services.processing_worker import ProcessingWorker

        worker = ProcessingWorker()
        deadline = monotonic() + timeout
        current = self.get(document_id)
        while current["status"] == "PROCESSING":
            assert monotonic() < deadline, f"Processing timed out: {document_id}"
            worked = worker.run_once(UUID(self.company_id))
            current = self.get(document_id)
            if not worked and current["status"] == "PROCESSING":
                sleep(0.25)
        assert current["status"] == "PENDING_REVIEW", current
        return current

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
                                headers=headers or self.headers,
                                json={"revision": current["updated_at"]})

    def checks(self, document_id) -> dict:
        response = self.client.get(f"/documents/{document_id}/checks", headers=self.headers)
        assert response.status_code == 200, response.text
        return response.json()

    def export(self, fmt="csv", **filters):
        return self.client.post("/exports", headers=self.headers, json={"format": fmt, **filters})


def complete_employee_password(client, creation) -> None:
    """Complete the real one-time credential flow before normal login."""
    assert creation.status_code == 201, creation.text
    data = creation.json()
    assert data["must_change_password"] is True
    temporary = data["temporary_password"]
    assert len(temporary) >= 12
    blocked = client.post("/auth/login", json={
        "email": data["email"], "password": temporary,
    })
    assert blocked.status_code == 403, blocked.text
    completed = client.post("/auth/complete-temporary-password", json={
        "email": data["email"], "temporary_password": temporary,
        "new_password": PASSWORD,
    })
    assert completed.status_code == 204, completed.text


def login(client, email: str) -> str:
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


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
