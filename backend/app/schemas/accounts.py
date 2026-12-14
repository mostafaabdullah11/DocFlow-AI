
from decimal import Decimal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    ValidationInfo,
    field_validator,
)

from app.schemas.auth import (
    UserRole,
    validate_password_value,
)


class StrictModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        hide_input_in_errors=True,
    )


class ProfileUpdate(StrictModel):

    full_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=150,
    )

    phone: str | None = Field(
        default=None,
        max_length=40,
    )

    theme_preference: str | None = Field(
        default=None,
        pattern="^(LIGHT|DARK|SYSTEM)$",
    )

    @field_validator("full_name")
    @classmethod
    def full_name_cannot_be_null(
        cls,
        value,
    ):

        if value is None:

            raise ValueError(
                "Full name must not be null."
            )

        return value

    @field_validator("theme_preference")
    @classmethod
    def theme_cannot_be_null(
        cls,
        value,
    ):

        if value is None:

            raise ValueError(
                "Theme preference must not be null."
            )

        return value


class ProfileResponse(StrictModel):

    id: UUID

    full_name: str

    email: str

    role: UserRole

    phone: str | None

    theme_preference: str

    must_change_password: bool


# ==========================================
# PASSWORD CHANGE
# ==========================================

class PasswordChange(StrictModel):

    mfa_code: SecretStr | None = None

    current_password: SecretStr

    new_password: SecretStr

    @field_validator("new_password")
    @classmethod
    def policy(
        cls,
        value: SecretStr,
    ) -> SecretStr:

        return validate_password_value(value)


# ==========================================
# USER MANAGEMENT
# ==========================================

class UserStatusUpdate(StrictModel):

    is_active: bool


class UserRoleUpdate(StrictModel):

    role: UserRole

    approval_limit: Decimal | None = Field(
        default=None,
        ge=0,
    )


# ==========================================
# OWNERSHIP TRANSFER
# ==========================================

class TransferOwnership(StrictModel):

    new_owner_id: UUID

    current_password: SecretStr

    mfa_code: SecretStr

    @field_validator("mfa_code")
    @classmethod
    def validate_mfa_code(
        cls,
        value: SecretStr,
    ) -> SecretStr:

        code = value.get_secret_value()

        if (
            len(code) != 6
            or not code.isascii()
            or not code.isdigit()
        ):

            raise ValueError(
                "MFA code must contain exactly six digits."
            )

        return value


# ==========================================
# COMPANY MANAGEMENT
# ==========================================

class CompanyUpdate(StrictModel):

    name: str = Field(
        min_length=2,
        max_length=150,
    )


class CompanyInfo(StrictModel):

    id: UUID

    name: str


class CompanySettingsUpdate(StrictModel):

    default_currency: str = Field(
        pattern="^[A-Z]{3}$",
    )

    dual_approval_threshold: Decimal = Field(
        ge=0,
    )

    enforce_separation_of_duties: bool

    require_2fa_for_privileged: bool

    duplicate_window_days: int = Field(
        ge=1,
        le=3650,
    )


class CompanySettingsInfo(CompanySettingsUpdate):

    company_id: UUID


# ==========================================
# NOTIFICATION PREFERENCES
# ==========================================

class NotificationPreference(StrictModel):

    event_code: str = Field(
        min_length=1,
        max_length=100,
        pattern="^[A-Z][A-Z0-9_]*$",
    )

    in_app_enabled: bool


# ==========================================
# EMPLOYEE INVITATION
# ==========================================

class EmployeeInvite(StrictModel):

    full_name: str = Field(
        min_length=2,
        max_length=150,
    )

    email: EmailStr

    temporary_password: SecretStr

    @field_validator("temporary_password")
    @classmethod
    def policy(
        cls,
        value: SecretStr,
        info: ValidationInfo,
    ) -> SecretStr:

        return validate_password_value(
            value,
            email=info.data.get("email"),
        )


# ==========================================
# EMPLOYEE PASSWORD RESET
# ==========================================

class EmployeeResetPassword(StrictModel):

    temporary_password: SecretStr

    @field_validator("temporary_password")
    @classmethod
    def policy(
        cls,
        value: SecretStr,
    ) -> SecretStr:

        return validate_password_value(value)


# ==========================================
# TEMPORARY PASSWORD COMPLETION
# ==========================================

class CompleteTemporaryPassword(StrictModel):

    email: EmailStr

    temporary_password: SecretStr

    new_password: SecretStr

    @field_validator("new_password")
    @classmethod
    def policy(
        cls,
        value: SecretStr,
        info: ValidationInfo,
    ) -> SecretStr:

        return validate_password_value(
            value,
            email=info.data.get("email"),
        )
