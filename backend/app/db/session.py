from functools import lru_cache
from typing import Annotated, Generator

from fastapi import Depends

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:

    database_url = get_settings().DATABASE_URL

    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured."
        )

    if not database_url.startswith(
        "postgresql+psycopg://"
    ):
        raise RuntimeError(
            "DATABASE_URL must use postgresql+psycopg."
        )

    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_timeout=5,
        pool_recycle=1800,
        connect_args={
            "connect_timeout": 5,
        },
        echo=False,
        hide_parameters=True,
    )


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker:

    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        expire_on_commit=False,
    )


def get_db_session() -> Generator[Session, None, None]:

    session = get_session_factory()()

    try:

        yield session

    except Exception:

        session.rollback()

        raise

    finally:

        session.close()


DatabaseSessionDep = Annotated[
    Session,
    Depends(get_db_session),
]


def is_database_available() -> bool:

    try:

        with get_engine().connect() as connection:

            connection.execute(
                text("SELECT 1")
            )

        return True

    except (SQLAlchemyError, RuntimeError):

        return False


def is_database_schema_ready() -> bool:

    try:

        with get_engine().connect() as connection:

            statements = [
                """
                SELECT id, created_at
                FROM companies LIMIT 0
                """,
                """
                SELECT id, company_id, created_at
                FROM users LIMIT 0
                """,
                """
                SELECT id, file_data, page_count,
                       extraction_outcome, created_at, updated_at
                FROM documents LIMIT 0
                """,
                """
                SELECT id, document_id, field_confidence
                FROM invoices LIMIT 0
                """,
                """
                SELECT id, invoice_id, line_total
                FROM invoice_items LIMIT 0
                """,
                """
                SELECT id, document_id, field_confidence
                FROM purchase_orders LIMIT 0
                """,
                """
                SELECT id, purchase_order_id, line_total
                FROM po_items LIMIT 0
                """,
                """
                SELECT id, invoice_id, purchase_order_id
                FROM po_matches LIMIT 0
                """,
                """
                SELECT id, workspace_managed
                FROM validation_issues LIMIT 0
                """,
                """
                SELECT id, resolution_note, workspace_managed
                FROM duplicate_flags LIMIT 0
                """,
                """
                SELECT company_id, total_uploaded_documents
                FROM v_dashboard_counts LIMIT 0
                """,
            ]

            for statement in statements:

                connection.execute(
                    text(statement)
                )

        return True

    except (SQLAlchemyError, RuntimeError):

        return False


def dispose_database_engine() -> None:

    if get_engine.cache_info().currsize > 0:

        get_engine().dispose()

    get_session_factory.cache_clear()

    get_engine.cache_clear()