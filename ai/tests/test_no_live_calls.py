
"""A normal test run must never reach the live Gemini API."""

import os
import socket

import pytest

import conftest
from ai.hybrid_extractor import process_text
from ai.llm_extractor import GeminiHeaderModel
from ai.schemas import DocumentType, ExecutionStatus

TEXT = "Invoice No: INV-1\nSupplier: ABC\nTotal: 10.00\n"


def test_the_llm_flag_is_off_and_no_credentials_are_present():
    assert os.getenv("DOCFLOW_ENABLE_LLM") == "0"
    assert os.getenv("GEMINI_API_KEY") is None
    assert os.getenv("DOCFLOW_LLM_MODEL") is None
    assert os.getenv("DOCFLOW_LLM_CALL_BUDGET") is None


@pytest.mark.expects_network_block
def test_outbound_connections_are_refused():
    sock = socket.socket()

    try:
        with pytest.raises(RuntimeError, match="network access blocked"):
            sock.connect(("generativelanguage.googleapis.com", 443))
    finally:
        sock.close()


@pytest.mark.expects_network_block
def test_loopback_is_still_allowed():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    client = socket.socket()

    try:
        client.connect(server.getsockname())
    finally:
        client.close()
        server.close()


@pytest.mark.expects_network_block
def test_a_real_gemini_client_cannot_get_through_even_with_a_key(monkeypatch):
    """With a key and a model set, the real SDK still cannot connect: the
    call fails and the document degrades instead of spending anything."""

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key-not-real")
    monkeypatch.setenv("DOCFLOW_LLM_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("DOCFLOW_LLM_MAX_ATTEMPTS", "1")

    result = process_text(
        TEXT, "INVOICE", llm=GeminiHeaderModel(timeout=5, sleep=lambda s: None),
    )

    assert result.extraction.execution == ExecutionStatus.HYBRID_DEGRADED
    assert result.extraction.gemini.ok is False
    assert result.header.number == "INV-1"             # rules still delivered


def test_the_unit_test_session_has_made_no_blocked_attempts_so_far():
    """Any unexpected attempt recorded earlier in the session would show here."""

    assert conftest.BLOCKED_CONNECTIONS == []


def test_live_tests_are_skipped_unless_explicitly_enabled(request):
    live = [item for item in request.session.items if "live" in item.keywords]

    assert live, "the live tests must exist"
    if os.getenv("DOCFLOW_LIVE_TESTS") != "1":
        assert all(
            any(m.name == "skip" for m in item.iter_markers()) for item in live
        )


def test_gemini_is_not_contacted_in_rules_only_mode(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key-not-real")

    result = process_text(TEXT, DocumentType.INVOICE, mode="rules_only")

    assert result.extraction.gemini.executed is False
