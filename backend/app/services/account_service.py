
"""BE-02-E rules: company scope, owner/admin boundaries and lifecycle."""

from datetime import datetime, timezone

from app.core.exceptions import (
    AuthenticationError,
    PermissionDeniedError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.core.permissions import check_permission
from app.core.security import (
    hash_password,
    verify_password,
)
from app.repositories.account_repository import AccountRepository
from app.schemas.auth import UserRole


# ==========================================
# MANDATORY SECURITY NOTIFICATIONS
# ==========================================

MANDATORY_EVENT_CODES = frozenset({
    "SECURITY_LOGIN",
    "SECURITY_PASSWORD_CHANGED",
    "SECURITY_MFA",
    "SECURITY_ACCOUNT_LOCKED",
})


# ==========================================
# ACCOUNT SERVICE
# ==========================================

class AccountService:

    def __init__(
        self,
        repository: AccountRepository,
        auth_repository,
    ):

        self.store = repository
        self.auth = auth_repository

    # ======================================
    # INTERNAL SECURITY HELPERS
    # ======================================

    def _target(self, actor, user_id):

        target = self.store.user_record(
            actor.company_id,
            user_id,
        )

        if (
            target is None
            or target.company_id != actor.company_id
        ):
            raise ResourceNotFoundError("User")

        return target

    @staticmethod
    def _active(actor):

        if not actor.is_active:
            raise AuthenticationError(
                "Account disabled."
            )

    # ======================================
    # PERSONAL PROFILE
    # ======================================

    def profile(self, actor):

        self._active(actor)

        return self.store.profile(
            actor.company_id,
            actor.id,
        )

    def update_profile(self, actor, body):

        self._active(actor)

        changes = body.model_dump(
            exclude_unset=True
        )

        if not changes:
            raise ResourceConflictError(
                "No profile changes supplied."
            )

        self.store.update_user(
            actor.company_id,
            actor.id,
            actor_id=actor.id,
            **changes,
        )

        return self.profile(actor)

    # ======================================
    # CHANGE PASSWORD
    # ======================================

    def change_password(self, actor, old, new):

        self._active(actor)

        if not verify_password(
            old,
            actor.password_hash,
        ):
            raise AuthenticationError(
                "Current password is incorrect."
            )

        if old == new:
            raise ResourceConflictError(
                "New password must be different."
            )

        self.store.update_user(
            actor.company_id,
            actor.id,
            actor_id=actor.id,
            password_hash=hash_password(new),
            must_change_password=False,
            password_changed_at=datetime.now(
                timezone.utc
            ),
            revoke_reason="password_changed",
        )

    # ======================================
    # COMPANY INFORMATION
    # ======================================

    def company(self, actor):

        self._active(actor)

        return self.store.company(
            actor.company_id
        )

    def rename_company(self, actor, body):

        self._active(actor)

        check_permission(
            actor.role,
            "company:settings",
        )

        self.store.rename_company(
            actor.company_id,
            body.name,
            actor_id=actor.id,
        )

        return self.company(actor)

    # ======================================
    # COMPANY SETTINGS
    # ======================================

    def company_settings(self, actor):

        self._active(actor)
        check_permission(actor.role, "company:settings")

        return self.store.company_settings(
            actor.company_id
        )

    def update_company_settings(self, actor, body):

        self._active(actor)

        check_permission(
            actor.role,
            "company:settings",
        )

        self.store.update_company_settings(
            actor.company_id,
            actor.id,
            body.model_dump(),
        )

        return self.company_settings(actor)

    # ======================================
    # NOTIFICATION PREFERENCES
    # ======================================

    def notification_preferences(self, actor):

        self._active(actor)

        return self.store.notification_preferences(
            actor.company_id,
            actor.id,
        )

    def set_notification_preference(self, actor, body):

        self._active(actor)

        if (
            body.event_code.startswith("SECURITY_")
            or body.event_code in MANDATORY_EVENT_CODES
        ) and not body.in_app_enabled:

            raise PermissionDeniedError(
                "Security notifications cannot be disabled."
            )

        self.store.set_notification_preference(
            actor.company_id,
            actor.id,
            body.event_code,
            body.in_app_enabled,
        )

        return body

    # ======================================
    # EMPLOYEE STATUS MANAGEMENT
    # ======================================

    def change_status(self, actor, user_id, active):

        self._active(actor)

        check_permission(
            actor.role,
            "users:manage",
        )

        target = self._target(
            actor,
            user_id,
        )

        if (
            target.id == actor.id
            or target.role == UserRole.OWNER
        ):

            raise PermissionDeniedError(
                "Cannot deactivate yourself or the owner."
            )

        if (
            target.role == UserRole.ADMIN
            and actor.role != UserRole.OWNER
        ):

            raise PermissionDeniedError(
                "Only OWNER can manage admins."
            )

        self.store.update_user(
            actor.company_id,
            target.id,
            actor_id=actor.id,
            is_active=active,
            revoke_reason=(
                "account_deactivated"
                if not active else None
            ),
        )

        return self.store.profile(
            actor.company_id,
            target.id,
        )

    # ======================================
    # EMPLOYEE ROLE MANAGEMENT
    # ======================================

    def change_role(
        self,
        actor,
        user_id,
        role,
        approval_limit,
    ):

        self._active(actor)

        check_permission(
            actor.role,
            "users:manage",
        )

        target = self._target(
            actor,
            user_id,
        )

        if (
            target.id == actor.id
            or target.role == UserRole.OWNER
            or role == UserRole.OWNER
        ):

            raise PermissionDeniedError(
                "Owner changes require the transfer endpoint."
            )

        if (
            target.role == UserRole.ADMIN
            or role == UserRole.ADMIN
        ) and actor.role != UserRole.OWNER:

            raise PermissionDeniedError(
                "Only OWNER may manage administrator roles."
            )

        if (
            role == UserRole.MANAGER
            and approval_limit is None
        ):

            raise ResourceConflictError(
                "Managers require an approval limit."
            )

        self.store.update_user(
            actor.company_id,
            target.id,
            actor_id=actor.id,
            role=role,
            approval_limit=(
                approval_limit
                if role == UserRole.MANAGER else None
            ),
            revoke_reason="role_changed",
        )

        return self.store.profile(
            actor.company_id,
            target.id,
        )

    # ======================================
    # OWNERSHIP TRANSFER
    # ======================================

    def transfer_ownership(
        self,
        actor,
        new_id,
        current_password,
        mfa_code,
    ):

        from app.api.auth import (
            _dev_mfa,
            _require_dev_sessions,
        )
        from app.services.mfa_service import MFAError

        self._active(actor)

        check_permission(
            actor.role,
            "company:transfer_ownership",
        )

        current_actor = self._target(
            actor,
            actor.id,
        )

        if (
            not current_actor.is_active
            or current_actor.role != UserRole.OWNER
            or current_actor.must_change_password
        ):

            raise PermissionDeniedError(
                "Only an active company owner can transfer ownership."
            )

        if actor.id == new_id:

            raise ResourceConflictError(
                "New owner must be a different user."
            )

        target = self._target(
            actor,
            new_id,
        )

        if (
            not target.is_active
            or target.role != UserRole.ADMIN
            or target.must_change_password
        ):

            raise ResourceConflictError(
                "New owner must be an active administrator "
                "with a completed password setup."
            )

        if not verify_password(
            current_password,
            current_actor.password_hash,
        ):

            raise AuthenticationError(
                "Current password is incorrect."
            )

        # Fail closed until persistent MFA is available.

        _require_dev_sessions()

        try:

            _dev_mfa.verify_sensitive_action(
                actor.id,
                mfa_code,
            )

        except MFAError as exc:

            raise AuthenticationError(
                "MFA verification failed."
            ) from exc

        self.store.transfer_ownership(
            actor.company_id,
            actor.id,
            new_id,
        )

    # ======================================
    # CREATE EMPLOYEE WITH TEMP PASSWORD
    # ======================================

    def create_temporary_employee(self, actor, body):

        self._active(actor)

        check_permission(
            actor.role,
            "users:manage",
        )

        email = str(body.email).lower()

        if self.auth.find_user_by_email(email):

            raise ResourceConflictError(
                "Email address is already registered."
            )

        user = self.store.create_temporary_employee(
            actor.company_id,
            body.full_name,
            email,
            hash_password(
                body.temporary_password.get_secret_value()
            ),
        )

        return self.store.profile(
            actor.company_id,
            user.id,
        )

    # ======================================
    # RESET EMPLOYEE PASSWORD
    # ======================================

    def reset_employee_password(
        self,
        actor,
        target_id,
        password,
    ):

        self._active(actor)

        check_permission(
            actor.role,
            "users:manage",
        )

        target = self._target(
            actor,
            target_id,
        )

        if (
            target.id == actor.id
            or target.role == UserRole.OWNER
        ):

            raise PermissionDeniedError(
                "Cannot reset your own or the owner's password here."
            )

        if (
            target.role == UserRole.ADMIN
            and actor.role != UserRole.OWNER
        ):

            raise PermissionDeniedError(
                "Only OWNER can reset an admin password."
            )

        self.store.update_user(
            actor.company_id,
            target.id,
            actor_id=actor.id,
            password_hash=hash_password(password),
            must_change_password=True,
            password_changed_at=datetime.now(
                timezone.utc
            ),
            revoke_reason="password_reset",
        )

    # ======================================
    # REVOKE USER SESSIONS
    # ======================================

    def revoke_user_sessions(
        self,
        actor,
        target_id,
    ):

        self._active(actor)

        target = self._target(
            actor,
            target_id,
        )

        if actor.id != target.id:

            check_permission(
                actor.role,
                "users:manage",
            )

            if (
                target.role == UserRole.OWNER
                or (
                    target.role == UserRole.ADMIN
                    and actor.role != UserRole.OWNER
                )
            ):

                raise PermissionDeniedError(
                    "Insufficient permission to revoke sessions."
                )

        # Invalidate existing access tokens and revoke sessions.
        # Persistent session validation remains part of BE-02-C.

        self.store.update_user(
            actor.company_id,
            target.id,
            actor_id=actor.id,
            password_changed_at=datetime.now(
                timezone.utc
            ),
            revoke_reason="admin_revoked",
        )

    # ======================================
    # COMPLETE TEMPORARY PASSWORD
    # ======================================

    def complete_temporary_password(self, request):

        """
        Verify a temporary credential, then require
        a distinct strong password.

        This endpoint never returns an access token.
        A normal login is required after the password
        has been changed.
        """

        from app.schemas.auth import validate_password_value

        email = str(request.email).lower()

        old = (
            request.temporary_password.get_secret_value()
        )

        new = (
            request.new_password.get_secret_value()
        )

        validate_password_value(
            request.new_password
        )

        user = self.auth.find_user_by_email(email)

        if (
            user is None
            or not user.is_active
            or not verify_password(
                old,
                user.password_hash,
            )
        ):

            raise AuthenticationError(
                "Invalid email or password."
            )

        if not user.must_change_password:

            raise ResourceConflictError(
                "Account does not require temporary password change."
            )

        if old == new:

            raise ResourceConflictError(
                "New password must be different."
            )

        self.store.update_user(
            user.company_id,
            user.id,
            actor_id=user.id,
            password_hash=hash_password(new),
            must_change_password=False,
            password_changed_at=datetime.now(
                timezone.utc
            ),
            revoke_reason="temporary_password_changed",
        )
