"""Offline contract between the backend and the database migrations.

The backend refuses to serve (503 DATABASE_SCHEMA_ERROR) unless every
migration in REQUIRED_MIGRATIONS has been applied. A requirement without a
migration file can never be satisfied, so this is checked statically.
"""
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.db.session import REQUIRED_MIGRATIONS
from app.repositories import tenant_scope
from app.services import workflow_integration

MIGRATIONS = Path(__file__).resolve().parents[2] / "database" / "migrations"


def migration_versions():
    return {path.name.split("_", 1)[0] for path in MIGRATIONS.glob("*.sql")}


def test_every_required_migration_has_a_file():
    assert MIGRATIONS.is_dir()
    missing = sorted(REQUIRED_MIGRATIONS - migration_versions())
    assert missing == []


@pytest.mark.parametrize(
    ("version", "objects"),
    [
        ("139", ["auth_mfa_challenges", "auth_ip_attempts_recent", "mfa_last_step",
                 "mfa_setup_expires_at", "analysis_status", "policy_digest",
                 "docflow_worker_companies"]),
        ("140", ["invoice_due_dates", "order_document_links"]),
    ],
)
def test_contract_migrations_define_backend_objects(version, objects):
    [path] = MIGRATIONS.glob(f"{version}_*.sql")
    up = path.read_text(encoding="utf-8").split("-- migrate:down")[0]
    assert [name for name in objects if name not in up] == []


class _Factory:
    def __init__(self):
        self.session = MagicMock()

    def begin(self):
        factory = self

        class _Ctx:
            def __enter__(self):
                return factory.session

            def __exit__(self, *exc):
                return False

        return _Ctx()


def _statements(session):
    return [str(call.args[0]) for call in session.execute.call_args_list]


def test_tenant_session_sets_isolation_before_any_query():
    factory = _Factory()
    company = "00000000-0000-0000-0000-000000000001"
    with tenant_scope.tenant_session(factory, company, isolation="REPEATABLE READ"):
        pass
    statements = _statements(factory.session)
    assert statements[0] == "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"
    assert statements[1] == "SET LOCAL ROLE docflow_app"


def test_tenant_session_rejects_unknown_isolation_level():
    with pytest.raises(ValueError):
        with tenant_scope.tenant_session(_Factory(), "00000000-0000-0000-0000-000000000001",
                                         isolation="READ UNCOMMITTED; DROP TABLE x"):
            pass


@pytest.mark.parametrize(
    ("reason", "status"),
    [
        ("DOCUMENT_NOT_REVIEWED", 409),
        ("DOCUMENT_ARCHIVED", 409),
        ("ANALYSIS_REQUIRED", 409),
        ("APPROVAL_HISTORY_STALE", 409),
        ("APPROVAL_COMPLETE", 409),
        ("SOD_UPLOADER", 403),
        ("SOD_REVIEWER", 403),
        ("LIMIT_EXCEEDED", 403),
        ("PERMISSION_DENIED", 403),
    ],
)
def test_approval_blockers_map_to_conflict_or_forbidden(monkeypatch, reason, status):
    revision = object()
    state = {"document": {"updated_at": revision}, "approvals": [],
             "can_approve": False, "reason": reason}
    monkeypatch.setattr(workflow_integration, "lock_company", lambda *a, **k: None)
    monkeypatch.setattr(workflow_integration, "approval_state", lambda *a, **k: state)
    with pytest.raises(HTTPException) as caught:
        workflow_integration.approve_in_transaction(
            MagicMock(), "company", "actor", "document", revision)
    assert (caught.value.status_code, caught.value.detail) == (status, reason)
