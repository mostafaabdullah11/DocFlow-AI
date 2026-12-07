"""
DocFlow AI - Database Session Tests

Sprint 1 - Backend

This module tests the database session infrastructure.

Tests cover:
    - Lazy engine creation
    - Database URL configuration
    - Engine caching
    - Session factory
    - Session creation
    - Session cleanup
    - Transaction rollback
    - Session isolation
    - Engine disposal
    - FastAPI database dependency injection

Testing strategy:
    - Mock SQLAlchemy Engine for infrastructure tests.
    - Use SQLite in memory for session factory tests.
    - Use mocked sessions for lifecycle tests.

No PostgreSQL server is required.
No production database is accessed.
"""

from collections.abc import Iterator
from unittest.mock import MagicMock, Mock

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings

from app.db import session as db_session

from app.db.session import (
    DatabaseSessionDep,
)


# ============================================================
# 1. TEST CONSTANTS
# ============================================================

TEST_DATABASE_URL = (
    "postgresql+psycopg://"
    "test_user:test_password@localhost:5432/test_db"
)

SQLITE_TEST_DATABASE_URL = (
    "sqlite+pysqlite:///:memory:"
)


# ============================================================
# 2. CACHE CLEANUP HELPER
# ============================================================

def clear_database_caches() -> None:
    """
    Clear cached database infrastructure.

    get_engine and get_session_factory may use
    functools.lru_cache.

    Clearing their caches prevents one test's
    configuration from affecting another test.
    """

    for function in (
        db_session.get_session_factory,
        db_session.get_engine,
    ):
        cache_clear = getattr(
            function,
            "cache_clear",
            None,
        )

        if callable(cache_clear):
            cache_clear()


# ============================================================
# 3. MOCK ENGINE FIXTURE
# ============================================================

@pytest.fixture
def mocked_engine_setup(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[MagicMock, Mock]]:
    """
    Replace real engine creation with a mock.

    This verifies engine configuration without
    connecting to PostgreSQL.
    """

    settings = Settings(
        _env_file=None,
        APP_ENV="development",
        DATABASE_URL=TEST_DATABASE_URL,
        JWT_SECRET=None,
    )

    fake_engine = MagicMock(
        spec=Engine,
    )

    create_engine_mock = Mock(
        return_value=fake_engine,
    )

    monkeypatch.setattr(
        db_session,
        "get_settings",
        lambda: settings,
    )

    monkeypatch.setattr(
        db_session,
        "create_engine",
        create_engine_mock,
    )

    clear_database_caches()

    try:
        yield (
            fake_engine,
            create_engine_mock,
        )

    finally:
        clear_database_caches()


# ============================================================
# 4. SQLITE ENGINE FIXTURE
# ============================================================

@pytest.fixture
def sqlite_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Engine]:
    """
    Create a temporary SQLite database in memory.

    This database exists only during testing.

    It does not require PostgreSQL or any
    external database server.
    """

    engine = create_engine(
        SQLITE_TEST_DATABASE_URL,
    )

    clear_database_caches()

    monkeypatch.setattr(
        db_session,
        "get_engine",
        lambda: engine,
    )

    try:
        yield engine

    finally:
        clear_database_caches()
        engine.dispose()


# ============================================================
# 5. ENGINE CREATION TESTS
# ============================================================

def test_get_engine_returns_engine(
    mocked_engine_setup: tuple[MagicMock, Mock],
) -> None:
    """
    get_engine() should return the Engine
    created by SQLAlchemy.
    """

    fake_engine, _ = mocked_engine_setup

    result = db_session.get_engine()

    assert result is fake_engine


def test_engine_uses_configured_database_url(
    mocked_engine_setup: tuple[MagicMock, Mock],
) -> None:
    """
    Engine creation must use DATABASE_URL
    from the application's settings.
    """

    _, create_engine_mock = mocked_engine_setup

    db_session.get_engine()

    assert create_engine_mock.called

    call_args = create_engine_mock.call_args

    assert call_args.args[0] == (
        TEST_DATABASE_URL
    )


def test_get_engine_is_cached(
    mocked_engine_setup: tuple[MagicMock, Mock],
) -> None:
    """
    Calling get_engine() repeatedly should reuse
    the same Engine instead of creating new ones.
    """

    fake_engine, create_engine_mock = (
        mocked_engine_setup
    )

    first_engine = db_session.get_engine()

    second_engine = db_session.get_engine()

    assert first_engine is second_engine

    assert first_engine is fake_engine

    create_engine_mock.assert_called_once()


def test_engine_creation_does_not_connect_immediately(
    mocked_engine_setup: tuple[MagicMock, Mock],
) -> None:
    """
    Creating an SQLAlchemy Engine must not
    open a database connection immediately.

    Connection acquisition should happen
    when database operations are performed.
    """

    fake_engine, _ = mocked_engine_setup

    db_session.get_engine()

    fake_engine.connect.assert_not_called()


# ============================================================
# 6. MISSING DATABASE CONFIGURATION TEST
# ============================================================

def test_database_is_unavailable_without_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    If DATABASE_URL is missing, the application
    should report that the database is unavailable.

    This is expected during Sprint 1 when
    fake repositories are used.
    """

    settings = Settings(
        _env_file=None,
        APP_ENV="development",
        DATABASE_URL=None,
        JWT_SECRET=None,
    )

    monkeypatch.setattr(
        db_session,
        "get_settings",
        lambda: settings,
    )

    clear_database_caches()

    try:
        result = db_session.is_database_available()

        assert result is False

    finally:
        clear_database_caches()


# ============================================================
# 7. SESSION FACTORY TESTS
# ============================================================

def test_session_factory_creates_session(
    sqlite_engine: Engine,
) -> None:
    """
    get_session_factory() should provide
    a factory that creates SQLAlchemy Sessions.
    """

    session_factory = (
        db_session.get_session_factory()
    )

    session = session_factory()

    try:
        assert isinstance(
            session,
            Session,
        )

    finally:
        session.close()


def test_created_session_uses_correct_engine(
    sqlite_engine: Engine,
) -> None:
    """
    Sessions created by the factory
    should be bound to the configured Engine.
    """

    session_factory = (
        db_session.get_session_factory()
    )

    session = session_factory()

    try:
        assert session.get_bind() is (
            sqlite_engine
        )

    finally:
        session.close()


def test_session_factory_creates_distinct_sessions(
    sqlite_engine: Engine,
) -> None:
    """
    Calling the session factory twice
    should return two separate Session objects.
    """

    session_factory = (
        db_session.get_session_factory()
    )

    first_session = session_factory()
    second_session = session_factory()

    try:
        assert first_session is not second_session

        assert isinstance(
            first_session,
            Session,
        )

        assert isinstance(
            second_session,
            Session,
        )

    finally:
        first_session.close()
        second_session.close()


# ============================================================
# 8. MOCK SESSION HELPER
# ============================================================

def create_mock_session_dependency(
    monkeypatch: pytest.MonkeyPatch,
) -> MagicMock:
    """
    Replace the real session factory with a mock.

    Returns:
        A mocked SQLAlchemy Session.
    """

    mock_session = MagicMock(
        spec=Session,
    )

    mock_factory = Mock(
        return_value=mock_session,
    )

    monkeypatch.setattr(
        db_session,
        "get_session_factory",
        lambda: mock_factory,
    )

    return mock_session


# ============================================================
# 9. DATABASE SESSION GENERATOR TESTS
# ============================================================

def test_get_db_session_yields_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    get_db_session() should yield
    the Session created by the factory.
    """

    mock_session = (
        create_mock_session_dependency(
            monkeypatch
        )
    )

    generator = db_session.get_db_session()

    try:
        yielded_session = next(generator)

        assert yielded_session is mock_session

    finally:
        generator.close()


def test_db_session_closes_after_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    The session must be closed when
    the dependency finishes normally.
    """

    mock_session = (
        create_mock_session_dependency(
            monkeypatch
        )
    )

    generator = db_session.get_db_session()

    yielded_session = next(generator)

    assert yielded_session is mock_session

    with pytest.raises(StopIteration):
        next(generator)

    mock_session.close.assert_called_once()


def test_db_session_rolls_back_on_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    If a database error occurs, the session
    must perform a rollback.
    """

    mock_session = (
        create_mock_session_dependency(
            monkeypatch
        )
    )

    generator = db_session.get_db_session()

    next(generator)

    simulated_error = SQLAlchemyError(
        "Simulated database failure"
    )

    with pytest.raises(SQLAlchemyError):
        generator.throw(
            simulated_error
        )

    mock_session.rollback.assert_called_once()


def test_db_session_closes_after_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    The session must be closed even when
    an exception occurs.
    """

    mock_session = (
        create_mock_session_dependency(
            monkeypatch
        )
    )

    generator = db_session.get_db_session()

    next(generator)

    with pytest.raises(SQLAlchemyError):
        generator.throw(
            SQLAlchemyError(
                "Database operation failed"
            )
        )

    mock_session.close.assert_called_once()


def test_db_session_does_not_commit_automatically(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    The session dependency should not
    automatically commit database changes.

    Transaction commits should be controlled
    by the layer performing the database operation.
    """

    mock_session = (
        create_mock_session_dependency(
            monkeypatch
        )
    )

    generator = db_session.get_db_session()

    next(generator)

    with pytest.raises(StopIteration):
        next(generator)

    mock_session.commit.assert_not_called()


def test_db_session_closes_when_generator_stops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Closing the generator early should
    release its Session.
    """

    mock_session = (
        create_mock_session_dependency(
            monkeypatch
        )
    )

    generator = db_session.get_db_session()

    next(generator)

    generator.close()

    mock_session.close.assert_called_once()


# ============================================================
# 10. FASTAPI DATABASE DEPENDENCY TEST
# ============================================================

def test_fastapi_injects_database_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    FastAPI should inject the database Session
    through DatabaseSessionDep.

    The endpoint should not need to create
    a Session manually.
    """

    mock_session = (
        create_mock_session_dependency(
            monkeypatch
        )
    )

    application = FastAPI(
        title="DocFlow AI DB Dependency Test",
    )

    @application.get("/db-session-test")
    def database_test_endpoint(
        session: DatabaseSessionDep,
    ):
        return {
            "session_received": (
                session is mock_session
            )
        }

    with TestClient(application) as client:

        response = client.get(
            "/db-session-test"
        )

        assert response.status_code == 200

        assert response.json() == {
            "session_received": True
        }

    mock_session.close.assert_called_once()


# ============================================================
# 11. ENGINE DISPOSAL TEST
# ============================================================

def test_dispose_database_engine(
    mocked_engine_setup: tuple[MagicMock, Mock],
) -> None:
    """
    Disposing the database engine should
    release its connection-pool resources.
    """

    fake_engine, _ = mocked_engine_setup

    db_session.get_engine()

    db_session.dispose_database_engine()

    fake_engine.dispose.assert_called_once()


# ============================================================
# END OF DATABASE SESSION TESTS
# ============================================================