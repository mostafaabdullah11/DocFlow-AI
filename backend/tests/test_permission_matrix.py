
import pytest

from app.core.exceptions import PermissionDeniedError
from app.core.permissions import (
    check_permission,
    get_permissions,
    has_permission,
    require_permission,
)
from app.schemas.auth import UserRole


ALL_ROLES = tuple(UserRole)

SUPERVISORS = (
    UserRole.OWNER,
    UserRole.ADMIN,
    UserRole.MANAGER,
)

ADMINS = (
    UserRole.OWNER,
    UserRole.ADMIN,
)

OWNERS = (UserRole.OWNER,)


# Independent expected permission matrix.
EXPECTED = {
    "documents:upload": ALL_ROLES,
    "documents:view": ALL_ROLES,
    "documents:edit": ALL_ROLES,
    "documents:review": ALL_ROLES,
    "documents:comment": ALL_ROLES,
    "matches:manage": ALL_ROLES,
    "profile:self": ALL_ROLES,

    "flags:resolve": SUPERVISORS,
    "documents:approve": SUPERVISORS,
    "documents:reject": SUPERVISORS,
    "documents:archive": SUPERVISORS,
    "documents:restore": SUPERVISORS,
    "exports:create": SUPERVISORS,
    "reports:view": SUPERVISORS,
    "reports:export": SUPERVISORS,
    "analytics:view": SUPERVISORS,

    "users:manage": ADMINS,
    "company:settings": ADMINS,
    "audit:view": ADMINS,
    "audit:export": ADMINS,
    "audit:verify": ADMINS,

    "users:manage_admins": OWNERS,
    "company:transfer_ownership": OWNERS,
    "users:reset_admin_mfa": OWNERS,
}


@pytest.mark.parametrize("role", ALL_ROLES)
@pytest.mark.parametrize(
    "permission,allowed_roles",
    EXPECTED.items(),
)
def test_policy_matrix(
    role,
    permission,
    allowed_roles,
):
    allowed = role in allowed_roles

    assert has_permission(
        role,
        permission,
    ) is allowed

    if allowed:
        check_permission(role, permission)
    else:
        with pytest.raises(PermissionDeniedError):
            check_permission(role, permission)


@pytest.mark.parametrize("role", ALL_ROLES)
def test_permission_list_matches_expected_policy(role):
    expected = sorted(
        name
        for name, roles in EXPECTED.items()
        if role in roles
    )

    assert get_permissions(role) == expected


@pytest.mark.parametrize("role", ALL_ROLES)
def test_unknown_permission_denied_by_default(role):
    assert not has_permission(
        role,
        "unknown:permission",
    )

    with pytest.raises(PermissionDeniedError):
        check_permission(
            role,
            "unknown:permission",
        )


def test_invalid_permission_dependency_rejected():
    with pytest.raises(
        ValueError,
        match="Unknown permission",
    ):
        require_permission("unknown:permission")
