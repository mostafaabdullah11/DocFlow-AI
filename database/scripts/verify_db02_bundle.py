"""Non-destructive full rebuild verification on a newly created isolated local DB.

Requires: psycopg, pytest, dbmate, PostgreSQL 16+; no Docker.
Read-only against DOCFLOW_TEST_DATABASE_URL (only used for admin connection).
This script creates/drops its OWN randomly named database and runs pytest there.

PowerShell:
  python database/scripts/verify_db02_bundle.py
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit
from uuid import uuid4

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / 'database' / 'migrations'


def run_dbmate(action, db_env, show=False):
    cmd = ['dbmate', '--env', 'DOCFLOW_BUNDLE_TMP_URL',
           '--migrations-dir', str(MIGRATIONS), '--no-dump-schema', action]
    return subprocess.run(cmd, cwd=ROOT, env=db_env,
                          text=True, capture_output=not show, check=True)


def run_tests(env):
    subprocess.run([sys.executable, '-m', 'pytest', '-q', 'database/tests'],
                   cwd=ROOT, env=env, check=True)


def main():
    if shutil.which('dbmate') is None:
        raise SystemExit('dbmate not found; install dbmate 2.37.0 first')
    src = os.environ.get('DOCFLOW_TEST_DATABASE_URL', '')
    parts = urlsplit(src)
    name = unquote(parts.path.lstrip('/'))
    if parts.scheme not in ('postgres', 'postgresql') or parts.hostname not in ('127.0.0.1','localhost') or name != 'docflow_ai_test':
        raise SystemExit('Safety stop: expected localhost/docflow_ai_test')
    if (MIGRATIONS/'136_integrity_hardening.sql').is_file() is False:
        raise SystemExit('Incomplete DB-02 bundle')
    tempname = f'docflow_bundle_{uuid4().hex[:12]}_test'
    tempurl = urlunsplit((parts.scheme,parts.netloc,'/'+tempname,parts.query,parts.fragment))
    env = os.environ.copy()
    env['DOCFLOW_BUNDLE_TMP_URL'] = tempurl
    env['DOCFLOW_TEST_DATABASE_URL'] = tempurl
    created = False
    try:
        with psycopg.connect(src, dbname='postgres', autocommit=True) as admin:
            admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(tempname)))
            created = True
        print('Created isolated local DB; original test DB untouched.', flush=True)
        print('Applying complete migration set...', flush=True)
        run_dbmate('up', env, show=True)
        print('Running full integration tests (first pass)...', flush=True)
        run_tests(env)
        print('Rolling back all migrations in strict reverse order...', flush=True)
        count = len(list(MIGRATIONS.glob('*.sql')))
        with psycopg.connect(tempurl) as conn:
            initial = conn.execute('SELECT count(*) FROM schema_migrations').fetchone()[0]
        if initial != count:
            raise RuntimeError(f'Expected {count} applied migrations, found {initial}')
        for expected in range(count-1, -1, -1):
            run_dbmate('down', env)
            with psycopg.connect(tempurl) as conn:
                remaining = conn.execute('SELECT count(*) FROM schema_migrations').fetchone()[0]
            if remaining != expected:
                raise RuntimeError(f'Rollback count mismatch: expected {expected}, found {remaining}')
        print('Re-applying and re-running tests...', flush=True)
        run_dbmate('up',env,show=True)
        run_tests(env)
        print('PASS: apply, full rollback, re-apply, tests x2.',flush=True)
    finally:
        if created:
            with psycopg.connect(src, dbname='postgres', autocommit=True) as admin:
                admin.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(tempname)))
            print('Temporary database deleted.',flush=True)


if __name__=='__main__':
    main()
