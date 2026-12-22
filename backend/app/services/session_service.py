
"""Development-only refresh-token session service.

This implementation is deliberately in memory and must not be used for
production sessions or multi-worker deployments.
"""

from __future__ import annotations

import hashlib
import secrets

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import UUID, uuid4

from app.core.exceptions import AuthenticationError


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RefreshSession:
    session_id: UUID
    user_id: UUID
    company_id: UUID
    expires_at: datetime


@dataclass
class _StoredSession:
    identity: RefreshSession
    token_digest: str
    revoked: bool = False


class InMemorySessionService:
    """Atomic refresh rotation for local development and testing."""

    def __init__(
        self,
        lifetime: timedelta = timedelta(days=7),
    ) -> None:

        if lifetime <= timedelta(0):
            raise ValueError(
                "Refresh session lifetime must be positive."
            )

        self._lifetime = lifetime
        self._sessions: dict[UUID, _StoredSession] = {}
        self._by_digest: dict[str, UUID] = {}
        self._lock = RLock()

    def issue(
        self,
        user_id: UUID,
        company_id: UUID,
    ) -> tuple[str, RefreshSession]:

        token = secrets.token_urlsafe(48)

        identity = RefreshSession(
            session_id=uuid4(),
            user_id=user_id,
            company_id=company_id,
            expires_at=(
                datetime.now(timezone.utc) + self._lifetime
            ),
        )

        stored = _StoredSession(
            identity=identity,
            token_digest=_digest(token),
        )

        with self._lock:
            self._sessions[identity.session_id] = stored
            self._by_digest[stored.token_digest] = identity.session_id

        return token, identity

    def rotate(
        self,
        refresh_token: str,
    ) -> tuple[str, RefreshSession]:

        """Consume the token once without extending session expiry."""

        if not refresh_token:
            raise AuthenticationError("Invalid refresh token.")

        old_digest = _digest(refresh_token)

        with self._lock:

            session_id = self._by_digest.get(old_digest)

            current = (
                self._sessions.get(session_id)
                if session_id
                else None
            )

            if current is None or current.revoked:
                raise AuthenticationError("Invalid refresh token.")

            if current.identity.expires_at <= datetime.now(timezone.utc):
                current.revoked = True
                raise AuthenticationError("Refresh token expired.")

            current.revoked = True

            token = secrets.token_urlsafe(48)

            identity = RefreshSession(
                session_id=uuid4(),
                user_id=current.identity.user_id,
                company_id=current.identity.company_id,
                expires_at=current.identity.expires_at,
            )

            self._sessions[identity.session_id] = _StoredSession(
                identity=identity,
                token_digest=_digest(token),
            )

            self._by_digest[_digest(token)] = identity.session_id

            return token, identity

    def revoke(self, refresh_token: str) -> None:

        """Invalidate one refresh token."""

        if not refresh_token:
            return

        with self._lock:

            session_id = self._by_digest.get(
                _digest(refresh_token)
            )

            if session_id is not None:
                self._sessions[session_id].revoked = True

    def revoke_user(self, user_id: UUID) -> None:

        """Invalidate all in-memory refresh sessions for a user."""

        with self._lock:

            for stored in self._sessions.values():

                if stored.identity.user_id == user_id:
                    stored.revoked = True
