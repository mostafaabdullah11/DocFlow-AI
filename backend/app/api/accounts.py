
"""BE-02-E account-management routes."""

from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.auth import AuthRepositoryDep, AuthServiceDep
from app.core.dependencies import BearerTokenDep
from app.repositories.account_repository import AccountRepository
from app.schemas.accounts import (
    CompleteTemporaryPassword,
    CompanyInfo,
    CompanySettingsInfo,
    CompanySettingsUpdate,
    CompanyUpdate,
    NotificationPreference,
    PasswordChange,
    ProfileResponse,
    ProfileUpdate,
    TransferOwnership,
    UserRoleUpdate,
    UserStatusUpdate,
)
from app.schemas.employee_management import (
    EmployeeCreate,
    EmployeeCreated,
    EmployeeDetails,
    EmployeePasswordReset,
    EmployeeUpdate,
)
from app.services.account_service import AccountService
from app.services.employee_management_service import (
    EmployeeManagementService,
)


router = APIRouter(tags=["Account Management"])


# ==========================================
# AUTHENTICATION CONTEXT
# ==========================================

def _context(token: str, auth, repo):

    actor = auth.get_current_user_record(token)

    return actor, AccountService(
        AccountRepository(repo),
        repo,
    )


def _employee_context(token: str, auth, repo):

    actor = auth.get_current_user_record(token)

    service = EmployeeManagementService(
        AccountRepository(repo)
    )

    return actor, service


# ==========================================
# PERSONAL PROFILE
# ==========================================

@router.get(
    "/account/profile",
    response_model=ProfileResponse,
)
def get_profile(
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _context(token, auth, repo)

    return svc.profile(actor)


@router.patch(
    "/account/profile",
    response_model=ProfileResponse,
)
def update_profile(
    body: ProfileUpdate,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _context(token, auth, repo)

    return svc.update_profile(
        actor,
        body,
    )


# ==========================================
# CHANGE PASSWORD
# ==========================================

@router.post(
    "/account/change-password",
    status_code=status.HTTP_204_NO_CONTENT,
)
def change_password(
    body: PasswordChange,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _context(token, auth, repo)

    svc.change_password(
        actor,
        body.current_password.get_secret_value(),
        body.new_password.get_secret_value(),
    )

    return Response(status_code=204)


# ==========================================
# COMPANY INFORMATION
# ==========================================

@router.get(
    "/company",
    response_model=CompanyInfo,
)
def company(
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _context(token, auth, repo)

    return svc.company(actor)


@router.patch(
    "/company",
    response_model=CompanyInfo,
)
def rename_company(
    body: CompanyUpdate,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _context(token, auth, repo)

    return svc.rename_company(
        actor,
        body,
    )


# ==========================================
# COMPANY SETTINGS
# ==========================================

@router.get(
    "/company/settings",
    response_model=CompanySettingsInfo,
)
def company_settings(
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _context(token, auth, repo)

    return svc.company_settings(actor)


@router.put(
    "/company/settings",
    response_model=CompanySettingsInfo,
)
def save_settings(
    body: CompanySettingsUpdate,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _context(token, auth, repo)

    return svc.update_company_settings(
        actor,
        body,
    )


# ==========================================
# NOTIFICATION PREFERENCES
# ==========================================

@router.get(
    "/account/notification-preferences",
    response_model=list[NotificationPreference],
)
def get_preferences(
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _context(token, auth, repo)

    return svc.notification_preferences(actor)


@router.put(
    "/account/notification-preferences",
    response_model=NotificationPreference,
)
def update_preferences(
    body: NotificationPreference,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _context(token, auth, repo)

    return svc.set_notification_preference(
        actor,
        body,
    )


# ==========================================
# EMPLOYEE INVITATION
# ==========================================

@router.post(
    "/users/invite",
    response_model=EmployeeCreated,
    status_code=status.HTTP_201_CREATED,
)
def invite_employee(
    body: EmployeeCreate,
    response: Response,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _employee_context(
        token,
        auth,
        repo,
    )

    response.headers["Cache-Control"] = "no-store"

    return svc.create_employee(
        actor,
        body,
    )


# ==========================================
# EMPLOYEE PASSWORD RESET
# ==========================================

@router.post(
    "/users/{user_id}/reset-password",
    response_model=EmployeePasswordReset,
    status_code=status.HTTP_200_OK,
)
def reset_employee_password(
    user_id: UUID,
    response: Response,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _employee_context(
        token,
        auth,
        repo,
    )

    response.headers["Cache-Control"] = "no-store"

    return svc.reset_password(
        actor,
        user_id,
    )


# ==========================================
# EMPLOYEE ACTIVATION / DEACTIVATION
# ==========================================

@router.patch(
    "/users/{user_id}/status",
    response_model=EmployeeDetails,
)
def update_status(
    user_id: UUID,
    body: UserStatusUpdate,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _employee_context(
        token,
        auth,
        repo,
    )

    return svc.change_status(
        actor,
        user_id,
        body.is_active,
    )


# ==========================================
# EMPLOYEE ROLE MANAGEMENT
# ==========================================

@router.patch(
    "/users/{user_id}/role",
    response_model=EmployeeDetails,
)
def update_role(
    user_id: UUID,
    body: UserRoleUpdate,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _employee_context(
        token,
        auth,
        repo,
    )

    request = EmployeeUpdate(
        role=body.role,
        approval_limit=body.approval_limit,
    )

    return svc.update_employee(
        actor,
        user_id,
        request,
    )


# ==========================================
# OWNERSHIP TRANSFER
# ==========================================

@router.post(
    "/company/transfer-ownership",
    status_code=status.HTTP_204_NO_CONTENT,
)
def transfer_ownership(
    body: TransferOwnership,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _context(token, auth, repo)

    svc.transfer_ownership(
        actor=actor,
        new_id=body.new_owner_id,
        current_password=(
            body.current_password.get_secret_value()
        ),
        mfa_code=(
            body.mfa_code.get_secret_value()
        ),
    )

    return Response(status_code=204)


# ==========================================
# SESSION REVOCATION
# ==========================================

@router.post(
    "/users/{user_id}/revoke-sessions",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_sessions(
    user_id: UUID,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, svc = _context(token, auth, repo)

    svc.revoke_user_sessions(
        actor,
        user_id,
    )

    return Response(status_code=204)


# ==========================================
# COMPLETE TEMPORARY PASSWORD
# ==========================================

@router.post(
    "/auth/complete-temporary-password",
    status_code=status.HTTP_204_NO_CONTENT,
)
def complete_temporary_password(
    body: CompleteTemporaryPassword,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    AccountService(
        AccountRepository(repo),
        repo,
    ).complete_temporary_password(body)

    return Response(status_code=204)
