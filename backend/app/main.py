import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    auth,
    users,
    documents,
    workspace as local_workspace,
)

from app.core.config import get_settings

from app.core.exceptions import (
    register_exception_handlers,
)

from app.db.session import (
    dispose_database_engine,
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
        "Authentication storage: %s",
        settings.AUTH_STORAGE,
    )

    logger.info(
        "AI processing mode: %s",
        settings.AI_PROCESSING_MODE,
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
        "DocFlow AI is an intelligent "
        "invoice and purchase-order "
        "processing platform."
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


register_exception_handlers(
    app
)


app.include_router(
    auth.router
)

app.include_router(
    users.router
)


# Keep the existing PostgreSQL implementation.
# Select the temporary local workspace only
# when running in memory mode outside production.

if (
    settings.AUTH_STORAGE == "memory"
    and not settings.is_production
):

    app.include_router(
        local_workspace.router
    )

else:

    app.include_router(
        documents.router
    )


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