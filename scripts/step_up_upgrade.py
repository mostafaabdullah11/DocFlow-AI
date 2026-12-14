"""Preview/apply phase 5 with backups; no database writes."""

import argparse
import difflib
import shutil
import tempfile

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true",
    )

    args = parser.parse_args()

    for name in (
        "backend/app/services/step_up.py",
        "backend/tests/test_step_up.py",
    ):

        path = ROOT / name

        if not path.is_file():

            raise SystemExit(
                f"Missing {name}"
            )

        compile(
            path.read_bytes(),
            str(path),
            "exec",
        )

    changes = {}

    def replace(name, old, new):

        path = ROOT / name

        if path not in changes:

            source = path.read_text(
                encoding="utf-8"
            )

            changes[path] = (
                source,
                source,
            )

        original, current = changes[path]

        if current.count(old) != 1:

            raise SystemExit(
                f"Unexpected source in {name}; "
                "no changes applied."
            )

        changes[path] = (
            original,
            current.replace(old, new, 1),
        )

    # ==========================================
    # ACCOUNT SCHEMAS
    # ==========================================

    schema = "backend/app/schemas/accounts.py"

    replace(
        schema,

        "class PasswordChange(StrictModel):\n",

        "class PasswordChange(StrictModel):\n\n"
        "    mfa_code: SecretStr | None = None\n",
    )

    # ==========================================
    # ACCOUNT API
    # ==========================================

    accounts = "backend/app/api/accounts.py"

    replace(
        accounts,

        "    APIRouter,\n",

        "    APIRouter,\n    Request,\n",
    )

    replace(
        accounts,

        "from app.core.dependencies import BearerTokenDep",

        """from app.core.dependencies import BearerTokenDep
from app.core.security import decode_access_token
from app.services import persistent_auth as live
from app.services import email_verification as email_gate
from app.services import step_up""",
    )

    replace(
        accounts,

        "def change_password(\n    body: PasswordChange,",

        "def change_password(\n"
        "    body: PasswordChange,\n"
        "    request: Request,",
    )

    replace(
        accounts,

        '''    svc.change_password(
        actor,
        body.current_password.get_secret_value(),
        body.new_password.get_secret_value(),
    )''',

        '''    if email_gate.enabled(live.get_settings()):
        step_up.change_password(
            decode_access_token(token),
            body,
            request,
            live,
            validate_password_value,
        )
    else:
        svc.change_password(
            actor,
            body.current_password.get_secret_value(),
            body.new_password.get_secret_value(),
        )''',
    )

    # ==========================================
    # AUTHENTICATION API
    # ==========================================

    api = "backend/app/api/auth.py"

    replace(
        api,

        "from app.services import trusted_devices as trusted",

        """from app.services import trusted_devices as trusted
from app.services import step_up""",
    )

    replace(
        api,

        '@router.post("/mfa/recovery-codes")',

        '''@router.post("/mfa/reset/setup")
def reset_mfa_setup(
    response: Response,
    token: BearerTokenDep,
):
    if not persistent() or not email_gate.enabled(get_settings()):
        raise HTTPException(
            503,
            "Staged MFA reset is unavailable.",
        )

    response.headers["Cache-Control"] = "no-store"

    return step_up.reset_setup(
        decode_access_token(token),
        live,
    )


@router.post("/mfa/reset")
def reset_mfa_confirm(
    body: step_up.ResetRequest,
    request: Request,
    response: Response,
    token: BearerTokenDep,
):
    if not persistent() or not email_gate.enabled(get_settings()):
        raise HTTPException(
            503,
            "Staged MFA reset is unavailable.",
        )

    codes = step_up.reset_confirm(
        decode_access_token(token),
        body,
        request,
        live,
    )

    _clear_session_cookies(response)

    response.delete_cookie(
        trusted.COOKIE,
        path="/auth",
        secure=True,
        httponly=True,
        samesite="strict",
    )

    response.headers["Cache-Control"] = "no-store"

    return {"recovery_codes": codes}


@router.post("/mfa/recovery/regenerate")
@router.post("/mfa/recovery-codes")''',
    )

    # ==========================================
    # PERSISTENT AUTHENTICATION
    # ==========================================

    live = "backend/app/services/persistent_auth.py"

    replace(
        live,

        "from app.services import trusted_devices as trusted",

        """from app.services import trusted_devices as trusted
from app.services import step_up""",
    )

    replace(
        live,

        '''            elif action == "recovery_codes":

                result = create_recovery_codes(
                    session, current
                )''',

        '''            elif action == "recovery_codes":

                result = create_recovery_codes(
                    session, current
                )

                step_up.revoke_trust(
                    session,
                    current,
                )

                step_up.invalidate_challenges(
                    session,
                    current,
                )

                notify_user(
                    session,
                    current["company_id"],
                    current["id"],
                    "N9",
                    "recovery_regenerated",
                )''',
    )

    # Revoke older sessions before recovery login.

    replace(
        live,

        '''            refresh, payload, expires_at = successful_login(
                session,
                user,
                request,
            )

            if trusted.enabled(settings):''',

        '''            if email_gate.enabled(settings) and not trusted.totp_only(code):

                revoke_all(
                    session,
                    user,
                    "recovery_code_used",
                )

                step_up.revoke_trust(
                    session,
                    user,
                )

                step_up.invalidate_challenges(
                    session,
                    user,
                )

                audit(
                    session,
                    user,
                    request,
                    "auth.recovery_code_used",
                )

                notify_user(
                    session,
                    user["company_id"],
                    user["id"],
                    "N9",
                    "recovery_used",
                )

            refresh, payload, expires_at = successful_login(
                session,
                user,
                request,
            )

            if trusted.enabled(settings):''',
    )

    # ==========================================
    # SECURITY NOTIFICATIONS
    # ==========================================

    replace(
        "backend/app/core/release_support.py",

        "SECURITY_MESSAGES = {",

        '''SECURITY_MESSAGES = {

    "mfa_reset": (
        "Authenticator reset",
        "Your authenticator was replaced and previous sessions revoked.",
    ),

    "recovery_regenerated": (
        "Recovery codes replaced",
        "Your previous recovery codes and trusted devices were revoked.",
    ),

    "recovery_used": (
        "Recovery code used",
        "A recovery code was used to sign in. Previous sessions were revoked.",
    ),''',
    )

    # ==========================================
    # DOCUMENTATION
    # ==========================================

    replace(
        "backend/README.md",

        "## Staged trusted devices",

        """## Staged step-up and recovery

When AUTH_EMAIL_VERIFICATION_REQUIRED=true, password changes require
mfa_code from the authenticator as well as the current password.

POST /auth/mfa/reset/setup returns a five-minute encrypted setup token
bound to the authenticated session and current factor.

The old factor remains active until POST /auth/mfa/reset confirms
password, current_code (TOTP or unused recovery code),
new_code and reset_token.

Reset revokes prior sessions, challenges and trusted devices and returns
replacement recovery codes. Store them securely; they are returned once.

Recovery sign-in revokes older sessions in the staged flow.

Loss of both authenticator and recovery codes requires a separate approved
identity-proofing process; email alone must not reset MFA.

Do not enable the staged flags before PostgreSQL and security integration tests.

## Staged trusted devices""",
    )

    # ==========================================
    # VALIDATION
    # ==========================================

    for path, (old, new) in changes.items():

        if path.suffix == ".py":

            compile(
                new,
                str(path),
                "exec",
            )

        print(
            "".join(
                difflib.unified_diff(
                    old.splitlines(True),
                    new.splitlines(True),

                    fromfile=str(path),
                    tofile=str(path),
                )
            )
        )

    if not args.apply:

        print(
            "Preview only. No files modified."
        )

        return

    # ==========================================
    # BACKUP
    # ==========================================

    backup = Path(
        tempfile.mkdtemp(
            prefix="docflow-phase5-"
        )
    )

    for path in changes:

        target = (
            backup / path.relative_to(ROOT)
        )

        target.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        shutil.copy2(
            path,
            target,
        )

    try:

        for path, (_, new) in changes.items():

            path.write_text(
                new,
                encoding="utf-8",
            )

    except OSError:

        for path in changes:

            shutil.copy2(
                backup / path.relative_to(ROOT),
                path,
            )

        raise

    print(
        f"Updated {len(changes)} files. "
        f"Backup: {backup}"
    )


if __name__ == "__main__":

    main()