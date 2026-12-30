
"""DocFlow AI backend application."""

import logging

from contextlib import asynccontextmanager
from hmac import compare_digest
from ipaddress import ip_address
from time import perf_counter
from uuid import uuid4

from fastapi import (
    APIRouter,
    FastAPI,
    HTTPException,
    Request,
    Response,
)

from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.routing import APIRoute

from sqlalchemy import text

from sqlalchemy.exc import (
    IntegrityError,
    OperationalError,
    ProgrammingError,
    SQLAlchemyError,
    TimeoutError,
)

from starlette.concurrency import run_in_threadpool

from app.api import (
    accounts,
    admin_security,
    auth,
    business_completion,
    business_extensions,
    email_connections,
    extended_sources,
    financial_operations,
    final_business,
    live_approval,
    live_audit,
    live_business,
    live_completion,
    live_features,
    live_intelligence,
    live_ledger,
    live_ledger_actions,
    order_intelligence,
    platform_admin,
    release_connections,
    release_copilot,
    release_insights,
    release_workflow,
    users,
    workflow,
    workspace,
)

from app.core.config import get_settings
from app.core.final_contract import install_error_contract
from app.core.release_support import bind_request

from app.core.exceptions import (
    create_error_response,
    register_exception_handlers,
)

from app.core.observability import (
    ObservabilityMiddleware,
    configure_logging,
    metrics,
)

from app.core.security import (
    decode_access_token,
    decode_platform_access_token,
    is_platform_jwt,
)

from app.db.session import (
    dispose_database_engine,
    get_session_factory,
    is_database_available,
    is_database_schema_ready,
)

from app.integrations.connector_runtime import (
    build_eta_connector,
)

from app.integrations.imap_runtime import (
    configured_mail_provider,
)

from app.repositories.processing_jobs_repository import (
    tenant,
)

from app.repositories.release_workflow_repository import (
    ReleaseWorkflow,
)

from app.schemas.auth import APIError


settings = get_settings()

configure_logging(settings.LOG_LEVEL)

logger = logging.getLogger("docflow")


@asynccontextmanager
async def lifespan(app: FastAPI):

    if (
        settings.is_production
        and settings.AUTH_STORAGE != "postgres"
    ):

        raise RuntimeError(
            "Production requires PostgreSQL."
        )

    logger.info("DocFlow AI backend started.")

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
        "Intelligent document processing, "
        "purchase order tracking, financial reconciliation "
        "and read-only business integrations."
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
    GZipMiddleware,
    minimum_size=1024,
)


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
        "Retry-After",
        "X-Request-ID",
    ],
)


app.add_middleware(
    ObservabilityMiddleware,
    max_body_bytes=(
        min(
            settings.MAX_UPLOAD_SIZE,
            10 * 1024 * 1024,
        )
        + 1024 * 1024
    ),
)


def audit_denied(
    token,
    request_id,
    route_name,
    client_ip=None,
    user_agent=None,
):

    if settings.AUTH_STORAGE != "postgres":
        return

    if is_platform_jwt(token):
        try:
            pclaims = decode_platform_access_token(
                token,
                validate_db_session=False,
            )
            from app.services.platform_auth import (
                platform_transaction,
                record_platform_audit,
            )

            with platform_transaction() as session:
                row = session.execute(
                    text("SELECT email FROM platform_users WHERE id = :id"),
                    {"id": pclaims.user_id},
                ).mappings().one_or_none()
                record_platform_audit(
                    session,
                    actor_id=pclaims.user_id,
                    actor_email=row["email"] if row else None,
                    actor_role=pclaims.role,
                    action="platform.access.denied",
                    category="SECURITY",
                    target_type="api",
                    target_id=route_name,
                    outcome="DENIED",
                    details={
                        "route": route_name,
                        "request_id": request_id,
                    },
                )
        except Exception:
            logger.warning("Unattributed platform access denial.")
        return

    try:

        claims = decode_access_token(token)

    except Exception:

        logger.warning(
            "Unattributed access denial."
        )

        return

    try:

        client_ip = str(
            ip_address(client_ip)
        )

    except (ValueError, TypeError):

        client_ip = None

    with get_session_factory().begin() as session:

        session.execute(
            text("SET LOCAL ROLE docflow_app")
        )

        tenant(
            session,
            claims.company_id,
        )

        session.execute(
            text("""
                INSERT INTO audit_logs(
                    company_id,
                    actor_user_id,
                    actor_role,
                    action,
                    entity_type,
                    outcome,
                    request_id,
                    ip_address,
                    user_agent,
                    details
                )

                SELECT
                    u.company_id,
                    u.id,
                    u.role,
                    'access.denied',
                    'api',
                    'DENIED',
                    :request_id,
                    CAST(:ip AS inet),
                    :agent,

                    jsonb_build_object(
                        'route',
                        CAST(:route AS text)
                    )

                FROM users u

                WHERE u.company_id=:company
                  AND u.id=:actor
            """),
            {
                "company": claims.company_id,
                "actor": claims.user_id,
                "request_id": request_id,
                "route": route_name,
                "ip": client_ip,
                "agent": (user_agent or "")[:256],
            },
        )


@app.middleware("http")
async def request_context(
    request: Request,
    call_next,
):

    request.state.request_id = str(uuid4())

    started = perf_counter()

    with bind_request(request):

        response = await call_next(request)

    response.headers["X-Request-ID"] = (
        request.state.request_id
    )

    route = request.scope.get("route")

    route_name = getattr(
        route,
        "path",
        "unresolved",
    )

    elapsed = perf_counter() - started

    metrics.observe(
        f"route.{request.method}.{route_name}",
        elapsed,
    )

    if route_name.startswith("/auth/"):

        if response.status_code in (401, 403):

            metrics.observe(
                "auth.denied",
                elapsed,
            )

            if "mfa" in route_name:

                metrics.observe(
                    "auth.mfa_denied",
                    elapsed,
                )

        elif response.status_code == 429:

            metrics.observe(
                "auth.throttled_or_locked",
                elapsed,
            )

    if response.status_code == 403:

        authorization = request.headers.get(
            "Authorization",
            "",
        )

        scheme, _, token = authorization.partition(" ")

        if scheme.lower() == "bearer" and token:

            try:

                await run_in_threadpool(
                    audit_denied,
                    token.strip(),
                    request.state.request_id,
                    route_name,
                    request.client.host if request.client else None,
                    request.headers.get("user-agent"),
                )

            except Exception:

                logger.error(
                    "Access denial audit failed."
                )

    return response


register_exception_handlers(app)
install_error_contract(app)


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(
    request: Request,
    exc: SQLAlchemyError,
):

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
            "Database schema verification is required.",
        )

    return create_error_response(
        500,
        "DATABASE_ERROR",
        "The database operation could not be completed.",
    )


registered_routes = set()


def mount_router(router):

    selected = APIRouter()

    for route in router.routes:

        if not isinstance(route, APIRoute):

            selected.routes.append(route)

            continue

        key = (
            route.path,
            frozenset(route.methods or ()),
        )

        if key in registered_routes:
            continue

        selected.routes.append(route)

        registered_routes.add(key)

    app.include_router(selected)


def get_release_workflow():
    return ReleaseWorkflow()


def get_mail_provider_factory():
    return configured_mail_provider


def get_eta_provider_factory():
    return build_eta_connector


mount_router(auth.router)

mount_router(accounts.router)

mount_router(users.router)

mount_router(platform_admin.router)


local_business = (
    (
        settings.is_development
        or settings.is_testing
    )
    and settings.AUTH_STORAGE == "memory"
)


if local_business:

    for router in (
        business_extensions.router,
        workspace.router,
        financial_operations.router,
        order_intelligence.router,
        business_completion.router,
    ):

        mount_router(router)


elif settings.AUTH_STORAGE == "postgres":

    app.dependency_overrides[
        workflow.get_workflow
    ] = get_release_workflow

    app.dependency_overrides[
        email_connections.get_provider_factory
    ] = get_mail_provider_factory

    app.dependency_overrides[
        live_completion.get_eta_connector_factory
    ] = get_eta_provider_factory

    for router in (
        final_business.router,
        release_connections.router,
        release_insights.router,
        release_workflow.router,
        admin_security.router,
        live_approval.router,
        live_ledger.router,
        live_ledger_actions.router,
        live_completion.router,
        live_intelligence.router,
        live_business.router,
        live_audit.router,
        live_features.router,
        release_copilot.router,
        extended_sources.router,
        workspace.router,
    ):

        mount_router(router)


else:

    mount_router(workspace.router)


@app.get("/", tags=["General"])
def root():

    return {
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "message": "Welcome to DocFlow AI Backend API",
        "status": "running",
        "documentation": "/docs",
        "health_check": "/health",
    }


@app.get("/health", tags=["System"])
def health_check():

    return {
        "status": "ok",
    }


@app.get("/ready", tags=["System"])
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


def authorize_metrics(request):

    token = settings.INTERNAL_METRICS_TOKEN

    if (
        token is None
        or not token.get_secret_value().strip()
    ):

        raise HTTPException(
            404,
            "Not found.",
        )

    supplied = request.headers.get(
        "Authorization",
        "",
    )

    expected = (
        "Bearer "
        + token.get_secret_value()
    )

    if not compare_digest(
        supplied.encode(),
        expected.encode(),
    ):

        raise HTTPException(
            403,
            "Forbidden.",
        )


@app.get(
    "/internal/metrics",
    include_in_schema=False,
)
def internal_metrics(request: Request):

    authorize_metrics(request)

    return {
        "scope": "api_process",
        "metrics": metrics.snapshot(),
    }


def metric_label(value):

    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
    )


@app.get(
    "/metrics",
    include_in_schema=False,
)
def prometheus_metrics(request: Request):

    authorize_metrics(request)

    snapshot = metrics.snapshot()

    lines = [
        "# HELP docflow_operations_total Recorded operations",
        "# TYPE docflow_operations_total counter",
    ]

    for operation, values in snapshot.items():

        label = metric_label(operation)

        lines.append(
            f'docflow_operations_total{{operation="{label}"}} '
            f'{values["count"]}'
        )

    lines.extend([
        "# HELP docflow_operation_seconds_total Total duration",
        "# TYPE docflow_operation_seconds_total counter",
    ])

    for operation, values in snapshot.items():

        label = metric_label(operation)

        lines.append(
            f'docflow_operation_seconds_total{{operation="{label}"}} '
            f'{values["seconds_total"]}'
        )

    lines.extend([
        "# HELP docflow_operation_seconds_max Maximum duration",
        "# TYPE docflow_operation_seconds_max gauge",
    ])

    for operation, values in snapshot.items():

        label = metric_label(operation)

        lines.append(
            f'docflow_operation_seconds_max{{operation="{label}"}} '
            f'{values["seconds_max"]}'
        )

    return Response(
        content="\n".join(lines) + "\n",
        media_type="text/plain; version=0.0.4",
    )


def custom_openapi():

    if app.openapi_schema is not None:
        return app.openapi_schema

    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
        openapi_version=app.openapi_version,
    )

    components = schema.setdefault(
        "components",
        {},
    ).setdefault(
        "schemas",
        {},
    )

    error_model = APIError.model_json_schema(
        ref_template="#/components/schemas/{model}"
    )

    definitions = error_model.pop(
        "$defs",
        {},
    )

    components.update(definitions)

    components["APIError"] = error_model

    error_schema = {
        "$ref": "#/components/schemas/APIError"
    }

    for path in schema["paths"].values():

        for method in (
            "get",
            "post",
            "put",
            "patch",
            "delete",
            "options",
            "head",
        ):

            operation = path.get(method)

            if operation is None:
                continue

            responses = operation.setdefault(
                "responses",
                {},
            )

            if "422" in responses:

                responses["422"]["content"] = {
                    "application/json": {
                        "schema": error_schema,
                    },
                }

            responses.setdefault(
                "default",
                {
                    "description": (
                        "Standard API error response."
                    ),
                    "content": {
                        "application/json": {
                            "schema": error_schema,
                        },
                    },
                },
            )

    app.openapi_schema = schema

    return schema


app.openapi = custom_openapi
