"""Unit tests for the safe audit event contract (no database required)."""

from uuid import uuid4

import pytest

from app.services.audit_service import AuditService, safe_details


class MemoryAuditRepository:
    def __init__(self):
        self.events = []

    def append(self, event):
        self.events.append(event)


def test_records_company_scoped_event():
    repository = MemoryAuditRepository()
    service = AuditService(repository)
    company_id, actor_id = uuid4(), uuid4()
    event = service.record(
        company_id=company_id,
        actor_id=actor_id,
        action="document.approve",
        entity="document",
        outcome="success",
        details={"field_names": ["status"], "password": "never-store-this"},
    )
    assert repository.events == [event]
    assert event.company_id == company_id
    assert event.actor_id == actor_id
    assert event.details == {"field_names": ["status"]}
    assert event.request_id


def test_strips_sensitive_details():
    assert safe_details({
        "password": "secret", "token": "jwt", "ocr_text": "private",
        "file_bytes": b"secret", "intent": "find_invoice",
    }) == {"intent": "find_invoice"}


def test_rejects_invalid_event():
    service = AuditService(MemoryAuditRepository())
    with pytest.raises(ValueError):
        service.record(company_id=uuid4(), action="", entity="user", outcome="success")


def test_persistence_failures_are_not_suppressed():
    class FailingRepository:
        def append(self, event):
            raise RuntimeError("audit storage unavailable")

    service = AuditService(FailingRepository())
    with pytest.raises(RuntimeError, match="audit storage unavailable"):
        service.record(company_id=uuid4(), action="login", entity="user", outcome="failed")
