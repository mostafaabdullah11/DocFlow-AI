"""Offline checks for bundled migrations; does not claim PostgreSQL syntax validation."""
import ast
import hashlib
import re
from pathlib import Path

DATABASE = Path(__file__).resolve().parents[1]
migrations = sorted((DATABASE/'migrations').glob('*.sql'))
versions = [int(p.name.split('_',1)[0]) for p in migrations]
assert len(versions) == len(set(versions)), 'Duplicate migration numbers'
assert len(migrations) >= 43, f'Expected >=43 migrations, got {len(migrations)}'
for p in migrations:
    source=p.read_text(encoding='utf-8')
    assert source.count('-- migrate:up') == 1, p.name
    assert source.count('-- migrate:down') == 1, p.name
    assert source.index('-- migrate:up') < source.index('-- migrate:down'),p.name
    assert source.split('-- migrate:down')[1].strip(),p.name
    # Catch the invalid policy expression that previously stopped migration 110.
    assert 'current_setting(app.company_id' not in source, f'Unquoted RLS GUC in {p.name}'
    assert not re.search(r'NULLIF\([^\n]*,\s*\)', source), f'Malformed NULLIF in {p.name}'
    # A PL/pgSQL DECLARE block starts once, followed by variable declarations.
    assert not re.search(r'(?m)^DECLARE[^\n]*\n[ \t]*DECLARE ', source), f'Repeated DECLARE in {p.name}'
for p in (DATABASE/'tests').glob('*.py'):
    ast.parse(p.read_text(encoding='utf-8'),filename=str(p))
for p in (DATABASE/'scripts').glob('*.py'):
    ast.parse(p.read_text(encoding='utf-8'),filename=str(p))
from importlib.util import spec_from_file_location, module_from_spec
src = DATABASE/'seeds'/'demo'/'build_demo.py'
spec=spec_from_file_location('docflow_demo_generator',src)
module=module_from_spec(spec)
spec.loader.exec_module(module)
a=module.generate(2026,4,2)
b=module.generate(2026,4,2)
assert a==b, 'Generator must be deterministic'
assert a.count('INSERT INTO invoices(')==4
assert a.count('INSERT INTO purchase_orders(')==2
assert re.search(r'INSERT INTO reconciliation_events',a)
print(f'STATIC PASS: {len(migrations)} numbered migrations, Python syntax, deterministic SQL generation.')
print('NOTE: SQL execution, RLS and rollback require PostgreSQL; run verify_db02_bundle.py.')
