
"""Verify DB-02-A migration on an isolated temporary database."""

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import psycopg
from psycopg import sql


ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / "database" / "migrations"


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def dbmate(action, directory):
    subprocess.run(
        [
            "dbmate",
            "--env", "DB02_ROLLBACK_URL",
            "--migrations-dir", str(directory),
            "--no-dump-schema",
            action,
        ],
        cwd=ROOT,
        check=True,
    )


def verify_owners(url, expected):
    with psycopg.connect(url) as db:
        rows = db.execute(
            """
            SELECT company_id, id
            FROM users
            WHERE role = 'OWNER'
              AND is_active = TRUE
            """
        ).fetchall()

        check(dict(rows) == expected, "Owner backfill incorrect")


def main():
    original = os.environ.get("DOCFLOW_TEST_DATABASE_URL", "")
    parts = urlsplit(original)

    check(
        parts.scheme in ("postgres", "postgresql"),
        "Test database connection missing",
    )
    check(
        parts.hostname in ("localhost", "127.0.0.1"),
        "Only local PostgreSQL is permitted",
    )
    check(
        parts.path == "/docflow_ai_test",
        "Expected docflow_ai_test",
    )
    check(
        (MIGRATIONS / "100_roles_owner.sql").is_file(),
        "Migration 100 is missing",
    )

    temporary_name = f"docflow_db02_rb_{uuid4().hex[:10]}_test"

    temporary_url = urlunsplit(
        (
            parts.scheme,
            parts.netloc,
            "/" + temporary_name,
            parts.query,
            parts.fragment,
        )
    )

    os.environ["DB02_ROLLBACK_URL"] = temporary_url
    created = False

    try:
        with psycopg.connect(
            original, dbname="postgres", autocommit=True
        ) as admin:
            admin.execute(
                sql.SQL("CREATE DATABASE {}").format(
                    sql.Identifier(temporary_name)
                )
            )
            created = True

        print("Created isolated test database.", flush=True)

        with tempfile.TemporaryDirectory() as folder:
            baseline_dir = Path(folder) / "migrations"
            baseline_dir.mkdir()

            # Copy migrations before 100 into a temporary folder.
            for file in MIGRATIONS.glob("*.sql"):
                match = re.match(r"^(\d+)_", file.name)

                if match and int(match.group(1)) < 100:
                    shutil.copy2(file, baseline_dir / file.name)

            print("Applying baseline migrations...", flush=True)
            dbmate("up", baseline_dir)

            company_a = uuid4()
            company_b = uuid4()

            inactive_admin = uuid4()
            first_admin = uuid4()
            later_admin = uuid4()
            second_company_admin = uuid4()

            with psycopg.connect(temporary_url) as db:
                db.execute(
                    """
                    INSERT INTO companies(id, name)
                    VALUES (%s, 'Rollback Alpha'),
                           (%s, 'Rollback Beta')
                    """,
                    (company_a, company_b),
                )

                users = [
                    (
                        inactive_admin, company_a,
                        "inactive", False, "2024-01-01",
                    ),
                    (
                        first_admin, company_a,
                        "first", True, "2024-02-01",
                    ),
                    (
                        later_admin, company_a,
                        "later", True, "2024-03-01",
                    ),
                    (
                        second_company_admin, company_b,
                        "second", True, "2024-02-15",
                    ),
                ]

                for uid, company, name, active, date in users:
                    db.execute(
                        """
                        INSERT INTO users
                            (id, company_id, email, full_name,
                             password_hash, role, is_active,
                             created_at)
                        VALUES
                            (%s, %s, %s, %s,
                             'test-only-hash', 'ADMIN', %s,
                             %s::timestamptz)
                        """,
                        (
                            uid, company,
                            name + "@example.invalid",
                            name, active, date,
                        ),
                    )

            print("Applying Migration 100...", flush=True)
            dbmate("up", MIGRATIONS)

            expected = {
                company_a: first_admin,
                company_b: second_company_admin,
            }

            verify_owners(temporary_url, expected)

            with psycopg.connect(temporary_url) as db:
                role = db.execute(
                    "SELECT role FROM users WHERE id = %s",
                    (inactive_admin,),
                ).fetchone()[0]

                check(
                    role == "ADMIN",
                    "Inactive admin should not be promoted",
                )

                manager_id = uuid4()

                db.execute(
                    """
                    INSERT INTO users
                        (id, company_id, email, full_name,
                         password_hash, role, approval_limit)
                    VALUES
                        (%s, %s, 'manager@example.invalid',
                         'Test Manager', 'hash', 'MANAGER', 100)
                    """,
                    (manager_id, company_a),
                )

            print("Rolling back Migration 100...", flush=True)
            dbmate("down", MIGRATIONS)

            with psycopg.connect(temporary_url) as db:
                owner_count = db.execute(
                    "SELECT COUNT(*) FROM users WHERE role = 'OWNER'"
                ).fetchone()[0]

                check(owner_count == 0, "OWNER rollback failed")

                role = db.execute(
                    "SELECT role FROM users WHERE id = %s",
                    (manager_id,),
                ).fetchone()[0]

                check(
                    role == "EMPLOYEE",
                    "MANAGER rollback failed",
                )

                column_count = db.execute(
                    """
                    SELECT COUNT(*)
                    FROM information_schema.columns
                    WHERE table_name = 'users'
                      AND column_name = 'approval_limit'
                    """
                ).fetchone()[0]

                check(
                    column_count == 0,
                    "approval_limit was not removed",
                )

            print("Reapplying Migration 100...", flush=True)
            dbmate("up", MIGRATIONS)

            verify_owners(temporary_url, expected)

            print("Running all database tests...", flush=True)

            test_env = os.environ.copy()
            test_env["DOCFLOW_TEST_DATABASE_URL"] = temporary_url

            subprocess.run(
                ["python", "-m", "pytest", "-q", "database/tests"],
                cwd=ROOT,
                env=test_env,
                check=True,
            )

            print(
                "PASS: backfill, rollback, reapply and tests.",
                flush=True,
            )

    finally:
        if created:
            with psycopg.connect(
                original, dbname="postgres", autocommit=True
            ) as admin:
                admin.execute(
                    sql.SQL("DROP DATABASE {} WITH (FORCE)").format(
                        sql.Identifier(temporary_name)
                    )
                )

            print("Temporary database removed.", flush=True)

        os.environ.pop("DB02_ROLLBACK_URL", None)


if __name__ == "__main__":
    main()
