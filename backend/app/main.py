# ==========================================
# DOCFLOW AI - MAIN BACKEND APPLICATION
# ==========================================

import logging

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings

from app.core.exceptions import (
    register_exception_handlers
)

from app.db.session import (
    dispose_database_engine
)

from app.api import (
    auth,
    users,
    documents
)


# ==========================================
# LOAD APPLICATION SETTINGS
# ==========================================

settings = get_settings()


# ==========================================
# LOGGING CONFIGURATION
# ==========================================

logging.basicConfig(
    level=getattr(
        logging,
        settings.LOG_LEVEL,
        logging.INFO
    ),
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(name)s | "
        "%(message)s"
    )
)

logger = logging.getLogger("docflow")


# ==========================================
# APPLICATION LIFESPAN
# ==========================================

@asynccontextmanager
async def lifespan(
    app: FastAPI
) -> AsyncIterator[None]:

    """
    Manage application startup and shutdown.

    PostgreSQL connections are initialized
    when database operations are requested.
    """

    logger.info(
        "Starting %s version %s",
        settings.APP_NAME,
        settings.APP_VERSION
    )

    logger.info(
        "Application environment: %s",
        settings.APP_ENV
    )

    logger.info(
        "AI processing mode: %s",
        settings.AI_PROCESSING_MODE
    )

    try:

        yield

    finally:

        logger.info(
            "Shutting down DocFlow AI Backend"
        )

        dispose_database_engine()

        logger.info(
            "Database resources released"
        )


# ==========================================
# CREATE FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title=settings.APP_NAME,

    description=(
        "DocFlow AI is an intelligent document "
        "processing platform for invoices "
        "and purchase orders. "
        "It provides authentication, "
        "document management, AI extraction, "
        "validation, matching, review, "
        "approval, and export APIs."
    ),

    version=settings.APP_VERSION,

    debug=(
        settings.DEBUG
        and not settings.is_production
    ),

    docs_url="/docs",

    redoc_url="/redoc",

    openapi_url="/openapi.json",

    lifespan=lifespan
)


# ==========================================
# STORE APPLICATION SETTINGS
# ==========================================

app.state.settings = settings


# ==========================================
# CORS CONFIGURATION
# ==========================================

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
        "OPTIONS"
    ],

    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept"
    ]
)


# ==========================================
# REGISTER GLOBAL EXCEPTION HANDLERS
# ==========================================

register_exception_handlers(
    app
)


# ==========================================
# REGISTER APPLICATION ROUTERS
# ==========================================

app.include_router(
    auth.router
)

app.include_router(
    users.router
)

app.include_router(
    documents.router
)


# ==========================================
# ROOT ENDPOINT
# ==========================================

@app.get(
    "/",
    tags=["General"],
    summary="API Information"
)
def root():

    return {
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "message": "Welcome to DocFlow AI Backend API",
        "status": "running",
        "documentation": "/docs",
        "health_check": "/health"
    }


# ==========================================
# HEALTH CHECK ENDPOINT
# ==========================================

@app.get(
    "/health",
    tags=["System"],
    summary="Backend Health Check"
)
def health_check():

    """
    Reports application liveness.

    Does not guarantee that PostgreSQL
    or the AI service is available.
    """

    return {
        "status": "ok"
    }