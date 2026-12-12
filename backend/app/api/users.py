"""BE-02-E employee management API."""

from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.auth import AuthRepositoryDep, AuthServiceDep
from app.core.dependencies import BearerTokenDep, PaginationDep
from app.repositories.account_repository import AccountRepository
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


router = APIRouter(
    prefix="/users",
    tags=["User Management"],
    responses={
        401: {"model": APIError},
        403: {"model": APIError},
        404: {"model": APIError},
        409: {"model": APIError},
        # An explicit description keeps the exported OpenAPI contract
        # independent of the Starlette version (whose default phrase for
        # 422 changed from "Unprocessable Entity" to "Unprocessable Content").
        422: {"model": APIError, "description": "Validation Error"},
    },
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

@router.post(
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

    actor, service = _context(token, auth, repo)

    response.headers["Cache-Control"] = "no-store"

    return service.create_employee(
        actor,
        request,
    )


# ==========================================
# LIST COMPANY EMPLOYEES
# ==========================================

@router.get(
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

    actor, service = _context(token, auth, repo)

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

@router.get(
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

    actor, service = _context(token, auth, repo)

    return service.get_employee(
        actor,
        user_id,
    )


# ==========================================
# UPDATE EMPLOYEE
# ==========================================

@router.patch(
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

    actor, service = _context(token, auth, repo)

    return service.update_employee(
        actor,
        user_id,
        request,
    )