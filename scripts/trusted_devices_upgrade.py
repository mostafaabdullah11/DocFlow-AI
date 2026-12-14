"""Preview/apply phase 4 without touching production data."""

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
        "database/migrations/143_trusted_devices.sql",
        "backend/app/services/trusted_devices.py",
        "backend/tests/test_trusted_devices.py",
        "database/tests/test_trusted_devices.py",
    ):

        path = ROOT / name

        if not path.is_file():

            raise SystemExit(
                f"Missing {name}"
            )

        if path.suffix == ".py":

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
    # CONFIGURATION
    # ==========================================

    config = "backend/app/core/config.py"

    replace(
        config,

        "    AUTH_EMAIL_VERIFICATION_REQUIRED: bool = False",

        """    AUTH_EMAIL_VERIFICATION_REQUIRED: bool = False
    AUTH_TRUSTED_DEVICES_ENABLED: bool = False""",
    )

    replace(
        config,

        '        if self.JWT_ALGORITHM != "HS256":',

        '''        if self.AUTH_TRUSTED_DEVICES_ENABLED and (
            self.AUTH_STORAGE != "postgres"
            or not self.AUTH_EMAIL_VERIFICATION_REQUIRED
            or not self.secure_cookies
        ):
            raise ValueError("Trusted devices require PostgreSQL, email verification and secure cookies.")

        if self.JWT_ALGORITHM != "HS256":''',
    )

    # ==========================================
    # PERSISTENT AUTHENTICATION
    # ==========================================

    live = "backend/app/services/persistent_auth.py"

    replace(
        live,

        "from app.services import registration as registration_flow",

        """from app.services import registration as registration_flow
from app.services import trusted_devices as trusted""",
    )

    replace(
        live,

        "    if new_family:\n\n        known_client",

        "    if new_family and not trusted.enabled(settings):\n\n        known_client",
    )

    replace(
        live,

        '''            elif (
                user["mfa_enabled"]
                or needs_mfa(user)
            ):''',

        '''            elif trusted.enabled(settings) and trusted.match(
                session, user, request, settings, request_ip(request), now()
            ):
                audit(session, user, request, "auth.trusted_device_login")
                result = successful_login(session, user, request)

            elif (
                user["mfa_enabled"]
                or needs_mfa(user)
            ):''',
    )

    replace(
        live,

        '''def complete_challenge(
    challenge_token,
    code,
    request,
    response,
):''',

        '''def complete_challenge(
    challenge_token,
    code,
    request,
    response,
    *,
    trust_device=False,
):''',
    )

    replace(
        live,

        '''    company, challenge_id = parse_opaque_token(
        challenge_token
    )

    result = None''',

        '''    settings = get_settings()
    credential = None
    company, challenge_id = parse_opaque_token(
        challenge_token
    )

    result = None''',
    )

    replace(
        live,

        '''            if codes is not None:
                payload["recovery_codes"] = codes''',

        '''            if trusted.enabled(settings):
                if not trusted.totp_only(code):
                    trusted.revoke_all(session, user)
                elif trust_device:
                    credential = trusted.remember(
                        session, user, request, settings, request_ip(request), now()
                    )
                    if credential is not None:
                        audit(session, user, request, "auth.trusted_device_registered")
                notify_user(session, user["company_id"], user["id"], "N9", "new_session")

            if codes is not None:
                payload["recovery_codes"] = codes''',
    )

    replace(
        live,

        '''    put_cookies(response, refresh, expires_at=expires_at)

    return payload


def optional_setup''',

        '''    put_cookies(response, refresh, expires_at=expires_at)
    if credential is not None:
        trusted.set_cookie(response, credential)

    return payload


def optional_setup''',
    )

    replace(
        live,

        '''                audit(
                    session,
                    user,
                    request,
                    "auth.refresh_reuse",''',

        '''                if trusted.enabled(get_settings()):
                    trusted.revoke_all(session, user)

                audit(
                    session,
                    user,
                    request,
                    "auth.refresh_reuse",''',
    )

    # ==========================================
    # AUTHENTICATION API
    # ==========================================

    api = "backend/app/api/auth.py"

    replace(
        api,

        "from pydantic import BaseModel, Field, SecretStr",

        "from pydantic import BaseModel, Field, SecretStr, StrictBool",
    )

    replace(
        api,

        "from app.services import registration as registration_flow",

        """from app.services import registration as registration_flow
from app.services import trusted_devices as trusted""",
    )

    replace(
        api,

        "class VerifyMFARequest(BaseModel):",

        """class VerifyMFARequest(BaseModel):
    trust_device: StrictBool = False
""",
    )

    replace(
        api,

        '''    if persistent():

        return live.complete_challenge(
            body.challenge_token,
            body.code.strip(),
            request,
            response,
        )''',

        '''    if body.trust_device and not trusted.enabled(get_settings()):
        raise HTTPException(503, "Trusted devices are unavailable.")

    if persistent():

        return live.complete_challenge(
            body.challenge_token,
            body.code.strip(),
            request,
            response,
            trust_device=body.trust_device,
        )''',
    )

    replace(
        api,

        '''@router.get(
    "/mfa/status",''',

        '''@router.get("/devices")
def list_trusted_devices(
    request: Request,
    response: Response,
    token: BearerTokenDep,
    service: AuthServiceDep,
):
    if not persistent() or not trusted.enabled(get_settings()):
        raise HTTPException(503, "Trusted devices are unavailable.")

    user = service.get_current_user_record(token)

    with live.transaction(user.company_id) as session:

        current = live.user_row(session, user.company_id, user.id)

        live.require_active(current)

        registration_flow.require_session_ready(current)

        email_gate.require_verified(current, get_settings())

        result = trusted.list_devices(session, current, request)

    response.headers["Cache-Control"] = "private, no-store"

    return {"items": result}


@router.delete("/devices/{device_id}", status_code=204)
def revoke_trusted_device(
    device_id: UUID,
    request: Request,
    response: Response,
    token: BearerTokenDep,
    service: AuthServiceDep,
):
    if not persistent() or not trusted.enabled(get_settings()):
        raise HTTPException(503, "Trusted devices are unavailable.")

    user = service.get_current_user_record(token)

    with live.transaction(user.company_id) as session:

        current = live.user_row(session, user.company_id, user.id)

        live.require_active(current)

        registration_flow.require_session_ready(current)

        email_gate.require_verified(current, get_settings())

        clear = trusted.revoke(session, current, device_id, request)

        live.audit(session, current, request, "auth.trusted_device_revoked")

    if clear:

        response.delete_cookie(
            trusted.COOKIE,
            path="/auth",
            httponly=True,
            secure=True,
            samesite="strict",
        )

    response.headers["Cache-Control"] = "no-store"


@router.get(
    "/mfa/status",''',
    )

    # ==========================================
    # DATABASE READINESS
    # ==========================================

    db = "backend/app/db/session.py"

    replace(
        db,

        "            # The table names are internal constants.",

        '''            if getattr(get_settings(), "AUTH_TRUSTED_DEVICES_ENABLED", False):
                if "143" not in applied:
                    return False

                connection.execute(
                    text("SELECT id FROM auth_trusted_devices LIMIT 0")
                )

            # The table names are internal constants.''',
    )

    # ==========================================
    # ENVIRONMENT EXAMPLE
    # ==========================================

    replace(
        ".env.example",

        "AUTH_EMAIL_VERIFICATION_REQUIRED=false",

        """AUTH_EMAIL_VERIFICATION_REQUIRED=false
AUTH_TRUSTED_DEVICES_ENABLED=false""",
    )

    # ==========================================
    # DOCUMENTATION
    # ==========================================

    replace(
        "backend/README.md",

        "## Staged company registration",

        """## Staged trusted devices

Migration 143 stores hashes of browser credentials.

Keep AUTH_TRUSTED_DEVICES_ENABLED=false until step-up authentication,
frontend and PostgreSQL security tests are complete.

Requires AUTH_EMAIL_VERIFICATION_REQUIRED=true and secure cookies over HTTPS.

After password and successful TOTP, POST /auth/login/mfa accepts
trust_device=true.

Trust expires after 30 days without extension.

A changed client IP or User-Agent requires MFA.

Recovery codes cannot enroll trusted devices.

GET /auth/devices lists devices.

DELETE /auth/devices/{id} revokes trust, not sessions.

Existing session revocation endpoints remain available.

Account security changes invalidate trust in the database.

## Staged company registration""",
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
            prefix="docflow-phase4-"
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