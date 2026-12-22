
from uuid import UUID

from fastapi import (
    APIRouter,
    HTTPException,
    Request,
    Response,
)

from sqlalchemy import text

from app.api.live_business import private, scoped
from app.api.live_features import audit
from app.api.workflow import CurrentUser
from app.core.permissions import check_permission
from app.repositories.postgres_workspace_repository import lock_company
from app.services import step_up
from app.services.persistent_auth import revoke_all, user_row
from app.services.workflow_integration import active_actor


router = APIRouter(
    tags=["Administrative Security"]
)


@router.post(
    "/users/{user_id}/reset-mfa",
    status_code=204,
)
def reset_user_mfa(
    user_id: UUID,
    user: CurrentUser,
    request: Request,
):

    check_permission(
        user.role,
        "users:manage",
    )

    if user.id == user_id:
        raise HTTPException(
            403,
            "Use your account security settings to manage your own MFA.",
        )

    with scoped(user) as session:

        lock_company(
            session,
            user.company_id,
        )

        actor = active_actor(
            session,
            user.company_id,
            user.id,
        )

        check_permission(
            actor.role,
            "users:manage",
        )

        target = user_row(
            session,
            user.company_id,
            user_id,
        )

        if target is None:
            raise HTTPException(
                404,
                "User not found.",
            )

        if target["role"] == "OWNER":
            raise HTTPException(
                403,
                "Owner MFA cannot be reset through employee management.",
            )

        if target["role"] == "ADMIN":

            check_permission(
                actor.role,
                "users:reset_admin_mfa",
            )

        params = {
            "company": user.company_id,
            "target": user_id,
        }

        session.execute(
            text("""
                UPDATE users SET
                    mfa_enabled = FALSE,
                    mfa_secret_encrypted = NULL,
                    mfa_enrolled_at = NULL,
                    mfa_setup_expires_at = NULL,
                    mfa_last_step = -1
                WHERE company_id = :company
                  AND id = :target
            """),
            params,
        )

        session.execute(
            text("""
                DELETE FROM user_recovery_codes
                WHERE company_id = :company
                  AND user_id = :target
            """),
            params,
        )

        session.execute(
            text("""
                UPDATE auth_mfa_challenges SET
                    consumed_at = clock_timestamp(),
                    pending_secret_encrypted = NULL
                WHERE company_id = :company
                  AND user_id = :target
                  AND consumed_at IS NULL
            """),
            params,
        )

        revoke_all(
            session,
            target,
            "administrative_mfa_reset",
        )

        step_up.revoke_trust(
            session,
            target,
        )

        session.execute(
            text("""
                INSERT INTO notifications(
                    company_id,
                    user_id,
                    event_code,
                    title,
                    body,
                    entity_type,
                    entity_id
                )
                VALUES (
                    :company,
                    :target,
                    'N9',
                    'Account security updated',
                    'An authorized administrator reset your MFA. '
                    'Existing sessions have been revoked.',
                    'user',
                    :target
                )
            """),
            params,
        )

        audit(
            session,
            user,
            request,
            "user.mfa_reset",
            "user",
            user_id,
        )

        audit(
            session,
            user,
            request,
            "auth.session_revoked",
            "user",
            user_id,
        )

    response = Response(status_code=204)

    private(response)

    return response


@router.get("/users/{user_id}/security-status")
def user_security_status(
    user_id: UUID,
    user: CurrentUser,
    response: Response,
):

    check_permission(
        user.role,
        "users:manage",
    )

    private(response)

    with scoped(user) as session:

        actor = active_actor(
            session,
            user.company_id,
            user.id,
        )

        check_permission(
            actor.role,
            "users:manage",
        )

        row = session.execute(
            text("""
                SELECT
                    id,
                    role,
                    is_active,
                    mfa_enabled,
                    mfa_enrolled_at,
                    last_login_at,
                    locked_until,
                    must_change_password
                FROM users
                WHERE company_id = :company
                  AND id = :target
            """),
            {
                "company": user.company_id,
                "target": user_id,
            },
        ).mappings().one_or_none()

        if row is None:
            raise HTTPException(
                404,
                "User not found.",
            )

        if (
            row["role"] in {"ADMIN", "OWNER"}
            and actor.role != "OWNER"
            and user.id != user_id
        ):
            raise HTTPException(
                403,
                "This account requires owner authorization.",
            )

        return dict(row)
