"""Interactive secure bootstrap & emergency recovery CLI for the DocFlow AI Super Admin.

Usage (Docker Compose on Windows / Linux / macOS):
    docker compose exec -it backend python -m app.cli.bootstrap_super_admin

Emergency recovery (requires host/container shell access to PostgreSQL):
    docker compose exec -it backend python -m app.cli.bootstrap_super_admin --reset-mfa
    docker compose exec -it backend python -m app.cli.bootstrap_super_admin --reset-password

Security guarantees:
- Never accepts passwords as CLI arguments (prevents shell history & process table exposure).
- Prompts interactively with hidden password input (`getpass`).
- Uses Argon2 password hashing via `app.core.security.hash_password`.
- Enforces single initial SUPER_ADMIN bootstrap and mandatory TOTP MFA on next login.
- Records every operation in the immutable `platform_audit_logs` hash chain.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from pydantic import EmailStr, SecretStr, TypeAdapter
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import ResourceConflictError
from app.core.security import hash_password
from app.schemas.auth import validate_password_value
from app.services.platform_auth import (
    bootstrap_super_admin_account,
    persistent,
    platform_transaction,
    record_platform_audit,
)


def _prompt_nonempty(prompt_label: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default else ""
    value = input(f"{prompt_label}{suffix}: ").strip()
    if not value and default is not None:
        return default
    return value


def _prompt_password(email: str, label: str = "Super Admin password") -> str:
    first = getpass.getpass(f"{label} (min 12 chars, input hidden): ")
    second = getpass.getpass(f"Confirm {label.lower()} (input hidden): ")
    if first != second:
        raise ValueError("Passwords do not match.")
    validate_password_value(SecretStr(first), email=email)
    return first


def _run_bootstrap() -> int:
    if not persistent():
        print("ERROR: Bootstrap requires PostgreSQL storage.", file=sys.stderr)
        return 1
    print("==========================================================")
    print(" DocFlow AI — Initial Super Admin Bootstrap")
    print("==========================================================")

    if persistent():
        with platform_transaction() as session:
            already = session.execute(
                text(
                    "SELECT EXISTS(SELECT 1 FROM platform_users WHERE role = 'SUPER_ADMIN')"
                )
            ).scalar_one()
            if already:
                print(
                    "ERROR: An initial SUPER_ADMIN account already exists. "
                    "Duplicate bootstrap is prohibited.",
                    file=sys.stderr,
                )
                return 1

    raw_email = _prompt_nonempty("Enter Super Admin email address")
    try:
        email = (
            str(TypeAdapter(EmailStr).validate_python(raw_email))
            .strip()
            .lower()
        )
    except Exception:
        print("ERROR: Enter a valid email address.", file=sys.stderr)
        return 1
    if _prompt_nonempty("Re-enter the Super Admin email address").casefold() != email:
        print("ERROR: Email addresses did not match. The account was not created.", file=sys.stderr)
        return 1

    full_name = _prompt_nonempty("Enter Super Admin full name", default="Platform Owner")
    if len(full_name) < 2 or len(full_name) > 150:
        print(
            "ERROR: Full name must contain between 2 and 150 characters.",
            file=sys.stderr,
        )
        return 1

    try:
        password = _prompt_password(email)
        created = bootstrap_super_admin_account(
            email=email,
            full_name=full_name,
            plain_password=password,
        )
    except (ValueError, ResourceConflictError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print("")
    print("SUCCESS: Initial Super Admin account created.")
    print(f"  Account ID : {created.id}")
    print(f"  Email      : {created.email}")
    print(f"  Role       : {created.role.value}")
    print("  MFA Policy : Mandatory TOTP enrollment required on first sign-in.")
    return 0


def _correct_unenrolled_email() -> int:
    if not persistent():
        print("ERROR: Email correction requires PostgreSQL storage.", file=sys.stderr)
        return 1
    with platform_transaction() as session:
        owner = session.execute(text("""
            SELECT id, email FROM platform_users
            WHERE role = 'SUPER_ADMIN' AND mfa_enabled = FALSE
              AND last_login_at IS NULL AND mfa_enrolled_at IS NULL
            FOR UPDATE
        """)).mappings().one_or_none()
        if owner is None:
            print("ERROR: Only an unenrolled Super Admin can use this command.", file=sys.stderr)
            return 1
        print(f"Current bootstrap email: {owner['email']}")
        try:
            corrected = str(TypeAdapter(EmailStr).validate_python(
                _prompt_nonempty("Enter the corrected email address")
            )).strip().lower()
        except ValueError:
            print("ERROR: Enter a valid email address.", file=sys.stderr)
            return 1
        if _prompt_nonempty("Re-enter the corrected email address").casefold() != corrected:
            print("ERROR: Email addresses did not match.", file=sys.stderr)
            return 1
        try:
            with session.begin_nested():
                session.execute(text("""
                    UPDATE platform_users
                    SET email = :email, failed_login_count = 0, locked_until = NULL
                    WHERE id = :id
                """), {"email": corrected, "id": owner["id"]})
                session.execute(text("""
                    UPDATE platform_mfa_challenges
                    SET consumed_at = clock_timestamp(), pending_secret_encrypted = NULL
                    WHERE user_id = :id AND consumed_at IS NULL
                """), {"id": owner["id"]})
        except IntegrityError:
            print("ERROR: The corrected email is already reserved.", file=sys.stderr)
            return 1
        record_platform_audit(
            session,
            actor_id=owner["id"],
            actor_email=corrected,
            actor_role="SYSTEM",
            action="platform.bootstrap_email_corrected",
            category="SECURITY",
            target_type="platform_user",
            target_id=str(owner["id"]),
            target_label=corrected,
            outcome="SUCCESS",
        )
    print("Bootstrap email updated. Sign in with the corrected address and enroll MFA.")
    return 0


def _run_recovery(*, reset_mfa: bool, reset_password: bool) -> int:
    if not persistent():
        print(
            "ERROR: Emergency recovery requires PostgreSQL storage (AUTH_STORAGE=postgres).",
            file=sys.stderr,
        )
        return 1

    print("==========================================================")
    print(" DocFlow AI — Super Admin Emergency Recovery")
    print("==========================================================")

    confirm_email = _prompt_nonempty("Confirm existing Super Admin email address").lower()
    new_hash = None
    if reset_password:
        try:
            new_pw = _prompt_password(confirm_email, label="New Super Admin password")
            new_hash = hash_password(new_pw)
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    with platform_transaction() as session:
        owner = session.execute(
            text("""
                SELECT id, email, full_name
                FROM platform_users
                WHERE role = 'SUPER_ADMIN'
                FOR UPDATE
            """)
        ).mappings().one_or_none()

        if owner is None:
            print("ERROR: No SUPER_ADMIN account exists yet.", file=sys.stderr)
            return 1

        if owner["email"].strip().lower() != confirm_email:
            record_platform_audit(
                session,
                actor_id=owner["id"],
                actor_email=owner["email"],
                actor_role="SYSTEM",
                action="platform.super_admin_recovery_denied",
                category="SECURITY",
                target_type="platform_user",
                target_id=str(owner["id"]),
                target_label=owner["email"],
                outcome="DENIED",
                details={"reason": "EMAIL_CONFIRMATION_MISMATCH"},
            )
            print(
                "ERROR: Email address does not match the registered Super Admin account.",
                file=sys.stderr,
            )
            return 1

        if reset_mfa:
            session.execute(
                text("""
                    UPDATE platform_users
                    SET mfa_enabled = FALSE,
                        mfa_secret_encrypted = NULL,
                        mfa_enrolled_at = NULL,
                        mfa_setup_expires_at = NULL,
                        mfa_last_step = -1,
                        failed_login_count = 0,
                        locked_until = NULL
                    WHERE id = :id
                """),
                {"id": owner["id"]},
            )
            session.execute(
                text("DELETE FROM platform_recovery_codes WHERE user_id = :id"),
                {"id": owner["id"]},
            )
            session.execute(
                text("""
                    UPDATE platform_mfa_challenges
                    SET consumed_at = clock_timestamp(),
                        pending_secret_encrypted = NULL
                    WHERE user_id = :id
                      AND consumed_at IS NULL
                """),
                {"id": owner["id"]},
            )

        if reset_password and new_hash is not None:
            session.execute(
                text("""
                    UPDATE platform_users
                    SET password_hash = :hash,
                        password_changed_at = clock_timestamp(),
                        must_change_password = FALSE,
                        failed_login_count = 0,
                        locked_until = NULL
                    WHERE id = :id
                """),
                {"id": owner["id"], "hash": new_hash},
            )

        session.execute(
            text("""
                UPDATE platform_sessions
                SET revoked_at = GREATEST(clock_timestamp(), created_at),
                    revoked_reason = 'emergency_cli_recovery'
                WHERE user_id = :id
                  AND revoked_at IS NULL
            """),
            {"id": owner["id"]},
        )

        record_platform_audit(
            session,
            actor_id=owner["id"],
            actor_email=owner["email"],
            actor_role="SYSTEM",
            action="platform.super_admin_emergency_recovery",
            category="SECURITY",
            target_type="platform_user",
            target_id=str(owner["id"]),
            target_label=owner["email"],
            outcome="SUCCESS",
            details={
                "reset_mfa": reset_mfa,
                "reset_password": reset_password,
            },
        )

    print("SUCCESS: Super Admin recovery completed and active sessions revoked.")
    if reset_mfa:
        print("  Next sign-in will prompt for a fresh TOTP MFA QR enrollment.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Interactive bootstrap and emergency recovery for DocFlow AI Super Admin."
    )
    parser.add_argument(
        "--reset-mfa",
        action="store_true",
        help="Reset Super Admin MFA enrollment and revoke active sessions (prompts interactively).",
    )
    parser.add_argument(
        "--reset-password",
        action="store_true",
        help="Reset Super Admin password and revoke active sessions (prompts interactively).",
    )
    parser.add_argument(
        "--correct-email",
        action="store_true",
        help="Correct a typo before the initial Super Admin enrolls MFA.",
    )
    args = parser.parse_args(argv)

    if args.correct_email:
        if args.reset_mfa or args.reset_password:
            parser.error("--correct-email must be run by itself.")
        return _correct_unenrolled_email()
    if args.reset_mfa or args.reset_password:
        return _run_recovery(
            reset_mfa=args.reset_mfa,
            reset_password=args.reset_password,
        )
    return _run_bootstrap()


if __name__ == "__main__":
    raise SystemExit(main())
