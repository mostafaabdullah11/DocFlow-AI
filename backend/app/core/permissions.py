"""Central role and permission policy for DocFlow AI."""

from app.schemas.auth import UserRole
from app.core.exceptions import PermissionDeniedError


COMMON = {
    "documents:upload",
    "documents:view",
    "documents:edit",
    "documents:review",
    "documents:comment",
    "matches:manage",
    "profile:self",
}

MANAGER = COMMON | {
    "flags:resolve",
    "documents:approve",
    "documents:reject",
    "documents:archive",
    "documents:restore",
    "exports:create",
    "reports:view",
    "reports:export",
    "analytics:view",
}

ADMIN = MANAGER | {
    "users:manage",
    "company:settings",
    "audit:view",
    "audit:export",
    "audit:verify",
}

OWNER = ADMIN | {
    "users:manage_admins",
    "company:transfer_ownership",
    "users:reset_admin_mfa",
}

ROLE_PERMISSIONS = {
    UserRole.OWNER: frozenset(OWNER),
    UserRole.ADMIN: frozenset(ADMIN),
    UserRole.MANAGER: frozenset(MANAGER),
    UserRole.EMPLOYEE: frozenset(COMMON),
}


ALL_PERMISSIONS = frozenset().union(
    *ROLE_PERMISSIONS.values()
)


def get_permissions(role: UserRole) -> list[str]:

    return sorted(
        ROLE_PERMISSIONS.get(
            role,
            frozenset(),
        )
    )


def has_permission(
    role: UserRole,
    permission: str,
) -> bool:

    return permission in ROLE_PERMISSIONS.get(
        role,
        frozenset(),
    )


def check_permission(
    role: UserRole,
    permission: str,
) -> None:

    if not has_permission(role, permission):

        raise PermissionDeniedError()


def require_permission(permission: str):

    """
    FastAPI dependency factory.

    Authentication is resolved through the existing
    workflow authentication dependency.

    Resource-specific checks, such as approval limits,
    tenant isolation and separation of duties, remain
    the responsibility of the corresponding service.
    """

    if permission not in ALL_PERMISSIONS:

        raise ValueError(
            f"Unknown permission: {permission}"
        )

    from app.api.workflow import CurrentUser

    def dependency(user: CurrentUser):

        check_permission(
            user.role,
            permission,
        )

        return user

    return dependency