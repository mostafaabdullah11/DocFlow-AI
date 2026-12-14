
"""Bounded process-local telemetry and HTTP security headers."""

import json
import logging
from datetime import datetime, timezone
from threading import Lock
from time import perf_counter
from uuid import UUID, uuid4

from app.core.exceptions import create_error_response


class Metrics:
    def __init__(self):
        self.lock = Lock()
        self.values = {}

    def observe(self, key, seconds):
        with self.lock:
            item = self.values.setdefault(key, {
                "count": 0,
                "seconds_total": 0.0,
                "seconds_max": 0.0,
            })
            item["count"] += 1
            item["seconds_total"] += max(0.0, seconds)
            item["seconds_max"] = max(item["seconds_max"], seconds)

    def snapshot(self):
        with self.lock:
            return {
                key: dict(value)
                for key, value in self.values.items()
            }


metrics = Metrics()


class SafeJSONFormatter(logging.Formatter):
    """Allowlisted telemetry without raw request content."""

    def format(self, record):
        payload = {
            "timestamp": datetime.fromtimestamp(
                record.created, timezone.utc,
            ).isoformat(),
            "level": record.levelname,
            "component": (
                "docflow"
                if record.name.startswith("docflow")
                else "dependency"
            ),
            "event": "application_log",
        }

        event = getattr(record, "safe_event", None)

        if event in (
            "http_request",
            "worker_attempt",
            "connector_cleanup_failed",
        ):
            payload["event"] = event

            outcome = getattr(record, "safe_outcome", None)

            if outcome in (
                "1xx", "2xx", "3xx", "4xx", "5xx",
                "success", "retry", "dead",
                "lease_lost", "failed_attempt",
            ):
                payload["outcome"] = outcome

            seconds = getattr(record, "safe_seconds", None)

            if isinstance(seconds, (int, float)) and 0 <= seconds < 1e9:
                payload["seconds"] = round(seconds, 6)

        if event == "http_request":
            try:
                payload["request_id"] = str(
                    UUID(str(record.safe_request_id))
                )
            except (AttributeError, ValueError, TypeError):
                pass

        return json.dumps(payload, allow_nan=False)


def configure_logging(level):
    handler = logging.StreamHandler()
    handler.setFormatter(SafeJSONFormatter())

    root = logging.getLogger()
    root.setLevel(getattr(logging, level, logging.INFO))

    if not any(
        isinstance(h.formatter, SafeJSONFormatter)
        for h in root.handlers
    ):
        for existing in root.handlers:
            existing.setFormatter(SafeJSONFormatter())

        if not root.handlers:
            root.addHandler(handler)

    logging.getLogger("uvicorn.access").disabled = True


def record_connector_cleanup_failure():
    logging.getLogger("docflow.connectors").warning(
        "connector_cleanup_failed",
        extra={"safe_event": "connector_cleanup_failed"},
    )


def record_worker(outcome, seconds):
    if outcome not in {
        "success",
        "retry",
        "dead",
        "lease_lost",
        "failed_attempt",
    }:
        outcome = "failed_attempt"

    metrics.observe("worker." + outcome, seconds)

    logging.getLogger("docflow.telemetry").info(
        "worker_attempt",
        extra={
            "safe_event": "worker_attempt",
            "safe_outcome": outcome,
            "safe_seconds": seconds,
        },
    )


AUTH_COOKIE_NAMES = frozenset({
    b"docflow_refresh",
    b"docflow_trusted_device",
})


def normalize_auth_cookie_paths(headers):
    """Support direct /auth and reverse-proxied /api/auth routes.

    Preserve security attributes and expiration. Clear old path-scoped
    cookies to prevent duplicate credentials during migration.
    """

    result = []

    for name, value in headers:

        if name.lower() != b"set-cookie":
            result.append((name, value))
            continue

        pair, *attributes = value.split(b";")
        cookie_name = pair.partition(b"=")[0].strip()

        if cookie_name not in AUTH_COOKIE_NAMES:
            result.append((name, value))
            continue

        parsed = [part.strip() for part in attributes]

        path_indexes = [
            i
            for i, part in enumerate(parsed)
            if part.partition(b"=")[0].lower() == b"path"
        ]

        if (
            len(path_indexes) != 1
            or parsed[path_indexes[0]].partition(b"=")[2]
            not in {b"/auth", b"/api/auth", b"/"}
        ):
            result.append((name, value))
            continue

        parsed[path_indexes[0]] = b"Path=/"

        preserved = [
            part
            for part in parsed
            if part.partition(b"=")[0].lower()
            not in {b"path", b"expires", b"max-age"}
        ]

        for path in (b"/auth", b"/api/auth"):

            expired = [
                cookie_name + b"=",
                b"Path=" + path,
                b"Max-Age=0",
                b"Expires=Thu, 01 Jan 1970 00:00:00 GMT",
                *preserved,
            ]

            result.append((name, b"; ".join(expired)))

        result.append((name, b"; ".join([pair, *parsed])))

    return result


class ObservabilityMiddleware:

    def __init__(self, app, max_body_bytes):
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        state = scope.setdefault("state", {})

        try:
            request_id = str(UUID(str(state.get("request_id"))))
        except (ValueError, TypeError):
            request_id = str(uuid4())

        state["request_id"] = request_id

        started = perf_counter()
        status = 500

        async def secured_send(message):

            nonlocal status

            if message["type"] == "http.response.start":

                status = message["status"]

                headers = normalize_auth_cookie_paths(
                    message.get("headers", [])
                )

                additions = {
                    b"x-content-type-options": b"nosniff",
                    b"x-frame-options": b"DENY",
                    b"referrer-policy": b"no-referrer",
                    b"permissions-policy": (
                        b"camera=(), microphone=(), geolocation=()"
                    ),
                    b"cache-control": b"private, no-store",
                    b"x-request-id": request_id.encode("ascii"),
                }

                if scope.get("scheme") == "https":
                    additions[b"strict-transport-security"] = (
                        b"max-age=31536000"
                    )

                if scope.get("path") not in {
                    "/docs",
                    "/redoc",
                    "/docs/oauth2-redirect",
                }:
                    additions[b"content-security-policy"] = (
                        b"default-src 'none'; "
                        b"frame-ancestors 'none'; "
                        b"base-uri 'none'"
                    )

                existing = {
                    name.lower()
                    for name, _ in headers
                }

                headers.extend(
                    (name, value)
                    for name, value in additions.items()
                    if name not in existing
                )

                message = dict(message, headers=headers)

            await send(message)

        async def reject():

            response = create_error_response(
                413,
                "REQUEST_TOO_LARGE",
                "Request exceeds the allowed size.",
            )

            await response(scope, receive, secured_send)

        try:

            if scope.get("method") in {
                "POST",
                "PUT",
                "PATCH",
                "DELETE",
            }:

                headers = dict(scope.get("headers", []))

                declared = headers.get(b"content-length")

                if declared is not None:

                    try:
                        length = int(declared)
                    except ValueError:
                        length = -1

                    if length < 0 or length > self.max_body_bytes:
                        await reject()
                        return

                body = bytearray()

                while True:

                    message = await receive()

                    if message["type"] == "http.disconnect":
                        return

                    chunk = message.get("body", b"")

                    if len(body) + len(chunk) > self.max_body_bytes:
                        await reject()
                        return

                    body.extend(chunk)

                    if not message.get("more_body", False):
                        break

                replayed = False

                async def replay():

                    nonlocal replayed

                    if not replayed:
                        replayed = True

                        return {
                            "type": "http.request",
                            "body": bytes(body),
                            "more_body": False,
                        }

                    return await receive()

                await self.app(scope, replay, secured_send)

            else:

                await self.app(scope, receive, secured_send)

        finally:

            seconds = perf_counter() - started

            outcome = (
                f"{status // 100}xx"
                if 100 <= status < 600
                else "5xx"
            )

            metrics.observe("http." + outcome, seconds)

            logging.getLogger("docflow.telemetry").info(
                "http_request",
                extra={
                    "safe_event": "http_request",
                    "safe_outcome": outcome,
                    "safe_seconds": seconds,
                    "safe_request_id": request_id,
                },
            )
