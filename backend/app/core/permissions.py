"""Central role and permission policy for DocFlow AI."""

from app.schemas.auth import PlatformRole, UserRole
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


PLATFORM_SELECTABLE_PERMISSIONS = frozenset({
    "platform:overview:view",
    "platform:companies:view",
    "platform:companies:manage_status",
    "platform:users:view",
    "platform:users:activity",
    "platform:users:manage",
    "platform:finance:view",
    "platform:finance:manage",
    "platform:analytics:view",
    "platform:audit:view",
})

SUPER_ADMIN_EXCLUSIVE_PERMISSIONS = frozenset({
    "platform:staff:manage",
    "platform:settings:manage",
})

ALL_PLATFORM_PERMISSIONS = (
    PLATFORM_SELECTABLE_PERMISSIONS
    | SUPER_ADMIN_EXCLUSIVE_PERMISSIONS
    | frozenset({"profile:self"})
)


def normalize_platform_permissions(
    permissions: list[str] | set[str] | tuple[str, ...] | None,
) -> list[str]:
    if not permissions:
        return []
    cleaned = []
    for item in permissions:
        perm = str(item).strip()
        if perm not in PLATFORM_SELECTABLE_PERMISSIONS:
            raise ValueError(f"Unsupported platform permission: {perm}")
        if perm not in cleaned:
            cleaned.append(perm)
    return sorted(cleaned)


def get_platform_permissions(
    role: PlatformRole | str,
    granted: list[str] | tuple[str, ...] | set[str] = (),
) -> list[str]:
    role_val = getattr(role, "value", str(role))
    if role_val == PlatformRole.SUPER_ADMIN.value:
        return sorted(ALL_PLATFORM_PERMISSIONS)
    if role_val == PlatformRole.PLATFORM_STAFF.value:
        allowed = (set(granted or ()) & PLATFORM_SELECTABLE_PERMISSIONS) | {
            "profile:self"
        }
        return sorted(allowed)
    return []


def has_platform_permission(
    role: PlatformRole | str,
    granted: list[str] | tuple[str, ...] | set[str],
    permission: str,
) -> bool:
    return permission in get_platform_permissions(role, granted)


def check_platform_permission(
    role: PlatformRole | str,
    granted: list[str] | tuple[str, ...] | set[str],
    permission: str,
) -> None:
    if not has_platform_permission(role, granted, permission):
        raise PermissionDeniedError()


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
