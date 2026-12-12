"""Transaction-local PostgreSQL tenant scoping."""

from contextlib import contextmanager, nullcontext
from uuid import UUID

from sqlalchemy import text


ISOLATION_LEVELS = frozenset({"READ COMMITTED", "REPEATABLE READ", "SERIALIZABLE"})


@contextmanager
def tenant_session(factory, company_id, isolation=None):
    """Open a tenant-scoped transaction.

    ``isolation`` must be applied here: PostgreSQL accepts
    SET TRANSACTION ISOLATION LEVEL only before the first query, and the
    role/tenant statements below are queries.
    """
    company = UUID(str(company_id))

    if isolation is not None and isolation not in ISOLATION_LEVELS:
        raise ValueError("Unsupported isolation level")

    with factory.begin() as session:
        if isolation is not None:
            session.execute(
                text(f"SET TRANSACTION ISOLATION LEVEL {isolation}")
            )

        session.execute(
            text("SET LOCAL ROLE docflow_app")
        )

        session.execute(
            text(
                "SELECT set_config("
                "'app.company_id', :company, true)"
            ),
            {"company": str(company)},
        )

        yield session


class BoundTenantSessionFactory:
    """Reuse an existing transaction without closing or committing it."""

    def __init__(self, session):
        self.session = session

    def __call__(self):
        return nullcontext(self.session)

    def begin(self):
        return nullcontext(self.session)


def tenant_repository_call(
    repository,
    company_id,
    method,
    *args,
    **kwargs,
):
    with tenant_session(
        repository.sessions(),
        company_id,
    ) as session:

        scoped = type(repository)(
            BoundTenantSessionFactory(session)
        )

        return getattr(scoped, method)(
            company_id,
            *args,
            **kwargs,
        )


def audit_success(
    session,
    user,
    request,
    action,
    entity,
    entity_id=None,
    details=None,
):
    """Record allowlisted metadata in the caller's transaction."""

    import json
    from ipaddress import ip_address

    from app.services.audit_service import safe_details

    if session is None:
        return

    try:
        ip = str(ip_address(request.client.host))

    except (ValueError, AttributeError):
        ip = None

    session.execute(
        text("""
            INSERT INTO audit_logs(
                company_id,
                actor_user_id,
                actor_role,
                action,
                entity_type,
                entity_id,
                outcome,
                ip_address,
                user_agent,
                request_id,
                details
            )
            VALUES(
                :company,
                :actor,
                :role,
                :action,
                :entity,
                :entity_id,
                'SUCCESS',
                CAST(:ip AS inet),
                :agent,
                :request_id,
                CAST(:details AS jsonb)
            )
        """),
        {
            "company": user.company_id,
            "actor": user.id,
            "role": user.role.value,
            "action": action,
            "entity": entity,
            "entity_id": entity_id,
            "ip": ip,
            "agent": request.headers.get(
                "user-agent", ""
            )[:256],
            "request_id": getattr(
                request.state,
                "request_id",
                None,
            ),
            "details": json.dumps(
                safe_details(details),
                allow_nan=False,
            ),
        },
    )