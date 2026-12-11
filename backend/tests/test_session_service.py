"""Unit tests for development-only refresh session logic."""

from datetime import timedelta
from uuid import uuid4

import pytest

from app.core.exceptions import AuthenticationError
from app.services.session_service import InMemorySessionService


def test_issue_and_rotate_reject_reuse():
    service = InMemorySessionService()
    user_id, company_id = uuid4(), uuid4()
    first, session = service.issue(user_id, company_id)
    assert session.user_id == user_id
    assert session.company_id == company_id
    assert first not in service._by_digest  # only SHA-256 digest stored
    second, renewed = service.rotate(first)
    assert second != first
    assert renewed.user_id == user_id
    with pytest.raises(AuthenticationError):
        service.rotate(first)
    assert service.rotate(second)[0] != second


def test_logout_revokes_refresh_token():
    service = InMemorySessionService()
    token, _ = service.issue(uuid4(), uuid4())
    service.revoke(token)
    service.revoke(token)
    with pytest.raises(AuthenticationError):
        service.rotate(token)


def test_revoke_user_invalidates_all_sessions():
    service = InMemorySessionService()
    user, company = uuid4(), uuid4()
    tokens = [service.issue(user, company)[0] for _ in range(2)]
    other = service.issue(uuid4(), company)[0]
    service.revoke_user(user)
    for token in tokens:
        with pytest.raises(AuthenticationError):
            service.rotate(token)
    service.rotate(other)


def test_refuses_invalid_lifetime_and_empty_token():
    with pytest.raises(ValueError):
        InMemorySessionService(timedelta(0))
    with pytest.raises(AuthenticationError):
        InMemorySessionService().rotate("")
