"""Safe, repository-agnostic audit event recording for DocFlow AI (BE-02-D).

Database persistence and hash-chain verification belong to DB-02-C. This
module deliberately does not invent or create a PostgreSQL audit table.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol
from uuid import UUID, uuid4

from fastapi import Request


# Only these fields may be persisted from caller-supplied details.
# Secret values, raw documents, OCR, request bodies and free-form slots
# are intentionally excluded.
SAFE_DETAIL_KEYS = frozenset({
    "field_names", "financial_changes", "reason_code", "status_from",
    "status_to", "document_type", "export_format", "intent", "changed_fields",
})


@dataclass(frozen=True)
class AuditEvent:
    id: UUID
    company_id: UUID
    actor_id: UUID | None
    action: str
    entity: str
    entity_id: UUID | None
    outcome: str
    details: dict[str, object]
    request_id: str
    ip_address: str | None
    user_agent: str | None
    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class AuditRepository(Protocol):
    """Implemented by the persistence adapter after DB-02-C is available."""

    def append(self, event: AuditEvent) -> None: ...


def safe_details(details: dict[str, object] | None) -> dict[str, object]:
    """Keep permitted metadata only; never accept raw secrets or content.

    Structured financial change values must be sanitized/validated by the
    calling service before passing them here.
    """
    if not details:
        return {}

    result: dict[str, object] = {}
    for key in SAFE_DETAIL_KEYS:
        if key not in details:
            continue
        value = details[key]
        if key in {"field_names", "changed_fields"}:
            if isinstance(value, (list, tuple)) and all(isinstance(x, str) for x in value):
                result[key] = list(value)[:100]
        elif key == "financial_changes":
            # Only numerical before/after values with field names are allowed.
            if isinstance(value, dict):
                valid: dict[str, dict[str, int | float | None]] = {}
                for field_name, change in value.items():
                    if not isinstance(field_name, str) or not isinstance(change, dict):
                        continue
                    if set(change) != {"old", "new"}:
                        continue
                    if all(v is None or (isinstance(v, (int, float)) and not isinstance(v, bool)) for v in change.values()):
                        valid[field_name] = {"old": change["old"], "new": change["new"]}
                result[key] = valid
        elif isinstance(value, str):
            result[key] = value[:200]
    return result


class AuditService:
    def __init__(self, repository: AuditRepository):
        self.repository = repository

    def record(
        self,
        *,
        company_id: UUID,
        action: str,
        entity: str,
        outcome: str,
        actor_id: UUID | None = None,
        entity_id: UUID | None = None,
        details: dict[str, object] | None = None,
        request_id: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuditEvent:
        if not company_id:
            raise ValueError("company_id is required for tenant-scoped auditing")
        if not action or not entity or not outcome:
            raise ValueError("action, entity and outcome are required")

        event = AuditEvent(
            id=uuid4(),
            company_id=company_id,
            actor_id=actor_id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            outcome=outcome,
            details=safe_details(details),
            request_id=request_id or str(uuid4()),
            ip_address=ip_address,
            user_agent=user_agent[:256] if user_agent else None,
        )
        # Do not silently ignore failed audit writes: the caller can roll back
        # its business transaction or refuse the sensitive operation.
        self.repository.append(event)
        return event


def request_metadata(request: Request) -> dict[str, str | None]:
    """Do not trust X-Forwarded-For without M5's trusted-proxy setup."""
    return {
        "request_id": getattr(request.state, "request_id", None),
        "ip_address": request.client.host if request.client else None,
        "user_agent": request.headers.get("user-agent"),
    }
