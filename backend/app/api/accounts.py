"""Account and employee management API."""

from uuid import UUID

from fastapi import (
    APIRouter,
    Request,
    HTTPException,
    Response,
    status,
)

from app.api.auth import (
    AuthRepositoryDep,
    AuthServiceDep,
)

from app.core.dependencies import BearerTokenDep
from app.core.security import decode_access_token, is_platform_jwt
from app.services import persistent_auth as live
from app.services import platform_auth
from app.services import email_verification as email_gate
from app.services import step_up

from app.repositories.account_repository import (
    AccountRepository,
)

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

from app.schemas.auth import (
    validate_password_value,
)

from app.schemas.employee_management import (
    EmployeeCreate,
    EmployeeCreated,
    EmployeeDetails,
    EmployeePasswordReset,
    EmployeeUpdate,
)

from app.services.account_service import (
    AccountService,
)

from app.services.employee_management_service import (
    EmployeeManagementService,
)

from app.services.persistent_auth import (
    clear_cookies,
)


router = APIRouter(
    tags=["Account Management"]
)


def _context(token, auth, repo):

    actor = auth.get_current_user_record(token)

    return actor, AccountService(
        AccountRepository(repo),
        repo,
    )


def _employee_context(token, auth, repo):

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
@router.get(
    "/me/profile",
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
@router.patch(
    "/me/profile",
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
    status_code=204,
)
@router.post(
    "/auth/password",
    status_code=204,
)
def change_password(
    body: PasswordChange,
    request: Request,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):
    if is_platform_jwt(token):
        response = Response(status_code=204)
        platform_auth.change_platform_password(
            token,
            body,
            request,
            response,
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    actor, svc = _context(token, auth, repo)

    try:

        validate_password_value(
            body.new_password,
            email=actor.email,
        )

    except ValueError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    if email_gate.enabled(live.get_settings()):
        step_up.change_password(
            decode_access_token(token),
            body,
            request,
            live,
            validate_password_value,
        )
    else:
        svc.change_password(
            actor,
            body.current_password.get_secret_value(),
            body.new_password.get_secret_value(),
        )

    response = Response(status_code=204)

    clear_cookies(response)

    response.headers["Cache-Control"] = "no-store"

    return response


# ==========================================
# COMPANY MANAGEMENT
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
@router.patch(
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
@router.get(
    "/me/notification-preferences",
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
@router.put(
    "/me/notification-preferences",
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
    status_code=200,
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
# EMPLOYEE ACTIVATION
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


@router.post(
    "/users/{user_id}/deactivate",
    response_model=EmployeeDetails,
)
def deactivate_employee(
    user_id: UUID,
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
        False,
    )


@router.post(
    "/users/{user_id}/reactivate",
    response_model=EmployeeDetails,
)
def reactivate_employee(
    user_id: UUID,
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
        True,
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
    status_code=204,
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
    status_code=204,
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
    status_code=204,
)
def complete_temporary_password(
    body: CompleteTemporaryPassword,
    request: Request,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):
    if not platform_auth.complete_platform_temporary_password(body, request):
        AccountService(
            AccountRepository(repo),
            repo,
        ).complete_temporary_password(body)

    response = Response(status_code=204)

    response.headers["Cache-Control"] = "no-store"

    return response