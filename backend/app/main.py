import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy.exc import (
    IntegrityError,
    OperationalError,
    ProgrammingError,
    SQLAlchemyError,
    TimeoutError,
)

from app.api import auth, users, workspace

from app.core.config import get_settings

from app.core.exceptions import (
    create_error_response,
    register_exception_handlers,
)

from app.db.session import (
    dispose_database_engine,
    is_database_available,
    is_database_schema_ready,
)


settings = get_settings()


logging.basicConfig(
    level=getattr(
        logging,
        settings.LOG_LEVEL,
        logging.INFO,
    ),
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(name)s | "
        "%(message)s"
    ),
)


logger = logging.getLogger(
    "docflow"
)


@asynccontextmanager
async def lifespan(app: FastAPI):

    logger.info(
        "Starting %s version %s",
        settings.APP_NAME,
        settings.APP_VERSION,
    )

    logger.info(
        "Application environment: %s",
        settings.APP_ENV,
    )

    logger.info(
        "Storage mode: %s",
        settings.AUTH_STORAGE,
    )

    if (
        settings.is_production
        and settings.AUTH_STORAGE != "postgres"
    ):

        raise RuntimeError(
            "Production requires PostgreSQL storage."
        )

    try:

        yield

    finally:

        dispose_database_engine()

        logger.info(
            "DocFlow AI backend stopped."
        )


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "DocFlow AI is an intelligent document "
        "processing platform for invoices "
        "and purchase orders."
    ),
    debug=(
        settings.DEBUG
        and not settings.is_production
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)


app.state.settings = settings


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=[
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "OPTIONS",
    ],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
    ],
    expose_headers=[
        "Content-Disposition",
    ],
)


register_exception_handlers(app)


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(
    request: Request,
    exc: SQLAlchemyError,
):

    # Do not expose SQL statements, passwords,
    # private documents or query parameters.

    logger.warning(
        "Database operation failed: %s",
        type(exc).__name__,
    )

    if isinstance(
        exc,
        (OperationalError, TimeoutError),
    ):

        return create_error_response(
            503,
            "DATABASE_UNAVAILABLE",
            "The database is currently unavailable.",
        )

    if isinstance(exc, IntegrityError):

        return create_error_response(
            409,
            "DATABASE_CONFLICT",
            "The operation conflicts with stored data.",
        )

    if isinstance(exc, ProgrammingError):

        return create_error_response(
            503,
            "DATABASE_SCHEMA_ERROR",
            "Database schema or query verification is required.",
        )

    return create_error_response(
        500,
        "DATABASE_ERROR",
        "The database operation could not be completed.",
    )


app.include_router(auth.router)

app.include_router(users.router)

app.include_router(workspace.router)


@app.get(
    "/",
    tags=["General"],
)
def root():

    return {
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "message": "Welcome to DocFlow AI Backend API",
        "status": "running",
        "documentation": "/docs",
        "health_check": "/health",
    }


@app.get(
    "/health",
    tags=["System"],
)
def health_check():

    return {
        "status": "ok"
    }


@app.get(
    "/ready",
    tags=["System"],
)
def readiness_check():

    if settings.AUTH_STORAGE != "postgres":

        return {
            "status": "ready",
            "storage": "memory",
            "persistent": False,
        }

    if not is_database_available():

        raise HTTPException(
            503,
            "PostgreSQL is not reachable.",
        )

    if not is_database_schema_ready():

        raise HTTPException(
            503,
            "Database migrations are incomplete.",
        )

    return {
        "status": "ready",
        "storage": "postgres",
        "persistent": True,
        "database": "connected",
        "schema": "ready",
    }