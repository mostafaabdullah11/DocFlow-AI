"""Reset a disposable demo database: drop, migrate, load the synthetic demo, verify.

Usage:
    python database/scripts/demo_reset.py --url postgresql://user@host:5432/docflow_demo
    make demo-reset DEMO_DATABASE_URL=postgresql://user@host:5432/docflow_demo

Safety: the database name must end with ``_demo`` or ``_test``; anything else is
refused before any command runs. The whole reset must finish within
``--max-seconds`` (default 120, requirement DB-02-J); a slower run exits 1.
Needs ``dbmate`` (https://github.com/amacneil/dbmate) on PATH or ``--dbmate``.
"""
import argparse
import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / 'database' / 'migrations'
GENERATOR = ROOT / 'database' / 'seeds' / 'demo' / 'build_demo.py'


def database_name(url):
    return unquote(urlparse(url).path.rsplit('/', 1)[-1])


def load_generator():
    spec = importlib.util.spec_from_file_location('docflow_demo_generator', GENERATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def apply_lines(connection, sql):
    """The generator writes one statement per line (BEGIN/COMMIT handled here)."""
    count = 0
    with connection.transaction():
        for number, line in enumerate(sql.splitlines(), 1):
            statement = line.strip()
            if not statement or statement.startswith('--') or statement.upper() in ('BEGIN;', 'COMMIT;'):
                continue
            if not statement.endswith(';'):
                raise SystemExit(f'Unexpected multiline SQL at line {number}')
            connection.execute(statement)
            count += 1
    return count


def verify(connection, generator, seed):
    checks = {
        'companies': ("SELECT count(*) FROM companies WHERE name IN ('Nile Valley Trading','Delta Office Supplies')", 2),
        'invoices': ("SELECT count(*) FROM invoices WHERE invoice_number LIKE 'INV-%%'", 400),
        'purchase_orders': ("SELECT count(*) FROM purchase_orders WHERE po_number LIKE 'PO-%%'", 120),
        'anomaly codes': ("SELECT count(DISTINCT code) FROM anomaly_flags", 8),
    }
    failures = []
    for name, (sql, expected) in checks.items():
        actual = connection.execute(sql).fetchone()[0]
        if actual != expected:
            failures.append(f'{name}: {actual} != {expected}')
    d11 = connection.execute('SELECT ordered_gross,invoiced_gross,remaining_gross FROM v_po_balance '
                             'WHERE purchase_order_id=%s', (generator.sid(seed, 'PO', 0),)).fetchone()
    if d11 is None or tuple(map(str, d11)) != ('500000.00', '300000.00', '200000.00'):
        failures.append(f'D11 balance {d11} != 500000/300000/200000')
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--url', default=os.environ.get('DEMO_DATABASE_URL'))
    parser.add_argument('--seed', type=int, default=2026)
    parser.add_argument('--dbmate', default='dbmate', help='dbmate executable')
    parser.add_argument('--max-seconds', type=float, default=120.0)
    args = parser.parse_args()
    if not args.url:
        parser.error('--url or DEMO_DATABASE_URL is required')
    name = database_name(args.url)
    if not name.endswith(('_demo', '_test')):
        parser.error(f'Refusing to reset {name!r}: the database name must end with _demo or _test')

    import psycopg

    started = time.perf_counter()
    base = [args.dbmate, '--url', args.url, '--migrations-dir', str(MIGRATIONS), '--no-dump-schema']
    for command in ('drop', 'up'):
        result = subprocess.run(base + [command], capture_output=True, text=True, check=False)
        if result.returncode != 0:
            print(result.stdout + result.stderr, file=sys.stderr)
            raise SystemExit(f'dbmate {command} failed')
    migrated = time.perf_counter()
    generator = load_generator()
    sql = generator.generate(args.seed, 400, 120)
    with psycopg.connect(args.url) as connection:
        if connection.execute('SELECT current_database()').fetchone()[0] != name:
            raise SystemExit('Connected to an unexpected database')
        statements = apply_lines(connection, sql)
        connection.execute('ANALYZE')
        failures = verify(connection, generator, args.seed)
    elapsed = time.perf_counter() - started
    print(f'demo-reset {name}: migrate {migrated - started:.1f}s, {statements} statements, total {elapsed:.1f}s')
    if failures:
        raise SystemExit('Demo verification failed: ' + '; '.join(failures))
    if elapsed > args.max_seconds:
        raise SystemExit(f'Demo reset took {elapsed:.1f}s > {args.max_seconds:.0f}s')
    print('PASS: 2 companies, 400 invoices, 120 POs, A1-A8, D11 remaining 200,000')


if __name__ == '__main__':
    main()
