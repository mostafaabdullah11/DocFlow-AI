
"""Verify migration 102 on an isolated local PostgreSQL database."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit
from uuid import uuid4

import psycopg
from psycopg import sql


ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / "database" / "migrations"


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def dbmate(action, migration_dir):
    subprocess.run(
        [
            "dbmate",
            "--env", "DB02_102_ROLLBACK_URL",
            "--migrations-dir", str(migration_dir),
            "--no-dump-schema",
            action,
        ],
        cwd=ROOT,
        check=True,
    )


def main():
    original = os.environ.get("DOCFLOW_TEST_DATABASE_URL", "")
    parts = urlsplit(original)

    check(
        parts.scheme in ("postgres", "postgresql")
        and parts.hostname in ("localhost", "127.0.0.1")
        and unquote(parts.path) == "/docflow_ai_test",
        "Only local docflow_ai_test is allowed.",
    )

    migration_102 = MIGRATIONS / "102_user_sessions.sql"
    check(migration_102.is_file(), "Migration 102 missing.")

    temp_name = f"docflow_102_rb_{uuid4().hex[:10]}_test"
    temp_url = urlunsplit(
        (
            parts.scheme,
            parts.netloc,
            "/" + temp_name,
            parts.query,
            parts.fragment,
        )
    )

    os.environ["DB02_102_ROLLBACK_URL"] = temp_url
    created = False

    try:
        # Create a brand-new isolated database.
        with psycopg.connect(
            original, dbname="postgres", autocommit=True
        ) as admin:
            admin.execute(
                sql.SQL("CREATE DATABASE {}").format(
                    sql.Identifier(temp_name)
                )
            )
            created = True

        print("Created isolated test database.", flush=True)

        with tempfile.TemporaryDirectory() as folder:
            migration_dir = Path(folder) / "migrations"
            migration_dir.mkdir()

            # Apply existing migrations through 101 only.
            for file in MIGRATIONS.glob("*.sql"):
                match = re.match(r"^(\d+)_", file.name)

                if match and int(match.group(1)) <= 101:
                    shutil.copy2(file, migration_dir / file.name)

            print("Applying baseline through 101...", flush=True)
            dbmate("up", migration_dir)

            # Seed a company and its first active administrator.
            with psycopg.connect(temp_url) as db:
                company_id = db.execute(
                    """
                    INSERT INTO companies(name)
                    VALUES ('Rollback 102 Test')
                    RETURNING id
                    """
                ).fetchone()[0]

                user_id, role = db.execute(
                    """
                    INSERT INTO users
                        (company_id, email, full_name,
                         password_hash, role)
                    VALUES
                        (%s, 'rollback102@example.invalid',
                         'Rollback Tester', 'fake-test-hash',
                         'ADMIN')
                    RETURNING id, role
                    """,
                    (company_id,),
                ).fetchone()

                check(role == "OWNER", "Migration 100 owner rule failed.")

            # Now apply migration 102.
            shutil.copy2(migration_102, migration_dir / migration_102.name)

            print("Applying Migration 102...", flush=True)
            dbmate("up", migration_dir)

            with psycopg.connect(temp_url) as db:
                session_id = db.execute(
                    """
                    INSERT INTO user_sessions (
                        company_id,
                        user_id,
                        refresh_token_hash,
                        idle_expires_at,
                        absolute_expires_at
                    )
                    VALUES (
                        %s, %s, %s,
                        now() + interval '30 minutes',
                        now() + interval '7 days'
                    )
                    RETURNING id
                    """,
                    (company_id, user_id, "a" * 64),
                ).fetchone()[0]

                check(session_id is not None, "Session insert failed.")

            print("Rolling back Migration 102...", flush=True)
            dbmate("down", migration_dir)

            with psycopg.connect(temp_url) as db:
                table = db.execute(
                    "SELECT to_regclass('public.user_sessions')"
                ).fetchone()[0]

                check(table is None, "user_sessions was not removed.")

                # Older user data and Migration 101 must survive.
                row = db.execute(
                    """
                    SELECT role, theme_preference
                    FROM users
                    WHERE id = %s
                    """,
                    (user_id,),
                ).fetchone()

                check(
                    row == ("OWNER", "SYSTEM"),
                    "Earlier migrations or user data were damaged.",
                )

            print("Reapplying Migration 102...", flush=True)
            dbmate("up", migration_dir)

            with psycopg.connect(temp_url) as db:
                table = db.execute(
                    "SELECT to_regclass('public.user_sessions')"
                ).fetchone()[0]

                check(table is not None, "Re-apply failed.")

            print("Running all database tests...", flush=True)

            test_env = os.environ.copy()
            test_env["DOCFLOW_TEST_DATABASE_URL"] = temp_url

            subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "database/tests"],
                cwd=ROOT,
                env=test_env,
                check=True,
            )

            print(
                "PASS: Migration 102 apply, rollback, "
                "re-apply and regression tests.",
                flush=True,
            )

    finally:
        if created:
            # Only delete the uniquely named database created here.
            with psycopg.connect(
                original, dbname="postgres", autocommit=True
            ) as admin:
                admin.execute(
                    sql.SQL("DROP DATABASE {} WITH (FORCE)").format(
                        sql.Identifier(temp_name)
                    )
                )

            print("Temporary database removed.", flush=True)

        os.environ.pop("DB02_102_ROLLBACK_URL", None)


if __name__ == "__main__":
    main()
