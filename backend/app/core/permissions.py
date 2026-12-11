
from app.schemas.auth import UserRole
from app.core.exceptions import PermissionDeniedError

COMMON = {
    "documents:upload", "documents:view",
    "documents:edit", "documents:review",
    "documents:comment", "matches:manage",
    "profile:self",
}

MANAGER = COMMON | {
    "flags:resolve",
    "documents:approve", "documents:reject",
    "documents:archive", "documents:restore",
    "exports:create", "reports:view",
    "reports:export", "analytics:view",
}

ADMIN = MANAGER | {
    "users:manage", "company:settings",
    "audit:view", "audit:export", "audit:verify",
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


def get_permissions(role: UserRole) -> list[str]:
    return sorted(ROLE_PERMISSIONS.get(role, frozenset()))


def check_permission(role: UserRole, permission: str) -> None:
    if permission not in ROLE_PERMISSIONS.get(role, frozenset()):
        raise PermissionDeniedError()
