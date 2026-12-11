
"""Verify Migration 101 rollback and re-apply in a temporary DB."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, unquote
from uuid import uuid4

import psycopg
from psycopg import sql


ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / "database" / "migrations"


def verify(condition, message):
    if not condition:
        raise RuntimeError(message)


def run_dbmate(action, migration_dir):
    subprocess.run(
        [
            "dbmate",
            "--env", "DB02_101_ROLLBACK_URL",
            "--migrations-dir", str(migration_dir),
            "--no-dump-schema",
            action,
        ],
        cwd=ROOT,
        check=True,
    )


def main():
    original_url = os.environ.get("DOCFLOW_TEST_DATABASE_URL", "")
    parts = urlsplit(original_url)

    verify(
        parts.scheme in ("postgres", "postgresql")
        and parts.hostname in ("localhost", "127.0.0.1")
        and unquote(parts.path) == "/docflow_ai_test",
        "Only the local docflow_ai_test database is allowed.",
    )

    migration_101 = MIGRATIONS / "101_user_profile_security.sql"
    verify(migration_101.is_file(), "Migration 101 not found.")

    temp_name = f"docflow_101_rb_{uuid4().hex[:10]}_test"
    temp_url = urlunsplit((
        parts.scheme,
        parts.netloc,
        "/" + temp_name,
        parts.query,
        parts.fragment,
    ))

    os.environ["DB02_101_ROLLBACK_URL"] = temp_url
    created = False

    try:
        with psycopg.connect(
            original_url, dbname="postgres", autocommit=True
        ) as admin:
            admin.execute(
                sql.SQL("CREATE DATABASE {}").format(
                    sql.Identifier(temp_name)
                )
            )
            created = True

        print("Created isolated database.", flush=True)

        with tempfile.TemporaryDirectory() as folder:
            migration_dir = Path(folder) / "migrations"
            migration_dir.mkdir()

            # Apply all migrations through 100.
            for file in MIGRATIONS.glob("*.sql"):
                match = re.match(r"^(\d+)_", file.name)
                if match and int(match.group(1)) <= 100:
                    shutil.copy2(file, migration_dir / file.name)

            print("Applying baseline through 100...", flush=True)
            run_dbmate("up", migration_dir)

            with psycopg.connect(temp_url) as db:
                db.execute(
                    "INSERT INTO companies(name) VALUES ('Rollback 101 Test')"
                )

                company_id = db.execute(
                    """
                    SELECT id
                    FROM companies
                    WHERE name = 'Rollback 101 Test'
                    """
                ).fetchone()[0]

                user_id, role = db.execute(
                    """
                    INSERT INTO users
                        (company_id, email, full_name, password_hash, role)
                    VALUES
                        (%s, 'rollback101@example.invalid',
                         'Rollback User', 'synthetic-hash', 'ADMIN')
                    RETURNING id, role
                    """,
                    (company_id,),
                ).fetchone()

                verify(role == "OWNER", "Migration 100 owner rule failed.")

            # Add Migration 101 and apply it.
            shutil.copy2(migration_101, migration_dir / migration_101.name)

            print("Applying Migration 101...", flush=True)
            run_dbmate("up", migration_dir)

            with psycopg.connect(temp_url) as db:
                defaults = db.execute(
                    """
                    SELECT theme_preference, mfa_enabled,
                           failed_login_count
                    FROM users
                    WHERE id = %s
                    """,
                    (user_id,),
                ).fetchone()

                verify(
                    defaults == ("SYSTEM", False, 0),
                    "Profile defaults are incorrect.",
                )

                db.execute(
                    """
                    INSERT INTO user_recovery_codes
                        (company_id, user_id, code_hash)
                    VALUES (%s, %s, %s)
                    """,
                    (company_id, user_id, "a" * 64),
                )

            print("Rolling back Migration 101...", flush=True)
            run_dbmate("down", migration_dir)

            with psycopg.connect(temp_url) as db:
                table = db.execute(
                    "SELECT to_regclass('public.user_recovery_codes')"
                ).fetchone()[0]

                verify(
                    table is None,
                    "Recovery code table was not removed.",
                )

                count = db.execute(
                    """
                    SELECT count(*)
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = 'users'
                      AND column_name IN (
                          'phone', 'theme_preference',
                          'mfa_enabled', 'mfa_secret_encrypted',
                          'mfa_enrolled_at', 'password_changed_at',
                          'must_change_password', 'failed_login_count',
                          'locked_until', 'last_login_at'
                      )
                    """
                ).fetchone()[0]

                verify(count == 0, "Security columns remain after rollback.")

                role = db.execute(
                    "SELECT role FROM users WHERE id = %s",
                    (user_id,),
                ).fetchone()[0]

                verify(role == "OWNER", "Existing user data was damaged.")

            print("Reapplying Migration 101...", flush=True)
            run_dbmate("up", migration_dir)

            test_env = os.environ.copy()
            test_env["DOCFLOW_TEST_DATABASE_URL"] = temp_url

            print("Running complete database test suite...", flush=True)
            subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "database/tests"],
                cwd=ROOT,
                env=test_env,
                check=True,
            )

            print("PASS: 101 rollback, re-apply, regression tests.", flush=True)

    finally:
        if created:
            with psycopg.connect(
                original_url, dbname="postgres", autocommit=True
            ) as admin:
                admin.execute(
                    sql.SQL("DROP DATABASE {} WITH (FORCE)").format(
                        sql.Identifier(temp_name)
                    )
                )

            print("Temporary database removed.", flush=True)

        os.environ.pop("DB02_101_ROLLBACK_URL", None)


if __name__ == "__main__":
    main()
