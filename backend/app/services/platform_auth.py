"""Platform-level authentication, mandatory TOTP MFA, session security, and audit logging."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
import hmac
import json
import secrets
from threading import RLock
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.core.config import get_settings
from app.core.exceptions import (
    AuthenticationError,
    PermissionDeniedError,
    ResourceConflictError,
)
from app.core.permissions import (
    get_platform_permissions,
    normalize_platform_permissions,
)
from app.core.security import (
    PlatformTokenClaims,
    create_platform_access_token,
    decode_platform_access_token,
    hash_password,
    verify_password,
)
from app.db.session import get_session_factory
from app.schemas.auth import (
    PlatformCurrentUserResponse,
    PlatformRole,
    PlatformUserResponse,
    validate_password_value,
)
from app.services import persistent_auth as live
from app.services.mfa_service import generate_secret


PLATFORM_TOKEN_PREFIX = "platform"
SESSION_LIFETIME = timedelta(hours=8)
IDLE_LIFETIME = timedelta(minutes=30)
MFA_TIMEOUT = timedelta(minutes=5)
LOCKOUT_TIMEOUT = timedelta(minutes=15)


def now() -> datetime:
    return datetime.now(timezone.utc)


def platform_idle_lifetime(session) -> timedelta:
    minutes = session.execute(text(
        "SELECT session_idle_minutes FROM platform_settings WHERE id = TRUE"
    )).scalar_one_or_none()
    return timedelta(minutes=min(30, minutes if minutes is not None else 30))


def is_platform_opaque_token(token: str | None) -> bool:
    return bool(token and token.startswith(f"{PLATFORM_TOKEN_PREFIX}."))


def new_platform_opaque_token(identifier: UUID) -> str:
    return f"{PLATFORM_TOKEN_PREFIX}.{identifier}.{secrets.token_urlsafe(48)}"


def parse_platform_opaque_token(token: str) -> UUID:
    try:
        if not token or len(token) > 300:
            raise ValueError
        prefix, identifier, secret = token.split(".")
        if prefix != PLATFORM_TOKEN_PREFIX or len(secret) < 40:
            raise ValueError
        return UUID(identifier)
    except (ValueError, AttributeError) as exc:
        raise AuthenticationError("Invalid authentication token.") from exc


@contextmanager
def platform_transaction():
    with get_session_factory().begin() as session:
        session.execute(text("SET LOCAL ROLE docflow_platform"))
        yield session


def record_platform_audit(
    session,
    *,
    actor_id: UUID | None,
    actor_email: str | None,
    actor_role: str | None,
    action: str,
    category: str,
    target_type: str,
    target_id: str | None = None,
    target_label: str | None = None,
    outcome: str = "SUCCESS",
    request=None,
    details: dict | None = None,
) -> None:
    ip = live.request_ip(request) if request is not None else None
    agent = (
        request.headers.get("user-agent", "")[:256]
        if request is not None
        else None
    )
    req_id = (
        getattr(request.state, "request_id", None)
        if request is not None
        else None
    )
    session.execute(
        text("""
            INSERT INTO platform_audit_logs (
                actor_user_id,
                actor_email,
                actor_role,
                action,
                category,
                target_type,
                target_id,
                target_label,
                outcome,
                ip_address,
                user_agent,
                request_id,
                details
            )
            VALUES (
                :actor_id,
                :actor_email,
                :actor_role,
                :action,
                :category,
                :target_type,
                :target_id,
                :target_label,
                :outcome,
                CAST(:ip AS inet),
                :agent,
                :request_id,
                CAST(:details AS jsonb)
            )
        """),
        {
            "actor_id": actor_id,
            "actor_email": actor_email,
            "actor_role": actor_role,
            "action": action,
            "category": category,
            "target_type": target_type,
            "target_id": str(target_id) if target_id is not None else None,
            "target_label": target_label,
            "outcome": outcome,
            "ip": ip,
            "agent": agent,
            "request_id": req_id,
            "details": json.dumps(details or {}, default=str),
        },
    )


# ==========================================
# IN-MEMORY PLATFORM STORE (DEV / UNIT TESTS)
# ==========================================


@dataclass
class MemoryPlatformUser:
    id: UUID
    email: str
    full_name: str
    password_hash: str
    role: PlatformRole
    permissions: list[str] = field(default_factory=list)
    is_active: bool = True
    theme_preference: str = "SYSTEM"
    mfa_enabled: bool = False
    mfa_secret: str | None = None
    mfa_enrolled_at: datetime | None = None
    mfa_last_step: int = -1
    must_change_password: bool = False
    password_changed_at: datetime = field(default_factory=now)
    failed_login_count: int = 0
    locked_until: datetime | None = None
    last_login_at: datetime | None = None
    created_by: UUID | None = None
    created_at: datetime = field(default_factory=now)
    updated_at: datetime = field(default_factory=now)
    avatar_bytes: bytes | None = None
    recovery_code_hashes: set[str] = field(default_factory=set)


@dataclass
class MemoryPlatformChallenge:
    id: UUID
    user_id: UUID
    token_hash: str
    purpose: str
    pending_secret: str | None
    account_role: str
    account_email: str
    password_changed_at: datetime
    expires_at: datetime
    attempts: int = 0
    consumed_at: datetime | None = None


@dataclass
class MemoryPlatformSession:
    id: UUID
    user_id: UUID
    refresh_token_hash: str
    previous_token_hash: str | None
    family_id: UUID
    user_agent: str
    ip_address: str
    created_at: datetime
    last_used_at: datetime
    idle_expires_at: datetime
    absolute_expires_at: datetime
    revoked_at: datetime | None = None
    revoked_reason: str | None = None


class InMemoryPlatformStore:
    def __init__(self) -> None:
        self.lock = RLock()
        self.users: dict[UUID, MemoryPlatformUser] = {}
        self.challenges: dict[UUID, MemoryPlatformChallenge] = {}
        self.sessions: dict[UUID, MemoryPlatformSession] = {}
        self.audit_logs: list[dict] = []
        self.company_status: dict[UUID, dict] = {}
        self.billing_records: dict[UUID, dict] = {}
        self.settings: dict = {
            "platform_name": "DocFlow AI",
            "support_email": "support@docflow.local",
            "allow_public_registration": True,
            "default_trial_plan": "Enterprise",
            "audit_retention_days": 365,
            "session_idle_minutes": 30,
            "updated_at": now(),
        }

    def reset(self) -> None:
        with self.lock:
            self.users.clear()
            self.challenges.clear()
            self.sessions.clear()
            self.audit_logs.clear()
            self.company_status.clear()
            self.billing_records.clear()
            self.settings = {
                "platform_name": "DocFlow AI",
                "support_email": "support@docflow.local",
                "allow_public_registration": True,
                "default_trial_plan": "Enterprise",
                "audit_retention_days": 365,
                "session_idle_minutes": 30,
                "updated_at": now(),
            }

    def find_by_email(self, email: str) -> MemoryPlatformUser | None:
        norm = email.strip().lower()
        with self.lock:
            for user in self.users.values():
                if user.email == norm:
                    return user
            return None

    def record_audit(
        self,
        *,
        actor_id: UUID | None,
        actor_email: str | None,
        actor_role: str | None,
        action: str,
        category: str,
        target_type: str,
        target_id: str | None = None,
        target_label: str | None = None,
        outcome: str = "SUCCESS",
        ip_address: str = "127.0.0.1",
        details: dict | None = None,
    ) -> None:
        with self.lock:
            prev = (
                self.audit_logs[-1]["row_hash"]
                if self.audit_logs
                else "0" * 64
            )
            entry_id = str(uuid4())
            stamp = now()
            payload = "|".join([
                prev,
                entry_id,
                str(actor_id or ""),
                str(actor_role or ""),
                action,
                category,
                target_type,
                str(target_id or ""),
                outcome,
                stamp.isoformat(),
                json.dumps(details or {}, sort_keys=True, default=str),
            ])
            row_hash = live.token_hash(payload)
            self.audit_logs.append({
                "id": entry_id,
                "seq": len(self.audit_logs) + 1,
                "actor_user_id": str(actor_id) if actor_id else None,
                "actor_email": actor_email,
                "actor_role": actor_role,
                "action": action,
                "category": category,
                "target_type": target_type,
                "target_id": str(target_id) if target_id else None,
                "target_label": target_label,
                "outcome": outcome,
                "ip_address": ip_address,
                "details": details or {},
                "created_at": stamp,
                "prev_hash": prev,
                "row_hash": row_hash,
            })


memory_platform_store = InMemoryPlatformStore()


# ==========================================
# RESPONSE BUILDERS
# ==========================================


def to_platform_user_response(row: dict | MemoryPlatformUser) -> PlatformUserResponse:
    if isinstance(row, MemoryPlatformUser):
        return PlatformUserResponse(
            id=row.id,
            full_name=row.full_name,
            email=row.email,
            role=row.role,
            is_active=row.is_active,
            has_avatar=row.avatar_bytes is not None,
            created_at=row.created_at,
        )
    return PlatformUserResponse(
        id=row["id"],
        full_name=row["full_name"],
        email=row["email"],
        role=PlatformRole(row["role"]),
        is_active=row["is_active"],
        has_avatar=bool(row.get("has_avatar", False)),
        created_at=row.get("created_at"),
    )


def to_platform_current_user_response(
    row: dict | MemoryPlatformUser,
) -> PlatformCurrentUserResponse:
    base = to_platform_user_response(row)
    granted = (
        row.permissions
        if isinstance(row, MemoryPlatformUser)
        else (row.get("permissions") or [])
    )
    return PlatformCurrentUserResponse(
        **base.model_dump(),
        permissions=get_platform_permissions(base.role, granted),
    )


# ==========================================
# POSTGRES HELPERS
# ==========================================


def persistent() -> bool:
    return get_settings().AUTH_STORAGE == "postgres"


def find_platform_identity(email: str) -> dict | MemoryPlatformUser | None:
    normalized = email.strip().lower()
    if not persistent():
        return memory_platform_store.find_by_email(normalized)

    try:
        with live.transaction() as session:
            row = session.execute(
                text("""
                    SELECT *
                    FROM auth_find_platform_user_by_email(:email)
                """),
                {"email": normalized},
            ).mappings().one_or_none()
            return dict(row) if row else None
    except ProgrammingError:
        return None


def public_registration_allowed() -> bool:
    if not persistent():
        return bool(memory_platform_store.settings["allow_public_registration"])
    try:
        with platform_transaction() as session:
            allowed = session.execute(
                text("""
                    SELECT allow_public_registration
                    FROM platform_settings
                    WHERE id = TRUE
                """)
            ).scalar_one_or_none()
            return True if allowed is None else bool(allowed)
    except ProgrammingError:
        return True


def _platform_user_row(session, user_id: UUID, *, lock: bool = True) -> dict | None:
    clause = "FOR UPDATE OF p" if lock else ""
    row = session.execute(
        text(f"""
            SELECT
                p.*,
                EXISTS(
                    SELECT 1
                    FROM platform_user_avatars a
                    WHERE a.user_id = p.id
                ) AS has_avatar
            FROM platform_users p
            WHERE p.id = :id
            {clause}
        """),
        {"id": user_id},
    ).mappings().one_or_none()
    return dict(row) if row else None


def _require_active_platform_user(user: dict | None) -> dict:
    if (
        user is None
        or not user["is_active"]
        or user["must_change_password"]
    ):
        raise AuthenticationError(
            "Authentication credentials are no longer valid."
        )
    return user


def _failed_platform_login(session, user: dict, request, reason: str) -> None:
    live.record_attempt(session, request, user["email"], False)
    failures = live.recent_failures(session, user["email"])
    locked = failures >= 5
    session.execute(
        text("""
            UPDATE platform_users
            SET failed_login_count = :count,
                locked_until = CASE
                    WHEN :locked THEN :until
                    ELSE locked_until
                END
            WHERE id = :id
        """),
        {
            "id": user["id"],
            "count": failures,
            "locked": locked,
            "until": now() + LOCKOUT_TIMEOUT,
        },
    )
    record_platform_audit(
        session,
        actor_id=user["id"],
        actor_email=user["email"],
        actor_role=user["role"],
        action="platform.auth.login_failed",
        category="SECURITY",
        target_type="platform_user",
        target_id=str(user["id"]),
        target_label=user["email"],
        outcome="FAILED",
        request=request,
        details={"reason_code": reason},
    )
    if locked:
        record_platform_audit(
            session,
            actor_id=user["id"],
            actor_email=user["email"],
            actor_role=user["role"],
            action="platform.auth.lockout",
            category="SECURITY",
            target_type="platform_user",
            target_id=str(user["id"]),
            target_label=user["email"],
            outcome="DENIED",
            request=request,
            details={"reason_code": "ATTEMPT_LIMIT"},
        )


def _create_platform_challenge_pg(
    session,
    user: dict,
    *,
    enrollment: bool,
    request,
) -> dict:
    challenge_id = uuid4()
    token = new_platform_opaque_token(challenge_id)
    secret = generate_secret() if enrollment else None

    session.execute(
        text("""
            UPDATE platform_mfa_challenges
            SET consumed_at = clock_timestamp(),
                pending_secret_encrypted = NULL
            WHERE user_id = :user
              AND consumed_at IS NULL
        """),
        {"user": user["id"]},
    )

    session.execute(
        text("""
            INSERT INTO platform_mfa_challenges (
                id,
                user_id,
                token_hash,
                purpose,
                pending_secret_encrypted,
                account_role,
                account_email,
                ip_address,
                user_agent,
                expires_at
            )
            VALUES (
                :id,
                :user,
                :hash,
                :purpose,
                :secret,
                :role,
                :email,
                CAST(:ip AS inet),
                :agent,
                :expiry
            )
        """),
        {
            "id": challenge_id,
            "user": user["id"],
            "hash": live.token_hash(token),
            "purpose": "ENROLL" if enrollment else "LOGIN",
            "secret": live.encrypt_secret(secret) if secret else None,
            "role": user["role"],
            "email": user["email"].strip().lower(),
            "ip": live.request_ip(request),
            "agent": request.headers.get("user-agent", "")[:256],
            "expiry": now() + MFA_TIMEOUT,
        },
    )

    return {
        "mfa_required": True,
        "challenge_token": token,
        "account_scope": "platform",
        "recovery_allowed": user["role"] == PlatformRole.SUPER_ADMIN.value,
        "enrollment_required": enrollment,
        "secret": secret,
        "otpauth_uri": live.setup_uri(secret, user["email"]) if secret else None,
    }


def _create_platform_recovery_codes_pg(session, user: dict) -> list[str] | None:
    # Requirement 9A: never expose recovery secrets to PLATFORM_STAFF assistants.
    if user["role"] != PlatformRole.SUPER_ADMIN.value:
        session.execute(
            text("DELETE FROM platform_recovery_codes WHERE user_id = :user"),
            {"user": user["id"]},
        )
        return None

    codes = [secrets.token_hex(16) for _ in range(10)]
    session.execute(
        text("DELETE FROM platform_recovery_codes WHERE user_id = :user"),
        {"user": user["id"]},
    )
    for code in codes:
        session.execute(
            text("""
                INSERT INTO platform_recovery_codes (user_id, code_hash)
                VALUES (:user, :hash)
            """),
            {"user": user["id"], "hash": live.token_hash(code)},
        )
    return codes


def _revoke_all_platform_sessions_pg(session, user_id: UUID, reason: str) -> int:
    res = session.execute(
        text("""
            UPDATE platform_sessions
            SET revoked_at = GREATEST(clock_timestamp(), created_at),
                revoked_reason = :reason
            WHERE user_id = :user
              AND revoked_at IS NULL
        """),
        {"user": user_id, "reason": reason},
    )
    return res.rowcount


def _revoke_platform_family_pg(
    session,
    user_id: UUID,
    family_id: UUID,
    reason: str,
) -> None:
    session.execute(
        text("""
            UPDATE platform_sessions
            SET revoked_at = GREATEST(clock_timestamp(), created_at),
                revoked_reason = :reason
            WHERE user_id = :user
              AND family_id = :family
              AND revoked_at IS NULL
        """),
        {"user": user_id, "family": family_id, "reason": reason},
    )


def _issue_platform_session_pg(
    session,
    user: dict,
    request,
    *,
    family_id: UUID | None = None,
    absolute_expires_at: datetime | None = None,
    previous_hash: str | None = None,
    idle_expires_at: datetime | None = None,
):
    if not user["mfa_enabled"]:
        raise AuthenticationError("Mandatory platform MFA enrollment is required.")

    timestamp = now()
    family_id = family_id or uuid4()
    row_id = uuid4()
    absolute = (
        absolute_expires_at
        or timestamp.replace(microsecond=0) + SESSION_LIFETIME
    )
    idle = min(
        idle_expires_at or (timestamp + platform_idle_lifetime(session)),
        absolute,
    )
    if idle <= timestamp:
        raise AuthenticationError("Session has expired.")

    refresh = new_platform_opaque_token(row_id)
    session.execute(
        text("""
            INSERT INTO platform_sessions (
                id,
                user_id,
                refresh_token_hash,
                previous_token_hash,
                family_id,
                user_agent,
                ip_address,
                created_at,
                last_used_at,
                idle_expires_at,
                absolute_expires_at
            )
            VALUES (
                :id,
                :user,
                :hash,
                :previous,
                :family,
                :agent,
                CAST(:ip AS inet),
                :timestamp,
                :timestamp,
                :idle,
                :absolute
            )
        """),
        {
            "id": row_id,
            "user": user["id"],
            "hash": live.token_hash(refresh),
            "previous": previous_hash,
            "family": family_id,
            "agent": request.headers.get("user-agent", "")[:256],
            "ip": live.request_ip(request),
            "timestamp": timestamp,
            "idle": idle,
            "absolute": absolute,
        },
    )

    access = create_platform_access_token(
        user_id=user["id"],
        role=user["role"],
        session_id=family_id,
        expires_at=absolute,
    )
    payload = {
        "access_token": access,
        "token_type": "bearer",
        "user": to_platform_user_response(user),
    }
    return refresh, payload, absolute


def _verify_platform_factor_pg(
    session,
    user: dict,
    code: str,
    *,
    allow_recovery: bool = True,
) -> bool:
    if not user["mfa_enabled"] or not user["mfa_secret_encrypted"]:
        return False

    step = live.valid_totp_step(
        live.decrypt_secret(user["mfa_secret_encrypted"]),
        code,
        user["mfa_last_step"],
    )
    if step is not None:
        session.execute(
            text("""
                UPDATE platform_users
                SET mfa_last_step = :step
                WHERE id = :id
            """),
            {"id": user["id"], "step": step},
        )
        return True

    if (
        allow_recovery
        and user["role"] == PlatformRole.SUPER_ADMIN.value
        and len(code) == 32
        and all(ch in "0123456789abcdef" for ch in code.lower())
    ):
        found = session.execute(
            text("""
                UPDATE platform_recovery_codes
                SET used_at = clock_timestamp()
                WHERE user_id = :user
                  AND code_hash = :hash
                  AND used_at IS NULL
                RETURNING id
            """),
            {"user": user["id"], "hash": live.token_hash(code.lower())},
        ).scalar_one_or_none()
        return found is not None

    return False


# ==========================================
# PUBLIC AUTH OPERATIONS (PG + MEMORY)
# ==========================================


def password_login(body, request, response):
    email = str(body.email).strip().lower()
    password = body.password.get_secret_value()
    response.headers["Cache-Control"] = "no-store"

    if not persistent():
        return _password_login_memory(email, password, request)

    challenge = None
    error = None

    with platform_transaction() as session:
        live.check_ip_limit(session, request)

        row = session.execute(
            text("""
                SELECT id
                FROM platform_users
                WHERE lower(btrim(email)) = :email
            """),
            {"email": email},
        ).mappings().one_or_none()

        if row is None:
            verify_password(password, live.dummy_hash())
            live.record_attempt(session, request, email, False)
            error = "INVALID"
        else:
            user = _platform_user_row(session, row["id"], lock=True)
            if user is None:
                raise AuthenticationError("Invalid email or password.")

            correct = verify_password(password, user["password_hash"])
            if user["locked_until"] and user["locked_until"] > now():
                live.record_attempt(session, request, email, False)
                error = "INVALID"
            elif not correct or not user["is_active"]:
                _failed_platform_login(
                    session, user, request, "INVALID_CREDENTIALS"
                )
                error = "INVALID"
            elif user["must_change_password"]:
                live.record_attempt(session, request, email, True)
                error = "PASSWORD_CHANGE"
            else:
                live.record_attempt(session, request, email, True)
                challenge = _create_platform_challenge_pg(
                    session,
                    user,
                    enrollment=not user["mfa_enabled"],
                    request=request,
                )
                record_platform_audit(
                    session,
                    actor_id=user["id"],
                    actor_email=user["email"],
                    actor_role=user["role"],
                    action="platform.auth.mfa_challenge",
                    category="SECURITY",
                    target_type="platform_user",
                    target_id=str(user["id"]),
                    target_label=user["email"],
                    outcome="SUCCESS",
                    request=request,
                    details={"enrollment": not user["mfa_enabled"]},
                )

    if error == "PASSWORD_CHANGE":
        raise HTTPException(
            403,
            "Password change required before login.",
        )
    if error or challenge is None:
        raise AuthenticationError("Invalid email or password.")

    return challenge


def _password_login_memory(email: str, password: str, request) -> dict:
    with memory_platform_store.lock:
        user = memory_platform_store.find_by_email(email)
        if user is None:
            verify_password(password, live.dummy_hash())
            raise AuthenticationError("Invalid email or password.")

        if user.locked_until and user.locked_until > now():
            raise AuthenticationError("Invalid email or password.")

        if not verify_password(password, user.password_hash) or not user.is_active:
            user.failed_login_count += 1
            if user.failed_login_count >= 5:
                user.locked_until = now() + LOCKOUT_TIMEOUT
            memory_platform_store.record_audit(
                actor_id=user.id,
                actor_email=user.email,
                actor_role=user.role.value,
                action="platform.auth.login_failed",
                category="SECURITY",
                target_type="platform_user",
                target_id=str(user.id),
                target_label=user.email,
                outcome="FAILED",
            )
            raise AuthenticationError("Invalid email or password.")

        if user.must_change_password:
            raise HTTPException(403, "Password change required before login.")

        for ch in memory_platform_store.challenges.values():
            if ch.user_id == user.id and ch.consumed_at is None:
                ch.consumed_at = now()
                ch.pending_secret = None

        challenge_id = uuid4()
        token = new_platform_opaque_token(challenge_id)
        enrollment = not user.mfa_enabled
        secret = generate_secret() if enrollment else None

        memory_platform_store.challenges[challenge_id] = MemoryPlatformChallenge(
            id=challenge_id,
            user_id=user.id,
            token_hash=live.token_hash(token),
            purpose="ENROLL" if enrollment else "LOGIN",
            pending_secret=secret,
            account_role=user.role.value,
            account_email=user.email,
            password_changed_at=user.password_changed_at,
            expires_at=now() + MFA_TIMEOUT,
        )
        return {
            "mfa_required": True,
            "challenge_token": token,
            "account_scope": "platform",
            "recovery_allowed": user.role == PlatformRole.SUPER_ADMIN,
            "enrollment_required": enrollment,
            "secret": secret,
            "otpauth_uri": live.setup_uri(secret, user.email) if secret else None,
        }


def complete_challenge(
    challenge_token: str,
    code: str,
    request,
    response,
    *,
    expected_email: str | None = None,
):
    challenge_id = parse_platform_opaque_token(challenge_token)
    normalized_expected_email = (
        expected_email.strip().lower() if expected_email else None
    )

    if not persistent():
        return _complete_challenge_memory(
            challenge_id,
            challenge_token,
            code,
            request,
            response,
            normalized_expected_email,
        )

    result = None

    with platform_transaction() as session:
        live.check_ip_limit(session, request)

        user_id = session.execute(
            text("""
                SELECT user_id
                FROM platform_mfa_challenges
                WHERE id = :id
            """),
            {"id": challenge_id},
        ).scalar_one_or_none()

        if user_id is None:
            raise AuthenticationError("Invalid or expired MFA challenge.")

        user = _platform_user_row(session, user_id, lock=True)
        _require_active_platform_user(user)

        challenge = session.execute(
            text("""
                SELECT *
                FROM platform_mfa_challenges
                WHERE id = :id
                  AND user_id = :user
                FOR UPDATE
            """),
            {"id": challenge_id, "user": user_id},
        ).mappings().one_or_none()

        if (
            challenge is None
            or challenge["consumed_at"] is not None
            or challenge["expires_at"] <= now()
            or challenge["attempts"] >= 5
            or challenge["account_role"] != user["role"]
            or challenge["account_email"].strip().lower()
            != user["email"].strip().lower()
            or (user["locked_until"] and user["locked_until"] > now())
            or not hmac.compare_digest(
                challenge["token_hash"],
                live.token_hash(challenge_token),
            )
        ):
            raise AuthenticationError("Invalid or expired MFA challenge.")

        email_matches = (
            normalized_expected_email is None
            or normalized_expected_email == user["email"].strip().lower()
        )

        codes = None
        valid = False
        failure_reason = "INVALID_MFA"

        if not email_matches:
            valid = False
            failure_reason = "MFA_IDENTITY_MISMATCH"
        elif challenge["purpose"] == "ENROLL":
            step = live.valid_totp_step(
                live.decrypt_secret(challenge["pending_secret_encrypted"]),
                code,
            )
            valid = not user["mfa_enabled"] and step is not None
            if valid:
                session.execute(
                    text("""
                        UPDATE platform_users
                        SET mfa_enabled = TRUE,
                            mfa_secret_encrypted = :secret,
                            mfa_enrolled_at = clock_timestamp(),
                            mfa_setup_expires_at = NULL,
                            mfa_last_step = :step
                        WHERE id = :id
                    """),
                    {
                        "id": user["id"],
                        "secret": bytes(challenge["pending_secret_encrypted"]),
                        "step": step,
                    },
                )
                _revoke_all_platform_sessions_pg(session, user["id"], "mfa_enabled")
                codes = _create_platform_recovery_codes_pg(session, user)
                user = _platform_user_row(session, user["id"], lock=True)
                record_platform_audit(
                    session,
                    actor_id=user["id"],
                    actor_email=user["email"],
                    actor_role=user["role"],
                    action="platform.auth.mfa_enabled",
                    category="SECURITY",
                    target_type="platform_user",
                    target_id=str(user["id"]),
                    target_label=user["email"],
                    outcome="SUCCESS",
                    request=request,
                )
        else:
            valid = _verify_platform_factor_pg(session, user, code)

        if not valid:
            session.execute(
                text("""
                    UPDATE platform_mfa_challenges
                    SET attempts = attempts + 1,
                        consumed_at = CASE
                            WHEN attempts + 1 >= 5 THEN clock_timestamp()
                            ELSE consumed_at
                        END,
                        pending_secret_encrypted = CASE
                            WHEN attempts + 1 >= 5 THEN NULL
                            ELSE pending_secret_encrypted
                        END
                    WHERE id = :id
                """),
                {"id": challenge_id},
            )
            _failed_platform_login(session, user, request, failure_reason)
        else:
            session.execute(
                text("""
                    UPDATE platform_mfa_challenges
                    SET consumed_at = clock_timestamp(),
                        pending_secret_encrypted = NULL
                    WHERE id = :id
                """),
                {"id": challenge_id},
            )
            session.execute(
                text("""
                    UPDATE platform_users
                    SET failed_login_count = 0,
                        locked_until = NULL,
                        last_login_at = clock_timestamp()
                    WHERE id = :id
                """),
                {"id": user["id"]},
            )
            live.record_attempt(session, request, user["email"], True)
            record_platform_audit(
                session,
                actor_id=user["id"],
                actor_email=user["email"],
                actor_role=user["role"],
                action="platform.auth.login",
                category="SECURITY",
                target_type="platform_user",
                target_id=str(user["id"]),
                target_label=user["email"],
                outcome="SUCCESS",
                request=request,
            )
            refresh, payload, expires_at = _issue_platform_session_pg(
                session, user, request
            )
            if codes is not None:
                payload["recovery_codes"] = codes
            result = refresh, payload, expires_at

    if result is None:
        raise AuthenticationError(
            live.MFA_EMAIL_MISMATCH if failure_reason == "MFA_IDENTITY_MISMATCH"
            else "Invalid or expired verification code."
        )

    refresh, payload, expires_at = result
    live.put_cookies(response, refresh, expires_at=expires_at)
    return payload


def _complete_challenge_memory(
    challenge_id: UUID,
    challenge_token: str,
    code: str,
    request,
    response,
    normalized_expected_email: str | None,
):
    with memory_platform_store.lock:
        challenge = memory_platform_store.challenges.get(challenge_id)
        if challenge is None:
            raise AuthenticationError("Invalid or expired MFA challenge.")
        user = memory_platform_store.users.get(challenge.user_id)
        if (
            user is None
            or not user.is_active
            or user.must_change_password
            or challenge.consumed_at is not None
            or challenge.expires_at <= now()
            or challenge.attempts >= 5
            or challenge.account_role != user.role.value
            or challenge.account_email != user.email
            or (user.locked_until and user.locked_until > now())
            or not hmac.compare_digest(
                challenge.token_hash, live.token_hash(challenge_token)
            )
        ):
            raise AuthenticationError("Invalid or expired MFA challenge.")

        codes = None
        valid = False
        email_mismatch = (
            normalized_expected_email is not None
            and normalized_expected_email != user.email
        )
        if email_mismatch:
            valid = False
        elif challenge.purpose == "ENROLL":
            step = live.valid_totp_step(challenge.pending_secret or "", code)
            valid = not user.mfa_enabled and step is not None
            if valid:
                user.mfa_enabled = True
                user.mfa_secret = challenge.pending_secret
                user.mfa_enrolled_at = now()
                user.mfa_last_step = step
                if user.role == PlatformRole.SUPER_ADMIN:
                    codes = [secrets.token_hex(16) for _ in range(10)]
                    user.recovery_code_hashes = {
                        live.token_hash(c) for c in codes
                    }
        else:
            step = (
                live.valid_totp_step(user.mfa_secret or "", code, user.mfa_last_step)
                if user.mfa_enabled and user.mfa_secret
                else None
            )
            if step is not None:
                user.mfa_last_step = step
                valid = True
            elif (
                user.role == PlatformRole.SUPER_ADMIN
                and len(code) == 32
                and live.token_hash(code.lower()) in user.recovery_code_hashes
            ):
                user.recovery_code_hashes.remove(live.token_hash(code.lower()))
                valid = True

        if not valid:
            challenge.attempts += 1
            if challenge.attempts >= 5:
                challenge.consumed_at = now()
                challenge.pending_secret = None
            user.failed_login_count += 1
            if user.failed_login_count >= 5:
                user.locked_until = now() + LOCKOUT_TIMEOUT
            raise AuthenticationError(
                live.MFA_EMAIL_MISMATCH if email_mismatch else "Invalid or expired verification code."
            )

        challenge.consumed_at = now()
        challenge.pending_secret = None
        user.failed_login_count = 0
        user.locked_until = None
        user.last_login_at = now()

        row_id = uuid4()
        family_id = uuid4()
        stamp = now()
        refresh = new_platform_opaque_token(row_id)
        memory_platform_store.sessions[row_id] = MemoryPlatformSession(
            id=row_id,
            user_id=user.id,
            refresh_token_hash=live.token_hash(refresh),
            previous_token_hash=None,
            family_id=family_id,
            user_agent=request.headers.get("user-agent", "")[:256],
            ip_address=live.request_ip(request),
            created_at=stamp,
            last_used_at=stamp,
            idle_expires_at=stamp + IDLE_LIFETIME,
            absolute_expires_at=stamp + SESSION_LIFETIME,
        )
        access = create_platform_access_token(
            user_id=user.id,
            role=user.role.value,
            session_id=family_id,
        )
        memory_platform_store.record_audit(
            actor_id=user.id,
            actor_email=user.email,
            actor_role=user.role.value,
            action="platform.auth.login",
            category="SECURITY",
            target_type="platform_user",
            target_id=str(user.id),
            target_label=user.email,
            outcome="SUCCESS",
        )
        live.put_cookies(response, refresh)
        payload = {
            "access_token": access,
            "token_type": "bearer",
            "user": to_platform_user_response(user),
        }
        if codes is not None:
            payload["recovery_codes"] = codes
        return payload


def validate_platform_session(claims: PlatformTokenClaims) -> None:
    with platform_transaction() as session:
        user = _platform_user_row(session, claims.user_id, lock=True)
        _require_active_platform_user(user)
        if (
            user["role"] != claims.role
            or not user["mfa_enabled"]
            or (
                user["password_changed_at"] is not None
                and claims.issued_at <= user["password_changed_at"]
            )
        ):
            raise AuthenticationError("Session is no longer authorized.")

        timestamp = now()
        idle_lifetime = platform_idle_lifetime(session)
        updated = session.execute(
            text("""
                UPDATE platform_sessions
                SET last_used_at = GREATEST(last_used_at, :timestamp),
                    idle_expires_at = LEAST(
                        absolute_expires_at,
                        :next_idle
                    )
                WHERE user_id = :user
                  AND family_id = :family
                  AND revoked_at IS NULL
                  AND idle_expires_at > :timestamp
                  AND last_used_at > :idle_cutoff
                  AND absolute_expires_at > :timestamp
                RETURNING id
            """),
            {
                "user": claims.user_id,
                "family": claims.session_id,
                "timestamp": timestamp,
                "next_idle": timestamp + idle_lifetime,
                "idle_cutoff": timestamp - idle_lifetime,
            },
        ).scalars().all()
        if len(updated) != 1:
            raise AuthenticationError("Session expired or revoked.")


def get_current_platform_user(token: str) -> tuple[dict | MemoryPlatformUser, PlatformTokenClaims]:
    claims = decode_platform_access_token(token)
    if not persistent():
        with memory_platform_store.lock:
            user = memory_platform_store.users.get(claims.user_id)
            if (
                user is None
                or not user.is_active
                or user.must_change_password
                or not user.mfa_enabled
                or user.role.value != claims.role
                or claims.issued_at <= user.password_changed_at
            ):
                raise AuthenticationError("Authentication credentials are no longer valid.")
            if claims.session_id is not None:
                active = any(
                    s.user_id == user.id
                    and s.family_id == claims.session_id
                    and s.revoked_at is None
                    and s.idle_expires_at > now()
                    and s.absolute_expires_at > now()
                    for s in memory_platform_store.sessions.values()
                )
                if not active:
                    raise AuthenticationError("Session expired or revoked.")
            return replace(user), claims

    with platform_transaction() as session:
        user = _platform_user_row(session, claims.user_id, lock=False)
        _require_active_platform_user(user)
        return user, claims


def refresh_session(request, response, token: str, csrf: str | None):
    row_id = parse_platform_opaque_token(token)

    if not persistent():
        with memory_platform_store.lock:
            stored = memory_platform_store.sessions.get(row_id)
            if (
                stored is None
                or not hmac.compare_digest(
                    stored.refresh_token_hash, live.token_hash(token)
                )
            ):
                raise AuthenticationError("Invalid refresh session.")
            user = memory_platform_store.users.get(stored.user_id)
            if user is None or not user.is_active or not user.mfa_enabled:
                raise AuthenticationError("Invalid refresh session.")
            if stored.revoked_at is not None:
                if stored.revoked_reason == "rotated":
                    for s in memory_platform_store.sessions.values():
                        if s.user_id == user.id and s.family_id == stored.family_id and s.revoked_at is None:
                            s.revoked_at = now()
                            s.revoked_reason = "refresh_reuse"
                raise AuthenticationError("Refresh session expired or revoked.")
            stored.revoked_at = now()
            stored.revoked_reason = "rotated"
            new_id = uuid4()
            stamp = now()
            rotated = new_platform_opaque_token(new_id)
            memory_platform_store.sessions[new_id] = MemoryPlatformSession(
                id=new_id,
                user_id=user.id,
                refresh_token_hash=live.token_hash(rotated),
                previous_token_hash=stored.refresh_token_hash,
                family_id=stored.family_id,
                user_agent=request.headers.get("user-agent", "")[:256],
                ip_address=live.request_ip(request),
                created_at=stamp,
                last_used_at=stamp,
                idle_expires_at=min(stamp + IDLE_LIFETIME, stored.absolute_expires_at),
                absolute_expires_at=stored.absolute_expires_at,
            )
            access = create_platform_access_token(
                user_id=user.id,
                role=user.role.value,
                session_id=stored.family_id,
            )
            live.put_cookies(response, rotated, csrf=csrf)
            return {
                "access_token": access,
                "token_type": "bearer",
                "user": to_platform_user_response(user),
            }

    result = None
    with platform_transaction() as session:
        user_id = session.execute(
            text("SELECT user_id FROM platform_sessions WHERE id = :id"),
            {"id": row_id},
        ).scalar_one_or_none()
        if user_id is None:
            raise AuthenticationError("Invalid refresh session.")

        user = _platform_user_row(session, user_id, lock=True)
        _require_active_platform_user(user)

        stored = session.execute(
            text("""
                SELECT *
                FROM platform_sessions
                WHERE id = :id
                  AND user_id = :user
                FOR UPDATE
            """),
            {"id": row_id, "user": user_id},
        ).mappings().one_or_none()

        if (
            stored is None
            or not hmac.compare_digest(
                stored["refresh_token_hash"], live.token_hash(token)
            )
        ):
            raise AuthenticationError("Invalid refresh session.")

        if stored["revoked_at"] is not None:
            if stored["revoked_reason"] == "rotated":
                _revoke_platform_family_pg(
                    session, user_id, stored["family_id"], "refresh_reuse"
                )
                record_platform_audit(
                    session,
                    actor_id=user["id"],
                    actor_email=user["email"],
                    actor_role=user["role"],
                    action="platform.auth.refresh_reuse",
                    category="SECURITY",
                    target_type="platform_user",
                    target_id=str(user["id"]),
                    target_label=user["email"],
                    outcome="DENIED",
                    request=request,
                )
        elif (
            stored["idle_expires_at"] <= now()
            or stored["last_used_at"] <= now() - platform_idle_lifetime(session)
            or stored["absolute_expires_at"] <= now()
            or not user["mfa_enabled"]
            or (
                user["password_changed_at"]
                and stored["created_at"] <= user["password_changed_at"]
            )
        ):
            _revoke_platform_family_pg(
                session, user_id, stored["family_id"], "session_expired"
            )
        else:
            session.execute(
                text("""
                    UPDATE platform_sessions
                    SET revoked_at = GREATEST(clock_timestamp(), created_at),
                        revoked_reason = 'rotated'
                    WHERE id = :id
                """),
                {"id": row_id},
            )
            result = _issue_platform_session_pg(
                session,
                user,
                request,
                family_id=stored["family_id"],
                absolute_expires_at=stored["absolute_expires_at"],
                previous_hash=stored["refresh_token_hash"],
            )

    if result is None:
        raise AuthenticationError("Refresh session expired or revoked.")

    refresh, payload, expires_at = result
    live.put_cookies(response, refresh, csrf=csrf, expires_at=expires_at)
    return payload


def logout_session(request, response, token: str | None) -> None:
    if token:
        row_id = parse_platform_opaque_token(token)
        if not persistent():
            with memory_platform_store.lock:
                stored = memory_platform_store.sessions.get(row_id)
                if stored and hmac.compare_digest(
                    stored.refresh_token_hash, live.token_hash(token)
                ):
                    for s in memory_platform_store.sessions.values():
                        if s.family_id == stored.family_id and s.revoked_at is None:
                            s.revoked_at = now()
                            s.revoked_reason = "logout"
        else:
            with platform_transaction() as session:
                stored = session.execute(
                    text("""
                        SELECT user_id, refresh_token_hash, family_id
                        FROM platform_sessions
                        WHERE id = :id
                        FOR UPDATE
                    """),
                    {"id": row_id},
                ).mappings().one_or_none()
                if stored and hmac.compare_digest(
                    stored["refresh_token_hash"], live.token_hash(token)
                ):
                    user = _platform_user_row(session, stored["user_id"], lock=False)
                    _revoke_platform_family_pg(
                        session, stored["user_id"], stored["family_id"], "logout"
                    )
                    if user:
                        record_platform_audit(
                            session,
                            actor_id=user["id"],
                            actor_email=user["email"],
                            actor_role=user["role"],
                            action="platform.auth.logout",
                            category="SECURITY",
                            target_type="platform_user",
                            target_id=str(user["id"]),
                            target_label=user["email"],
                            outcome="SUCCESS",
                            request=request,
                        )
    live.clear_cookies(response)


def logout_all_sessions(token: str, request, response) -> None:
    user, _ = get_current_platform_user(token)
    if not persistent():
        with memory_platform_store.lock:
            for s in memory_platform_store.sessions.values():
                if s.user_id == user.id and s.revoked_at is None:
                    s.revoked_at = now()
                    s.revoked_reason = "logout_all"
    else:
        with platform_transaction() as session:
            _revoke_all_platform_sessions_pg(session, user["id"], "logout_all")
            record_platform_audit(
                session,
                actor_id=user["id"],
                actor_email=user["email"],
                actor_role=user["role"],
                action="platform.auth.logout_all",
                category="SECURITY",
                target_type="platform_user",
                target_id=str(user["id"]),
                target_label=user["email"],
                outcome="SUCCESS",
                request=request,
            )
    live.clear_cookies(response)


def list_platform_sessions(token: str) -> list[dict]:
    user, claims = get_current_platform_user(token)
    if not persistent():
        with memory_platform_store.lock:
            items = []
            for s in memory_platform_store.sessions.values():
                if (
                    s.user_id == user.id
                    and s.revoked_at is None
                    and s.idle_expires_at > now()
                    and s.absolute_expires_at > now()
                ):
                    items.append({
                        "id": str(s.family_id),
                        "user_agent": s.user_agent,
                        "ip_address": s.ip_address,
                        "created_at": s.created_at,
                        "last_used_at": s.last_used_at,
                        "idle_expires_at": s.idle_expires_at,
                        "absolute_expires_at": s.absolute_expires_at,
                        "is_current": s.family_id == claims.session_id,
                    })
            return items

    with platform_transaction() as session:
        rows = session.execute(
            text("""
                SELECT
                    family_id AS id,
                    user_agent,
                    host(ip_address) AS ip_address,
                    created_at,
                    last_used_at,
                    idle_expires_at,
                    absolute_expires_at,
                    family_id = :current AS is_current
                FROM platform_sessions
                WHERE user_id = :user
                  AND revoked_at IS NULL
                  AND idle_expires_at > now()
                  AND absolute_expires_at > now()
                ORDER BY last_used_at DESC
            """),
            {"user": user["id"], "current": claims.session_id},
        ).mappings().all()
        return [dict(r) for r in rows]


def revoke_platform_session(token: str, family_id: UUID, request) -> bool:
    user, claims = get_current_platform_user(token)
    if not persistent():
        with memory_platform_store.lock:
            for s in memory_platform_store.sessions.values():
                if s.user_id == user.id and s.family_id == family_id and s.revoked_at is None:
                    s.revoked_at = now()
                    s.revoked_reason = "user_revoked"
        return claims.session_id == family_id

    with platform_transaction() as session:
        _revoke_platform_family_pg(session, user["id"], family_id, "user_revoked")
        record_platform_audit(
            session,
            actor_id=user["id"],
            actor_email=user["email"],
            actor_role=user["role"],
            action="platform.auth.session_revoked",
            category="SECURITY",
            target_type="platform_session",
            target_id=str(family_id),
            outcome="SUCCESS",
            request=request,
        )
    return claims.session_id == family_id


def revoke_other_platform_sessions(token: str, request) -> None:
    user, claims = get_current_platform_user(token)
    if claims.session_id is None:
        raise AuthenticationError("Persistent session required.")
    if not persistent():
        with memory_platform_store.lock:
            for s in memory_platform_store.sessions.values():
                if (
                    s.user_id == user.id
                    and s.family_id != claims.session_id
                    and s.revoked_at is None
                ):
                    s.revoked_at = now()
                    s.revoked_reason = "user_revoked_other"
        return

    with platform_transaction() as session:
        session.execute(
            text("""
                UPDATE platform_sessions
                SET revoked_at = GREATEST(clock_timestamp(), created_at),
                    revoked_reason = 'user_revoked_other'
                WHERE user_id = :user
                  AND family_id <> :current
                  AND revoked_at IS NULL
            """),
            {"user": user["id"], "current": claims.session_id},
        )
        record_platform_audit(
            session,
            actor_id=user["id"],
            actor_email=user["email"],
            actor_role=user["role"],
            action="platform.auth.other_sessions_revoked",
            category="SECURITY",
            target_type="platform_user",
            target_id=str(user["id"]),
            target_label=user["email"],
            outcome="SUCCESS",
            request=request,
        )


def regenerate_platform_recovery_codes(
    token: str,
    password: str,
    code: str,
    request,
    response,
) -> list[str]:
    user, _ = get_current_platform_user(token)
    role_val = user.role.value if isinstance(user, MemoryPlatformUser) else user["role"]
    if role_val != PlatformRole.SUPER_ADMIN.value:
        raise PermissionDeniedError(
            "Recovery codes are restricted to the Super Admin account."
        )

    if not persistent():
        with memory_platform_store.lock:
            current = memory_platform_store.users[user.id]
            step = live.valid_totp_step(
                current.mfa_secret or "", code, current.mfa_last_step
            )
            if not verify_password(password, current.password_hash) or step is None:
                raise AuthenticationError("Password or verification code is invalid.")
            current.mfa_last_step = step
            codes = [secrets.token_hex(16) for _ in range(10)]
            current.recovery_code_hashes = {live.token_hash(c) for c in codes}
            live.clear_cookies(response)
            return codes

    codes = None
    with platform_transaction() as session:
        current = _platform_user_row(session, user["id"], lock=True)
        _require_active_platform_user(current)
        if (
            verify_password(password, current["password_hash"])
            and _verify_platform_factor_pg(
                session, current, code, allow_recovery=False
            )
        ):
            codes = _create_platform_recovery_codes_pg(session, current)
            _revoke_all_platform_sessions_pg(
                session, current["id"], "recovery_codes_regenerated"
            )
            record_platform_audit(
                session,
                actor_id=current["id"],
                actor_email=current["email"],
                actor_role=current["role"],
                action="platform.auth.recovery_codes_regenerated",
                category="SECURITY",
                target_type="platform_user",
                target_id=str(current["id"]),
                target_label=current["email"],
                outcome="SUCCESS",
                request=request,
            )
        else:
            _failed_platform_login(
                session, current, request, "INVALID_SECURITY_VERIFICATION"
            )

    if codes is None:
        raise AuthenticationError("Password or verification code is invalid.")

    live.clear_cookies(response)
    return codes


def complete_platform_temporary_password(body, request=None) -> bool:
    email = str(body.email).strip().lower()
    temp_pw = body.temporary_password.get_secret_value()
    new_pw = body.new_password.get_secret_value()

    if temp_pw == new_pw:
        raise ResourceConflictError("New password must be different.")

    if not persistent():
        with memory_platform_store.lock:
            user = memory_platform_store.find_by_email(email)
            if user is None:
                return False
            if (
                not user.is_active
                or not user.must_change_password
                or not verify_password(temp_pw, user.password_hash)
            ):
                raise AuthenticationError("Invalid temporary credentials.")
            user.password_hash = hash_password(new_pw)
            user.must_change_password = False
            user.password_changed_at = now()
            user.updated_at = now()
            memory_platform_store.record_audit(
                actor_id=user.id,
                actor_email=user.email,
                actor_role=user.role.value,
                action="platform.auth.temporary_password_completed",
                category="SECURITY",
                target_type="platform_user",
                target_id=str(user.id),
                target_label=user.email,
            )
            return True

    identity = find_platform_identity(email)
    if identity is None:
        return False

    with platform_transaction() as session:
        if request is not None:
            live.check_ip_limit(session, request)
        user = _platform_user_row(session, identity["id"], lock=True)
        if (
            user is None
            or not user["is_active"]
            or not user["must_change_password"]
            or (user["locked_until"] and user["locked_until"] > now())
            or not verify_password(temp_pw, user["password_hash"])
        ):
            if user is not None and request is not None:
                _failed_platform_login(
                    session, user, request, "INVALID_TEMP_PASSWORD"
                )
            # Persist attempt accounting before returning the authentication error.
            session.commit()
            raise AuthenticationError("Invalid temporary credentials.")

        session.execute(
            text("""
                UPDATE platform_users
                SET password_hash = :hash,
                    must_change_password = FALSE,
                    password_changed_at = clock_timestamp(),
                    failed_login_count = 0,
                    locked_until = NULL
                WHERE id = :id
            """),
            {"id": user["id"], "hash": hash_password(new_pw)},
        )
        _revoke_all_platform_sessions_pg(session, user["id"], "password_changed")
        record_platform_audit(
            session,
            actor_id=user["id"],
            actor_email=user["email"],
            actor_role=user["role"],
            action="platform.auth.temporary_password_completed",
            category="SECURITY",
            target_type="platform_user",
            target_id=str(user["id"]),
            target_label=user["email"],
            outcome="SUCCESS",
            request=request,
        )
    return True


def change_platform_password(token: str, body, request, response) -> None:
    user, _ = get_current_platform_user(token)
    email = user.email if isinstance(user, MemoryPlatformUser) else user["email"]
    try:
        validate_password_value(body.new_password, email=email)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    old_pw = body.current_password.get_secret_value()
    new_pw = body.new_password.get_secret_value()
    if old_pw == new_pw:
        raise ResourceConflictError("New password must be different.")

    mfa_code = body.mfa_code.get_secret_value() if body.mfa_code else None
    if not mfa_code:
        raise HTTPException(403, "A fresh 6-digit authenticator code is required.")

    if not persistent():
        with memory_platform_store.lock:
            current = memory_platform_store.users[user.id]
            step = live.valid_totp_step(
                current.mfa_secret or "", mfa_code, current.mfa_last_step
            )
            if not verify_password(old_pw, current.password_hash) or step is None:
                raise AuthenticationError("Password or verification code is invalid.")
            current.mfa_last_step = step
            current.password_hash = hash_password(new_pw)
            current.password_changed_at = now()
            current.must_change_password = False
            for s in memory_platform_store.sessions.values():
                if s.user_id == current.id and s.revoked_at is None:
                    s.revoked_at = now()
                    s.revoked_reason = "password_changed"
            live.clear_cookies(response)
            return

    ok = False
    with platform_transaction() as session:
        current = _platform_user_row(session, user["id"], lock=True)
        _require_active_platform_user(current)
        if verify_password(
            old_pw, current["password_hash"]
        ) and _verify_platform_factor_pg(
            session, current, mfa_code, allow_recovery=False
        ):
            session.execute(
                text("""
                    UPDATE platform_users
                    SET password_hash = :hash,
                        password_changed_at = clock_timestamp(),
                        must_change_password = FALSE
                    WHERE id = :id
                """),
                {"id": current["id"], "hash": hash_password(new_pw)},
            )
            _revoke_all_platform_sessions_pg(
                session, current["id"], "password_changed"
            )
            record_platform_audit(
                session,
                actor_id=current["id"],
                actor_email=current["email"],
                actor_role=current["role"],
                action="platform.auth.password_changed",
                category="SECURITY",
                target_type="platform_user",
                target_id=str(current["id"]),
                target_label=current["email"],
                outcome="SUCCESS",
                request=request,
            )
            ok = True
        else:
            _failed_platform_login(
                session, current, request, "INVALID_PASSWORD_CHANGE"
            )

    if not ok:
        raise AuthenticationError("Password or verification code is invalid.")

    live.clear_cookies(response)


def bootstrap_super_admin_account(
    *,
    email: str,
    full_name: str,
    plain_password: str,
) -> PlatformUserResponse:
    """Create the single initial SUPER_ADMIN account securely (never callable publicly)."""
    from pydantic import SecretStr, TypeAdapter, EmailStr

    validated_email = str(TypeAdapter(EmailStr).validate_python(email)).strip().lower()
    cleaned_name = full_name.strip()
    if len(cleaned_name) < 2 or len(cleaned_name) > 150:
        raise ValueError("Full name must contain between 2 and 150 characters.")
    validate_password_value(SecretStr(plain_password), email=validated_email)
    pw_hash = hash_password(plain_password)

    if not persistent():
        with memory_platform_store.lock:
            if any(
                u.role == PlatformRole.SUPER_ADMIN
                for u in memory_platform_store.users.values()
            ):
                raise ResourceConflictError(
                    "Initial SUPER_ADMIN account already exists."
                )
            if memory_platform_store.find_by_email(validated_email) is not None:
                raise ResourceConflictError("Email address is already registered.")
            uid = uuid4()
            user = MemoryPlatformUser(
                id=uid,
                email=validated_email,
                full_name=cleaned_name,
                password_hash=pw_hash,
                role=PlatformRole.SUPER_ADMIN,
                permissions=normalize_platform_permissions([]),
                is_active=True,
                mfa_enabled=False,
            )
            memory_platform_store.users[uid] = user
            memory_platform_store.record_audit(
                actor_id=uid,
                actor_email=validated_email,
                actor_role=PlatformRole.SUPER_ADMIN.value,
                action="platform.bootstrap_super_admin",
                category="SECURITY",
                target_type="platform_user",
                target_id=str(uid),
                target_label=validated_email,
            )
            return to_platform_user_response(user)

    from sqlalchemy.exc import IntegrityError

    try:
        with platform_transaction() as session:
            exists = session.execute(
                text("""
                    SELECT EXISTS(
                        SELECT 1
                        FROM platform_users
                        WHERE role = 'SUPER_ADMIN'
                    )
                """)
            ).scalar_one()
            if exists:
                raise ResourceConflictError(
                    "Initial SUPER_ADMIN account already exists."
                )

            row = session.execute(
                text("""
                    INSERT INTO platform_users (
                        email,
                        full_name,
                        password_hash,
                        role,
                        permissions,
                        is_active,
                        mfa_enabled,
                        must_change_password
                    )
                    VALUES (
                        :email,
                        :full_name,
                        :password_hash,
                        'SUPER_ADMIN',
                        '{}',
                        TRUE,
                        FALSE,
                        FALSE
                    )
                    RETURNING id, email, full_name, role, is_active, created_at
                """),
                {
                    "email": validated_email,
                    "full_name": cleaned_name,
                    "password_hash": pw_hash,
                },
            ).mappings().one()

            record_platform_audit(
                session,
                actor_id=row["id"],
                actor_email=row["email"],
                actor_role="SUPER_ADMIN",
                action="platform.bootstrap_super_admin",
                category="SECURITY",
                target_type="platform_user",
                target_id=str(row["id"]),
                target_label=row["email"],
                outcome="SUCCESS",
                details={"mfa_enrollment_required_on_first_login": True},
            )
            return to_platform_user_response({**dict(row), "has_avatar": False})
    except IntegrityError as exc:
        sqlstate = getattr(exc.orig, "sqlstate", None)
        if sqlstate == "23505":
            raise ResourceConflictError(
                "Initial SUPER_ADMIN already exists or email is already registered."
            ) from None
        raise
