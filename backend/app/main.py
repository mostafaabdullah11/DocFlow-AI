import logging
from contextlib import asynccontextmanager
from hmac import compare_digest

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.routing import APIRoute

from sqlalchemy.exc import (
    IntegrityError,
    OperationalError,
    ProgrammingError,
    SQLAlchemyError,
    TimeoutError,
)

from app.api import (
    accounts,
    auth,
    business_completion,
    business_extensions,
    financial_operations,
    order_intelligence,
    users,
    workspace,
)

from app.core.config import get_settings
from app.core.observability import ObservabilityMiddleware, configure_logging, metrics

from app.core.exceptions import (
    create_error_response,
    register_exception_handlers,
)

from app.db.session import (
    dispose_database_engine,
    is_database_available,
    is_database_schema_ready,
)


# ==========================================
# APPLICATION SETTINGS
# ==========================================

settings = get_settings()


# ==========================================
# LOGGING CONFIGURATION
# ==========================================

configure_logging(settings.LOG_LEVEL)

logger = logging.getLogger("docflow")


# ==========================================
# APPLICATION LIFESPAN
# ==========================================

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


# ==========================================
# FASTAPI APPLICATION
# ==========================================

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


# ==========================================
# CORS MIDDLEWARE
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
        "OPTIONS",
    ],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "X-CSRF-Token",
    ],
    expose_headers=[
        "Content-Disposition",
    ],
)


# ==========================================
# GLOBAL EXCEPTION HANDLERS
# ==========================================

app.add_middleware(ObservabilityMiddleware, max_body_bytes=min(settings.MAX_UPLOAD_SIZE, 10 * 1024 * 1024) + 1024 * 1024)

register_exception_handlers(app)


# ==========================================
# DATABASE EXCEPTION HANDLER
# ==========================================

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


# ==========================================
# REGISTER API ROUTERS
# ==========================================

app.include_router(auth.router)

app.include_router(accounts.router)

app.include_router(users.router)

local_business = (
    (settings.is_development or settings.is_testing)
    and settings.AUTH_STORAGE == "memory"
)


def local_workspace_router() -> APIRouter:
    """Register direct workspace, workflow and email endpoints exactly once.

    FastAPI versions may represent included routers as nested entries
    instead of flattening them into APIRoute objects. The existing
    workspace includes workflow_router and email_router without extra prefixes or dependencies.
    Enumerate all three known routers explicitly, never inspect private wrappers.
    """
    registered = {
        (route.path, frozenset(route.methods or ()))
        for route in business_extensions.router.routes
        if isinstance(route, APIRoute)
    }

    result = APIRouter()

    for source in (
        workspace.router,
        workspace.workflow_router,
        workspace.email_router,
    ):
        for route in source.routes:

            if not isinstance(route, APIRoute):
                continue

            key = (
                route.path,
                frozenset(route.methods or ()),
            )

            if key not in registered:
                result.routes.append(route)
                registered.add(key)

    return result


if local_business:

    app.include_router(
        business_extensions.router
    )

    app.include_router(
        local_workspace_router()
    )

    app.include_router(
        financial_operations.router
    )

    app.include_router(
        order_intelligence.router
    )

    app.include_router(
        business_completion.router
    )

else:

    app.include_router(
        workspace.router
    )


# ==========================================
# ROOT ENDPOINT
# ==========================================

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


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get(
    "/health",
    tags=["System"],
)
def health_check():
    return {
        "status": "ok"
    }


# ==========================================
# READINESS CHECK
# ==========================================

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


@app.get("/internal/metrics", include_in_schema=False)
def internal_metrics(request: Request):
    token = settings.INTERNAL_METRICS_TOKEN
    if token is None or not token.get_secret_value().strip():
        raise HTTPException(404, "Not found.")
    provided = request.headers.get("Authorization", "")
    expected = "Bearer " + token.get_secret_value()
    if not compare_digest(provided.encode(), expected.encode()):
        raise HTTPException(403, "Forbidden.")
    return {"scope": "api_process", "metrics": metrics.snapshot()}


# ==========================================
# STANDARD OPENAPI ERROR CONTRACT
# ==========================================

def custom_openapi():

    """
    Generate the OpenAPI contract using
    the standard DocFlow AI error schema.

    Preserve endpoint-specific responses
    while replacing FastAPI's default
    validation error documentation.
    """

    if app.openapi_schema is not None:
        return app.openapi_schema

    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
        openapi_version=app.openapi_version,
    )

    error_schema = {
        "$ref": "#/components/schemas/APIError"
    }

    # Apply the shared error documentation
    # to every registered API operation.

    for path_item in schema["paths"].values():

        for method in (
            "get",
            "post",
            "put",
            "patch",
            "delete",
            "options",
            "head",
            "trace",
        ):

            operation = path_item.get(method)

            if operation is None:
                continue

            responses = operation.setdefault(
                "responses",
                {},
            )

            # Replace the default FastAPI
            # 422 error schema with APIError.

            if "422" in responses:

                responses["422"]["content"] = {
                    "application/json": {
                        "schema": error_schema
                    }
                }

            # Add the standard error response
            # without overwriting existing
            # endpoint-specific status codes.

            responses.setdefault(
                "default",
                {
                    "description": (
                        "Standard API error response."
                    ),
                    "content": {
                        "application/json": {
                            "schema": error_schema
                        }
                    },
                },
            )

    # Cache the generated specification.

    app.openapi_schema = schema

    return schema


# ==========================================
# REGISTER CUSTOM OPENAPI GENERATOR
# ==========================================

app.openapi = custom_openapi
