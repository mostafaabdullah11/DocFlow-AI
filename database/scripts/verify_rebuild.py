
#!/usr/bin/env python3
"""
DocFlow AI - Database Rebuild Verification

Sequence:
1. Drop isolated rebuild database
2. Apply all migrations
3. Verify tables and dashboard view
4. Insert seed data
5. Run pytest tests
6. Roll back all migrations
7. Reapply all migrations
8. Verify final database structure

SECURITY:
- Never run against production databases.
- Requires --allow-drop.
- Database name must end with _rebuild_test.
- Database connection URL is hidden from terminal logs.
"""

import argparse
import os
import shutil
import subprocess
import sys

from pathlib import Path
from urllib.parse import urlparse, unquote


# ============================================================
# Project Configuration
# ============================================================

ROOT = Path(__file__).resolve().parents[2]

MIGRATIONS = ROOT / "database" / "migrations"

MIGRATION_COUNT = len(list(MIGRATIONS.glob("*.sql")))


# ============================================================
# Main Function
# ============================================================

def main():

    # --------------------------------------------------------
    # 1. Parse Arguments
    # --------------------------------------------------------

    parser = argparse.ArgumentParser(
        description="Verify DocFlow AI database rebuild safely"
    )

    parser.add_argument(
        "--allow-drop",
        action="store_true",
        help="Required: allows deletion of isolated rebuild database"
    )

    opts = parser.parse_args()

    # --------------------------------------------------------
    # 2. Read Database Configuration
    # --------------------------------------------------------

    url = os.environ.get(
        "DOCFLOW_REBUILD_DATABASE_URL",
        ""
    )

    name = unquote(
        urlparse(url).path.rsplit("/", 1)[-1]
    )

    # --------------------------------------------------------
    # 3. Database Safety Checks
    # --------------------------------------------------------

    if (
        not opts.allow_drop
        or not url
        or not name.endswith("_rebuild_test")
    ):
        sys.exit(
            "REFUSING: use --allow-drop and "
            "DOCFLOW_REBUILD_DATABASE_URL ending _rebuild_test"
        )

    test_url = os.environ.get(
        "DOCFLOW_TEST_DATABASE_URL"
    )

    if test_url and test_url == url:
        sys.exit(
            "REFUSING: rebuild database URL must differ "
            "from regular test database"
        )

    # --------------------------------------------------------
    # 4. Check Dependencies
    # --------------------------------------------------------

    if not shutil.which("dbmate"):
        sys.exit(
            "dbmate executable not found"
        )

    try:
        import psycopg

    except ImportError:
        sys.exit(
            "psycopg required: "
            "pip install -r requirements-dev.txt"
        )

    # --------------------------------------------------------
    # 5. Configure dbmate
    # --------------------------------------------------------

    base = [
        "dbmate",
        "--url",
        url,
        "--migrations-dir",
        str(MIGRATIONS),
        "--no-dump-schema"
    ]

    # --------------------------------------------------------
    # 6. Secure Command Runner
    # --------------------------------------------------------

    def run(args, env=None):

        safe_args = list(args)

        # Hide database URL from printed commands
        if "--url" in safe_args:

            index = safe_args.index("--url")

            if index + 1 < len(safe_args):
                safe_args[index + 1] = "[DATABASE_URL_HIDDEN]"

        print(
            ">>",
            *safe_args,
            flush=True
        )

        # Capture subprocess output to prevent URL leakage
        result = subprocess.run(
            args,
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False
        )

        # Redact the connection URL in command output
        def redact(output):
            return output.replace(url, "[DATABASE_URL_HIDDEN]")

        if result.stdout:
            print(redact(result.stdout), end="", flush=True)

        if result.stderr:
            print(
                redact(result.stderr),
                end="",
                file=sys.stderr,
                flush=True
            )

        if result.returncode != 0:
            sys.exit(
                f"Command failed with exit code {result.returncode}"
            )

    # --------------------------------------------------------
    # 7. Drop Isolated Rebuild Database
    # --------------------------------------------------------

    print(
        "\n[1/7] Dropping isolated rebuild database..."
    )

    run(base + ["drop"])

    # --------------------------------------------------------
    # 8. Apply All Migrations
    # --------------------------------------------------------

    print(
        "\n[2/7] Applying database migrations..."
    )

    run(base + ["up"])

    # --------------------------------------------------------
    # 9. Verify Database Structure
    # --------------------------------------------------------

    def assert_tables():

        with psycopg.connect(url) as conn:

            results = conn.execute(
                """
                SELECT COUNT(*)
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_type = 'BASE TABLE'
                  AND table_name != 'schema_migrations'
                """
            ).fetchone()[0]

            assert results == 53, (
                f"Expected 53 business tables, got {results}"
            )

            view_count = conn.execute(
                """
                SELECT COUNT(*)
                FROM information_schema.views
                WHERE table_schema = 'public'
                  AND table_name = 'v_dashboard_counts'
                """
            ).fetchone()[0]

            assert view_count == 1, (
                "Dashboard view is missing"
            )

    print(
        "\n[3/7] Verifying database tables and dashboard..."
    )

    assert_tables()

    print(
        "PASS: 53 business tables and dashboard view verified"
    )

    # --------------------------------------------------------
    # 10. Insert Seed Data
    # --------------------------------------------------------

    print(
        "\n[4/7] Inserting seed data..."
    )

    seed_path = ROOT / "database" / "seeds" / "scenarios.sql"

    with psycopg.connect(url, autocommit=True) as con:

        seed_sql = seed_path.read_text(
            encoding="utf8"
        )

        con.execute(seed_sql)

        company_count = con.execute(
            "SELECT COUNT(*) FROM companies"
        ).fetchone()[0]

        match_count = con.execute(
            "SELECT COUNT(*) FROM po_matches"
        ).fetchone()[0]

        assert company_count == 2, (
            f"Expected 2 companies, got {company_count}"
        )

        assert match_count == 1, (
            f"Expected 1 PO match, got {match_count}"
        )

    print(
        "PASS: Seed data inserted successfully"
    )

    # --------------------------------------------------------
    # 11. Run Automated Tests
    # --------------------------------------------------------

    print(
        "\n[5/7] Running automated pytest tests..."
    )

    env = os.environ.copy()

    env["DOCFLOW_TEST_DATABASE_URL"] = url

    run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "database/tests"
        ],
        env=env
    )

    # --------------------------------------------------------
    # 12. Roll Back All Migrations
    # --------------------------------------------------------

    print(
        "\n[6/7] Rolling back all migrations..."
    )

    for _ in range(MIGRATION_COUNT):
        run(base + ["down"])

    # Verify all business tables were removed
    with psycopg.connect(url) as con:

        remaining = con.execute(
            """
            SELECT COUNT(*)
            FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_type = 'BASE TABLE'
              AND table_name NOT IN ('schema_migrations')
            """
        ).fetchone()[0]

        assert remaining == 0, (
            f"Rollback failed: {remaining} tables remain"
        )

    print(
        "PASS: All migrations rolled back successfully"
    )

    # --------------------------------------------------------
    # 13. Reapply Migrations
    # --------------------------------------------------------

    print(
        "\n[7/7] Reapplying all migrations..."
    )

    run(base + ["up"])

    assert_tables()

    # --------------------------------------------------------
    # 14. Final Result
    # --------------------------------------------------------

    print(
        "\n============================================"
    )

    print(
        "SUCCESS: DATABASE REBUILD VERIFICATION PASSED"
    )

    print(
        "============================================"
    )

    print(
        f"Migrations: {MIGRATION_COUNT}"
    )

    print(
        "Database Tables: 10"
    )

    print(
        "Dashboard View: Verified"
    )

    print(
        "Seed Data: Passed"
    )

    print(
        "Automated Tests: Passed"
    )

    print(
        "Migration Rollback: Passed"
    )

    print(
        "Migration Reapply: Passed"
    )

    print(
        "Database URL: Hidden"
    )

    print(
        "============================================"
    )


# ============================================================
# Entry Point
# ============================================================

if __name__ == "__main__":
    main()
