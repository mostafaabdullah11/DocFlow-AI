
import pytest

from app.core.exceptions import PermissionDeniedError
from app.core.permissions import check_permission
from app.schemas.auth import UserRole


@pytest.mark.parametrize("role", [UserRole.OWNER, UserRole.ADMIN])
def test_manage_users_allowed(role):
    check_permission(role, "users:manage")


@pytest.mark.parametrize("role", [UserRole.MANAGER, UserRole.EMPLOYEE])
def test_manage_users_denied(role):
    with pytest.raises(PermissionDeniedError):
        check_permission(role, "users:manage")
