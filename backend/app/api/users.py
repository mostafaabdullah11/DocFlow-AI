
"""BE-02-E employee management and administration API."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response, status
from pydantic import BaseModel

from app.api import email_change, legal, profile_avatar

from app.api.auth import (
    AuthRepositoryDep,
    AuthServiceDep,
)

from app.core.dependencies import (
    BearerTokenDep,
    PaginationDep,
)

from app.core.permissions import (
    check_permission,
    get_permissions,
)

from app.repositories.account_repository import (
    AccountRepository,
)

from app.schemas.accounts import CompanyInfo

from app.schemas.auth import APIError, UserRole

from app.schemas.employee_management import (
    EmployeeCreate,
    EmployeeCreated,
    EmployeeDetails,
    EmployeeList,
    EmployeeStatus,
    EmployeeUpdate,
)

from app.services.employee_management_service import (
    EmployeeManagementService,
)


employee_router = APIRouter(
    prefix="/users",
    tags=["User Management"],
    responses={
        401: {"model": APIError},
        403: {"model": APIError},
        404: {"model": APIError},
        409: {"model": APIError},
        422: {
            "model": APIError,
            "description": "Validation Error",
        },
    },
)


employee_router.include_router(
    profile_avatar.router,
)

employee_router.include_router(
    email_change.router,
)


def _context(token, auth, repo):

    actor = auth.get_current_user_record(token)

    service = EmployeeManagementService(
        AccountRepository(repo)
    )

    return actor, service


# ==========================================
# CREATE EMPLOYEE
# ==========================================

@employee_router.post(
    "",
    response_model=EmployeeCreated,
    status_code=status.HTTP_201_CREATED,
    summary="Create Employee",
)
def create_employee(
    request: EmployeeCreate,
    response: Response,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, service = _context(
        token,
        auth,
        repo,
    )

    response.headers["Cache-Control"] = "no-store"

    return service.create_employee(
        actor,
        request,
    )


# ==========================================
# LIST COMPANY EMPLOYEES
# ==========================================

@employee_router.get(
    "",
    response_model=EmployeeList,
    summary="List Company Employees",
)
def list_company_users(
    token: BearerTokenDep,
    pagination: PaginationDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
    search: str | None = Query(
        default=None,
        max_length=150,
    ),
    role: UserRole | None = None,
    status: EmployeeStatus | None = None,
):

    actor, service = _context(
        token,
        auth,
        repo,
    )

    return service.list_employees(
        actor=actor,
        pagination=pagination,
        search=search,
        role=role,
        status=status,
    )


# ==========================================
# GET EMPLOYEE DETAILS
# ==========================================

@employee_router.get(
    "/{user_id}",
    response_model=EmployeeDetails,
    summary="Get Employee Details",
)
def get_employee(
    user_id: UUID,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, service = _context(
        token,
        auth,
        repo,
    )

    return service.get_employee(
        actor,
        user_id,
    )


# ==========================================
# UPDATE EMPLOYEE
# ==========================================

@employee_router.patch(
    "/{user_id}",
    response_model=EmployeeDetails,
    summary="Update Employee",
)
def update_employee(
    user_id: UUID,
    request: EmployeeUpdate,
    token: BearerTokenDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
):

    actor, service = _context(
        token,
        auth,
        repo,
    )

    return service.update_employee(
        actor,
        user_id,
        request,
    )


# ==========================================
# ROUTER REGISTRATION
# ==========================================

router = APIRouter()

router.include_router(employee_router)

router.include_router(legal.router)


# ==========================================
# ADMIN DASHBOARD RESPONSE
# ==========================================

class AdminDashboardResponse(BaseModel):

    scope: Literal["COMPANY"] = "COMPANY"

    page_path: Literal[
        "/admin/users"
    ] = "/admin/users"

    company: CompanyInfo

    role: UserRole

    permissions: list[str]

    users: EmployeeList


# ==========================================
# ADMIN DASHBOARD
# ==========================================

@router.get(
    "/admin/dashboard",
    response_model=AdminDashboardResponse,
    tags=["Company Administration"],
    summary="Company administration dashboard",
)
def admin_dashboard(
    token: BearerTokenDep,
    pagination: PaginationDep,
    auth: AuthServiceDep,
    repo: AuthRepositoryDep,
    response: Response,
):

    actor = auth.get_current_user_record(token)

    check_permission(
        actor.role,
        "users:manage",
    )

    store = AccountRepository(repo)

    company = CompanyInfo.model_validate(
        store.company(actor.company_id)
    )

    users = EmployeeManagementService(
        store
    ).list_employees(
        actor=actor,
        pagination=pagination,
    )

    response.headers[
        "Cache-Control"
    ] = "private, no-store"

    return AdminDashboardResponse(
        company=company,
        role=actor.role,
        permissions=get_permissions(
            actor.role
        ),
        users=users,
    )
