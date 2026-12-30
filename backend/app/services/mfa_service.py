"""In-process TOTP MFA for development/testing (not production storage)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from dataclasses import dataclass
from threading import RLock
from urllib.parse import quote
from uuid import UUID

MFA_EMAIL_MISMATCH = "This email does not match the account. Go back and sign in with the correct email."

class MFAError(ValueError):
    """Invalid or expired MFA challenge or verification code."""


@dataclass
class _Enrollment:
    secret: str
    enabled: bool = False
    pending_until: float = 0.0
    last_step: int = -1
    email: str | None = None
    attempts: int = 0


@dataclass
class _Challenge:
    user_id: UUID
    company_id: UUID
    expires_at: float
    attempts: int = 0
    email: str | None = None


def generate_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp(secret: str, *, timestamp: float | None = None) -> str:
    """RFC 6238 SHA-1, 6 digits, 30-second period."""
    if timestamp is None:
        timestamp = time.time()
    step = int(timestamp // 30)
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    mac = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    number = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


class InMemoryMFAService:
    """Per-process MFA store, unsuitable for multi-worker/production deployments."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._enrollments: dict[UUID, _Enrollment] = {}
        self._challenges: dict[str, _Challenge] = {}

    def enabled(self, user_id: UUID) -> bool:
        with self._lock:
            entry = self._enrollments.get(user_id)
            return bool(entry and entry.enabled)

    def begin_setup(self, user_id: UUID, email: str, *, now: float | None = None) -> tuple[str, str]:
        now = time.time() if now is None else now
        with self._lock:
            if self.enabled(user_id):
                raise MFAError("MFA is already enabled.")
            secret = generate_secret()
            self._enrollments[user_id] = _Enrollment(secret, pending_until=now + 600, email=email.strip().lower())
            uri = ("otpauth://totp/" + quote("DocFlow AI:" + email, safe="")
                   + "?secret=" + secret + "&issuer=" + quote("DocFlow AI", safe="")
                   + "&algorithm=SHA1&digits=6&period=30")
            return secret, uri

    @staticmethod
    def _valid_step(entry: _Enrollment, code: str, now: float) -> int | None:
        if not isinstance(code, str) or len(code) != 6 or not code.isascii() or not code.isdigit():
            return None
        current = int(now // 30)
        for step in (current - 1, current, current + 1):
            if step > entry.last_step and hmac.compare_digest(totp(entry.secret, timestamp=step * 30), code):
                return step
        return None

    def finish_setup(self, user_id: UUID, code: str, *, now: float | None = None, email: str | None = None) -> None:
        now = time.time() if now is None else now
        with self._lock:
            entry = self._enrollments.get(user_id)
            if entry is None or entry.enabled or now >= entry.pending_until:
                raise MFAError("MFA setup is missing or expired.")
            mismatch = email is not None and email.strip().lower() != entry.email
            step = None if mismatch else self._valid_step(entry, code, now)
            if step is None:
                entry.attempts += 1
                if entry.attempts >= 5:
                    del self._enrollments[user_id]
                raise MFAError(MFA_EMAIL_MISMATCH if mismatch else "Invalid MFA code.")
            entry.enabled = True
            entry.pending_until = 0
            entry.last_step = step

    def disable(self, user_id: UUID, code: str, *, now: float | None = None) -> None:
        now = time.time() if now is None else now
        with self._lock:
            entry = self._enrollments.get(user_id)
            if entry is None or not entry.enabled:
                raise MFAError("MFA is not enabled.")
            if self._valid_step(entry, code, now) is None:
                raise MFAError("Invalid MFA code.")
            del self._enrollments[user_id]
            for token, challenge in list(self._challenges.items()):
                if challenge.user_id == user_id:
                    del self._challenges[token]

    def create_challenge(self, user_id: UUID, company_id: UUID, *, now: float | None = None, email: str | None = None) -> str:
        now = time.time() if now is None else now
        with self._lock:
            if not self.enabled(user_id):
                raise MFAError("MFA is not enabled.")
            token = secrets.token_urlsafe(32)
            self._challenges[token] = _Challenge(
                user_id, company_id, now + 300, email=email.strip().lower() if email else None
            )
            return token

    def complete_challenge(self, token: str, code: str, *, now: float | None = None, email: str | None = None) -> tuple[UUID, UUID]:
        now = time.time() if now is None else now
        with self._lock:
            challenge = self._challenges.get(token)
            if challenge is None or now >= challenge.expires_at:
                self._challenges.pop(token, None)
                raise MFAError("Invalid or expired MFA challenge.")
            if email is not None and email.strip().lower() != challenge.email:
                challenge.attempts += 1
                if challenge.attempts >= 5:
                    del self._challenges[token]
                raise MFAError(MFA_EMAIL_MISMATCH)
            entry = self._enrollments.get(challenge.user_id)
            if entry is None or not entry.enabled:
                del self._challenges[token]
                raise MFAError("MFA enrollment is unavailable.")
            step = self._valid_step(entry, code, now)
            if step is None:
                challenge.attempts += 1
                if challenge.attempts >= 5:
                    del self._challenges[token]
                raise MFAError("Invalid MFA code.")
            entry.last_step = step
            del self._challenges[token]
            return challenge.user_id, challenge.company_id
    def verify_sensitive_action(
        self,
        user_id: UUID,
        code: str,
        *,
        now: float | None = None,
    ) -> None:

        now = time.time() if now is None else now

        with self._lock:

            entry = self._enrollments.get(user_id)

            if entry is None or not entry.enabled:

                raise MFAError(
                    "MFA enrollment is required."
                )

            step = self._valid_step(
                entry,
                code,
                now,
            )

            if step is None:

                raise MFAError(
                    "Invalid or replayed MFA code."
                )

            entry.last_step = step
