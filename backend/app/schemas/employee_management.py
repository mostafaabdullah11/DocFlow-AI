
"""BE-02-E employee management API contracts."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.schemas.auth import UserRole


class EmployeeManagementSchema(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        from_attributes=True,
    )


# ==========================================
# EMPLOYEE STATUS FILTER
# ==========================================

class EmployeeStatus(str, Enum):

    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


# ==========================================
# CREATE EMPLOYEE REQUEST
# ==========================================

class EmployeeCreate(EmployeeManagementSchema):

    email: EmailStr

    full_name: str = Field(
        min_length=2,
        max_length=150,
    )

    role: UserRole = UserRole.EMPLOYEE

    approval_limit: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=2,
    )

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr):

        return str(value).lower()

    @model_validator(mode="after")
    def validate_approval_limit(self):

        if self.role == UserRole.MANAGER:

            if self.approval_limit is None:

                raise ValueError(
                    "Managers require an explicit approval limit."
                )

        elif self.approval_limit is not None:

            raise ValueError(
                "Approval limits apply only to managers."
            )

        return self


# ==========================================
# UPDATE EMPLOYEE REQUEST
# ==========================================

class EmployeeUpdate(EmployeeManagementSchema):

    full_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=150,
    )

    role: UserRole | None = None

    approval_limit: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=2,
    )

    @model_validator(mode="after")
    def validate_changes(self):

        fields = self.model_fields_set

        if not fields:

            raise ValueError(
                "At least one field must be supplied."
            )

        if (
            "full_name" in fields
            and self.full_name is None
        ):

            raise ValueError(
                "Full name cannot be null."
            )

        if (
            "role" in fields
            and self.role is None
        ):

            raise ValueError(
                "Role cannot be null."
            )

        return self


# ==========================================
# EMPLOYEE DETAILS RESPONSE
# ==========================================

class EmployeeDetails(EmployeeManagementSchema):

    id: UUID

    company_id: UUID

    full_name: str

    email: EmailStr

    role: UserRole

    is_active: bool

    approval_limit: Decimal | None = None

    phone: str | None = None

    must_change_password: bool = False

    created_at: datetime | None = None


# ==========================================
# EMPLOYEE CREATION RESPONSE
# ==========================================

class EmployeeCreated(EmployeeDetails):

    temporary_password: str = Field(
        min_length=12,
        max_length=128,
        repr=False,
        description=(
            "Random temporary password returned only "
            "when the account is created."
        ),
    )


# ==========================================
# PASSWORD RESET RESPONSE
# ==========================================

class EmployeePasswordReset(EmployeeManagementSchema):

    user_id: UUID

    must_change_password: bool = True

    temporary_password: str = Field(
        min_length=12,
        max_length=128,
        repr=False,
        description=(
            "Random temporary password returned "
            "once after password reset."
        ),
    )


# ==========================================
# PAGINATED EMPLOYEE LIST
# ==========================================

class EmployeeList(EmployeeManagementSchema):

    items: list[EmployeeDetails]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    page_size: int = Field(
        ge=1,
        le=100,
    )
