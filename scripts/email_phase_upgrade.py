"""Apply the staged email-verification integration."""

import argparse
import difflib

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true",
    )

    args = parser.parse_args()

    required = (
        "database/migrations/141_email_verification.sql",
        "backend/app/services/email_verification.py",
        "backend/tests/test_email_verification.py",
    )

    for name in required:

        if not (ROOT / name).is_file():

            raise SystemExit(
                f"Missing required file: {name}"
            )

    changes = {}

    def replace(name, old, new):

        path = ROOT / name

        original, current = changes.get(
            path,
            (None, None),
        )

        if original is None:

            original = current = path.read_text(
                encoding="utf-8"
            )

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

        "    COOKIE_SECURE: bool | None = None",

        """    AUTH_EMAIL_VERIFICATION_REQUIRED: bool = False

    AUTH_EMAIL_OTP_KEY: SecretStr | None = None

    AUTH_SMTP_HOST: str = ""

    AUTH_SMTP_PORT: int = Field(
        default=465,
        ge=1,
        le=65535,
    )

    AUTH_SMTP_FROM: str = ""
    AUTH_SMTP_USERNAME: str = ""
    AUTH_SMTP_PASSWORD: SecretStr | None = None

    COOKIE_SECURE: bool | None = None"""
    )

    replace(
        config,

        '        if self.JWT_ALGORITHM != "HS256":',

        """        if self.AUTH_EMAIL_VERIFICATION_REQUIRED and self.AUTH_STORAGE != "postgres":
            raise ValueError(
                "Email verification requires PostgreSQL."
            )

        if self.JWT_ALGORITHM != "HS256":"""
    )

    # ==========================================
    # PERSISTENT AUTHENTICATION
    # ==========================================

    service = "backend/app/services/persistent_auth.py"

    replace(
        service,

        "from app.core.release_support import notify_user",

        """from app.core.release_support import notify_user
from app.services import email_verification as email_gate"""
    )

    replace(
        service,

        "def needs_mfa(user):\n    return (",

        """def needs_mfa(user):
    if email_gate.enabled(get_settings()):
        return True

    return ("""
    )

    replace(
        service,

        "    timestamp = now()\n\n"
        "    new_family = family_id is None",

        """    settings = get_settings()

    email_gate.require_verified(user, settings)

    if email_gate.enabled(settings) and not user["mfa_enabled"]:
        raise AuthenticationError(
            "MFA enrollment is required."
        )

    timestamp = now()

    new_family = family_id is None"""
    )

    replace(
        service,

        "        require_active(user)\n\n"
        "        if (\n"
        '            user["role"] != claims.role',

        """        require_active(user)

        email_gate.require_verified(
            user,
            get_settings(),
        )

        if (
            user["role"] != claims.role"""
    )

    replace(
        service,

        "        require_active(user)\n\n"
        "        stored = session.execute(",

        """        require_active(user)

        email_gate.require_verified(
            user,
            get_settings(),
        )

        stored = session.execute("""
    )

    replace(
        service,

        "def create_challenge(session, user, enrollment=False):\n"
        "    challenge_id",

        """def create_challenge(session, user, enrollment=False):
    email_gate.require_verified(
        user,
        get_settings(),
    )

    challenge_id"""
    )

    replace(
        service,

        "    result = None\n"
        "    error = None\n\n"
        "    with transaction() as session:",

        """    result = None
    error = None
    email_delivery = None

    settings = get_settings()

    with transaction() as session:"""
    )

    replace(
        service,

        "            elif (\n"
        '                user["mfa_enabled"]\n'
        "                or needs_mfa(user)\n"
        "            ):",

        """            elif (
                email_gate.enabled(settings)
                and not email_gate.is_verified(user)
            ):

                record_attempt(
                    session,
                    request,
                    email,
                    True,
                )

                result, email_delivery = email_gate.begin(
                    session,
                    user,
                    settings,
                )

            elif (
                user["mfa_enabled"]
                or needs_mfa(user)
            ):"""
    )

    replace(
        service,

        "    if isinstance(result, tuple):\n\n"
        "        refresh, payload, expires_at = result",

        """    if email_delivery is not None:
        email_gate.deliver(
            settings,
            *email_delivery,
        )

    if isinstance(result, tuple):

        refresh, payload, expires_at = result"""
    )

    replace(
        service,

        "        require_active(user)\n\n"
        "        challenge = session.execute(",

        """        require_active(user)

        email_gate.require_verified(
            user,
            get_settings(),
        )

        challenge = session.execute("""
    )

    replace(
        service,

        "            refresh, payload, expires_at = successful_login(\n"
        "                session,\n"
        "                user,\n"
        "                request,\n"
        "            )",

        """            if (
                codes is not None
                and email_gate.enabled(get_settings())
            ):
                user = user_row(
                    session,
                    company,
                    identity,
                )

                require_active(user)

            refresh, payload, expires_at = successful_login(
                session,
                user,
                request,
            )"""
    )

    # ==========================================
    # AUTHENTICATION API
    # ==========================================

    api = "backend/app/api/auth.py"

    replace(
        api,

        "from app.services import persistent_auth as live",

        """from app.services import persistent_auth as live
from app.services import email_verification as email_gate"""
    )

    replace(
        api,

        "response_model=SessionTokenResponse | LoginChallenge,",

        "response_model=SessionTokenResponse | email_gate.EmailChallenge | LoginChallenge,"
    )

    replace(
        api,

        '@router.get("/session", response_model=CurrentUserResponse)',

        '''@router.post(
    "/email/verify",
    response_model=LoginChallenge,
    response_model_exclude_none=True,
)
def verify_email(
    body: email_gate.VerifyEmailRequest,
    request: Request,
    response: Response,
):
    return email_gate.confirm(
        body,
        request,
        response,
    )


@router.get("/session", response_model=CurrentUserResponse)'''
    )

    # ==========================================
    # DATABASE READINESS
    # ==========================================

    db = "backend/app/db/session.py"

    replace(
        db,

        "            # The table names are internal constants.",

        """            if getattr(
                get_settings(),
                "AUTH_EMAIL_VERIFICATION_REQUIRED",
                False,
            ):

                if "141" not in applied:
                    return False

                connection.execute(
                    text(
                        "SELECT email_verified_at, "
                        "email_verified_address "
                        "FROM users LIMIT 0"
                    )
                )

                connection.execute(
                    text(
                        "SELECT id "
                        "FROM auth_email_challenges LIMIT 0"
                    )
                )

            # The table names are internal constants."""
    )

    # ==========================================
    # ENVIRONMENT EXAMPLE
    # ==========================================

    replace(
        ".env.example",

        "AUTH_STORAGE=postgres",

        """AUTH_STORAGE=postgres

# Staged email verification.
# Do not enable before integration testing.

AUTH_EMAIL_VERIFICATION_REQUIRED=false

# Configure secrets outside version control.

AUTH_EMAIL_OTP_KEY=
AUTH_SMTP_HOST=
AUTH_SMTP_PORT=465
AUTH_SMTP_FROM=
AUTH_SMTP_USERNAME=
AUTH_SMTP_PASSWORD="""
    )

    # ==========================================
    # DOCUMENTATION
    # ==========================================

    replace(
        "backend/README.md",

        "# Final release runtime notes",

        """# Final release runtime notes

## Staged email verification

Migration 141 adds verification state and single-use email challenges.

The feature is disabled by default to preserve existing login clients.

When enabled with PostgreSQL and SMTP over implicit TLS, `/auth/login`
issues a password-bound email challenge for unverified users.

Repeat login with valid credentials after 60 seconds to replace the code.

Submit `challenge_token` and `code` to `POST /auth/email/verify`, then
complete the existing MFA challenge through `POST /auth/login/mfa`.

No access JWT is issued by the email endpoint.

Existing sessions are revoked on verification.

Do not enable this feature in production before PostgreSQL, SMTP,
frontend and legacy-account recovery tests, and before legal consent
and company activation are implemented.

Existing users are not auto-verified.
"""
    )

    # ==========================================
    # VALIDATE BEFORE WRITING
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

    for path, (_, new) in changes.items():

        path.write_text(
            new,
            encoding="utf-8",
        )

    print(
        f"Updated {len(changes)} files. "
        "Syntax validation passed."
    )


if __name__ == "__main__":

    main()