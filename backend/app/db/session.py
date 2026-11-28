# ==========================================
# DOCFLOW AI - DATABASE SESSION MANAGEMENT
# ==========================================

from functools import lru_cache
from typing import Annotated, Generator

from fastapi import Depends

from sqlalchemy import (
    create_engine,
    text
)

from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from sqlalchemy.orm import (
    Session,
    sessionmaker
)

from app.core.config import get_settings


# ==========================================
# DATABASE ENGINE CONFIGURATION
# ==========================================

@lru_cache(maxsize=1)
def get_engine() -> Engine:

    """
    Create and cache the SQLAlchemy Engine.

    The Engine manages PostgreSQL
    connections and connection pooling.

    The Engine is initialized lazily.

    This allows Sprint 1 to use
    Fake Repositories without requiring
    a running PostgreSQL database.
    """

    settings = get_settings()

    database_url = settings.DATABASE_URL

    # --------------------------------------
    # VALIDATE DATABASE CONFIGURATION
    # --------------------------------------

    if not database_url:

        raise RuntimeError(
            "DATABASE_URL is not configured."
        )

    if not database_url.startswith(
        "postgresql+psycopg://"
    ):

        raise RuntimeError(
            "DATABASE_URL must use "
            "the PostgreSQL psycopg driver."
        )

    # --------------------------------------
    # CREATE SQLALCHEMY ENGINE
    # --------------------------------------

    engine = create_engine(
        database_url,

        # Verify connections before reuse.
        pool_pre_ping=True,

        # Base connection pool size.
        pool_size=5,

        # Additional temporary connections.
        max_overflow=10,

        # Maximum time to wait for a connection.
        pool_timeout=30,

        # Recycle connections after 30 minutes.
        pool_recycle=1800,

        # Avoid logging SQL statements
        # and potentially sensitive values.
        echo=False
    )

    return engine


# ==========================================
# DATABASE SESSION FACTORY
# ==========================================

@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker:

    """
    Create a reusable SQLAlchemy
    Session factory.

    Sessions are created when needed
    rather than shared globally.
    """

    engine = get_engine()

    SessionFactory = sessionmaker(
        bind=engine,

        # Do not flush automatically.
        autoflush=False,

        # Keep loaded attributes available
        # after a successful commit.
        expire_on_commit=False
    )

    return SessionFactory


# ==========================================
# DATABASE SESSION DEPENDENCY
# ==========================================

def get_db_session() -> Generator[
    Session,
    None,
    None
]:

    """
    Provide a database session
    for one API request.

    The session is closed after use.

    If an exception occurs,
    pending changes are rolled back.

    Important:
    Successful writes must be committed
    explicitly by the transaction owner.
    """

    SessionFactory = get_session_factory()

    session = SessionFactory()

    try:

        # ----------------------------------
        # PROVIDE SESSION
        # ----------------------------------

        yield session

    except Exception:

        # ----------------------------------
        # ROLLBACK FAILED TRANSACTION
        # ----------------------------------

        session.rollback()

        raise

    finally:

        # ----------------------------------
        # CLOSE SESSION
        # ----------------------------------

        session.close()


# ==========================================
# REUSABLE DATABASE DEPENDENCY
# ==========================================

DatabaseSessionDep = Annotated[
    Session,
    Depends(get_db_session)
]


# ==========================================
# DATABASE CONNECTION HEALTH CHECK
# ==========================================

def is_database_available() -> bool:

    """
    Check whether PostgreSQL
    can be reached successfully.

    Returns True if the connection works.

    Returns False if the database
    is unavailable or not configured.
    """

    try:

        engine = get_engine()

        with engine.connect() as connection:

            connection.execute(
                text("SELECT 1")
            )

        return True

    except (
        SQLAlchemyError,
        RuntimeError
    ):

        return False


# ==========================================
# DATABASE CONNECTION CLEANUP
# ==========================================

def dispose_database_engine() -> None:

    """
    Dispose the SQLAlchemy connection pool.

    Intended to be called during
    application shutdown.

    Also clears cached database objects.
    """

    # --------------------------------------
    # DISPOSE EXISTING ENGINE
    # --------------------------------------

    if get_engine.cache_info().currsize > 0:

        engine = get_engine()

        engine.dispose()

    # --------------------------------------
    # CLEAR SESSION FACTORY CACHE
    # --------------------------------------

    get_session_factory.cache_clear()

    # --------------------------------------
    # CLEAR ENGINE CACHE
    # --------------------------------------

    get_engine.cache_clear()