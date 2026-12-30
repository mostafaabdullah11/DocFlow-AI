"""BE-02-E account storage using existing DB-02 tables (no migrations).

All PostgreSQL reads and writes set transaction-local RLS company context.
"""


from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import (
    PermissionDeniedError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.db.session import get_session_factory
from app.core.release_support import (
    notify_user,
    record_audit,
    record_user_update,
)
from app.repositories.auth_repository import FakeAuthRepository
from app.schemas.auth import UserRole
from app.services.auth_service import UserRecord


USER_EDITABLE = frozenset({
    "full_name",
    "phone",
    "theme_preference",
    "role",
    "approval_limit",
    "is_active",
    "password_hash",
    "must_change_password",
    "password_changed_at",
})

SETTINGS_COLUMNS = frozenset({
    "default_currency",
    "dual_approval_threshold",
    "enforce_separation_of_duties",
    "require_2fa_for_privileged",
    "duplicate_window_days",
})


class AccountRepository:

    def __init__(self, auth_repo):

        self.auth_repo = auth_repo

        self.memory = isinstance(
            auth_repo,
            FakeAuthRepository,
        )

        if self.memory:

            if not hasattr(auth_repo, "_account_extensions"):
                auth_repo._account_extensions = {}

        else:

            self.sessions = (
                getattr(auth_repo, "_sessions", None)
                or get_session_factory()
            )

    # ======================================
    # TENANT CONTEXT
    # ======================================

    @staticmethod
    def _tenant(session, company_id: UUID):

        session.execute(
            text("SET LOCAL ROLE docflow_app")
        )

        session.execute(
            text(
                "SELECT set_config('app.company_id', :company_id, true)"
            ),
            {"company_id": str(company_id)},
        )

    def _extras(self, user_id: UUID):

        return self.auth_repo._account_extensions.setdefault(
            user_id,
            {
                "phone": None,
                "theme_preference": "SYSTEM",
                "approval_limit": None,
            },
        )

    # ======================================
    # FIND USER WITHIN COMPANY
    # ======================================

    def user_record(
        self,
        company_id: UUID,
        user_id: UUID,
    ) -> UserRecord | None:

        if self.memory:

            user = self.auth_repo.find_user_by_id(user_id)

            return (
                user
                if user is not None
                and user.company_id == company_id
                else None
            )

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            row = session.execute(
                text("""
                    SELECT id, company_id, full_name, email,
                           password_hash, role, is_active,
                           must_change_password, password_changed_at
                    FROM users
                    WHERE company_id=:cid AND id=:uid
                """),
                {
                    "cid": company_id,
                    "uid": user_id,
                },
            ).mappings().first()

            if row is None:
                return None

            return UserRecord(
                id=UUID(str(row["id"])),
                company_id=UUID(str(row["company_id"])),
                full_name=row["full_name"],
                email=row["email"],
                password_hash=row["password_hash"],
                role=UserRole(row["role"]),
                is_active=row["is_active"],
                must_change_password=row["must_change_password"],
                password_changed_at=row["password_changed_at"],
            )

    # ======================================
    # USER PROFILE
    # ======================================

    def profile(self, company_id: UUID, user_id: UUID):

        if self.memory:

            user = self.user_record(company_id, user_id)

            if user is None:
                raise ResourceNotFoundError("User")

            extras = self._extras(user_id)

            return {
                "id": user.id,
                "full_name": user.full_name,
                "email": user.email,
                "role": user.role,
                "phone": extras["phone"],
                "theme_preference": extras["theme_preference"],
                "must_change_password": user.must_change_password,
            }

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            row = session.execute(
                text("""
                    SELECT id, full_name, email, role,
                           phone, theme_preference,
                           must_change_password
                    FROM users
                    WHERE company_id=:cid AND id=:uid
                """),
                {
                    "cid": company_id,
                    "uid": user_id,
                },
            ).mappings().first()

            if row is None:
                raise ResourceNotFoundError("User")

            return dict(row)

    # ======================================
    # UPDATE USER
    # ======================================

    def update_user(
        self,
        company_id: UUID,
        user_id: UUID,
        *,
        revoke_reason=None,
        actor_id=None,
        **updates,
    ):

        if not updates or not set(updates) <= USER_EDITABLE:
            raise ValueError("Unsupported user field")

        if self.memory:

            with self.auth_repo._lock:

                user = self.user_record(company_id, user_id)

                if user is None:
                    raise ResourceNotFoundError("User")

                changes = {
                    k: v
                    for k, v in updates.items()
                    if k in UserRecord.__dataclass_fields__
                }

                if changes:

                    self.auth_repo._users[user_id] = replace(
                        user,
                        **changes,
                    )

                self._extras(user_id).update({
                    k: v
                    for k, v in updates.items()
                    if k not in changes
                })

            if revoke_reason:

                self.revoke_sessions(
                    company_id,
                    user_id,
                    revoke_reason,
                )

            return

        values = {
            k: (v.value if isinstance(v, UserRole) else v)
            for k, v in updates.items()
        }

        query = "UPDATE users SET " + ", ".join(
            f"{k}=:{k}" for k in sorted(values)
        )

        query += " WHERE company_id=:cid AND id=:uid"

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            before = session.execute(
                text("""
                    SELECT role, approval_limit, is_active
                    FROM users
                    WHERE company_id=:cid
                      AND id=:uid
                    FOR UPDATE
                """),
                {
                    "cid": company_id,
                    "uid": user_id,
                },
            ).mappings().first()

            if before is None:
                raise ResourceNotFoundError("User")

            result = session.execute(
                text(query),
                {
                    **values,
                    "cid": company_id,
                    "uid": user_id,
                },
            )

            if result.rowcount != 1:
                raise ResourceNotFoundError("User")

            if revoke_reason:

                self._revoke(
                    session,
                    company_id,
                    user_id,
                    revoke_reason,
                )

            record_user_update(
                session,
                company_id,
                actor_id,
                user_id,
                dict(before),
                updates,
                revoke_reason,
            )

    # ======================================
    # COMPANY INFORMATION
    # ======================================

    def company(self, company_id: UUID):

        if self.memory:

            company = self.auth_repo._companies.get(company_id)

            if company is None:
                raise ResourceNotFoundError("Company")

            return {
                "id": company.id,
                "name": company.name,
            }

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            row = session.execute(
                text("""
                    SELECT id, name
                    FROM companies
                    WHERE id=:cid
                """),
                {"cid": company_id},
            ).mappings().first()

            if row is None:
                raise ResourceNotFoundError("Company")

            return dict(row)

    # ======================================
    # RENAME COMPANY
    # ======================================

    def rename_company(
        self,
        company_id: UUID,
        name: str,
        actor_id=None,
    ):

        if self.memory:

            with self.auth_repo._lock:

                company = self.auth_repo._companies.get(company_id)

                if company is None:
                    raise ResourceNotFoundError("Company")

                self.auth_repo._companies[company_id] = replace(
                    company,
                    name=name,
                )

            return

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            result = session.execute(
                text("""
                    UPDATE companies
                    SET name=:name
                    WHERE id=:cid
                """),
                {
                    "name": name,
                    "cid": company_id,
                },
            )

            if result.rowcount != 1:
                raise ResourceNotFoundError("Company")

            if actor_id is not None:

                record_audit(
                    session,
                    company_id,
                    actor_id,
                    "company.rename",
                    "company",
                    company_id,
                    {"changed_fields": ["name"]},
                )

    # ======================================
    # COMPANY SETTINGS
    # ======================================

    def company_settings(self, company_id: UUID):

        if self.memory:

            if not hasattr(self.auth_repo, "_company_settings"):
                self.auth_repo._company_settings = {}

            settings = self.auth_repo._company_settings.setdefault(
                company_id,
                {
                    "default_currency": "EGP",
                    "dual_approval_threshold": Decimal("100000.00"),
                    # Opt-in, as in PostgreSQL (migration 147).
                    "enforce_separation_of_duties": False,
                    "require_2fa_for_privileged": True,
                    "duplicate_window_days": 90,
                },
            )

            return {
                "company_id": company_id,
                **settings,
            }

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            row = session.execute(
                text("""
                    SELECT company_id, default_currency,
                           dual_approval_threshold,
                           enforce_separation_of_duties,
                           require_2fa_for_privileged,
                           duplicate_window_days
                    FROM company_settings
                    WHERE company_id=:cid
                """),
                {"cid": company_id},
            ).mappings().first()

            if row is None:
                raise ResourceNotFoundError("Company settings")

            return dict(row)

    # ======================================
    # UPDATE COMPANY SETTINGS
    # ======================================

    def update_company_settings(
        self,
        company_id,
        actor_id,
        changes,
    ):

        if not changes or set(changes) != SETTINGS_COLUMNS:
            raise ValueError("Unexpected company settings")

        if self.memory:

            self.company_settings(company_id)

            self.auth_repo._company_settings[company_id].update(
                changes
            )

            return

        assignments = ", ".join(
            f"{k}=:{k}"
            for k in sorted(SETTINGS_COLUMNS)
        )

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            result = session.execute(
                text(
                    f"UPDATE company_settings SET {assignments}, "
                    "updated_by=:actor, updated_at=now() "
                    "WHERE company_id=:cid"
                ),
                {
                    **changes,
                    "cid": company_id,
                    "actor": actor_id,
                },
            )

            if result.rowcount != 1:
                raise ResourceNotFoundError("Company settings")

            record_audit(
                session,
                company_id,
                actor_id,
                "company.settings_changed",
                "company",
                company_id,
                {"changed_fields": sorted(changes)},
            )

    # ======================================
    # NOTIFICATION PREFERENCES
    # ======================================

    def notification_preferences(self, company_id, user_id):

        if self.memory:

            if not hasattr(
                self.auth_repo,
                "_notification_preferences",
            ):
                self.auth_repo._notification_preferences = {}

            return sorted(
                (
                    {
                        "event_code": key[2],
                        "in_app_enabled": value,
                    }
                    for key, value in
                    self.auth_repo._notification_preferences.items()
                    if key[:2] == (company_id, user_id)
                ),
                key=lambda item: item["event_code"],
            )

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            rows = session.execute(
                text("""
                    SELECT event_code, in_app_enabled
                    FROM user_notification_preferences
                    WHERE company_id=:cid AND user_id=:uid
                    ORDER BY event_code
                """),
                {
                    "cid": company_id,
                    "uid": user_id,
                },
            ).mappings().all()

            return [dict(row) for row in rows]

    # ======================================
    # UPDATE NOTIFICATION PREFERENCES
    # ======================================

    def set_notification_preference(
        self,
        company_id,
        user_id,
        event_code,
        enabled,
    ):

        if self.memory:

            self.notification_preferences(company_id, user_id)

            self.auth_repo._notification_preferences[
                (company_id, user_id, event_code)
            ] = enabled

            return

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            session.execute(
                text("""
                    INSERT INTO user_notification_preferences(
                        company_id,
                        user_id,
                        event_code,
                        in_app_enabled
                    )
                    VALUES (:cid, :uid, :event, :enabled)
                    ON CONFLICT (company_id, user_id, event_code)
                    DO UPDATE SET
                        in_app_enabled=EXCLUDED.in_app_enabled
                """),
                {
                    "cid": company_id,
                    "uid": user_id,
                    "event": event_code,
                    "enabled": enabled,
                },
            )

    # ======================================
    # SESSION REVOCATION
    # ======================================

    @staticmethod
    def _revoke(session, company_id, user_id, reason):

        session.execute(
            text("""
                UPDATE user_sessions
                SET revoked_at=now(),
                    revoked_reason=:reason
                WHERE company_id=:cid
                  AND user_id=:uid
                  AND revoked_at IS NULL
            """),
            {
                "cid": company_id,
                "uid": user_id,
                "reason": reason,
            },
        )

    def revoke_sessions(
        self,
        company_id,
        user_id,
        reason="account_changed",
    ):

        if self.memory:

            from app.api.auth import _dev_sessions

            _dev_sessions.revoke_user(user_id)

            return

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            self._revoke(
                session,
                company_id,
                user_id,
                reason,
            )

    # ======================================
    # OWNERSHIP TRANSFER
    # ======================================

    def transfer_ownership(
        self,
        company_id: UUID,
        old_id: UUID,
        new_id: UUID,
    ):

        if old_id == new_id:

            raise ResourceConflictError(
                "New owner must be a different user."
            )

        if self.memory:

            with self.auth_repo._lock:

                old = self.user_record(company_id, old_id)

                new = self.user_record(company_id, new_id)

                if (
                    old is None
                    or new is None
                    or old.role != UserRole.OWNER
                    or new.role != UserRole.ADMIN
                    or not old.is_active
                    or not new.is_active
                    or old.must_change_password
                    or new.must_change_password
                ):

                    raise ResourceConflictError(
                        "Ownership transfer is not permitted."
                    )

                revoked_at = datetime.now(timezone.utc)

                self.auth_repo._users[old_id] = replace(
                    old,
                    role=UserRole.ADMIN,
                    password_changed_at=revoked_at,
                )

                self.auth_repo._users[new_id] = replace(
                    new,
                    role=UserRole.OWNER,
                    password_changed_at=revoked_at,
                )

            self.revoke_sessions(
                company_id,
                old_id,
                "ownership_transfer",
            )

            self.revoke_sessions(
                company_id,
                new_id,
                "ownership_transfer",
            )

            return

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            # Lock the company to serialize ownership transfers.

            company_lock = session.execute(
                text("""
                    SELECT id
                    FROM companies
                    WHERE id=:cid
                    FOR UPDATE
                """),
                {"cid": company_id},
            ).first()

            if company_lock is None:
                raise ResourceNotFoundError("Company")

            rows = session.execute(
                text("""
                    SELECT id, role, is_active, must_change_password
                    FROM users
                    WHERE company_id=:cid
                      AND id IN (:old, :new)
                    FOR UPDATE
                """),
                {
                    "cid": company_id,
                    "old": old_id,
                    "new": new_id,
                },
            ).mappings().all()

            by_id = {
                UUID(str(row["id"])): row
                for row in rows
            }

            old = by_id.get(old_id)
            new = by_id.get(new_id)

            if (
                old is None
                or new is None
                or old["role"] != "OWNER"
                or new["role"] != "ADMIN"
                or not old["is_active"]
                or not new["is_active"]
                or old["must_change_password"]
                or new["must_change_password"]
            ):

                raise ResourceConflictError(
                    "Ownership transfer is not permitted."
                )

            # Demote the previous owner first.
            # Both changes belong to the same transaction.

            session.execute(
                text("""
                    UPDATE users
                    SET role='ADMIN',
                        password_changed_at=now()
                    WHERE company_id=:cid AND id=:uid
                """),
                {
                    "cid": company_id,
                    "uid": old_id,
                },
            )

            session.execute(
                text("""
                    UPDATE users
                    SET role='OWNER',
                        password_changed_at=now()
                    WHERE company_id=:cid AND id=:uid
                """),
                {
                    "cid": company_id,
                    "uid": new_id,
                },
            )

            self._revoke(
                session,
                company_id,
                old_id,
                "ownership_transfer",
            )

            self._revoke(
                session,
                company_id,
                new_id,
                "ownership_transfer",
            )

            record_audit(
                session=session,
                company=company_id,
                actor=old_id,
                actor_role="OWNER",
                action="company.ownership_transferred",
                entity="company",
                entity_id=company_id,
                details={
                    "changed_fields": ["role"],
                },
            )

            for user_id in (old_id, new_id):

                notify_user(
                    session,
                    company_id,
                    user_id,
                    "N10",
                    "role_changed",
                )

    # ======================================
    # CREATE TEMPORARY EMPLOYEE
    # ======================================

    def create_temporary_employee(
        self,
        company_id,
        full_name,
        email,
        password_hash,
    ):

        if self.memory:

            user = self.auth_repo.create_employee(
                company_id,
                full_name,
                email,
                password_hash,
            )

            self.update_user(
                company_id,
                user.id,
                must_change_password=True,
            )

            return self.user_record(
                company_id,
                user.id,
            )

        user_id = uuid4()

        try:

            with self.sessions.begin() as session:

                self._tenant(session, company_id)

                session.execute(
                    text("""
                        INSERT INTO users(
                            id,
                            company_id,
                            full_name,
                            email,
                            password_hash,
                            role,
                            is_active,
                            must_change_password
                        )
                        VALUES (
                            :uid,
                            :cid,
                            :name,
                            :email,
                            :password,
                            'EMPLOYEE',
                            TRUE,
                            TRUE
                        )
                    """),
                    {
                        "uid": user_id,
                        "cid": company_id,
                        "name": full_name,
                        "email": email,
                        "password": password_hash,
                    },
                )

        except IntegrityError as exc:

            if getattr(exc.orig, "sqlstate", None) == "23505":

                raise ResourceConflictError(
                    "Email address is already registered."
                ) from exc

            raise

        return self.user_record(
            company_id,
            user_id,
        )

    # ======================================
    # EMPLOYEE DETAILS
    # ======================================

    def get_user(
        self,
        company_id: UUID,
        user_id: UUID,
    ):

        if self.memory:

            with self.auth_repo._lock:

                user = self.user_record(
                    company_id,
                    user_id,
                )

                if user is None:
                    return None

                extras = self._extras(user_id)

                return {
                    "id": user.id,
                    "company_id": user.company_id,
                    "full_name": user.full_name,
                    "email": user.email,
                    "role": user.role,
                    "is_active": user.is_active,
                    "approval_limit": extras["approval_limit"],
                    "phone": extras["phone"],
                    "must_change_password": user.must_change_password,
                    "created_at": user.created_at,
                }

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            row = session.execute(
                text("""
                    SELECT id, company_id, full_name,
                           email, role, is_active,
                           approval_limit, phone,
                           must_change_password,
                           created_at
                    FROM users
                    WHERE company_id = :cid
                      AND id = :uid
                      AND removed_at IS NULL
                """),
                {
                    "cid": company_id,
                    "uid": user_id,
                },
            ).mappings().first()

            return dict(row) if row else None

    # ======================================
    # EMPLOYEE SEARCH, FILTERS AND PAGINATION
    # ======================================

    def list_users(
        self,
        company_id: UUID,
        search: str | None = None,
        role: UserRole | None = None,
        is_active: bool | None = None,
        offset: int = 0,
        limit: int = 20,
    ):

        if offset < 0:
            raise ValueError("Offset cannot be negative.")

        if not 1 <= limit <= 100:
            raise ValueError("Limit must be between 1 and 100.")

        if search:
            search = search.strip()

        if self.memory:

            with self.auth_repo._lock:

                items = [
                    self.get_user(company_id, user.id)
                    for user in self.auth_repo._users.values()
                    if user.company_id == company_id
                ]

                items = [
                    item for item in items
                    if item is not None
                ]

            if search:

                term = search.casefold()

                items = [
                    item for item in items
                    if term in item["full_name"].casefold()
                    or term in item["email"].casefold()
                ]

            if role is not None:

                items = [
                    item for item in items
                    if item["role"] == role
                ]

            if is_active is not None:

                items = [
                    item for item in items
                    if item["is_active"] == is_active
                ]

            items.sort(
                key=lambda item: (
                    item["full_name"].lower(),
                    str(item["id"]),
                )
            )

            return items[offset:offset + limit], len(items)

        conditions = ["company_id = :cid", "removed_at IS NULL"]

        params = {"cid": company_id}

        if search:

            conditions.append(
                "(strpos(lower(full_name), lower(:search)) > 0 "
                "OR strpos(lower(email), lower(:search)) > 0)"
            )

            params["search"] = search

        if role is not None:

            conditions.append("role = :role")

            params["role"] = (
                role.value if isinstance(role, UserRole) else role
            )

        if is_active is not None:

            conditions.append("is_active = :active")

            params["active"] = is_active

        where = " AND ".join(conditions)

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            total = session.execute(
                text(f"""
                    SELECT COUNT(*)
                    FROM users
                    WHERE {where}
                """),
                params,
            ).scalar_one()

            rows = session.execute(
                text(f"""
                    SELECT id, company_id, full_name,
                           email, role, is_active,
                           approval_limit, phone,
                           must_change_password,
                           created_at
                    FROM users
                    WHERE {where}
                    ORDER BY lower(full_name), id
                    OFFSET :offset
                    LIMIT :limit
                """),
                {
                    **params,
                    "offset": offset,
                    "limit": limit,
                },
            ).mappings().all()

            return [dict(row) for row in rows], total

    # ======================================
    # EMPLOYEE MANAGEMENT WRITE OPERATIONS
    # ======================================

    @staticmethod
    def _validate_employee_role(actor, role, approval_limit):

        if role == UserRole.OWNER:
            raise PermissionDeniedError(
                "Use the ownership transfer endpoint."
            )

        if (
            role == UserRole.ADMIN
            and actor.role != UserRole.OWNER
        ):
            raise PermissionDeniedError(
                "Only the owner can manage administrators."
            )

        if role == UserRole.MANAGER:
            if approval_limit is None or approval_limit < 0:
                raise ResourceConflictError(
                    "Managers require a valid approval limit."
                )

        elif approval_limit is not None:
            raise ResourceConflictError(
                "Approval limits apply only to managers."
            )

    @staticmethod
    def _validate_management_actor(actor, current_actor):

        if (
            current_actor is None
            or not current_actor.is_active
            or current_actor.role != actor.role
            or current_actor.role not in {
                UserRole.OWNER,
                UserRole.ADMIN,
            }
        ):
            raise PermissionDeniedError()

    @staticmethod
    def _validate_management_target(actor, target):

        if target is None:
            raise ResourceNotFoundError("User")

        if target.role == UserRole.OWNER:
            raise PermissionDeniedError(
                "The owner cannot be modified here."
            )

        if (
            target.role == UserRole.ADMIN
            and actor.role != UserRole.OWNER
        ):
            raise PermissionDeniedError(
                "Only the owner can manage administrators."
            )

    # ======================================
    # CREATE EMPLOYEE
    # ======================================

    def create_user(
        self,
        *,
        actor,
        full_name,
        email,
        password_hash,
        role,
        approval_limit=None,
    ):

        company_id = actor.company_id
        email = email.strip().lower()

        self._validate_employee_role(
            actor,
            role,
            approval_limit,
        )

        if self.memory:

            with self.auth_repo._lock:

                current_actor = self.user_record(
                    company_id,
                    actor.id,
                )

                self._validate_management_actor(
                    actor,
                    current_actor,
                )

                user = self.auth_repo.create_employee(
                    company_id,
                    full_name,
                    email,
                    password_hash,
                )

                self.auth_repo._users[user.id] = replace(
                    user,
                    role=role,
                    must_change_password=True,
                    password_changed_at=datetime.now(
                        timezone.utc
                    ),
                )

                self._extras(user.id)[
                    "approval_limit"
                ] = approval_limit

                return self.get_user(
                    company_id,
                    user.id,
                )

        user_id = uuid4()

        try:

            with self.sessions.begin() as session:

                self._tenant(session, company_id)

                self._lock_management_actor(
                    session,
                    actor,
                )

                row = session.execute(
                    text("""
                        INSERT INTO users (
                            id,
                            company_id,
                            full_name,
                            email,
                            password_hash,
                            role,
                            approval_limit,
                            is_active,
                            must_change_password,
                            password_changed_at
                        )
                        VALUES (
                            :uid,
                            :cid,
                            :name,
                            :email,
                            :password,
                            :role,
                            :approval_limit,
                            TRUE,
                            TRUE,
                            now()
                        )
                        RETURNING
                            id,
                            company_id,
                            full_name,
                            email,
                            role,
                            approval_limit,
                            phone,
                            is_active,
                            must_change_password,
                            created_at
                    """),
                    {
                        "uid": user_id,
                        "cid": company_id,
                        "name": full_name,
                        "email": email,
                        "password": password_hash,
                        "role": role.value,
                        "approval_limit": approval_limit,
                    },
                ).mappings().one()

                record_audit(
                    session=session,
                    company=company_id,
                    actor=actor.id,
                    actor_role=actor.role,
                    action="user.create",
                    entity="user",
                    entity_id=row["id"],
                    details={
                        "changed_fields": [
                            "role",
                            "approval_limit",
                        ],
                    },
                )

                return dict(row)

        except IntegrityError as exc:

            if getattr(
                exc.orig,
                "sqlstate",
                None,
            ) == "23505":

                raise ResourceConflictError(
                    "Email address is already registered."
                ) from exc

            raise

    # ======================================
    # LOCK AND VALIDATE ACTOR
    # ======================================

    def _lock_management_actor(self, session, actor):

        from types import SimpleNamespace

        company = session.execute(
            text("""
                SELECT id
                FROM companies
                WHERE id = :cid
                FOR UPDATE
            """),
            {
                "cid": actor.company_id,
            },
        ).first()

        if company is None:
            raise ResourceNotFoundError("Company")

        row = session.execute(
            text("""
                SELECT id, role, is_active
                FROM users
                WHERE company_id = :cid
                  AND id = :uid
                FOR UPDATE
            """),
            {
                "cid": actor.company_id,
                "uid": actor.id,
            },
        ).mappings().first()

        current_actor = None

        if row is not None:

            current_actor = SimpleNamespace(
                id=row["id"],
                role=UserRole(row["role"]),
                is_active=row["is_active"],
            )

        self._validate_management_actor(
            actor,
            current_actor,
        )

    # ======================================
    # PREPARE EMPLOYEE CHANGES
    # ======================================

    def _prepare_employee_changes(
        self,
        actor,
        target,
        changes,
    ):

        changes = dict(changes)

        if actor.id == target.id and (
            {"role", "approval_limit", "is_active",
             "password_hash"} & changes.keys()
        ):
            raise PermissionDeniedError(
                "You cannot modify your own security settings here."
            )

        role = changes.get(
            "role",
            target.role,
        )

        approval_limit = changes.get(
            "approval_limit",
            target.approval_limit,
        )

        if (
            "role" in changes
            and role != UserRole.MANAGER
            and "approval_limit" not in changes
        ):
            approval_limit = None
            changes["approval_limit"] = None

        self._validate_employee_role(
            actor,
            role,
            approval_limit,
        )

        security_fields = {
            "role",
            "approval_limit",
            "is_active",
            "password_hash",
        }

        revoke = bool(
            security_fields & changes.keys()
        )

        if revoke:

            changes["password_changed_at"] = (
                datetime.now(timezone.utc)
            )

        return changes, revoke

    # ======================================
    # UPDATE EMPLOYEE
    # ======================================

    def update_employee(
        self,
        *,
        actor,
        user_id,
        changes,
    ):

        from types import SimpleNamespace

        company_id = actor.company_id

        allowed = {
            "full_name",
            "role",
            "approval_limit",
            "is_active",
            "password_hash",
            "must_change_password",
        }

        if not changes or not set(changes) <= allowed:

            raise ValueError(
                "Unsupported employee fields."
            )

        if self.memory:

            with self.auth_repo._lock:

                current_actor = self.user_record(
                    company_id,
                    actor.id,
                )

                self._validate_management_actor(
                    actor,
                    current_actor,
                )

                record = self.get_user(
                    company_id,
                    user_id,
                )

                target = (
                    SimpleNamespace(**record)
                    if record is not None
                    else None
                )

                self._validate_management_target(
                    actor,
                    target,
                )

                updates, revoke = (
                    self._prepare_employee_changes(
                        actor,
                        target,
                        changes,
                    )
                )

                self.update_user(
                    company_id,
                    user_id,
                    revoke_reason=(
                        "employee_security_changed"
                        if revoke
                        else None
                    ),
                    **updates,
                )

                return self.get_user(
                    company_id,
                    user_id,
                )

        with self.sessions.begin() as session:

            self._tenant(session, company_id)

            self._lock_management_actor(
                session,
                actor,
            )

            row = session.execute(
                text("""
                    SELECT
                        id,
                        role,
                        approval_limit,
                        is_active
                    FROM users
                    WHERE company_id = :cid
                      AND id = :uid
                      AND removed_at IS NULL
                    FOR UPDATE
                """),
                {
                    "cid": company_id,
                    "uid": user_id,
                },
            ).mappings().first()

            target = None

            if row is not None:

                target = SimpleNamespace(
                    id=row["id"],
                    role=UserRole(row["role"]),
                    approval_limit=row["approval_limit"],
                    is_active=row["is_active"],
                )

            self._validate_management_target(
                actor,
                target,
            )

            updates, revoke = (
                self._prepare_employee_changes(
                    actor,
                    target,
                    changes,
                )
            )

            values = {
                key: (
                    value.value
                    if isinstance(value, UserRole)
                    else value
                )
                for key, value in updates.items()
            }

            assignments = ", ".join(
                f"{key} = :{key}"
                for key in sorted(values)
            )

            updated = session.execute(
                text(f"""
                    UPDATE users
                    SET {assignments}
                    WHERE company_id = :cid
                      AND id = :uid
                    RETURNING
                        id,
                        company_id,
                        full_name,
                        email,
                        role,
                        approval_limit,
                        phone,
                        is_active,
                        must_change_password,
                        created_at
                """),
                {
                    **values,
                    "cid": company_id,
                    "uid": user_id,
                },
            ).mappings().one()

            if revoke:

                self._revoke(
                    session,
                    company_id,
                    user_id,
                    "employee_security_changed",
                )

            record_user_update(
                session,
                company_id,
                actor.id,
                user_id,
                dict(row),
                updates,
                "employee_security_changed" if revoke else None,
            )

            return dict(updated)

    # ======================================
    # ACTIVATE / DEACTIVATE EMPLOYEE
    # ======================================

    def set_active(
        self,
        *,
        actor,
        user_id,
        is_active,
    ):

        return self.update_employee(
            actor=actor,
            user_id=user_id,
            changes={
                "is_active": is_active,
            },
        )

    # ======================================
    # RESET EMPLOYEE PASSWORD
    # ======================================

    def reset_password(
        self,
        *,
        actor,
        user_id,
        password_hash,
    ):

        return self.update_employee(
            actor=actor,
            user_id=user_id,
            changes={
                "password_hash": password_hash,
                "must_change_password": True,
            },
        )
