
"""Test-suite safety net: normal runs never reach the live Gemini API.

* Every test starts with DOCFLOW_ENABLE_LLM=0, no extraction-mode override, no
  API key and no call budget/ledger, so a real key in .env cannot leak in.
* Outbound network connections are refused (loopback is allowed).
* Tests marked `live` run only when DOCFLOW_LIVE_TESTS=1 is set explicitly;
  they are the only tests allowed to spend API calls.

Tests that need a key or the LLM flag set them themselves with monkeypatch.
"""

import ipaddress
import os
import socket

import pytest

LIVE = os.getenv("DOCFLOW_LIVE_TESTS") == "1"

_LLM_ENV = (
    "GEMINI_API_KEY",
    "DOCFLOW_LLM_MODEL",
    "DOCFLOW_LLM_PROVIDER",
    "DOCFLOW_EXTRACTION_MODE",
    "DOCFLOW_LLM_CALL_BUDGET",
    "DOCFLOW_LLM_USAGE_LOG",
    "DOCFLOW_LLM_THINKING_LEVEL",
    "DOCFLOW_LLM_MAX_ATTEMPTS",
    "DOCFLOW_LLM_RETRY_BASE_SECONDS",
    "DOCFLOW_LLM_CIRCUIT_THRESHOLD",
    "DOCFLOW_LLM_CIRCUIT_COOLDOWN_SECONDS",
)


# Every refused connection is recorded. The hybrid code deliberately swallows
# model errors, so a raised exception alone could hide an accidental live call;
# the session therefore fails if any attempt was recorded.
BLOCKED_CONNECTIONS: list[str] = []


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "live: calls the real Gemini API; runs only with DOCFLOW_LIVE_TESTS=1",
    )
    config.addinivalue_line(
        "markers",
        "expects_network_block: the test itself provokes a refused connection",
    )
    config.addinivalue_line(
        "markers",
        "ocr: runs the real Tesseract engine; skipped (with the reason shown) "
        "only when Tesseract is not installed",
    )


def pytest_terminal_summary(terminalreporter):
    terminalreporter.write_line(
        f"outbound network attempts blocked during unit tests: {len(BLOCKED_CONNECTIONS)}"
    )


def pytest_sessionfinish(session, exitstatus):
    if BLOCKED_CONNECTIONS:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_collection_modifyitems(config, items):
    if LIVE:
        return

    skip = pytest.mark.skip(reason="live Gemini test: set DOCFLOW_LIVE_TESTS=1 to run")

    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def isolate_from_live_gemini(request, monkeypatch):
    from ai.llm_extractor import reset_circuit, reset_usage

    reset_circuit()
    reset_usage()

    if request.node.get_closest_marker("live") and LIVE:
        # Opt-in live run: read the local .env explicitly (nothing does on import).
        from pathlib import Path

        from ai.llm_extractor import load_local_env_file

        load_local_env_file(Path(__file__).resolve().parents[2] / ".env")
        yield
        return

    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "0")

    for name in _LLM_ENV:
        monkeypatch.delenv(name, raising=False)

    real_connect = socket.socket.connect

    def guarded_connect(self, address):
        host = address[0] if isinstance(address, tuple) else address

        try:
            local = ipaddress.ip_address(host).is_loopback
        except ValueError:
            local = host in ("localhost",)

        if not local:
            if not request.node.get_closest_marker("expects_network_block"):
                BLOCKED_CONNECTIONS.append(f"{request.node.nodeid} -> {host}")

            raise RuntimeError(
                f"network access blocked in unit tests (connect to {host!r})"
            )

        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)

    yield
