
"""BE-02-E employee management business logic."""

import secrets
from uuid import UUID

from app.core.exceptions import (
    AuthenticationError,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from app.core.permissions import check_permission
from app.core.security import hash_password
from app.schemas.auth import UserRole
from app.schemas.employee_management import (
    EmployeeCreate,
    EmployeeCreated,
    EmployeeDetails,
    EmployeeList,
    EmployeePasswordReset,
    EmployeeStatus,
    EmployeeUpdate,
)


class EmployeeManagementService:

    def __init__(self, repository):

        self.repository = repository

    # ======================================
    # AUTHORIZATION
    # ======================================

    @staticmethod
    def _authorize(actor):

        if not actor.is_active:
            raise AuthenticationError(
                "Account disabled."
            )

        check_permission(
            actor.role,
            "users:manage",
        )

    # ======================================
    # TARGET USER
    # ======================================

    def _target(self, actor, user_id: UUID):

        record = self.repository.get_user(
            actor.company_id,
            user_id,
        )

        if record is None:
            raise ResourceNotFoundError("User")

        target = EmployeeDetails.model_validate(
            record
        )

        if target.company_id != actor.company_id:
            raise ResourceNotFoundError("User")

        return target

    # ======================================
    # MANAGEMENT PERMISSIONS
    # ======================================

    @staticmethod
    def _authorize_target(actor, target):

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

    @staticmethod
    def _authorize_role(actor, role):

        if role == UserRole.OWNER:

            raise PermissionDeniedError(
                "Use the ownership transfer endpoint."
            )

        if role == UserRole.ADMIN:

            check_permission(
                actor.role,
                "users:manage_admins",
            )

    # ======================================
    # SECURE TEMPORARY PASSWORD
    # ======================================

    @staticmethod
    def _temporary_password() -> str:

        return secrets.token_urlsafe(32)

    # ======================================
    # LIST EMPLOYEES
    # ======================================

    def list_employees(
        self,
        actor,
        pagination,
        search: str | None = None,
        role: UserRole | None = None,
        status: EmployeeStatus | None = None,
    ) -> EmployeeList:

        self._authorize(actor)

        items, total = self.repository.list_users(
            company_id=actor.company_id,
            search=search.strip() if search else None,
            role=role,
            is_active=(
                None
                if status is None
                else status == EmployeeStatus.ACTIVE
            ),
            offset=pagination.offset,
            limit=pagination.limit,
        )

        return EmployeeList(
            items=[
                EmployeeDetails.model_validate(item)
                for item in items
            ],
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        )

    # ======================================
    # EMPLOYEE DETAILS
    # ======================================

    def get_employee(
        self,
        actor,
        user_id: UUID,
    ) -> EmployeeDetails:

        self._authorize(actor)

        return self._target(
            actor,
            user_id,
        )

    # ======================================
    # CREATE EMPLOYEE
    # ======================================

    def create_employee(
        self,
        actor,
        request: EmployeeCreate,
    ) -> EmployeeCreated:

        self._authorize(actor)

        self._authorize_role(
            actor,
            request.role,
        )

        temporary_password = (
            self._temporary_password()
        )

        employee = self.repository.create_user(
            actor=actor,
            full_name=request.full_name,
            email=str(request.email).lower(),
            password_hash=hash_password(
                temporary_password
            ),
            role=request.role,
            approval_limit=request.approval_limit,
        )

        details = EmployeeDetails.model_validate(
            employee
        )

        return EmployeeCreated(
            **details.model_dump(),
            temporary_password=temporary_password,
        )

    # ======================================
    # UPDATE EMPLOYEE
    # ======================================

    def update_employee(
        self,
        actor,
        user_id: UUID,
        request: EmployeeUpdate,
    ) -> EmployeeDetails:

        self._authorize(actor)

        target = self._target(
            actor,
            user_id,
        )

        self._authorize_target(
            actor,
            target,
        )

        changes = request.model_dump(
            exclude_unset=True
        )

        if "role" in changes:

            if actor.id == target.id:

                raise PermissionDeniedError(
                    "You cannot change your own role."
                )

            self._authorize_role(
                actor,
                changes["role"],
            )

        if (
            actor.id == target.id
            and "approval_limit" in changes
        ):

            raise PermissionDeniedError(
                "You cannot change your own approval limit."
            )

        updated = self.repository.update_employee(
            actor=actor,
            user_id=user_id,
            changes=changes,
        )

        return EmployeeDetails.model_validate(
            updated
        )

    # ======================================
    # ACTIVATE / DEACTIVATE
    # ======================================

    def change_status(
        self,
        actor,
        user_id: UUID,
        is_active: bool,
    ) -> EmployeeDetails:

        self._authorize(actor)

        target = self._target(
            actor,
            user_id,
        )

        self._authorize_target(
            actor,
            target,
        )

        if actor.id == target.id:

            raise PermissionDeniedError(
                "You cannot change your own account status."
            )

        updated = self.repository.set_active(
            actor=actor,
            user_id=user_id,
            is_active=is_active,
        )

        return EmployeeDetails.model_validate(
            updated
        )

    # ======================================
    # RESET EMPLOYEE PASSWORD
    # ======================================

    def reset_password(
        self,
        actor,
        user_id: UUID,
    ) -> EmployeePasswordReset:

        self._authorize(actor)

        target = self._target(
            actor,
            user_id,
        )

        self._authorize_target(
            actor,
            target,
        )

        if actor.id == target.id:

            raise PermissionDeniedError(
                "Use the personal password change endpoint."
            )

        temporary_password = (
            self._temporary_password()
        )

        self.repository.reset_password(
            actor=actor,
            user_id=user_id,
            password_hash=hash_password(
                temporary_password
            ),
        )

        return EmployeePasswordReset(
            user_id=user_id,
            must_change_password=True,
            temporary_password=temporary_password,
        )
