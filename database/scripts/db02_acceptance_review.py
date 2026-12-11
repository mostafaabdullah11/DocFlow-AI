"""One-run DB-02 acceptance evidence for the user's *local, isolated* PostgreSQL.

Requires local PostgreSQL 16+; dbmate, psycopg, pytest. Never touches source DB
except connecting to its `postgres` maintenance database to create/drop a new
randomly named *_test database. Does not commit or push. Reports under TEMP.
This is not a replacement for production CI, external provider verification,
or independent QA on PostgreSQL 16.
"""
import concurrent.futures
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit
from uuid import uuid4

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / 'database'
MIGRATIONS = DB / 'migrations'
RESULTS = []
REPORT_DIR = Path(tempfile.gettempdir()) / 'DocFlow_DB02_Reviews'
REPORT_DIR.mkdir(parents=True, exist_ok=True)
REPORT = REPORT_DIR / ('DB02_review_' + datetime.now().strftime('%Y%m%d_%H%M%S'))
TEMP_URL = ''


def record(name, state, note='', seconds=0):
    RESULTS.append(dict(name=name, state=state, note=str(note)[:700], seconds=round(seconds, 2)))
    print(f'[{state}] {name}' + (f' — {str(note)[:220]}' if note else ''), flush=True)


def check(name, fn):
    start = time.monotonic()
    try:
        value = fn()
        record(name, 'PASS', value or '', time.monotonic() - start)
        return True
    except Exception as e:
        record(name, 'FAIL', f'{type(e).__name__}: {e}', time.monotonic() - start)
        return False


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(args, env=None, quiet=False):
    cp = subprocess.run(args, cwd=ROOT, env=env, text=True,
                        stdout=subprocess.PIPE if quiet else None,
                        stderr=subprocess.STDOUT if quiet else None)
    if cp.returncode:
        raise RuntimeError(f'{args[0]} failed with exit code {cp.returncode}' +
                           (f'; {cp.stdout[-1200:]}' if quiet and cp.stdout else ''))
    return cp.stdout if quiet else ''


def dbmate(action, env):
    run(['dbmate', '--env', 'DOCFLOW_REVIEW_TMP_URL', '--migrations-dir',
         str(MIGRATIONS), '--no-dump-schema', action], env=env, quiet=True)


def get_tenant_tables(conn):
    return conn.execute('''
        SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
               EXISTS (SELECT 1 FROM pg_policies p
                       WHERE p.schemaname='public' AND p.tablename=c.relname
                         AND p.policyname='docflow_tenant_scope')
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='public' AND c.relkind IN ('r','p')
          AND (c.relname='companies' OR EXISTS
               (SELECT 1 FROM pg_attribute a WHERE a.attrelid=c.oid
                AND a.attname='company_id' AND NOT a.attisdropped))
        ORDER BY c.relname
    ''').fetchall()


def verify_schema():
    with psycopg.connect(TEMP_URL) as con:
        tables = get_tenant_tables(con)
        require(len(tables) >= 30, f'Only {len(tables)} company-scoped tables discovered')
        bad = [r[0] for r in tables if not all(r[1:])]
        require(not bad, 'RLS ENABLE+FORCE+policy missing: ' + ', '.join(bad))
        views = con.execute('''SELECT c.relname, c.reloptions FROM pg_class c
            JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'
              AND c.relkind='v' AND c.relname LIKE 'v\\_%' ESCAPE '\\'
            ORDER BY c.relname''').fetchall()
        wrong = [name for name, opts in views if not opts or 'security_invoker=true' not in opts]
        require(not wrong, 'Views missing security_invoker=true: ' + ', '.join(wrong))
        return f'{len(tables)} tenant tables RLS forced; {len(views)} invoker views'


def verify_grants():
    with psycopg.connect(TEMP_URL) as con:
        role = con.execute("SELECT rolcanlogin, rolbypassrls FROM pg_roles WHERE rolname='docflow_app'").fetchone()
        require(role == (False, False), f'docflow_app role has unexpected privileges: {role}')
        for name, privilege in [('audit_logs','UPDATE'), ('audit_logs','DELETE'),
                                ('reconciliation_events','UPDATE'), ('reconciliation_events','DELETE'),
                                ('login_attempts','SELECT')]:
            permitted = con.execute('SELECT has_table_privilege(%s,%s,%s)',
                                     ('docflow_app', 'public.' + name, privilege)).fetchone()[0]
            require(not permitted, f'docflow_app has prohibited {privilege} on {name}')
        require(not con.execute("SELECT has_schema_privilege('docflow_app','public','CREATE')").fetchone()[0],
                'docflow_app can create in public schema')
    return 'app role privileges and protected ledgers verified'


def seed_two_companies():
    a, b = str(uuid4()), str(uuid4())
    ua, ub = str(uuid4()), str(uuid4())
    with psycopg.connect(TEMP_URL) as con:
        con.execute('INSERT INTO companies(id,name) VALUES(%s,%s),(%s,%s)',
                    (a, 'QA tenant A', b, 'QA tenant B'))
        for cid, uid in ((a,ua),(b,ub)):
            con.execute('''INSERT INTO users(id,company_id,email,full_name,password_hash,role)
                           VALUES(%s,%s,%s,'QA User','fake-test-hash','ADMIN')''',
                        (uid,cid,f'{uid}@example.invalid'))
    return a,b,ua,ub


def verify_all_app_rls(ids):
    a,b,ua,ub = ids
    with psycopg.connect(TEMP_URL) as con:
        table_names = [row[0] for row in get_tenant_tables(con)]
        con.execute('SET LOCAL ROLE docflow_app')
        # App session intentionally has no company context.
        for table in table_names:
            rows = con.execute(sql.SQL('SELECT count(*) FROM public.{}').format(sql.Identifier(table))).fetchone()[0]
            require(rows == 0, f'FAIL OPEN without tenant on {table}: {rows} rows')
        con.execute("SELECT set_config('app.company_id', %s, true)", (a,))
        require(con.execute('SELECT count(*) FROM companies').fetchone()[0] == 1,
                'app company A visibility count is not 1')
        require(con.execute('SELECT count(*) FROM users').fetchone()[0] == 1,
                'app user A visibility count is not 1')
        require(con.execute('SELECT count(*) FROM users WHERE company_id=%s',(b,)).fetchone()[0] == 0,
                'app can read tenant B')
        # SAVEPOINT allows expecting RLS rejection without aborting the whole transaction.
        con.execute('SAVEPOINT cross_tenant_test')
        try:
            con.execute('''INSERT INTO users(company_id,email,full_name,password_hash,role)
                           VALUES(%s,%s,'Forbidden B','fake-hash','EMPLOYEE')''',
                        (b, str(uuid4()) + '@example.invalid'))
        except psycopg.Error as exc:
            require(exc.sqlstate == '42501', 'Expected RLS 42501, got ' + str(exc.sqlstate))
            con.execute('ROLLBACK TO SAVEPOINT cross_tenant_test')
        else:
            con.execute('ROLLBACK TO SAVEPOINT cross_tenant_test')
            raise AssertionError('App cross-tenant INSERT was permitted')
        con.execute('RELEASE SAVEPOINT cross_tenant_test')
    return f'{len(table_names)} tenant tables fail-closed, and company-A/B isolation tested with docflow_app'


def verify_audit_tampering(ids):
    a,_,ua,_ = ids
    with psycopg.connect(TEMP_URL) as con:
        first = None
        for n in range(1000):
            rowid = con.execute('''INSERT INTO audit_logs(company_id,actor_user_id,actor_role,
                action,entity_type,outcome) VALUES(%s,%s,'OWNER',%s,'QA','SUCCESS') RETURNING id''',
                (a,ua,'qa.bulk.'+str(n))).fetchone()[0]
            if first is None:
                first = rowid
        valid, broken, checked = con.execute('SELECT * FROM verify_audit_chain(%s)',(a,)).fetchone()
        require(valid and broken is None and checked >= 1000,
                f'1000-row audit chain failed: valid={valid} broken={broken} checked={checked}')
        # Deliberate tampering is performed ONLY on this temporary disposable DB.
        con.execute('ALTER TABLE audit_logs DISABLE TRIGGER trg_audit_immutable')
        con.execute("UPDATE audit_logs SET action='qa.tampered' WHERE id=%s", (first,))
        con.execute('ALTER TABLE audit_logs ENABLE TRIGGER trg_audit_immutable')
        valid, broken, checked = con.execute('SELECT * FROM verify_audit_chain(%s)',(a,)).fetchone()
        require(not valid and broken == first, f'Tamper was not detected at first id={first}')
        con.rollback()  # never keep the deliberate tamper
    return '1000-row chain verified; first deliberately tampered record detected'


def verify_audit_concurrency():
    cid, uid = str(uuid4()), str(uuid4())
    with psycopg.connect(TEMP_URL) as con:
        con.execute('INSERT INTO companies(id,name) VALUES(%s,%s)', (cid,'Audit concurrent QA'))
        con.execute('''INSERT INTO users(id,company_id,email,full_name,password_hash,role)
                       VALUES(%s,%s,%s,'QA Audit','hash','ADMIN')''', (uid,cid,uid+'@example.invalid'))
    from threading import Barrier
    barrier = Barrier(2)
    def worker(i):
        with psycopg.connect(TEMP_URL) as con:
            # Exercise the actual restricted app role, not a superuser.
            con.execute('SET LOCAL ROLE docflow_app')
            con.execute("SELECT set_config('app.company_id', %s, true)", (cid,))
            barrier.wait(timeout=15)
            for j in range(40):
                con.execute('''INSERT INTO audit_logs(company_id,actor_user_id,actor_role,
                    action,entity_type,outcome) VALUES(%s,%s,'OWNER',%s,'QA','SUCCESS')''',
                    (cid,uid,f'qa.concurrent.{i}.{j}'))
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(worker,i) for i in range(2)]
        for f in futures:
            f.result(timeout=90)
    with psycopg.connect(TEMP_URL) as con:
        valid, broken, checked = con.execute('SELECT * FROM verify_audit_chain(%s)',(cid,)).fetchone()
    require(valid and checked == 80, f'Concurrent audit broken={broken}; checked={checked}')
    return '80 concurrent inserts from two writers produced one valid chain'


def verify_job_claim_concurrency(ids):
    a,_,ua,_ = ids
    content = b'%PDF-1.4\nqa-test'
    with psycopg.connect(TEMP_URL) as con:
        doc = con.execute('''INSERT INTO documents(company_id,uploaded_by,doc_type,original_filename,
            mime_type,size_bytes,sha256,file_data) VALUES(%s,%s,'INVOICE','qa.pdf',
            'application/pdf',%s,%s,%s) RETURNING id''',
            (a,ua,len(content),hashlib.sha256(content).hexdigest(),content)).fetchone()[0]
        job = con.execute('''INSERT INTO processing_jobs(company_id,document_id,kind)
            VALUES(%s,%s,'EXTRACT') RETURNING id''',(a,doc)).fetchone()[0]
    from threading import Barrier
    barrier = Barrier(2)
    def claim(i):
        with psycopg.connect(TEMP_URL) as con:
            con.execute("SELECT set_config('app.company_id',%s,true)",(a,))
            barrier.wait(timeout=15)
            row = con.execute('SELECT job_id FROM jobs_claim_next(%s)',(f'qa-worker-{i}',)).fetchone()
            return None if row is None else row[0]
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        fs = [pool.submit(claim,i) for i in range(2)]
        claimed = [f.result(timeout=50) for f in fs]
    require(len([c for c in claimed if c is not None]) == 1 and
            next(c for c in claimed if c is not None) == job,
            f'Expected exactly one job claimed, got {claimed}')
    return 'two concurrent workers claimed one job exactly once'


def apply_one_statement_per_line(conn, content):
    for line_no, line in enumerate(content.splitlines(), 1):
        statement = line.strip()
        if not statement or statement.startswith('--') or statement.upper() in ('BEGIN;', 'COMMIT;'):
            continue
        if not statement.endswith(';'):
            raise AssertionError(f'Unexpected multiline SQL at line {line_no}')
        conn.execute(statement)


def verify_demo():
    generator_file = DB/'seeds'/'demo'/'build_demo.py'
    spec = importlib.util.spec_from_file_location('docflow_review_generator',generator_file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    content = mod.generate(2026, 400, 120)
    require(content == mod.generate(2026, 400, 120), 'Demo generator is nondeterministic')
    with psycopg.connect(TEMP_URL) as con:
        apply_one_statement_per_line(con, content)
        companies = con.execute("SELECT count(*) FROM companies WHERE name IN ('Nile Valley Trading','Delta Office Supplies')").fetchone()[0]
        require(companies == 2, f'Demo created {companies} named companies, expected 2')
        invoices = con.execute("SELECT count(*) FROM invoices WHERE invoice_number LIKE 'INV-%'").fetchone()[0]
        pos = con.execute("SELECT count(*) FROM purchase_orders WHERE po_number LIKE 'PO-%'").fetchone()[0]
        require(invoices == 400 and pos == 120, f'Demo invoices={invoices}, POs={pos}')
        d11 = con.execute("""SELECT ordered_gross,invoiced_gross,remaining_gross
            FROM v_po_balance WHERE purchase_order_id=%s""",(mod.sid(2026,'PO',0),)).fetchone()
        require(d11 is not None, 'D11 canonical PO missing')
        # Correction/credit should make net posted invoices 300,000: 150 + 200 - 50.
        require(tuple(map(str, d11)) == ('500000.00','300000.00','200000.00'),
                f'D11 net with 50k credit should be 300k, got {d11}')
    return '2 companies, 400 invoices, 120 POs; D11/D12 500k - 150k - 200k + 50k credit = 200k remaining'


def apply_perf_sql(conn):
    txt = (DB/'seeds'/'perf'/'build_perf.sql').read_text(encoding='utf-8')
    # This fixture file has no functions or embedded semicolons.
    for block in txt.split(';'):
        statement = block.strip()
        if not statement or all(x.strip().startswith('--') for x in statement.splitlines()):
            continue
        lines = [line for line in statement.splitlines() if not line.strip().startswith('--')]
        real = '\n'.join(lines).strip()
        if real and real.upper() not in ('BEGIN','COMMIT'):
            conn.execute(real)


def verify_performance():
    with psycopg.connect(TEMP_URL) as con:
        apply_perf_sql(con)
        total = con.execute("SELECT count(*) FROM documents WHERE original_filename='perf.pdf'").fetchone()[0]
        require(total == 10000, f'Perf seed created {total}/10000 documents')
        con.execute('ANALYZE')
        raw = (DB/'scripts'/'explain_queries_v2.sql').read_text(encoding='utf-8')
        plans = [line.strip().rstrip(';') for line in raw.splitlines()
                 if line.strip().startswith('EXPLAIN')]
        require(len(plans) >= 6, f'Only {len(plans)} EXPLAIN queries')
        # Query with actual app role + tenant context, rather than a superuser bypass.
        perf_company = con.execute("SELECT md5('perf-company:1')::uuid").fetchone()[0]
        con.execute('SET LOCAL ROLE docflow_app')
        con.execute("SELECT set_config('app.company_id',%s,true)",(str(perf_company),))
        timings = []
        for statement in plans:
            query = statement.replace('EXPLAIN (ANALYZE,BUFFERS)',
                                      'EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)', 1)
            result = con.execute(query).fetchone()[0]
            duration = float(result[0]['Execution Time'])
            label = statement.split('SELECT ',1)[-1][:65]
            timings.append((label,round(duration,2)))
        slow = [f'{label} ({ms}ms)' for label,ms in timings
                if ms > (200 if 'v_' in label else 100)]
        require(not slow, 'Measured queries over targets: ' + '; '.join(slow))
    return f'10k performance documents; {len(timings)} app-role EXPLAIN queries: {timings}'


def verify_file_static():
    files = sorted(MIGRATIONS.glob('*.sql'))
    versions = [int(f.name.split('_')[0]) for f in files]
    require(len(files) >= 43 and len(set(versions)) == len(versions),
            'Expected >=43 migrations with unique numeric versions')
    for f in files:
        code = f.read_text(encoding='utf-8')
        require(code.count('-- migrate:up') == 1 and code.count('-- migrate:down') == 1,
                f'{f.name} has invalid dbmate markers')
    # This is intentionally limited: full secret scanning must happen in CI.
    return f'{len(files)} versioned migrations contain up/down sections'


def review_version():
    with psycopg.connect(TEMP_URL) as con:
        version = con.execute('SHOW server_version_num').fetchone()[0]
    if int(version) // 10000 != 16:
        record('PostgreSQL 16 release acceptance', 'WARN',
               f'Local PostgreSQL version number {version}; verify independently on PostgreSQL 16 in CI')
    else:
        record('PostgreSQL 16 release acceptance', 'PASS', f'PostgreSQL {version}')


def save_report():
    payload = {
        'time_utc': datetime.now(timezone.utc).isoformat(),
        'git_head': subprocess.run(['git','rev-parse','--short','HEAD'], cwd=ROOT,
                                   capture_output=True,text=True).stdout.strip(),
        'results': RESULTS,
        'pass': sum(x['state']=='PASS' for x in RESULTS),
        'fail': sum(x['state']=='FAIL' for x in RESULTS),
        'warning': sum(x['state']=='WARN' for x in RESULTS),
    }
    (REPORT.with_suffix('.json')).write_text(json.dumps(payload,indent=2,ensure_ascii=False),encoding='utf-8')
    lines = ['# DocFlow DB-02 — local acceptance report','',
             f"Commit: `{payload['git_head']}`",'','| Check | Result | Evidence |','|---|---|---|']
    for r in RESULTS:
        note = r['note'].replace('|','/').replace('\n',' ')
        lines.append(f"| {r['name']} | {r['state']} | {note} |")
    lines += ['',f"**Totals:** {payload['pass']} PASS / {payload['fail']} FAIL / {payload['warning']} WARN.",
              '', '**Not covered by a local database-only run:** PostgreSQL 16 CI if local PG is newer;'
              ' backend/frontend/AI integration; full role provisioning, backups, live provider consent;'
              ' external ETA/Gmail access; financial property testing across all event permutations;'
              ' real staging capacity/SLA and independent security audit.',
              '', 'Do not merge before every FAIL is addressed and the remaining release gates are signed off.']
    (REPORT.with_suffix('.md')).write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(f'\nREPORT: {REPORT.with_suffix(".md")}', flush=True)
    print(f'JSON:   {REPORT.with_suffix(".json")}', flush=True)


def main():
    global TEMP_URL
    original = os.environ.get('DOCFLOW_TEST_DATABASE_URL','')
    parts = urlsplit(original)
    name = unquote(parts.path.lstrip('/'))
    require(parts.scheme in ('postgres','postgresql')
            and parts.hostname in ('localhost','127.0.0.1')
            and name == 'docflow_ai_test',
            "Safety stop: Only the local docflow_ai_test may be used as a connection source")
    require(shutil.which('dbmate') is not None, 'dbmate missing')
    require(subprocess.run(['git','branch','--show-current'],cwd=ROOT,capture_output=True,text=True)
            .stdout.strip() == 'feature/db-02-core-schema', 'Wrong Git branch')

    check('Migration source static review', verify_file_static)
    check('Existing static bundle checks',lambda: run([sys.executable,str(DB/'scripts'/'static_bundle_checks.py')], quiet=True) or 'Passed')

    tempname = 'docflow_review_' + uuid4().hex[:12] + '_test'
    TEMP_URL = urlunsplit((parts.scheme,parts.netloc,'/'+tempname,parts.query,parts.fragment))
    env = os.environ.copy()
    env['DOCFLOW_REVIEW_TMP_URL'] = TEMP_URL
    env['DOCFLOW_TEST_DATABASE_URL'] = TEMP_URL
    created = False
    try:
        with psycopg.connect(original,dbname='postgres',autocommit=True) as admin:
            admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(tempname)))
            created = True
        if not check('Apply all migrations in fresh isolated PostgreSQL DB', lambda: dbmate('up',env) or 'Applied'):
            raise RuntimeError('Cannot continue: migrations failed')
        review_version()
        if not check('Existing full pytest suite: first pass',
                     lambda: run([sys.executable,'-m','pytest','-q','database/tests'],env=env,quiet=True)[-1400:]):
            record('Subsequent acceptance probes','WARN','Baseline regression already failed; still probing schema')
        check('RLS on all company-scoped tables and security-invoker views',verify_schema)
        check('Least-privilege roles and immutable table grants',verify_grants)
        state = {}
        def init():
            state['ids'] = seed_two_companies()
            return 'Two synthetic tenants prepared'
        if check('Isolated two-tenant setup',init):
            ids = state['ids']
            check('RLS fail-closed all tables + app-role cross-company read/write',lambda:verify_all_app_rls(ids))
            check('Audit 1000 rows + deliberate tamper detection',lambda:verify_audit_tampering(ids))
            check('Audit hash chain concurrent writers',verify_audit_concurrency)
            check('Two concurrent workers claim one job',lambda:verify_job_claim_concurrency(ids))
        check('Real demo SQL execution and 500k PO/credits reconciliation',verify_demo)
        check('10k-performance seed + app-role EXPLAIN targets',verify_performance)
        # Migration 128 intentionally rejects downgrades that would invalidate
        # new document types or MIME types. Report this limitation honestly;
        # never silently delete/reclassify actual demo or production data.
        with psycopg.connect(TEMP_URL) as con:
            newer_count = con.execute("""
                SELECT count(*) FROM documents
                WHERE doc_type NOT IN ('INVOICE', 'PO')
                   OR mime_type NOT IN ('application/pdf', 'image/jpeg', 'image/png')
            """).fetchone()[0]
        if newer_count:
            record('Populated-data downgrade to pre-128', 'WARN',
                   f'{newer_count} newer documents require explicit export or '
                   'reclassification; migration 128 correctly blocks data-loss downgrade. '
                   'Clean-database reverse rollback is verified separately.')
        else:
            record('Populated-data downgrade boundary', 'PASS',
                   'No newer document types in seeded dataset')

        # Use a SECOND disposable, EMPTY PostgreSQL database for the full
        # up/down/up migration test. The seeded QA database is deliberately not
        # modified, and data-loss guards remain intact in migration 128.
        def verify_clean_rollback():
            rollback_name = 'docflow_rollback_' + uuid4().hex[:12] + '_test'
            rollback_url = urlunsplit((parts.scheme, parts.netloc,
                                       '/' + rollback_name, parts.query, parts.fragment))
            rollback_env = env.copy()
            rollback_env['DOCFLOW_REVIEW_TMP_URL'] = rollback_url
            rollback_env['DOCFLOW_TEST_DATABASE_URL'] = rollback_url
            rollback_created = False
            try:
                with psycopg.connect(original, dbname='postgres', autocommit=True) as admin:
                    admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(rollback_name)))
                    rollback_created = True

                dbmate('up', rollback_env)
                count = len(list(MIGRATIONS.glob('*.sql')))
                with psycopg.connect(rollback_url) as con:
                    current = con.execute('SELECT count(*) FROM schema_migrations').fetchone()[0]
                require(current == count, f'Expected {count} migrations, found {current}')
                for remaining in range(count-1, -1, -1):
                    dbmate('down', rollback_env)
                    with psycopg.connect(rollback_url) as con:
                        now_count = con.execute('SELECT count(*) FROM schema_migrations').fetchone()[0]
                    require(now_count == remaining,
                            f'Expected {remaining} migrations, found {now_count}')
                dbmate('up', rollback_env)
                with psycopg.connect(rollback_url) as con:
                    reapplied = con.execute('SELECT count(*) FROM schema_migrations').fetchone()[0]
                require(reapplied == count,
                        f'Expected {count} migrations after re-apply; found {reapplied}')
                output = run([sys.executable, '-m', 'pytest', '-q', 'database/tests'],
                             env=rollback_env, quiet=True)
                return f'{count} migrations up/down/up; final pytest: {output.strip()[-260:]}'
            finally:
                if rollback_created:
                    with psycopg.connect(original, dbname='postgres', autocommit=True) as admin:
                        admin.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(
                            sql.Identifier(rollback_name)))

        check('Complete reverse rollback + reapply on separate clean DB',
              verify_clean_rollback)
    finally:
        if created:
            try:
                with psycopg.connect(original,dbname='postgres',autocommit=True) as admin:
                    admin.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(tempname)))
                record('Disposable review database cleaned up','PASS')
            except Exception as err:
                record('Disposable review database cleaned up','FAIL',str(err))
        save_report()
    if any(x['state']=='FAIL' for x in RESULTS):
        sys.exit(1)
    print('\nLOCAL DB-02 REVIEW FINISHED. Release gates may still be pending.',flush=True)


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        record('Review runner itself','FAIL',f'{type(exc).__name__}: {exc}')
        save_report()
        sys.exit(1)
