"""Shared fixtures for the independent QA integration and security suites (M6).

These tests drive the REAL FastAPI application end to end:
real JWT authentication, real PostgreSQL persistence (through the M1
migrations), and the real AI/OCR pipeline in RULES_ONLY mode. Nothing is
mocked except the external LLM, which is switched off.

Safety rules
------------
* Runs only when DOCFLOW_TEST_DATABASE_URL points at an already migrated,
  isolated PostgreSQL database whose name ends with ``_test``.
  Otherwise every test is SKIPPED (reported as NOT RUN, never as passed).
* Every test registers its own fictional companies with unique e-mail
  addresses, so tests never depend on each other or on seed data.
* No external AI API is called: DOCFLOW_ENABLE_LLM=0 and no API key.

Run from the repository root:

    DOCFLOW_TEST_DATABASE_URL=postgres://user@host:5432/docflow_ai_test \
        python -m pytest tests/integration tests/security -q
"""
from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BACKEND = ROOT / "backend"

sys.path.insert(0, str(HERE))

from qa_support import Tenant  # noqa: E402


def _database_url() -> str | None:
    url = os.environ.get("DOCFLOW_TEST_DATABASE_URL", "")
    if not url:
        return None
    name = unquote(urlparse(url).path.rsplit("/", 1)[-1])
    if not name.endswith("_test"):
        pytest.exit("Safety: DOCFLOW_TEST_DATABASE_URL must name a *_test database", 2)
    return url


@pytest.fixture(scope="session")
def database_url() -> str:
    url = _database_url()
    if url is None:
        pytest.skip("NOT RUN: set DOCFLOW_TEST_DATABASE_URL to a migrated *_test database")
    return url


@pytest.fixture(scope="session")
def client(database_url):
    """The full DocFlow AI application, configured for the isolated test DB."""

    sqlalchemy_url = database_url
    for prefix in ("postgres://", "postgresql://"):
        if sqlalchemy_url.startswith(prefix):
            sqlalchemy_url = "postgresql+psycopg://" + sqlalchemy_url[len(prefix):]
            break

    os.environ.update({
        "APP_ENV": "testing",
        "AUTH_STORAGE": "postgres",
        "DATABASE_URL": sqlalchemy_url,
        "JWT_SECRET": secrets.token_urlsafe(48),
        "AI_PROCESSING_MODE": "real",
        "DOCFLOW_ENABLE_LLM": "0",
        "GEMINI_API_KEY": "",
    })
    # OWNER/ADMIN logins require TOTP by default (company_settings
    # require_2fa_for_privileged). A throwaway key is generated per run so the
    # suite exercises the real MFA path; it is never written anywhere.
    from cryptography.fernet import Fernet
    os.environ["MFA_ENCRYPTION_KEY"] = Fernet.generate_key().decode("ascii")
    for path in (str(ROOT), str(BACKEND)):
        if path not in sys.path:
            sys.path.insert(0, path)

    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def db(database_url):
    """Direct database access, used only to verify what the API stored."""

    import psycopg

    with psycopg.connect(database_url, autocommit=True) as connection:
        yield connection


@pytest.fixture
def tenant(client) -> Tenant:
    return Tenant(client, "Alpha")


@pytest.fixture
def other_tenant(client) -> Tenant:
    return Tenant(client, "Beta")
