
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from sqlalchemy.exc import SQLAlchemyError

from app.db import session as db


@pytest.fixture
def schema(monkeypatch):

    settings = SimpleNamespace(
        AUTH_EMAIL_VERIFICATION_REQUIRED=True,
        AUTH_TRUSTED_DEVICES_ENABLED=True,
    )

    engine = MagicMock()

    connection = (
        engine.connect.return_value.__enter__.return_value
    )

    applied = set(db.REQUIRED_MIGRATIONS) | {
        "141",
        "142",
        "143",
        "144",
        "145",
    }

    monkeypatch.setattr(
        db,
        "get_engine",
        lambda: engine,
    )

    monkeypatch.setattr(
        db,
        "get_settings",
        lambda: settings,
    )

    connection.execute.return_value.scalars.return_value = applied

    return settings, connection, applied


@pytest.mark.parametrize(
    "version",
    [
        "141",
        "142",
        "143",
        "144",
        "145",
    ],
)
def test_missing_security_migration_blocks_readiness(
    schema,
    version,
):

    _, _, applied = schema

    applied.remove(version)

    assert db.is_database_schema_ready() is False


@pytest.mark.parametrize(
    "table",
    [
        "user_avatars",
        "auth_email_change_challenges",
    ],
)
def test_missing_security_table_blocks_readiness(
    schema,
    table,
):

    _, connection, applied = schema

    result = MagicMock()

    result.scalars.return_value = applied

    def execute(statement):

        if f"FROM {table} LIMIT 0" in str(statement):

            raise SQLAlchemyError(
                "missing relation"
            )

        return result

    connection.execute.side_effect = execute

    assert db.is_database_schema_ready() is False


def test_ready_probes_security_columns(schema):

    _, connection, _ = schema

    assert db.is_database_schema_ready() is True

    statements = [
        str(call.args[0])
        for call in connection.execute.call_args_list
    ]

    assert any(
        "image_data, updated_at FROM user_avatars" in statement
        for statement in statements
    )

    assert any(
        "attempts, consumed_at FROM auth_email_change_challenges"
        in statement
        for statement in statements
    )


def test_disabled_features_preserve_legacy_readiness(schema):

    settings, connection, applied = schema

    settings.AUTH_EMAIL_VERIFICATION_REQUIRED = False

    settings.AUTH_TRUSTED_DEVICES_ENABLED = False

    applied.intersection_update(
        db.REQUIRED_MIGRATIONS
    )

    assert db.is_database_schema_ready() is True

    statements = [
        str(call.args[0])
        for call in connection.execute.call_args_list
    ]

    assert not any(
        "FROM user_avatars" in statement
        for statement in statements
    )

    assert not any(
        "FROM auth_email_change_challenges" in statement
        for statement in statements
    )


def test_trusted_devices_remains_optional(schema):

    settings, _, applied = schema

    settings.AUTH_TRUSTED_DEVICES_ENABLED = False

    applied.remove("143")

    assert db.is_database_schema_ready() is True
