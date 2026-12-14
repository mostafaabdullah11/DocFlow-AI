"""Preview or apply phase 3, with backups outside the project."""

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

    required = (
        "database/migrations/142_registration_consent.sql",
        "backend/app/services/registration.py",
        "backend/tests/test_registration.py",
        "database/tests/test_registration_consent.py",
    )

    for name in required:

        if not (ROOT / name).is_file():

            raise SystemExit(
                f"Missing required file: {name}"
            )

    changes = {}

    def replace(name, old, new):

        path = ROOT / name

        if path not in changes:

            source = path.read_text(
                encoding="utf-8"
            )

            changes[path] = (source, source)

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
    # AUTHENTICATION API
    # ==========================================

    api = "backend/app/api/auth.py"

    replace(
        api,

        "from typing import Annotated",

        "from typing import Annotated, Literal",
    )

    replace(
        api,

        "from app.services import email_verification as email_gate",

        """from app.services import email_verification as email_gate
from app.services import registration as registration_flow""",
    )

    replace(
        api,

        '@router.post(\n    "/register-company",',

        '''class RegistrationRequest(CompanyRegisterRequest):
    consent: registration_flow.RegistrationConsent | None = None


class PendingRegistrationResponse(CompanyRegistrationResponse):
    registration_status: Literal["PENDING_VERIFICATION"]


@router.get(
    "/legal/documents",
    response_model=list[registration_flow.LegalDocument],
)
def get_legal_documents(response: Response):

    if not email_gate.enabled(get_settings()):

        raise HTTPException(
            503,
            "Staged registration is unavailable.",
        )

    with live.transaction() as session:

        documents = registration_flow.current_documents(session)

    response.headers["Cache-Control"] = "no-store"

    return list(documents.values())


@router.post(
    "/register-company",''',
    )

    replace(
        api,

        "    response_model=CompanyRegistrationResponse,",

        "    response_model=PendingRegistrationResponse | CompanyRegistrationResponse,",
    )

    replace(
        api,

        '''def register_company(
    request: CompanyRegisterRequest,
    service: AuthServiceDep,
):
    return service.register_company(
        request=request
    )''',

        '''def register_company(
    request: RegistrationRequest,
    service: AuthServiceDep,
    http_request: Request,
):

    if email_gate.enabled(get_settings()):

        return registration_flow.register(
            request,
            http_request,
            live,
        )

    if request.consent is not None:

        raise HTTPException(
            503,
            "Staged registration is unavailable.",
        )

    return service.register_company(
        request=request
    )''',
    )

    # ==========================================
    # PERSISTENT AUTHENTICATION
    # ==========================================

    service = "backend/app/services/persistent_auth.py"

    replace(
        service,

        "from app.services import email_verification as email_gate",

        """from app.services import email_verification as email_gate
from app.services import registration as registration_flow""",
    )

    replace(
        service,

        '''                u.*,
                coalesce(''',

        '''                u.*,
                coalesce(
                    (to_jsonb(co)->>'registration_pending')::boolean,
                    FALSE
                ) AS company_registration_pending,
                coalesce(''',
    )

    replace(
        service,

        '''            FROM users u

            LEFT JOIN company_settings c''',

        '''            FROM users u

            JOIN companies co ON co.id=u.company_id

            LEFT JOIN company_settings c''',
    )

    # Never issue a token to a pending account.

    replace(
        service,

        '''    email_gate.require_verified(user, settings)

    if email_gate.enabled(settings)''',

        '''    registration_flow.require_session_ready(user)

    email_gate.require_verified(user, settings)

    if email_gate.enabled(settings)''',
    )

    # Validate both access-token and refresh-token paths.

    for after in (
        '        if (\n            user["role"] != claims.role',

        '        stored = session.execute(',
    ):

        replace(
            service,

            '''        require_active(user)

        email_gate.require_verified(
            user,
            get_settings(),
        )

''' + after,

            '''        require_active(user)

        registration_flow.require_session_ready(user)

        email_gate.require_verified(
            user,
            get_settings(),
        )

''' + after,
        )

    # Protect MFA challenge creation.

    replace(
        service,

        '''def create_challenge(session, user, enrollment=False):
    email_gate.require_verified(''',

        '''def create_challenge(session, user, enrollment=False):

    registration_flow.require_setup_allowed(
        user,
        get_settings(),
    )

    email_gate.require_verified(''',
    )

    # Pending accounts can use only the permitted setup flow.

    replace(
        service,

        '''            elif (
                email_gate.enabled(settings)
                and not email_gate.is_verified(user)
            ):''',

        '''            elif not registration_flow.setup_allowed(user, settings):

                record_attempt(
                    session,
                    request,
                    email,
                    False,
                )

                error = "INVALID"

            elif (
                email_gate.enabled(settings)
                and not email_gate.is_verified(user)
            ):''',
    )

    replace(
        service,

        '''        require_active(user)

        email_gate.require_verified(
            user,
            get_settings(),
        )

        challenge = session.execute(''',

        '''        require_active(user)

        registration_flow.require_setup_allowed(
            user,
            get_settings(),
        )

        email_gate.require_verified(
            user,
            get_settings(),
        )

        challenge = session.execute(''',
    )

    # Activation occurs after MFA and before token issuance.

    replace(
        service,

        '''            refresh, payload, expires_at = successful_login(
                session,
                user,
                request,
            )''',

        '''            user = registration_flow.activate_after_mfa(
                session,
                user,
                request,
                get_settings(),
                audit,
            )

            refresh, payload, expires_at = successful_login(
                session,
                user,
                request,
            )''',
    )

    # ==========================================
    # DATABASE READINESS
    # ==========================================

    db = "backend/app/db/session.py"

    replace(
        db,

        '                if "141" not in applied:',

        '                if not {"141", "142"}.issubset(applied):',
    )

    replace(
        db,

        "            # The table names are internal constants.",

        '''                for query in (
                    "SELECT registration_pending FROM companies LIMIT 0",
                    "SELECT registration_pending FROM users LIMIT 0",
                    "SELECT kind, version FROM legal_documents LIMIT 0",
                    "SELECT user_id, kind, version FROM user_consents LIMIT 0",
                ):

                    connection.execute(text(query))

            # The table names are internal constants.''',
    )

    # ==========================================
    # DOCUMENTATION
    # ==========================================

    replace(
        "backend/README.md",

        "## Staged email verification",

        """## Staged company registration

Apply migrations 141 and 142 on an isolated test database before testing.

Keep AUTH_EMAIL_VERIFICATION_REQUIRED=false until the frontend and security
integration tests are ready.

Publish approved terms and privacy text into legal_documents as separate
versioned rows; exactly one current row per kind.

Never reuse a version for changed content.
No policy text is seeded automatically.

GET /auth/legal/documents returns the current policies when the feature is on.

POST /auth/register-company then requires consent with terms_version,
privacy_version and accepted=true.

The company and owner remain pending.

Log in with the registered password to receive an email challenge; finish
email verification and MFA through the existing challenge routes.

Successful MFA activates the company and owner in the token transaction.

Legacy accounts are not backfilled as consented.

Consent renewals, incomplete registration cleanup and trusted devices are
separate work items.

## Staged email verification""",
    )

    replace(
        "backend/README.md",

        "and before legal consent\nand company activation are implemented.",

        "and before the remaining security requirements are implemented.",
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
    # BACKUP BEFORE APPLYING CHANGES
    # ==========================================

    backup = Path(
        tempfile.mkdtemp(
            prefix="docflow-phase3-"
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