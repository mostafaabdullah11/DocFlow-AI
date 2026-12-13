"""Explicitly opt-in, network-free mail-provider fixture for demos and tests.

Never substitutes for production OAuth, IMAP, or ETA integrations.
The generic four-provider JSON scenarios are *demo contracts*, not raw API payloads.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from app.schemas.email_contracts import (
    EmailMessage,
    EmailPage,
    EmailProviderError,
    validate_request,
)

FIXTURE_DIR = Path(__file__).resolve().parents[3] / "devops" / "fixtures" / "providers"
ALLOWED = frozenset({"gmail", "graph", "imap"})
ERRORS = {
    "rate_limited": ("RATE_LIMITED", True),
    "revoked": ("CONNECTION_UNAVAILABLE", False),
    "timeout": ("PROVIDER_TIMEOUT", True),
    "cursor_invalid": ("CURSOR_EXPIRED", False),
    "malformed": ("INVALID_PROVIDER_DATA", False),
}


class OfflineFixtureProvider:
    """Read-only EmailProvider using a fixed, tenant-neutral synthetic contract."""

    def __init__(self, provider: str, *, scenario: str = "page_1", fixture_dir=None):
        name = provider.strip().lower()
        if name not in ALLOWED:
            raise ValueError("Only synthetic mail fixtures are supported")
        if scenario not in {"page_1", "rate_limited", "revoked", "timeout", "cursor_invalid", "malformed"}:
            raise ValueError("Unsupported fixture scenario")
        location = Path(fixture_dir) if fixture_dir else FIXTURE_DIR
        data = json.loads((location / f"{name}.json").read_text(encoding="utf-8"))
        if data.get("provider") != name or data.get("network_required") is not False or data.get("verification") != "MOCK_VERIFIED":
            raise ValueError("Fixture provenance not verified")
        self.provider = name
        self.scenario = scenario
        self.scenarios = data["scenarios"]

    def fetch_page(self, *, since: datetime, cursor: str | None, limit: int) -> EmailPage:
        validate_request(since, limit)
        if self.scenario in ERRORS:
            category, retry = ERRORS[self.scenario]
            raise EmailProviderError(category, retryable=retry)
        if cursor not in (None, "fixture-page-2"):
            raise EmailProviderError("INVALID_CURSOR")
        key = "page_2" if cursor else "page_1"
        response = self.scenarios[key]
        if response["status"] != 200:
            raise EmailProviderError("INVALID_PROVIDER_DATA")
        rows = response["body"]["items"][:limit]
        received = datetime(2026, 12, 1, tzinfo=timezone.utc)
        messages = tuple(
            EmailMessage(
                provider_id=row["id"],
                thread_id=row["id"],
                received_at=received,
                subject=row["subject"],
                sender="synthetic@example.invalid",
                body="Offline synthetic fixture; not live provider data.",
            )
            for row in rows if received >= since
        )
        next_cursor = response["body"]["next_cursor"]
        return EmailPage(messages, next_cursor, bool(next_cursor))


def offline_fixture_provider(connection):
    """Safe factory for --provider-factory; disabled unless explicitly opted in."""
    if os.getenv("DOCFLOW_OFFLINE_FIXTURES") != "1":
        raise EmailProviderError("OFFLINE_FIXTURES_DISABLED")
    provider = str(connection.get("provider", "")).lower()
    if provider == "microsoft365":
        provider = "graph"
    return OfflineFixtureProvider(provider)
