"""Synthetic demo (DB-02-J): deterministic SQL, and every labelled scenario is
backed by data that satisfies the rule of ai/intelligence/anomalies.py."""
import importlib.util
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import median

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location('docflow_demo_generator', ROOT / 'database' / 'seeds' / 'demo' / 'build_demo.py')
demo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(demo)
SEED = 2026


def test_generator_is_deterministic_and_matches_committed_sql():
    first, second = demo.generate(SEED, 400, 120), demo.generate(SEED, 400, 120)
    assert first == second
    assert demo.generate(SEED + 1, 400, 120) != first
    committed = (ROOT / 'database' / 'seeds' / 'demo' / f'generated_seed_{SEED}.sql').read_text(encoding='utf-8')
    assert committed == first, 'Regenerate: python database/seeds/demo/build_demo.py --seed 2026'
    assert all(line.strip().endswith(';') for line in first.splitlines()
               if line.strip() and not line.startswith('--')), 'one statement per line'


def test_severities_are_those_of_the_ai_detector():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    anomalies = pytest.importorskip('ai.intelligence.anomalies')
    assert demo.ANOMALY_CODES == anomalies.CODES


@pytest.fixture
def seeded(db):
    sql = demo.generate(SEED, 400, 120)
    for line in sql.splitlines():
        statement = line.strip()
        if statement and not statement.startswith('--') and statement.upper() not in ('BEGIN;', 'COMMIT;'):
            db.execute(statement)
    company = demo.sid(SEED, 'company', 0)
    return db, company


def doc(j):
    return demo.sid(SEED, 'document', f'INVOICE-{j}')


def test_demo_volumes_languages_and_d11(seeded):
    db, company = seeded
    company_ids = (company, demo.sid(SEED, 'company', 1))
    assert db.execute("SELECT count(*) FROM invoices WHERE company_id IN (%s,%s) AND invoice_number LIKE 'INV-%%'",
                      company_ids).fetchone()[0] == 400
    assert db.execute("SELECT count(*) FROM purchase_orders WHERE company_id IN (%s,%s) AND po_number LIKE 'PO-%%'",
                      company_ids).fetchone()[0] == 120
    names = [r[0] for r in db.execute('SELECT display_name FROM suppliers WHERE company_id IN (%s,%s)',
                                      (company, demo.sid(SEED, 'company', 1)))]
    arabic = [n for n in names if demo.is_arabic(n)]
    assert len(names) == 21 and len(arabic) >= 10 and len(names) - len(arabic) >= 10
    assert db.execute("SELECT count(*) FROM documents WHERE company_id=%s AND language='ar'", (company,)).fetchone()[0] > 0
    assert tuple(map(str, db.execute('SELECT ordered_gross,invoiced_gross,remaining_gross FROM v_po_balance '
                                     'WHERE purchase_order_id=%s', (demo.sid(SEED, 'PO', 0),)).fetchone())) == \
        ('500000.00', '300000.00', '200000.00')
    # Every itemised invoice adds up: sum(lines) = subtotal and subtotal + tax = total.
    bad = db.execute("""SELECT count(*) FROM invoices i WHERE i.company_id=%s AND i.subtotal IS NOT NULL AND (
        i.subtotal <> (SELECT sum(line_total) FROM invoice_items l WHERE l.invoice_id=i.id)
        OR i.subtotal + COALESCE(i.tax_amount,0) <> i.total_amount) AND i.id NOT IN (
        SELECT id FROM invoices WHERE document_id=%s)""", (company, doc(38))).fetchone()[0]
    assert bad == 0


def test_seasonality_q4_above_summer(seeded):
    db, company = seeded
    by_month = dict(db.execute("""SELECT extract(month FROM spend_month)::int, avg(approved_total)
        FROM v_monthly_spend WHERE company_id=%s AND currency='EGP' GROUP BY 1""", (company,)).fetchall())
    q4 = sum(by_month.get(m, 0) for m in (10, 11, 12)) / 3
    summer = sum(by_month.get(m, 0) for m in (7, 8)) / 2
    assert q4 > summer * Decimal('1.5')


def test_each_anomaly_label_is_backed_by_its_rule(seeded):
    db, company = seeded
    flags = {(str(r[0]), r[1]): r[2] for r in db.execute(
        "SELECT document_id,code,severity FROM anomaly_flags WHERE company_id=%s", (company,))}
    assert {code for _, code in flags} == {f'A{n}' for n in range(1, 9)}
    assert all(severity == demo.ANOMALY_CODES[code][1] for (_, code), severity in flags.items())
    total = lambda j: db.execute('SELECT total_amount FROM invoices WHERE document_id=%s', (doc(j),)).fetchone()[0]
    supplier = lambda j: db.execute('SELECT supplier_id FROM invoices WHERE document_id=%s', (doc(j),)).fetchone()[0]

    # A1 robust z = |x - median| / max(1.4826 * MAD, 10% median) > 3.5 over >= 5 prior approved invoices.
    prior = [r[0] for r in db.execute("""SELECT i.total_amount FROM invoices i JOIN documents d ON d.id=i.document_id
        WHERE i.supplier_id=%s AND d.status='APPROVED' AND i.document_id<>%s AND i.currency='EGP'""", (supplier(10), doc(10)))]
    m = median(prior)
    mad = median(abs(x - m) for x in prior)
    assert len(prior) >= 5 and abs(total(10) - m) / max(Decimal('1.4826') * mad, m / 10) > Decimal('3.5')
    assert (str(doc(10)), 'A1') in flags
    # A2 unit price >= 20 % above the last approved price of the same supplier and item.
    old, new = [r[0] for r in db.execute("""SELECT unit_price FROM v_item_price_history WHERE document_id IN (%s,%s)
        ORDER BY invoice_date""", (doc(14), doc(12)))]
    assert new >= old * Decimal('1.20') and (str(doc(12)), 'A2') in flags
    # A3 >= 2 invoices, same supplier, within 7 days, each below the approver limit, together above it.
    split = db.execute("""SELECT total_amount,invoice_date,supplier_id FROM invoices WHERE document_id IN (%s,%s,%s)""",
                       (doc(20), doc(22), doc(24))).fetchall()
    assert len({s for _, _, s in split}) == 1 and max(d for _, d, _ in split) - min(d for _, d, _ in split) <= \
        date(2026, 1, 8) - date(2026, 1, 1)
    assert all(t < demo.MANAGER_LIMIT for t, _, _ in split) and sum(t for t, _, _ in split) > demo.MANAGER_LIMIT
    assert all((str(doc(j)), 'A3') in flags for j in (20, 22, 24))
    # A4 total multiple of 1,000 and no line items.
    assert total(30) % 1000 == 0 and db.execute('SELECT count(*) FROM invoice_items i JOIN invoices v ON v.id=i.invoice_id '
                                                'WHERE v.document_id=%s', (doc(30),)).fetchone()[0] == 0
    # A5 date in the future.
    assert db.execute('SELECT invoice_date FROM invoices WHERE document_id=%s', (doc(32),)).fetchone()[0] > date.today()
    # A6 first document of the supplier and above the company p90 of approved totals.
    assert db.execute('SELECT count(*) FROM invoices WHERE supplier_id=%s', (supplier(34),)).fetchone()[0] == 1
    p90 = db.execute("""SELECT percentile_cont(0.9) WITHIN GROUP (ORDER BY i.total_amount) FROM invoices i
        JOIN documents d ON d.id=i.document_id WHERE i.company_id=%s AND d.status='APPROVED' AND i.document_id<>%s""",
                     (company, doc(34))).fetchone()[0]
    assert total(34) > Decimal(str(p90))
    # A7 effective tax rate differs > 1 pp from the supplier's most common rate.
    rates = [r[0] for r in db.execute("""SELECT round(tax_amount/subtotal*100,1) FROM invoices
        WHERE supplier_id=%s AND subtotal>0 AND document_id<>%s""", (supplier(36), doc(36)))]
    usual = max(set(rates), key=rates.count)
    rate = db.execute('SELECT round(tax_amount/subtotal*100,1) FROM invoices WHERE document_id=%s', (doc(36),)).fetchone()[0]
    assert abs(rate - usual) > 1
    # A8 a human changed a field the AI extracted with >= 0.95 confidence and evidence.
    feed = db.execute('SELECT field,confidence,has_evidence,old_value<>new_value FROM v_ai_correction_feed '
                      'WHERE document_id=%s', (doc(38),)).fetchone()
    assert feed == ('total_amount', Decimal('0.9700'), True, True)


def test_duplicates_unmatched_comments_and_payment(seeded):
    db, company = seeded
    company_ids = (company, demo.sid(SEED, 'company', 1))
    assert db.execute('SELECT basis FROM duplicate_flags WHERE document_id=%s AND matched_document_id=%s',
                      (doc(42), doc(40))).fetchone()[0] == 'SAME_SUPPLIER_AND_NUMBER'
    assert db.execute("""SELECT count(*) FROM exception_cases e JOIN invoices i ON i.document_id=e.document_id
        WHERE e.code='UNMATCHED_INVOICE' AND i.po_reference='PO-99999'
        AND i.company_id IN (%s,%s)""", company_ids).fetchone()[0] == 2
    assert db.execute('SELECT count(*) FROM purchase_orders WHERE po_number=%s AND company_id IN (%s,%s)',
                      ('PO-99999', *company_ids)).fetchone()[0] == 0
    comments = [r[0] for r in db.execute('SELECT body FROM document_comments WHERE company_id=%s', (company,))]
    assert len(comments) == 3 and any(demo.is_arabic(c) for c in comments)
    # 150,000 - 100,000 paid = 50,000; an unpaid balance past its due date is OVERDUE.
    outstanding, status, due = db.execute('SELECT outstanding_gross,payment_status,due_date FROM v_invoice_payment_status '
                                          'WHERE invoice_id=%s', (demo.sid(SEED, 'INVOICE', 0),)).fetchone()
    assert (outstanding, status) == (Decimal('50000.00'), 'OVERDUE' if due < date.today() else 'PARTIALLY_PAID')
    assert db.execute("SELECT count(*) FROM ai_classifications WHERE company_id=%s AND label='PURCHASE_ORDER'",
                      (company,)).fetchone()[0] == 1