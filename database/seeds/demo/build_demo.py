"""Generate reproducible, synthetic PostgreSQL demo data without external services.

Usage: python database/seeds/demo/build_demo.py --seed 2026
Reset a disposable demo database: python database/scripts/demo_reset.py (make demo-reset).
Never apply output to a live company or production database.
Requires migrations through 138 and a disposable, already-migrated demo DB.

Contents (seed 2026, 400 invoices, 120 POs):
* 2 companies with the four roles, 10 suppliers each (Arabic and English names),
  itemised invoices/POs (stable supplier prices, 14 % VAT, Q4 seasonality).
* D9-D12 fixtures: email provenance, ETA record, competing PO suggestions,
  500k PO with 150k + 200k partial invoices and a 50k credit (200k remaining).
* Anomaly scenarios A1-A8 built so the data satisfies each rule of
  ai/intelligence/anomalies.py, stored through ai_store_anomalies() with the
  severities of that module; a duplicate pair; unmatched invoices; comments;
  a partial payment; an AI extraction run and a human correction (A8).
Every statement is on one line (the acceptance review applies it line by line).
Preview PDFs show the full layout in Latin script: the built-in Helvetica font
has no Arabic glyphs, so Arabic supplier names appear transliterated there and
in Arabic in the database.
"""
import argparse
import hashlib
import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

CENT = Decimal('0.01')
VAT = Decimal('0.14')
MANAGER_LIMIT = Decimal('100000.00')

# code -> (name, severity) exactly as ai/intelligence/anomalies.py CODES.
ANOMALY_CODES = {
    'A1': ('AMOUNT_OUTLIER', 'HIGH'), 'A2': ('PRICE_INCREASE', 'MEDIUM'), 'A3': ('SPLIT_INVOICE', 'HIGH'),
    'A4': ('ROUND_AMOUNT', 'LOW'), 'A5': ('DATE_ANOMALY', 'MEDIUM'), 'A6': ('NEW_SUPPLIER_HIGH_VALUE', 'MEDIUM'),
    'A7': ('TAX_RATE_CHANGE', 'LOW'), 'A8': ('HIGH_CONFIDENCE_OVERRIDE', 'MEDIUM'),
}
SEVERITY_POINTS = {'HIGH': 40, 'MEDIUM': 20, 'LOW': 10}

COMPANIES = [('Nile Valley Trading', 'EGP'), ('Delta Office Supplies', 'EGP')]
# (display name, Latin name for the preview PDF)
SUPPLIERS = [
    [('Cairo Steel Works', None), ('الأهرام للصلب', 'Al-Ahram Steel'), ('Alexandria Paper Mills', None),
     ('مطابع اللوتس الأزرق', 'Blue Lotus Printing'), ('Red Sea Logistics', None), ('النيل للتوريدات', 'Nile Supplies'),
     ('Delta Cables Co.', None), ('الفيروز للتكنولوجيا', 'Fayrouz Technology'), ('Giza Safety Gear', None),
     ('الوادي للأثاث المكتبي', 'Al-Wadi Office Furniture')],
    [('Suez Industrial Supply', None), ('الشروق للمعدات', 'Al-Shorouk Equipment'), ('Luxor Office Hub', None),
     ('الدلتا للكابلات', 'Delta Cables'), ('Aswan Building Materials', None), ('المنصورة للطباعة', 'Mansoura Printing'),
     ('Port Said Trading', None), ('الإسكندرية للحاسبات', 'Alexandria Computers'), ('Faiyum Hardware', None),
     ('سوهاج للتوريدات العامة', 'Sohag General Supplies')],
]
NEW_SUPPLIER = ('سيناء للطاقة الشمسية', 'Sinai Solar Energy')   # A6: first and only document
# code, English, Arabic, base unit price
ITEMS = [
    ('GATE', 'Steel gate supply and installation', 'توريد وتركيب بوابة صلب', Decimal('5900.00')),
    ('PAPER', 'A4 paper box (5 reams)', 'كرتونة ورق A4', Decimal('650.00')),
    ('CABLE', 'Network cable 305m', 'كابل شبكة 305 متر', Decimal('2400.00')),
    ('HELMET', 'Safety helmet', 'خوذة سلامة', Decimal('210.00')),
    ('PRINTER', 'Laser printer', 'طابعة ليزر', Decimal('11800.00')),
    ('DESK', 'Office desk', 'مكتب إداري', Decimal('4300.00')),
    ('TONER', 'Printer toner', 'حبر طابعة', Decimal('1450.00')),
]
PANEL = ('PANEL', 'Solar panel 550W', 'لوح طاقة شمسية 550 وات', Decimal('7800.00'))
# Q4 peak, summer low (monthly quantity factor).
SEASON = {7: Decimal('0.6'), 8: Decimal('0.6'), 10: Decimal('1.4'), 11: Decimal('1.6'), 12: Decimal('1.8')}
DEMO_HASH = '$argon2id$v=19$m=19456,t=2,p=1$ZG9jZmxvd19kZW1vX3YyIQ$U0eMAa3JYSvP9+hdmkH4V2OTlxCDsT3Pi+TWQ+HPuhY'
# DEMO-ONLY credential is published in database/README.md (section H.6).
# Never use this credential or its hash in production.


def sqltext(value):
    return 'NULL' if value is None else "'" + str(value).replace("'", "''") + "'"


def sqljson(value):
    return sqltext(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))) + '::jsonb'


def sid(seed, category, key):
    return str(uuid5(NAMESPACE_URL, f'docflow-demo-v2:{seed}:{category}:{key}'))


def is_arabic(text):
    return any('؀' <= ch <= 'ۿ' for ch in text)


def money(value):
    return Decimal(value).quantize(CENT)


def pdf_bytes(text_lines):
    """Structurally valid one-page PDF (Helvetica, ASCII) with exact xref offsets."""
    if isinstance(text_lines, str):
        text_lines = [text_lines]
    safe = [''.join(c if 32 <= ord(c) <= 126 and c not in '()\\' else '_' for c in line)[:95] for line in text_lines]
    body = ' T* '.join(f'({line}) Tj' for line in safe)
    stream = f'BT /F1 11 Tf 15 TL 50 740 Td {body} ET\n'.encode('ascii')
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>',
        b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'endstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    ]
    data = b'%PDF-1.4\n'
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += f'{index} 0 obj\n'.encode() + obj + b'\nendobj\n'
    xref_pos = len(data)
    data += f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode()
    for offset in offsets[1:]:
        data += f'{offset:010d} 00000 n \n'.encode()
    data += f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n'.encode()
    return data


def preview(kind, number, day, currency, supplier_latin, lines, subtotal, tax, total, reference=None):
    """Full document layout (header, parties, line table, totals) as preview text."""
    title = 'TAX INVOICE' if kind == 'INVOICE' else 'PURCHASE ORDER'
    out = ['DOCFLOW SYNTHETIC DEMO - NOT A REAL DOCUMENT', title,
           f'{"Invoice" if kind == "INVOICE" else "PO"} No: {number}', f'Date: {day.isoformat()}',
           f'Supplier: {supplier_latin}']
    if reference:
        out.append(f'PO reference: {reference}')
    out += ['', 'No  Description                              Qty      Unit price       Line total']
    for no, (desc_en, qty, price, line_total) in enumerate(lines, 1):
        out.append(f'{no:<3} {desc_en[:38]:<38} {qty:>6} {price:>14} {line_total:>16}')
    out.append('')
    if subtotal is not None:
        out.append(f'Subtotal: {subtotal} {currency}')
    if tax is not None:
        out.append(f'VAT: {tax} {currency}')
    out.append(f'Total: {total} {currency}')
    return pdf_bytes(out)


def risk(signals):
    score = min(100, sum(SEVERITY_POINTS[s['severity']] for s in signals))
    return score, ('HIGH' if score >= 60 else 'MEDIUM' if score >= 25 else 'LOW')


def signal(code, explanation, **values):
    name, severity = ANOMALY_CODES[code]
    return {'code': code, 'name': name, 'severity': severity, 'explanation': explanation,
            'values': values, 'resolved': False}


def scenario_plan(invoices):
    """Invoice index -> scenario (company 0 uses even indexes). Only indexes that exist."""
    plan = {
        10: 'A1', 14: 'A2_BEFORE', 12: 'A2', 20: 'A3', 22: 'A3', 24: 'A3', 30: 'A4', 32: 'A5',
        34: 'A6', 36: 'A7', 38: 'A8', 40: 'DUP_ORIGINAL', 42: 'DUP_COPY', 44: 'UNMATCHED', 46: 'UNMATCHED',
    }
    return {j: s for j, s in plan.items() if j < invoices}


def generate(seed=2026, invoices=400, purchase_orders=120):
    rand = random.Random(seed)
    out = [
        '-- SYNTHETIC DEMO ONLY. Never run against production.',
        '-- Requires PostgreSQL 16+ and schema migrations through 138.',
        'BEGIN;',
    ]
    companies, owners, suppliers = [], {}, {}
    for ci, (name, currency) in enumerate(COMPANIES):
        company_id = sid(seed, 'company', ci)
        companies.append(company_id)
        out.append(f"INSERT INTO companies(id,name,default_currency) VALUES('{company_id}',{sqltext(name)},'{currency}') ON CONFLICT(id) DO NOTHING;")
        for ri, role in enumerate(['OWNER', 'ADMIN', 'MANAGER', 'EMPLOYEE']):
            user_id = sid(seed, 'user', f'{ci}-{ri}')
            if ri == 0:
                owners[ci] = user_id
            limit = str(MANAGER_LIMIT) if role == 'MANAGER' else 'NULL'
            out.append(f"INSERT INTO users(id,company_id,email,full_name,password_hash,role,approval_limit) VALUES('{user_id}','{company_id}','demo-{ci}-{ri}@example.invalid','Demo {role} {ci}',{sqltext(DEMO_HASH)},'{role}',{limit}) ON CONFLICT(id) DO NOTHING;")
        catalog = SUPPLIERS[ci] + ([NEW_SUPPLIER] if ci == 0 else [])
        for si, (display, latin) in enumerate(catalog):
            supplier_id = sid(seed, 'supplier', f'{ci}-{si}')
            items = [PANEL] if (ci, si) == (0, 10) else [ITEMS[(si + k) % len(ITEMS)] for k in range(3)]
            factor = Decimal('0.90') + Decimal('0.02') * si
            prices = {code: money(base * factor) for code, _, _, base in items}
            suppliers[(ci, si)] = {'id': supplier_id, 'name': display, 'latin': latin or display, 'items': items,
                                       'prices': prices, 'arabic': is_arabic(display)}
            out.append(f"INSERT INTO suppliers(id,company_id,display_name,normalized_key) VALUES('{supplier_id}','{company_id}',{sqltext(display)},{sqltext(display.lower())}) ON CONFLICT(id) DO NOTHING;")

    plan = scenario_plan(invoices)
    docs = {}            # (kind, j) -> dict(doc, entity, company, total, day, supplier, status, ...)

    def lines_for(supplier, day, count, scale=Decimal(1)):
        result = []
        for _ in range(count):
            code, en, ar, _ = rand.choice(supplier['items'])
            qty = max(1, int((Decimal(rand.randrange(1, 15)) * SEASON.get(day.month, Decimal(1)) * scale)
                             .to_integral_value()))
            price = supplier['prices'][code]
            result.append({'desc': ar if supplier['arabic'] else en, 'en': en, 'qty': Decimal(qty), 'price': price,
                               'total': money(price * qty)})
        return result

    for kind, total_count in (('PO', purchase_orders), ('INVOICE', invoices)):
        for j in range(total_count):
            ci = j % 2
            company = companies[ci]
            owner = owners[ci]
            si = rand.randrange(10)
            day = date(2025, 6, 9) + timedelta(days=rand.randrange(0, 549))   # 18 months ending 2026-12-09
            currency = 'USD' if ci == 1 and j % 5 == 0 else 'EGP'
            n_lines = 1 + rand.randrange(3)
            status = 'APPROVED' if j % 5 < 3 else ('REJECTED' if j % 5 == 3 else 'PENDING_REVIEW')
            scenario = plan.get(j) if kind == 'INVOICE' else None
            tax_rate = VAT
            number = f'{"INV" if kind == "INVOICE" else "PO"}-{j:05d}'
            reference = None
            lines = None
            if scenario:
                status = 'APPROVED'
            if scenario == 'A1':                       # ~40x a normal invoice of supplier 0
                si, day, lines = 0, date(2026, 11, 20), None
            elif scenario in ('A2_BEFORE', 'A2'):      # same supplier/item, +25 % unit price
                si = 1
                day = date(2026, 9, 1) if scenario == 'A2_BEFORE' else date(2026, 10, 5)
            elif scenario == 'A3':                      # 3 invoices in 3 days, each < limit, together > limit
                si, day = 2, date(2026, 10, 12) + timedelta(days=(j - 20) // 2)
            elif scenario == 'A4':
                si, day = 3, date(2026, 8, 18)
            elif scenario == 'A5':                      # dated far in the future
                si, day = 4, date(2027, 6, 30)
            elif scenario == 'A6':
                si, day = 10, date(2026, 11, 2)
            elif scenario == 'A7':
                si, day, tax_rate = 4, date(2026, 11, 9), Decimal('0.05')
            elif scenario == 'A8':
                si, day, status = 5, date(2026, 12, 1), 'PENDING_REVIEW'
            elif scenario == 'DUP_ORIGINAL':
                si, day = 6, date(2026, 11, 24)
            elif scenario == 'DUP_COPY':
                si, day, status, number = 6, date(2026, 11, 25), 'PENDING_REVIEW', 'INV-00040'
            elif scenario == 'UNMATCHED':
                si, reference = 7, 'PO-99999'
            supplier = suppliers[(ci, si)]
            if kind == 'PO' and j == 0:                 # D11: 5 gates x 100,000
                lines = [{'desc': 'Five steel gates', 'en': 'Five steel gates', 'qty': Decimal(5), 'price': Decimal('100000.00'),
                              'total': Decimal('500000.00')}]
                subtotal, tax, total = Decimal('500000.00'), None, Decimal('500000.00')
            elif kind == 'INVOICE' and j in (0, 2):     # D11 partial invoices 150,000 and 200,000
                amount = Decimal('150000.00') if j == 0 else Decimal('200000.00')
                lines = [{'desc': 'Steel gates (partial)', 'en': 'Steel gates (partial)', 'qty': Decimal(1), 'price': amount,
                              'total': amount}]
                subtotal, tax, total = amount, None, amount
            elif scenario == 'A4':                      # round total, no line items
                lines, subtotal, tax, total = [], None, None, Decimal('25000.00')
            else:
                if scenario == 'A1':
                    code, en, ar, _ = supplier['items'][0]
                    lines = [{'desc': ar if supplier['arabic'] else en, 'en': en, 'qty': Decimal(160),
                                  'price': supplier['prices'][code], 'total': money(supplier['prices'][code] * 160)}]
                elif scenario in ('A2_BEFORE', 'A2'):
                    code, en, ar, _ = supplier['items'][0]
                    price = supplier['prices'][code] * (Decimal('1.25') if scenario == 'A2' else 1)
                    lines = [{'desc': ar if supplier['arabic'] else en, 'en': en, 'qty': Decimal(4), 'price': money(price),
                                  'total': money(money(price) * 4)}]
                elif scenario == 'A3':
                    lines = [{'desc': 'Laser printer', 'en': 'Laser printer', 'qty': Decimal(4), 'price': Decimal('10000.00'),
                                  'total': Decimal('40000.00')}]
                elif scenario == 'A6':
                    lines = [{'desc': PANEL[2], 'en': PANEL[1], 'qty': Decimal(120), 'price': supplier['prices']['PANEL'],
                                  'total': money(supplier['prices']['PANEL'] * 120)}]
                elif scenario in ('DUP_ORIGINAL', 'DUP_COPY'):
                    code, en, ar, _ = supplier['items'][1]
                    lines = [{'desc': ar if supplier['arabic'] else en, 'en': en, 'qty': Decimal(6),
                                  'price': supplier['prices'][code], 'total': money(supplier['prices'][code] * 6)}]
                else:
                    lines = lines_for(supplier, day, n_lines)
                subtotal = sum((line['total'] for line in lines), Decimal('0.00'))
                tax = money(subtotal * tax_rate)
                total = subtotal + tax
            if kind == 'INVOICE' and scenario is None and ci == 0 and status == 'APPROVED' and j % 7 == 0 and j < purchase_orders:
                reference = f'PO-{j:05d}'
            doc_id = sid(seed, 'document', f'{kind}-{j}')
            entity_id = sid(seed, kind, j)
            pdf = preview(kind, number, day, currency, supplier['latin'],
                          [(l['en'], l['qty'], l['price'], l['total']) for l in lines], subtotal, tax, total, reference)
            approver = f"'{owner}'" if status == 'APPROVED' else 'NULL'
            approved_at = f"'{day.isoformat()} 12:00:00+00'" if status == 'APPROVED' else 'NULL'
            rejector = f"'{owner}'" if status == 'REJECTED' else 'NULL'
            rejected_at = f"'{day.isoformat()} 12:00:00+00'" if status == 'REJECTED' else 'NULL'
            reject_reason = sqltext('Synthetic rejection for demo') if status == 'REJECTED' else 'NULL'
            created = f"'{min(day, date(2026, 12, 9)).isoformat()} 10:00:00+00'"
            language = 'ar' if supplier['arabic'] else 'en'
            sha = hashlib.sha256(pdf).hexdigest()
            out.append(f"INSERT INTO documents(id,company_id,uploaded_by,doc_type,status,original_filename,mime_type,size_bytes,sha256,file_data,created_at,updated_at,approved_by,approved_at,rejected_by,rejected_at,rejection_reason,language,page_count) VALUES('{doc_id}','{company}','{owner}','{kind}','{status}',{sqltext(kind.lower() + str(j) + '.pdf')},'application/pdf',{len(pdf)},'{sha}',decode('{pdf.hex()}','hex'),{created},{created},{approver},{approved_at},{rejector},{rejected_at},{reject_reason},'{language}',1) ON CONFLICT(id) DO NOTHING;")
            sub, taxv = ('NULL' if subtotal is None else subtotal), ('NULL' if tax is None else tax)
            if kind == 'INVOICE':
                due = day + timedelta(days=30)
                out.append(f"INSERT INTO invoices(id,company_id,document_id,invoice_number,supplier_name,invoice_date,due_date,currency,subtotal,tax_amount,total_amount,supplier_id,po_reference) VALUES('{entity_id}','{company}','{doc_id}','{number}',{sqltext(supplier['name'])},'{day.isoformat()}','{due.isoformat()}','{currency}',{sub},{taxv},{total},'{supplier['id']}',{sqltext(reference)}) ON CONFLICT(id) DO NOTHING;")
                table, parent_col, line_cat = 'invoice_items', 'invoice_id', 'invoice-line'
            else:
                out.append(f"INSERT INTO purchase_orders(id,company_id,document_id,po_number,supplier_name,order_date,currency,total_amount,supplier_id) VALUES('{entity_id}','{company}','{doc_id}','{number}',{sqltext(supplier['name'])},'{day.isoformat()}','{currency}',{total},'{supplier['id']}') ON CONFLICT(id) DO NOTHING;")
                table, parent_col, line_cat = 'po_items', 'purchase_order_id', 'po-line'
            for no, line in enumerate(lines, 1):
                line_id = sid(seed, line_cat, j) if no == 1 else sid(seed, line_cat, f'{j}-{no}')
                out.append(f"INSERT INTO {table}(id,company_id,{parent_col},line_no,description,quantity,unit_price,line_total) VALUES('{line_id}','{company}','{entity_id}',{no},{sqltext(line['desc'])},{line['qty']},{line['price']},{line['total']}) ON CONFLICT(id) DO NOTHING;")
            docs[(kind, j)] = {'doc': doc_id, 'entity': entity_id, 'company': company, 'owner': owner, 'total': total,
                                   'day': day, 'supplier': supplier, 'status': status, 'lines': lines, 'tax': tax, 'subtotal': subtotal}

    out.extend(fixtures(seed, companies, owners, docs, invoices))
    out.extend(scenarios(seed, docs, plan))
    out.append('COMMIT;')
    return '\n'.join(out) + '\n'


def fixtures(seed, companies, owners, docs, invoices):
    """D9-D12 acceptance fixtures (unchanged identities and amounts)."""
    out = []
    c, owner = companies[0], owners[0]
    po = sid(seed, 'PO', 0)
    version = sid(seed, 'po-version', 'D11-1')
    version_line = sid(seed, 'po-version-line', 'D11-1')
    out.append('-- D11 baseline: 500,000 EGP effective PO, partial invoices 150,000 and 200,000.')
    out.append(f"INSERT INTO po_versions(id,company_id,purchase_order_id,version_no,status,is_effective,effective_at,currency,created_by) VALUES('{version}','{c}','{po}',1,'EFFECTIVE',TRUE,'2026-11-01 00:00:00+00','EGP','{owner}') ON CONFLICT(id) DO NOTHING;")
    out.append(f"INSERT INTO po_version_lines(id,company_id,po_version_id,line_no,description,uom,quantity,unit_price) VALUES('{version_line}','{c}','{version}',1,'Five steel gates','EA',5,100000) ON CONFLICT(id) DO NOTHING;")
    for j, amount, quantity in ((0, 150000, '1.500'), (2, 200000, '2.000')):
        if ('INVOICE', j) not in docs:
            continue
        invoice = sid(seed, 'INVOICE', j)
        item = sid(seed, 'invoice-line', j)
        decision = sid(seed, 'matching-decision', f'D11-{j}')
        allocation = sid(seed, 'allocation', f'D11-{j}')
        event = sid(seed, 'ledger-event', f'D11-{j}')
        key = f'D11-invoice-{j}'
        out.append(f"INSERT INTO matching_decisions(id,company_id,invoice_id,po_version_id,decision,actor_user_id,document_revision,idempotency_key) VALUES('{decision}','{c}','{invoice}','{version}','CONFIRM','{owner}',1,'{key}-decision') ON CONFLICT(id) DO NOTHING;")
        out.append(f"INSERT INTO invoice_po_line_allocations(id,company_id,invoice_item_id,po_version_line_id,matching_decision_id,state,quantity,uom,net_amount,gross_amount,currency,authorized_by,authorized_at,idempotency_key) VALUES('{allocation}','{c}','{item}','{version_line}','{decision}','POSTED',{quantity},'EA',{amount},{amount},'EGP','{owner}',now(),'{key}-allocation') ON CONFLICT(id) DO NOTHING;")
        out.append(f"INSERT INTO reconciliation_events(id,company_id,source_event_id,po_version_id,allocation_id,event_kind,signed_quantity,signed_net,signed_gross,currency,actor_user_id,correlation_id) VALUES('{event}','{c}','{key}-event','{version}','{allocation}','INVOICE',{quantity},{amount},{amount},'EGP','{owner}','{sid(seed, 'correlation', key)}') ON CONFLICT(id) DO NOTHING;")
    if ('INVOICE', 2) in docs:
        # D12 credit note: only an approved credit affects balances; 50,000 returned.
        credit_doc = sid(seed, 'document', 'D12-credit')
        credit = sid(seed, 'credit-note', 'D12')
        credit_line = sid(seed, 'credit-line', 'D12')
        decision = sid(seed, 'matching-decision', 'D12-credit')
        allocation = sid(seed, 'allocation', 'D12-credit')
        event = sid(seed, 'ledger-event', 'D12-credit')
        body = pdf_bytes(['DOCFLOW SYNTHETIC DEMO - NOT A REAL DOCUMENT', 'CREDIT NOTE D12',
                          'Against invoice INV-00002', 'Gate credit 0.5 EA', 'Total: 50000.00 EGP'])
        digest = hashlib.sha256(body).hexdigest()
        out.append(f"INSERT INTO documents(id,company_id,uploaded_by,doc_type,status,original_filename,mime_type,size_bytes,sha256,file_data,approved_by,approved_at,language,page_count) VALUES('{credit_doc}','{c}','{owner}','CREDIT_NOTE','APPROVED','credit-d12.pdf','application/pdf',{len(body)},'{digest}',decode('{body.hex()}','hex'),'{owner}',now(),'en',1) ON CONFLICT(id) DO NOTHING;")
        out.append(f"INSERT INTO credit_notes(id,company_id,document_id,source_invoice_id,currency,total_amount) VALUES('{credit}','{c}','{credit_doc}','{sid(seed, 'INVOICE', 2)}','EGP',50000) ON CONFLICT(id) DO NOTHING;")
        out.append(f"INSERT INTO credit_note_lines(id,company_id,credit_note_id,line_no,description,quantity,net_amount) VALUES('{credit_line}','{c}','{credit}',1,'Gate credit',0.5,50000) ON CONFLICT(id) DO NOTHING;")
        out.append(f"INSERT INTO matching_decisions(id,company_id,invoice_id,po_version_id,decision,actor_user_id,document_revision,idempotency_key) VALUES('{decision}','{c}','{sid(seed, 'INVOICE', 2)}','{version}','CONFIRM','{owner}',1,'D12-credit-decision') ON CONFLICT(id) DO NOTHING;")
        out.append(f"INSERT INTO invoice_po_line_allocations(id,company_id,credit_note_line_id,po_version_line_id,matching_decision_id,state,quantity,uom,net_amount,gross_amount,currency,authorized_by,authorized_at,idempotency_key) VALUES('{allocation}','{c}','{credit_line}','{version_line}','{decision}','POSTED',0.5,'EA',50000,50000,'EGP','{owner}',now(),'D12-credit-allocation') ON CONFLICT(id) DO NOTHING;")
        out.append(f"INSERT INTO reconciliation_events(id,company_id,source_event_id,po_version_id,allocation_id,event_kind,signed_quantity,signed_net,signed_gross,currency,actor_user_id,correlation_id) VALUES('{event}','{c}','D12-credit-event','{version}','{allocation}','CREDIT',-0.5,-50000,-50000,'EGP','{owner}','{sid(seed, 'correlation', 'D12-credit')}') ON CONFLICT(id) DO NOTHING;")
    if ('INVOICE', 0) not in docs:
        return out
    # D9: synthetic bilingual email thread with provider identities and provenance.
    gmail = sid(seed, 'connection', 'D9-gmail')
    thread = sid(seed, 'thread', 'D9-thread')
    message = sid(seed, 'message', 'D9-message')
    attachment = sid(seed, 'attachment', 'D9-attachment')
    invoice_doc = sid(seed, 'document', 'INVOICE-0')
    out.append('-- D9: mocked bilingual email-to-document source chain, not live Gmail.')
    out.append(f"INSERT INTO external_connections(id,company_id,provider,account_label,consented_by,readiness) VALUES('{gmail}','{c}','GMAIL','synthetic-d9@example.invalid','{owner}','MOCK_VERIFIED') ON CONFLICT(id) DO NOTHING;")
    out.append(f"INSERT INTO email_threads(id,company_id,connection_id,provider_thread_id,subject) VALUES('{thread}','{c}','{gmail}','mock-thread-d9','PO steel gates / توريد بوابات') ON CONFLICT(id) DO NOTHING;")
    out.append(f"INSERT INTO email_messages(id,company_id,connection_id,thread_id,provider_message_id,subject,direction,classification,body_storage_ref) VALUES('{message}','{c}','{gmail}','{thread}','mock-message-d9','Synthetic bilingual PO and invoice','INBOUND','PURCHASE_ORDER','demo://body/mock-message-d9') ON CONFLICT(id) DO NOTHING;")
    out.append(f"INSERT INTO email_attachments(id,company_id,email_message_id,provider_attachment_id,source_sha256,mime_type,size_bytes,normalized_filename,content_storage_ref,processing_result) VALUES('{attachment}','{c}','{message}','mock-attachment-d9','{hashlib.sha256(pdf_bytes('D9 attachment')).hexdigest()}','application/pdf',0,'invoice-d9.pdf','demo://attachment/d9','MOCK_VERIFIED') ON CONFLICT(id) DO NOTHING;")
    out.append(f"INSERT INTO source_links(id,company_id,document_id,source_kind,source_id) VALUES('{sid(seed, 'source-link', 'D9-email')}','{c}','{invoice_doc}','EMAIL_ATTACHMENT','{attachment}') ON CONFLICT(id) DO NOTHING;")
    classification = {'label': 'PURCHASE_ORDER', 'predicted': 'PURCHASE_ORDER', 'confidence': 0.93,
                      'probabilities': {'PURCHASE_ORDER': 0.93, 'INVOICE': 0.05, 'OTHER': 0.02}, 'decision': 'AUTO',
                      'flags': [], 'evidence': [{'span': 'PO steel gates'}], 'model_version': 'mail_classifier_v1'}
    out.append(f"INSERT INTO ai_classifications(id,company_id,subject_kind,subject_id,label,predicted_label,confidence,probabilities,decision,flags,evidence,model_version) VALUES('{sid(seed, 'classification', 'D9')}','{c}','EMAIL_MESSAGE','{message}','PURCHASE_ORDER','PURCHASE_ORDER',0.93,{sqljson(classification['probabilities'])},'AUTO','{{}}',{sqljson(classification['evidence'])},'mail_classifier_v1') ON CONFLICT(id) DO NOTHING;")
    # Mock-only official invoice registry; official external status is separate from local APPROVED.
    eta = sid(seed, 'eta-record', 'D9-invoice')
    out.append(f"INSERT INTO external_invoice_records(id,company_id,authority,official_uuid,reported_currency,reported_total,record_type,external_status,canonical_document_id) VALUES('{eta}','{c}','ETA','DEMO-ETA-{seed}-00001','EGP',150000,'INVOICE','VALID','{invoice_doc}') ON CONFLICT(id) DO NOTHING;")
    out.append(f"INSERT INTO external_invoice_status_events(id,company_id,external_invoice_record_id,provider_event_key,new_status) VALUES('{sid(seed, 'eta-event', 'D9-v1')}','{c}','{eta}','mock-status-v1','VALID') ON CONFLICT(id) DO NOTHING;")
    out.append(f"INSERT INTO source_links(id,company_id,document_id,source_kind,source_id) VALUES('{sid(seed, 'source-link', 'D9-eta')}','{c}','{invoice_doc}','ETA','{eta}') ON CONFLICT(id) DO NOTHING;")
    # D10: competing PO suggestions are deliberately close and need human review.
    out.append('-- D10: two competing POs; no automatic matching decision is posted.')
    for rank, po_index, score in ((1, 0, '0.940'), (2, 4, '0.910')):
        out.append(f"INSERT INTO po_match_suggestions(id,company_id,invoice_document_id,po_document_id,rank,score,breakdown) VALUES('{sid(seed, 'suggestion', f'D10-{rank}')}','{c}','{invoice_doc}','{sid(seed, 'document', f'PO-{po_index}')}',{rank},{score},'{{}}'::jsonb) ON CONFLICT(id) DO NOTHING;")
    # A D11 invoice is partly paid: 150,000 - 100,000 = 50,000 outstanding.
    out.append(f"INSERT INTO payment_events(id,company_id,invoice_id,amount,currency,paid_at,authorised_by,verified_evidence_ref,idempotency_key) VALUES('{sid(seed, 'payment', 'D11-0')}','{c}','{sid(seed, 'INVOICE', 0)}',100000,'EGP','2026-12-05 09:00:00+00','{owner}','demo-bank-statement-001','demo-payment-D11-0') ON CONFLICT(id) DO NOTHING;")
    return out


def extraction_payload(info, number, confidence):
    """A contract-v2 AI result as ai/pipeline.py returns it (synthetic boxes)."""
    def field(value, method, conf, box):
        return {'value': value, 'confidence': conf, 'raw_confidence': round(conf - 0.1, 4), 'method': method,
                'reasons': ['LABEL_MATCH', 'CALIBRATED'], 'evidence': [{'page': 1, 'bbox': box, 'text': value}]}
    fields = {
        'number': field(number, 'PDF_TEXT_RULE', 0.98, [0.1, 0.12, 0.4, 0.14]),
        'date': field(info['day'].isoformat(), 'PDF_TEXT_RULE', 0.97, [0.1, 0.14, 0.4, 0.16]),
        'total_amount': field(str(info['total']), 'PDF_TEXT_RANKER', confidence, [0.1, 0.6, 0.5, 0.62]),
    }
    return {'document_type': 'INVOICE', 'outcome': 'SUCCESS', 'warnings': [],
            'header': {'number': number, 'date': info['day'].isoformat(), 'total_amount': str(info['total'])},
            'items': [], 'field_confidence': {},
            'extraction': {'contract_version': 2, 'mode': 'RULES_ONLY', 'execution': 'LOCAL',
                           'language': 'ar' if info['supplier']['arabic'] else 'en',
                           'ocr_languages': [], 'missing_ocr_languages': [], 'extraction_profile': 'default',
                           'model_versions': {'ranker': 'ranker_v2', 'calibration': 'calibration_v2'},
                           'review_required': False, 'review_reasons': [], 'field_sources': {},
                           'document': {'text_source': 'PDF_TEXT', 'pages': 1}, 'fields': fields,
                           'line_evidence': []}}


def scenarios(seed, docs, plan):
    out = ['-- Demo scenarios: anomalies A1-A8 (severities of ai/intelligence/anomalies.py), duplicates, comments.']
    inv = {s: docs[('INVOICE', j)] for j, s in plan.items() if s not in ('A3', 'UNMATCHED')}
    split = [docs[('INVOICE', j)] for j, s in sorted(plan.items()) if s == 'A3']
    unmatched = [docs[('INVOICE', j)] for j, s in sorted(plan.items()) if s == 'UNMATCHED']
    signals = {}
    if 'A1' in inv:
        signals['A1'] = [signal('A1', 'Total is far above this supplier\'s usual invoices (robust z > 3.5).',
                                total=str(inv['A1']['total']))]
    if 'A2' in inv and 'A2_BEFORE' in inv:
        old, new = inv['A2_BEFORE']['lines'][0]['price'], inv['A2']['lines'][0]['price']
        signals['A2'] = [signal('A2', f'Unit price rose from {old} to {new} (+25%) for the same supplier and item.',
                                previous=str(old), current=str(new))]
    if len(split) == 3:
        together = sum(d['total'] for d in split)
        for d in split:
            anomalies_for = signals.setdefault(('A3', d['doc']), [])
            anomalies_for.append(signal('A3', f'3 invoices from one supplier within 3 days, each below the approver '
                                              f'limit {MANAGER_LIMIT}, together {together}.', together=str(together)))
    if 'A4' in inv:
        signals['A4'] = [signal('A4', 'Total is a round multiple of 1,000 and the invoice has no line items.',
                                total=str(inv['A4']['total']))]
    if 'A5' in inv:
        signals['A5'] = [signal('A5', 'Invoice date is in the future.', date=inv['A5']['day'].isoformat())]
    if 'A6' in inv:
        signals['A6'] = [signal('A6', 'First document from a new supplier and above the company 90th percentile.',
                                total=str(inv['A6']['total']))]
    if 'A7' in inv:
        rate = (inv['A7']['tax'] / inv['A7']['subtotal'] * 100).quantize(Decimal('0.1'))
        signals['A7'] = [signal('A7', f'Effective tax rate {rate}% differs from the supplier\'s usual 14.0%.',
                                rate=str(rate), usual='14.0')]
    for key, sigs in signals.items():
        doc = key[1] if isinstance(key, tuple) else inv[key]['doc']
        score, level = risk(sigs)
        out.append(f"SELECT ai_store_anomalies('{doc}',{sqljson({'signals': sigs, 'risk_score': score, 'risk_level': level})});")
    if 'A8' in inv:
        info = inv['A8']
        number = 'INV-00038'
        out.append(f"SELECT ai_store_extraction('{info['doc']}',{sqljson(extraction_payload(info, number, 0.97))},NULL);")
        human = info['total'] - Decimal('1000.00')
        out.append(f"UPDATE invoices SET total_amount={human} WHERE id='{info['entity']}';")
        out.append(f"SELECT ai_record_correction('{info['doc']}','total_amount','{human}','{info['owner']}');")
        sig = [signal('A8', f"Field 'total_amount' was changed from '{info['total']}' to '{human}' although the AI was "
                             f"97% confident and showed evidence.", field='total_amount', old=str(info['total']),
                      new=str(human), confidence=0.97)]
        score, level = risk(sig)
        out.append(f"SELECT ai_store_anomalies('{info['doc']}',{sqljson({'signals': sig, 'risk_score': score, 'risk_level': level})});")
    if 'DUP_ORIGINAL' in inv and 'DUP_COPY' in inv:
        matches = [{'candidate_id': inv['DUP_ORIGINAL']['doc'], 'basis': 'SAME_SUPPLIER_AND_NUMBER',
                    'similarity_score': 1.0, 'explanation': {'number': 'normalized numbers equal (INV00040)',
                                                             'supplier_similarity': 1.0}}]
        out.append(f"SELECT ai_store_duplicates('{inv['DUP_COPY']['doc']}',{sqljson(matches)});")
    for d in unmatched:
        out.append(f"INSERT INTO exception_cases(id,company_id,document_id,code,severity,evidence) VALUES('{sid(seed, 'exception', d['doc'])}','{d['company']}','{d['doc']}','UNMATCHED_INVOICE','MEDIUM',{sqljson({'po_reference': 'PO-99999', 'reason': 'No purchase order with this number'})}) ON CONFLICT(id) DO NOTHING;")
    if ('INVOICE', 0) in docs:
        d0 = docs[('INVOICE', 0)]
        out.append(f"SELECT ai_store_extraction('{d0['doc']}',{sqljson(extraction_payload(d0, 'INV-00000', 0.99))},NULL);")
        for n, body in enumerate(('Checked against the delivery note for 1.5 gates.',
                                  'تمت المراجعة مع إذن الاستلام، المتبقي 50,000 جنيه.')):
            out.append(f"INSERT INTO document_comments(id,company_id,document_id,author_id,body) VALUES('{sid(seed, 'comment', f'D11-{n}')}','{d0['company']}','{d0['doc']}','{d0['owner']}',{sqltext(body)}) ON CONFLICT(id) DO NOTHING;")
    if 'A2' in inv:
        d = inv['A2']
        out.append(f"INSERT INTO document_comments(id,company_id,document_id,author_id,body) VALUES('{sid(seed, 'comment', 'A2')}','{d['company']}','{d['doc']}','{d['owner']}','Supplier confirmed the new price list by email.') ON CONFLICT(id) DO NOTHING;")
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--seed', type=int, default=2026)
    parser.add_argument('--invoices', type=int, default=400)
    parser.add_argument('--pos', type=int, default=120)
    parser.add_argument('--output', type=Path, default=None)
    args = parser.parse_args()
    if args.invoices < 0 or args.pos < 0:
        parser.error('Counts must be nonnegative')
    output = args.output or Path(__file__).parent / f'generated_seed_{args.seed}.sql'
    output.parent.mkdir(parents=True, exist_ok=True)
    text = generate(args.seed, args.invoices, args.pos)
    output.write_text(text, encoding='utf-8', newline='\n')
    print(f'Wrote {output} ({args.invoices} invoices, {args.pos} POs). Synthetic only.')


if __name__ == '__main__':
    main()
