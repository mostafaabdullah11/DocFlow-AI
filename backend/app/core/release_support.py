
"""Backend release support services."""

import json
import logging

from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from ipaddress import ip_address
from threading import RLock
from time import monotonic

from sqlalchemy import text

from app.db.session import get_engine
from app.services.audit_service import safe_details


logger = logging.getLogger("docflow.release")

request_metadata = ContextVar(
    "docflow_request_metadata",
    default=None,
)


# ==========================================
# REQUEST CONTEXT
# ==========================================

@contextmanager
def bind_request(request):

    try:
        ip = str(ip_address(request.client.host))

    except (ValueError, AttributeError):
        ip = None

    token = request_metadata.set({
        "request_id": getattr(
            request.state,
            "request_id",
            None,
        ),
        "ip": ip,
        "agent": request.headers.get(
            "user-agent",
            "",
        )[:256],
    })

    try:
        yield

    finally:
        request_metadata.reset(token)


# ==========================================
# AUDIT LOGGING
# ==========================================

def record_audit(
    session,
    company,
    actor,
    action,
    entity,
    entity_id=None,
    details=None,
    actor_role=None,
    outcome="SUCCESS",
):

    if outcome not in {
        "SUCCESS",
        "FAILURE",
        "DENIED",
    }:
        raise ValueError("Invalid audit outcome.")

    if actor_role is None:

        actor_role = session.execute(
            text("""
                SELECT role
                FROM users
                WHERE company_id=:company
                  AND id=:actor
            """),
            {
                "company": company,
                "actor": actor,
            },
        ).scalar_one_or_none()

    if actor_role is None:
        raise RuntimeError("Audit actor not found.")

    role = getattr(
        actor_role,
        "value",
        actor_role,
    )

    metadata = request_metadata.get() or {}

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
                request_id,
                ip_address,
                user_agent,
                details
            )
            VALUES(
                :company,
                :actor,
                :role,
                :action,
                :entity,
                :entity_id,
                :outcome,
                :request_id,
                CAST(:ip AS inet),
                :agent,
                CAST(:details AS jsonb)
            )
        """),
        {
            "company": company,
            "actor": actor,
            "role": role,
            "action": action,
            "entity": entity,
            "entity_id": entity_id,
            "outcome": outcome,
            "request_id": metadata.get("request_id"),
            "ip": metadata.get("ip"),
            "agent": metadata.get("agent"),
            "details": json.dumps(
                safe_details(details),
                default=str,
                allow_nan=False,
            ),
        },
    )


# ==========================================
# SECURITY NOTIFICATIONS
# ==========================================

SECURITY_MESSAGES = {

    "mfa_reset": (
        "Authenticator reset",
        "Your authenticator was replaced and previous sessions revoked.",
    ),

    "recovery_regenerated": (
        "Recovery codes replaced",
        "Your previous recovery codes and trusted devices were revoked.",
    ),

    "recovery_used": (
        "Recovery code used",
        "A recovery code was used to sign in. Previous sessions were revoked.",
    ),

    "password_changed": (
        "Password changed",
        "Your account password was changed.",
    ),

    "password_reset": (
        "Password reset",
        "An administrator reset your password.",
    ),

    "new_session": (
        "New sign-in",
        "A session was created using an unfamiliar client.",
    ),

    "mfa_enabled": (
        "Two-factor authentication enabled",
        "Your account security settings were updated.",
    ),

    "mfa_disabled": (
        "Two-factor authentication disabled",
        "Your account security settings were updated.",
    ),

    "account_locked": (
        "Account temporarily locked",
        "Your account was locked after failed sign-in attempts.",
    ),

    "refresh_reuse": (
        "Session security alert",
        "A session was revoked after refresh-token reuse.",
    ),

    "role_changed": (
        "Account permissions changed",
        "Your role or approval limit was updated.",
    ),

    "account_reactivated": (
        "Account reactivated",
        "Your account is now active.",
    ),
}


def notify_user(
    session,
    company,
    user,
    event_code,
    event,
):

    if event_code not in {"N9", "N10"}:
        raise ValueError("Invalid notification code.")

    title, body = SECURITY_MESSAGES[event]

    session.execute(
        text("""
            INSERT INTO notifications(
                company_id,
                user_id,
                event_code,
                title,
                body,
                entity_type,
                entity_id
            )
            SELECT
                :company,
                :user,
                :code,
                :title,
                :body,
                'user',
                :user
            FROM users u
            WHERE u.company_id=:company
              AND u.id=:user
              AND u.is_active
              AND (
                  :code='N9'
                  OR COALESCE(
                      (
                          SELECT in_app_enabled
                          FROM user_notification_preferences
                          WHERE company_id=:company
                            AND user_id=:user
                            AND event_code=:code
                      ),
                      TRUE
                  )
              )
        """),
        {
            "company": company,
            "user": user,
            "code": event_code,
            "title": title,
            "body": body,
        },
    )


# ==========================================
# ACCOUNT MANAGEMENT AUDIT
# ==========================================

def record_user_update(
    session,
    company,
    actor,
    target,
    before,
    updates,
    revoke_reason=None,
):

    if actor is None:
        return

    events = []

    if "password_hash" in updates:

        if actor == target:
            events.append((
                "auth.password_changed",
                "N9",
                "password_changed",
            ))

        else:
            events.append((
                "user.password_reset",
                "N9",
                "password_reset",
            ))

    old_role = before.get("role")
    old_role = getattr(old_role, "value", old_role)

    role = updates.get("role", old_role)
    role = getattr(role, "value", role)

    approval_limit = updates.get(
        "approval_limit",
        before.get("approval_limit"),
    )

    if (
        role != old_role
        or approval_limit != before.get("approval_limit")
    ):

        events.append((
            "user.role_changed",
            "N10",
            "role_changed",
        ))

    if (
        "is_active" in updates
        and updates["is_active"] != before.get("is_active")
    ):

        if updates["is_active"]:

            events.append((
                "user.reactivated",
                "N10",
                "account_reactivated",
            ))

        else:

            events.append((
                "user.deactivated",
                None,
                None,
            ))

    if revoke_reason:

        events.append((
            "session.revoke",
            None,
            None,
        ))

    if not events:

        events.append((
            "user.update",
            None,
            None,
        ))

    safe_fields = sorted(
        set(updates) & {
            "full_name",
            "phone",
            "theme_preference",
            "role",
            "approval_limit",
            "is_active",
            "must_change_password",
        }
    )

    for action, code, event in events:

        record_audit(
            session=session,
            company=company,
            actor=actor,
            action=action,
            entity="user",
            entity_id=target,
            details={
                "changed_fields": safe_fields,
            },
        )

        if code is not None:

            notify_user(
                session,
                company,
                target,
                code,
                event,
            )


# ==========================================
# ANALYTICS CACHE
# ==========================================

class AnalyticsCache:

    def __init__(
        self,
        ttl_seconds=45,
        max_entries=256,
    ):

        if not 0 < ttl_seconds <= 60:
            raise ValueError("Invalid cache TTL.")

        if max_entries <= 0:
            raise ValueError("Invalid cache capacity.")

        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries

        self.entries = {}
        self.lock = RLock()

    def get(self, company):

        key = str(company)

        with self.lock:

            entry = self.entries.get(key)

            if entry is None:
                return None

            expires_at, value = entry

            if expires_at <= monotonic():

                self.entries.pop(key, None)
                return None

            return deepcopy(value)

    def put(self, company, value):

        key = str(company)

        with self.lock:

            timestamp = monotonic()

            expired = [
                item
                for item, entry in self.entries.items()
                if entry[0] <= timestamp
            ]

            for item in expired:
                self.entries.pop(item, None)

            if (
                key not in self.entries
                and len(self.entries) >= self.max_entries
            ):

                oldest = min(
                    self.entries,
                    key=lambda item: self.entries[item][0],
                )

                self.entries.pop(oldest)

            self.entries[key] = (
                timestamp + self.ttl_seconds,
                deepcopy(value),
            )

    def invalidate(self, company):

        with self.lock:
            self.entries.pop(str(company), None)


overview_cache = AnalyticsCache(
    ttl_seconds=45,
    max_entries=256,
)


# ==========================================
# WORKER COMPANY DISCOVERY
# ==========================================

def list_worker_companies(explicit=None):

    if explicit:
        return list(dict.fromkeys(explicit))

    with get_engine().begin() as connection:

        connection.execute(
            text("SET LOCAL ROLE docflow_worker")
        )

        companies = connection.execute(
            text("""
                SELECT company_id
                FROM public.docflow_worker_companies()
                ORDER BY company_id
            """)
        ).scalars().all()

    return list(companies)


def worker_companies_for_cycle(explicit=None):

    try:
        return list_worker_companies(explicit)

    except Exception as exc:

        logger.warning(
            "Worker discovery failed: %s",
            type(exc).__name__,
        )

        return []


# ==========================================
# API REFERENCE GENERATOR
# ==========================================

def write_api_reference(schema, target):

    lines = [
        "# DocFlow AI - Live API Reference",
        "",
        "Generated from the FastAPI OpenAPI contract.",
        "",
        "Authorization is enforced by backend services.",
        "",
    ]

    methods = {
        "get",
        "post",
        "put",
        "patch",
        "delete",
    }

    for path, operations in sorted(
        schema.get("paths", {}).items()
    ):

        for method, operation in operations.items():

            if method not in methods:
                continue

            lines.extend([
                f"## {method.upper()} {path}",
                "",
                operation.get("summary", ""),
                "",
            ])

            if operation.get("description"):

                lines.extend([
                    operation["description"],
                    "",
                ])

            for parameter in operation.get(
                "parameters",
                [],
            ):

                name = parameter.get("name", "")
                location = parameter.get("in", "")
                required = parameter.get("required", False)

                lines.append(
                    f"- {name}: {location}; "
                    f"required={required}"
                )

            if "requestBody" in operation:

                lines.extend([
                    "",
                    "### Request",
                    "",
                    json.dumps(
                        operation["requestBody"],
                        indent=2,
                        ensure_ascii=False,
                    ),
                    "",
                ])

            lines.append("### Responses")

            for status, response in sorted(
                operation.get("responses", {}).items()
            ):

                lines.extend([
                    "",
                    f"Status: {status}",
                    "",
                    json.dumps(
                        response,
                        indent=2,
                        ensure_ascii=False,
                    ),
                ])

            lines.append("")

    target.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    target.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )
