
import json
from unittest.mock import MagicMock

from sqlalchemy.exc import SQLAlchemyError

from app.db import session as db_session
from app.services.audit_service import safe_details


def test_audit_discards_nonfinite_financial_values():
    result = safe_details({
        "financial_changes": {
            "total": {"old": 10, "new": 20.5},
            "invalid_nan": {
                "old": 0,
                "new": float("nan"),
            },
            "invalid_inf": {
                "old": float("inf"),
                "new": 1,
            },
            "invalid_bool": {
                "old": False,
                "new": 1,
            },
        }
    })

    assert result == {
        "financial_changes": {
            "total": {"old": 10, "new": 20.5},
        }
    }

    json.dumps(result, allow_nan=False)


def test_schema_readiness_rejects_missing_migration(
    monkeypatch,
):
    engine = MagicMock()

    connection = (
        engine.connect.return_value.__enter__.return_value
    )

    connection.execute.return_value.scalars.return_value = (
        db_session.REQUIRED_MIGRATIONS - {"140"}
    )

    monkeypatch.setattr(
        db_session,
        "get_engine",
        lambda: engine,
    )

    assert db_session.is_database_schema_ready() is False


def test_schema_readiness_accepts_complete_migrations(
    monkeypatch,
):
    engine = MagicMock()

    connection = (
        engine.connect.return_value.__enter__.return_value
    )

    connection.execute.return_value.scalars.return_value = (
        db_session.REQUIRED_MIGRATIONS
    )

    monkeypatch.setattr(
        db_session,
        "get_engine",
        lambda: engine,
    )

    assert db_session.is_database_schema_ready() is True


def test_schema_readiness_rejects_missing_release_table(
    monkeypatch,
):
    engine = MagicMock()

    connection = (
        engine.connect.return_value.__enter__.return_value
    )

    result = MagicMock()
    result.scalars.return_value = (
        db_session.REQUIRED_MIGRATIONS
    )

    connection.execute.side_effect = [
        result,
        SQLAlchemyError("missing table"),
    ]

    monkeypatch.setattr(
        db_session,
        "get_engine",
        lambda: engine,
    )

    assert db_session.is_database_schema_ready() is False
