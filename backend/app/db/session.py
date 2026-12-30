
from functools import lru_cache
from typing import Annotated, Generator

from fastapi import Depends

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


REQUIRED_MIGRATIONS = frozenset({
    "001", "002", "010", "020", "021",
    "030", "031", "040", "041", "042",
    "050", "060", "070", "080", "090",
    "091", "092", "100", "101", "102",
    "103", "104", "105", "106", "107",
    "110", "120", "121", "122", "123",
    "124", "125", "126", "127", "128",
    "129", "130", "131", "132", "133",
    "134", "135", "136", "137", "138",
    "139", "140", "148", "149", "150", "151",
})


REQUIRED_RELEASE_TABLES = (
    "external_connections",
    "sync_cursors",
    "email_threads",
    "email_messages",
    "email_attachments",
    "source_links",
    "projects",
    "counterparties",
    "po_versions",
    "po_version_lines",
    "external_invoice_records",
    "external_invoice_status_events",
    "matching_candidates",
    "matching_decisions",
    "credit_notes",
    "credit_note_lines",
    "invoice_po_line_allocations",
    "reconciliation_events",
    "fulfilment_events",
    "payment_events",
    "po_status_events",
    "document_requirements",
    "due_date_rules",
    "exception_cases",
    "business_notification_events",
)


@lru_cache(maxsize=1)
def get_engine() -> Engine:

    settings = get_settings()

    database_url = settings.DATABASE_URL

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
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT,
        pool_recycle=settings.DB_POOL_RECYCLE,
        connect_args={
            "connect_timeout": settings.DB_CONNECT_TIMEOUT,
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

    statements = (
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
        """
        SELECT id, company_id, user_id
        FROM user_sessions LIMIT 0
        """,
        """
        SELECT id, company_id, document_id
        FROM processing_jobs LIMIT 0
        """,
        """
        SELECT id, company_id, action
        FROM audit_logs LIMIT 0
        """,
        """
        SELECT company_id
        FROM company_settings LIMIT 0
        """,
        """
        SELECT company_id, document_id
        FROM extraction_evidence LIMIT 0
        """,
        """
        SELECT company_id, user_id, event_code
        FROM notifications LIMIT 0
        """,
        """
        SELECT company_id
        FROM user_recovery_codes LIMIT 0
        """,
        """
        SELECT company_id
        FROM auth_mfa_challenges LIMIT 0
        """,
    )

    try:

        with get_engine().connect() as connection:

            applied = frozenset(
                connection.execute(
                    text(
                        "SELECT version FROM schema_migrations"
                    )
                ).scalars()
            )

            # Verify the existing database migrations.

            if not REQUIRED_MIGRATIONS.issubset(applied):

                return False

            # Verify email authentication, registration,
            # legal consent, avatars and email changes.

            if getattr(
                get_settings(),
                "AUTH_EMAIL_VERIFICATION_REQUIRED",
                False,
            ):

                if not {
                    "142",
                    "143",
                    "145",
                    "146",
                }.issubset(applied):

                    return False

                connection.execute(
                    text(
                        "SELECT email_verified_at, "
                        "email_verified_address "
                        "FROM users LIMIT 0"
                    )
                )

                connection.execute(
                    text(
                        "SELECT id "
                        "FROM auth_email_challenges LIMIT 0"
                    )
                )

                for query in (
                    "SELECT registration_pending "
                    "FROM companies LIMIT 0",

                    "SELECT registration_pending "
                    "FROM users LIMIT 0",

                    "SELECT kind, version "
                    "FROM legal_documents LIMIT 0",

                    "SELECT user_id, kind, version "
                    "FROM user_consents LIMIT 0",

                    "SELECT company_id, user_id, image_data, updated_at "
                    "FROM user_avatars LIMIT 0",

                    "SELECT id, company_id, user_id, new_email, binding_hash, "
                    "code_hash, created_at, expires_at, attempts, consumed_at "
                    "FROM auth_email_change_challenges LIMIT 0",
                ):

                    connection.execute(
                        text(query)
                    )

            # Trusted devices remain an optional feature.

            if getattr(
                get_settings(),
                "AUTH_TRUSTED_DEVICES_ENABLED",
                False,
            ):

                if "144" not in applied:

                    return False

                connection.execute(
                    text(
                        "SELECT id "
                        "FROM auth_trusted_devices LIMIT 0"
                    )
                )

            # Internal table names only.
            # No user-controlled SQL is accepted.

            for table in REQUIRED_RELEASE_TABLES:

                connection.execute(
                    text(
                        f"SELECT 1 FROM {table} LIMIT 0"
                    )
                )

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
