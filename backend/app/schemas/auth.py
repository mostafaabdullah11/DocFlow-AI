from enum import Enum
from io import BytesIO
from uuid import UUID

import segno

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    ValidationInfo,
    computed_field,
    field_validator,
)


class AuthBaseSchema(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        from_attributes=True,
        hide_input_in_errors=True,
    )


class UserRole(str, Enum):

    OWNER = "OWNER"

    ADMIN = "ADMIN"

    MANAGER = "MANAGER"

    EMPLOYEE = "EMPLOYEE"


class PlatformRole(str, Enum):

    SUPER_ADMIN = "SUPER_ADMIN"

    PLATFORM_STAFF = "PLATFORM_STAFF"


PLATFORM_ROLES = frozenset({"SUPER_ADMIN", "PLATFORM_STAFF"})


ADMIN_ROLES = frozenset({"OWNER", "ADMIN"})


def is_admin_role(role) -> bool:
    """True for the roles that hold administrator powers (OWNER, ADMIN)."""

    return getattr(role, "value", role) in ADMIN_ROLES


COMMON_PASSWORDS = frozenset({
    "password",
    "password123",
    "password1234",
    "password12345",
    "password123456",
    "password123!",
    "password1234!",
    "password12345!",
    "123456789012",
    "1234567890123",
    "12345678901234",
    "123456789012345",
    "123456123456",
    "111111111111",
    "000000000000",
    "qwerty123456",
    "qwerty1234567",
    "qwertyuiop123",
    "admin12345678",
    "administrator",
    "administrator123",
    "letmein123456",
    "welcome123456",
    "welcome12345",
    "changeme123456",
    "iloveyou12345",
    "abc123abc123",
    "abcdef123456",
    "passw0rd1234",
    "docflow123456",
    "docflowai1234",
})


def validate_password_value(
    password: SecretStr,
    email: str | None = None,
) -> SecretStr:

    raw = password.get_secret_value()

    if len(raw) < 12:

        raise ValueError(
            "Password must contain at least 12 characters."
        )

    if len(raw) > 128:

        raise ValueError(
            "Password must not exceed 128 characters."
        )

    normalized = raw.strip().casefold()

    if not normalized:

        raise ValueError(
            "Password cannot contain only whitespace."
        )

    if normalized in COMMON_PASSWORDS:

        raise ValueError(
            "Common passwords are not permitted."
        )

    if len(set(normalized)) == 1:

        raise ValueError(
            "Repeated-character passwords are not permitted."
        )

    if email and normalized == email.strip().casefold():

        raise ValueError(
            "Password must not equal the email address."
        )

    return password


class CompanyRegisterRequest(AuthBaseSchema):

    company_name: str = Field(
        min_length=2,
        max_length=150,
        description="Registered company name",
    )

    admin_full_name: str = Field(
        min_length=2,
        max_length=150,
        description="Administrator full name",
    )

    email: EmailStr

    password: SecretStr

    @field_validator("email")
    @classmethod
    def normalize_email(
        cls,
        value: EmailStr,
    ) -> str:

        return str(value).lower()

    @field_validator("password")
    @classmethod
    def validate_password(
        cls,
        value: SecretStr,
        info: ValidationInfo,
    ) -> SecretStr:

        return validate_password_value(
            value,
            email=info.data.get("email"),
        )


class LoginRequest(AuthBaseSchema):

    email: EmailStr

    password: SecretStr

    @field_validator("email")
    @classmethod
    def normalize_email(
        cls,
        value: EmailStr,
    ) -> str:

        return str(value).lower()


class CompanyResponse(AuthBaseSchema):

    id: UUID

    name: str

    created_at: AwareDatetime | None = None


class UserResponse(AuthBaseSchema):

    id: UUID

    company_id: UUID

    full_name: str

    email: EmailStr

    role: UserRole

    is_active: bool

    created_at: AwareDatetime | None = None


class CurrentUserResponse(UserResponse):

    permissions: list[str]


class PlatformUserResponse(AuthBaseSchema):

    id: UUID

    company_id: None = None

    account_scope: str = Field(
        default="platform",
        pattern="^platform$",
    )

    full_name: str

    email: EmailStr

    role: PlatformRole

    is_active: bool

    has_avatar: bool = False

    created_at: AwareDatetime | None = None


class PlatformCurrentUserResponse(PlatformUserResponse):

    permissions: list[str]


class PlatformTokenResponse(AuthBaseSchema):

    access_token: str

    token_type: str = Field(
        default="bearer",
        pattern="^bearer$",
    )

    user: PlatformUserResponse
    recovery_codes: list[str] | None = None


class CompanyRegistrationResponse(AuthBaseSchema):

    company: CompanyResponse

    admin_user: UserResponse


class TokenResponse(AuthBaseSchema):

    access_token: str

    token_type: str = Field(
        default="bearer",
        pattern="^bearer$",
    )

    user: UserResponse


class EmployeeCreateRequest(AuthBaseSchema):

    full_name: str = Field(
        min_length=2,
        max_length=150,
    )

    email: EmailStr

    password: SecretStr

    @field_validator("email")
    @classmethod
    def normalize_email(
        cls,
        value: EmailStr,
    ) -> str:

        return str(value).lower()

    @field_validator("password")
    @classmethod
    def validate_password(
        cls,
        value: SecretStr,
        info: ValidationInfo,
    ) -> SecretStr:

        return validate_password_value(
            value,
            email=info.data.get("email"),
        )


class UserListResponse(AuthBaseSchema):

    items: list[UserResponse]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    page_size: int = Field(ge=1)


class APIErrorDetail(AuthBaseSchema):

    code: str

    message: str

    details: dict[str, object] | None = None


class APIError(AuthBaseSchema):

    error: APIErrorDetail


class MFAChallengeResponse(AuthBaseSchema):

    mfa_required: bool = True

    challenge_token: str


class MFACodeRequest(AuthBaseSchema):

    email: EmailStr | None = None

    code: str = Field(
        min_length=6,
        max_length=6,
        pattern=r"^[0-9]{6}$",
    )


class MFAFinishLoginRequest(MFACodeRequest):

    challenge_token: str = Field(
        min_length=20,
        max_length=256,
    )


class MFASetupResponse(AuthBaseSchema):

    secret: str = Field(repr=False)

    otpauth_uri: str = Field(repr=False)

    @computed_field(repr=False)
    @property
    def qr_svg(self) -> str:

        qr = segno.make_qr(
            self.otpauth_uri,
            error="m",
        )

        output = BytesIO()

        qr.save(
            output,
            kind="svg",
            scale=4,
        )

        return output.getvalue().decode("utf-8")


class MFAStatusResponse(AuthBaseSchema):

    enabled: bool
