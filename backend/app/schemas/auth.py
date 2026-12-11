# ==========================================
# DOCFLOW AI - AUTHENTICATION SCHEMAS
# ==========================================

from enum import Enum
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator
)


# ==========================================
# BASE SCHEMA
# ==========================================

class AuthBaseSchema(BaseModel):

    """
    Base configuration for authentication
    request and response schemas.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        from_attributes=True
    )


# ==========================================
# USER ROLES
# ==========================================

class UserRole(str, Enum):
    OWNER = "OWNER"
    ADMIN = "ADMIN"
    MANAGER = "MANAGER"
    EMPLOYEE = "EMPLOYEE"


ADMIN_ROLES = frozenset({"OWNER", "ADMIN"})


def is_admin_role(role) -> bool:
    """True for the roles that hold administrator powers (OWNER, ADMIN)."""

    return getattr(role, "value", role) in ADMIN_ROLES


# ==========================================
# PASSWORD VALIDATION
# ==========================================

def validate_password_value(
    password: SecretStr
) -> SecretStr:

    """
    Apply the initial password policy.

    Passwords must contain between
    8 and 128 characters.
    """

    raw_password = password.get_secret_value()

    if len(raw_password) < 8:

        raise ValueError(
            "Password must contain at least 8 characters."
        )

    if len(raw_password) > 128:

        raise ValueError(
            "Password must not exceed 128 characters."
        )

    return password


# ==========================================
# COMPANY REGISTRATION REQUEST
# ==========================================

class CompanyRegisterRequest(AuthBaseSchema):

    """
    Request body for registering
    a new company and its first Admin.
    """

    company_name: str = Field(
        min_length=2,
        max_length=150,
        description="Registered company name"
    )

    admin_full_name: str = Field(
        min_length=2,
        max_length=150,
        description="Full name of the first company administrator"
    )

    email: EmailStr = Field(
        description="Administrator email address"
    )

    password: SecretStr = Field(
        description="Administrator account password"
    )

    @field_validator("email")
    @classmethod
    def normalize_email(
        cls,
        value: EmailStr
    ) -> str:

        return str(value).lower()

    @field_validator("password")
    @classmethod
    def validate_password(
        cls,
        value: SecretStr
    ) -> SecretStr:

        return validate_password_value(value)


# ==========================================
# LOGIN REQUEST
# ==========================================

class LoginRequest(AuthBaseSchema):

    """
    Request body for user login.
    """

    email: EmailStr = Field(
        description="User email address"
    )

    password: SecretStr = Field(
        description="User account password"
    )

    @field_validator("email")
    @classmethod
    def normalize_email(
        cls,
        value: EmailStr
    ) -> str:

        return str(value).lower()


# ==========================================
# COMPANY RESPONSE
# ==========================================

class CompanyResponse(AuthBaseSchema):

    """
    Public company information
    returned by the Backend.
    """

    id: UUID

    name: str

    created_at: AwareDatetime | None = None


# ==========================================
# USER RESPONSE
# ==========================================

class UserResponse(AuthBaseSchema):

    """
    Public user information.

    Passwords and password hashes
    must never appear in API responses.
    """

    id: UUID

    company_id: UUID

    full_name: str

    email: EmailStr

    role: UserRole

    is_active: bool

    created_at: AwareDatetime | None = None

class CurrentUserResponse(UserResponse):
    permissions: list[str]

# ==========================================
# COMPANY REGISTRATION RESPONSE
# ==========================================

class CompanyRegistrationResponse(AuthBaseSchema):

    """
    Response returned after successfully
    registering a new company.
    """

    company: CompanyResponse

    admin_user: UserResponse


# ==========================================
# JWT TOKEN RESPONSE
# ==========================================

class TokenResponse(AuthBaseSchema):

    """
    Response returned after
    successful authentication.
    """

    access_token: str

    token_type: str = Field(
        default="bearer",
        pattern="^bearer$"
    )

    user: UserResponse


# ==========================================
# EMPLOYEE CREATION REQUEST
# ==========================================

class EmployeeCreateRequest(AuthBaseSchema):

    """
    Request body for creating
    a new employee account.

    The company ID and role must be
    assigned by the Backend, not
    accepted from the request body.
    """

    full_name: str = Field(
        min_length=2,
        max_length=150
    )

    email: EmailStr

    password: SecretStr

    @field_validator("email")
    @classmethod
    def normalize_email(
        cls,
        value: EmailStr
    ) -> str:

        return str(value).lower()

    @field_validator("password")
    @classmethod
    def validate_password(
        cls,
        value: SecretStr
    ) -> SecretStr:

        return validate_password_value(value)


# ==========================================
# USER LIST RESPONSE
# ==========================================

class UserListResponse(AuthBaseSchema):

    """
    Paginated response containing
    company users.
    """

    items: list[UserResponse]

    total: int = Field(
        ge=0
    )

    page: int = Field(
        ge=1
    )

    page_size: int = Field(
        ge=1
    )



class APIErrorDetail(AuthBaseSchema):

    code: str

    message: str

    details: dict[str, object] | None = None


# ==========================================
# STANDARD API ERROR RESPONSE
# ==========================================

class APIError(AuthBaseSchema):

    """
    Standard error response.

    Example:

    {
        "error": {
            "code": "AUTHENTICATION_FAILED",
            "message": "Invalid credentials.",
            "details": null
        }
    }
    """

    error: APIErrorDetail


# Development-only MFA API shapes.
class MFAChallengeResponse(AuthBaseSchema):
    mfa_required: bool = True
    challenge_token: str


class MFACodeRequest(AuthBaseSchema):
    code: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")


class MFAFinishLoginRequest(MFACodeRequest):
    challenge_token: str = Field(min_length=20, max_length=256)


class MFASetupResponse(AuthBaseSchema):
    secret: str
    otpauth_uri: str


class MFAStatusResponse(AuthBaseSchema):
    enabled: bool
