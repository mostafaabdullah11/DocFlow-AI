# ==========================================
# DOCFLOW AI - USER MANAGEMENT API
# ==========================================

from fastapi import (
    APIRouter,
    status
)

from app.api.auth import AuthServiceDep

from app.core.dependencies import (
    BearerTokenDep,
    PaginationDep
)

from app.schemas.auth import (
    APIError,
    EmployeeCreateRequest,
    UserListResponse,
    UserResponse
)


# ==========================================
# USERS ROUTER
# ==========================================

router = APIRouter(
    prefix="/users",
    tags=["User Management"]
)


# ==========================================
# CREATE EMPLOYEE ENDPOINT
# ==========================================

@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Employee",
    description=(
        "Allow an authenticated company "
        "OWNER or ADMIN to create a new "
        "employee account."
    ),
    responses={
        401: {
            "model": APIError,
            "description": "Missing or invalid authentication"
        },
        403: {
            "model": APIError,
            "description": "User management permission required"
        },
        409: {
            "model": APIError,
            "description": "Email address already registered"
        },
        422: {
            "model": APIError,
            "description": "Invalid employee information"
        },
        500: {
            "model": APIError,
            "description": "Internal server error"
        }
    }
)
def create_employee(
    request: EmployeeCreateRequest,
    token: BearerTokenDep,
    service: AuthServiceDep
) -> UserResponse:

    """
    POST /users

    Create a new employee account
    inside the authenticated
    administrator's company.

    Authentication:
        Required

    Authorization:
        OWNER or ADMIN

    Request:
        EmployeeCreateRequest

    Response:
        UserResponse

    Success:
        HTTP 201 Created
    """

    # ======================================
    # STEP 1: AUTHENTICATE USER
    # ======================================

    current_user = (
        service.get_current_user_record(
            token=token
        )
    )

    # ======================================
    # STEP 2: CREATE EMPLOYEE
    # ======================================

    # AuthService checks users:manage permission.
    #
    # The company ID is obtained from
    # the authenticated user.
    #
    # The request cannot specify
    # another company's ID.

    employee = service.create_employee(
        current_user=current_user,
        request=request
    )

    # ======================================
    # STEP 3: RETURN EMPLOYEE DATA
    # ======================================

    return employee


# ==========================================
# LIST COMPANY USERS ENDPOINT
# ==========================================

@router.get(
    "",
    response_model=UserListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Company Users",
    description=(
        "Return a paginated list of users "
        "belonging to the authenticated "
        "authenticated user's company."
    ),
    responses={
        401: {
            "model": APIError,
            "description": "Missing or invalid authentication"
        },
        403: {
            "model": APIError,
            "description": "User management permission required"
        },
        422: {
            "model": APIError,
            "description": "Invalid pagination parameters"
        },
        500: {
            "model": APIError,
            "description": "Internal server error"
        }
    }
)
def list_company_users(
    token: BearerTokenDep,
    pagination: PaginationDep,
    service: AuthServiceDep
) -> UserListResponse:

    """
    GET /users

    Return users belonging only
    to the authenticated company.

    Authentication:
        Required

    Authorization:
        OWNER or ADMIN

    Query Parameters:
        page: int
        page_size: int

    Response:
        UserListResponse

    Success:
        HTTP 200 OK
    """

    # ======================================
    # STEP 1: AUTHENTICATE USER
    # ======================================

    current_user = (
        service.get_current_user_record(
            token=token
        )
    )

    # ======================================
    # STEP 2: RETRIEVE COMPANY USERS
    # ======================================

    # The service verifies users:manage permission
    # and filters by current_user.company_id.

    result = service.list_company_users(
        current_user=current_user,
        pagination=pagination
    )

    # ======================================
    # STEP 3: RETURN PAGINATED RESPONSE
    # ======================================

    return result
