"""Generate reproducible, synthetic PostgreSQL demo data without external services.

Usage: python database/seeds/demo/build_demo.py --seed 2026
Never apply output to a live company or production database.
Requires migrations through 136 and a disposable, already-migrated demo DB.
"""
import argparse
import hashlib
import random
from datetime import date, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5


def sqltext(value):
    return "'" + str(value).replace("'", "''") + "'"


def sid(seed, category, key):
    return str(uuid5(NAMESPACE_URL, f'docflow-demo-v2:{seed}:{category}:{key}'))


def pdf_bytes(label):
    """Emit a structurally valid single-page ASCII PDF with proper xref offsets."""
    safe = ''.join(c if 32 <= ord(c) <= 126 and c not in '()\\' else '_' for c in label)[:95]
    stream = f'BT /F1 12 Tf 40 730 Td ({safe}) Tj ET\n'.encode('ascii')
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>',
        b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'endstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    ]
    data = b'%PDF-1.4\n'
    offsets = [0]
    for index, body in enumerate(objects, 1):
        offsets.append(len(data))
        data += f'{index} 0 obj\n'.encode() + body + b'\nendobj\n'
    xref_pos = len(data)
    data += f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode()
    for offset in offsets[1:]:
        data += f'{offset:010d} 00000 n \n'.encode()
    data += f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n'.encode()
    return data


DEMO_HASH = '$argon2id$v=19$m=19456,t=2,p=1$ZG9jZmxvd19kZW1vX3YyIQ$U0eMAa3JYSvP9+hdmkH4V2OTlxCDsT3Pi+TWQ+HPuhY'
# DEMO-ONLY credential is published in database/docs/demo-accounts.md.
# Never use this credential or its hash in production.


def generate(seed=2026, invoices=400, purchase_orders=120):
    rand = random.Random(seed)
    lines = [
        '-- SYNTHETIC DEMO ONLY. Never run against production.',
        '-- Requires PostgreSQL 16+ and schema migrations through 136.',
        'BEGIN;',
    ]
    names = ['Nile Valley Trading', 'Delta Office Supplies']
    currency_defaults = ['EGP', 'EGP']
    companies = []
    users = []
    suppliers = []
    for ci, name in enumerate(names):
        company_id = sid(seed, 'company', ci)
        companies.append(company_id)
        lines.append(f"INSERT INTO companies(id,name,default_currency) VALUES('{company_id}',{sqltext(name)},'{currency_defaults[ci]}') ON CONFLICT(id) DO NOTHING;")
        for ri, role in enumerate(['OWNER','ADMIN','MANAGER','EMPLOYEE']):
            user_id = sid(seed,'user',f'{ci}-{ri}')
            users.append((ci, ri, user_id))
            limit = '100000.00' if role == 'MANAGER' else 'NULL'
            lines.append(f"INSERT INTO users(id,company_id,email,full_name,password_hash,role,approval_limit) VALUES('{user_id}','{company_id}','demo-{ci}-{ri}@example.invalid','Demo {role} {ci}',{sqltext(DEMO_HASH)},'{role}',{limit}) ON CONFLICT(id) DO NOTHING;")
        for si in range(10):
            supplier_id = sid(seed,'supplier',f'{ci}-{si}')
            supplier_name = f'Synthetic Supplier {ci+1}-{si+1}'
            suppliers.append((ci,si,supplier_id,supplier_name))
            lines.append(f"INSERT INTO suppliers(id,company_id,display_name,normalized_key) VALUES('{supplier_id}','{company_id}',{sqltext(supplier_name)},{sqltext(supplier_name.lower())}) ON CONFLICT(id) DO NOTHING;")
    for kind, total in [('PO',purchase_orders),('INVOICE',invoices)]:
        for j in range(total):
            ci=j%2
            c=companies[ci]
            owner=next(u for cc,rr,u in users if cc==ci and rr==0)
            supplier_id, supplier_name = [(sid,name) for cc,_,sid,name in suppliers if cc==ci][rand.randrange(10)]
            doc_id=sid(seed,'document',f'{kind}-{j}')
            entity_id=sid(seed,kind,j)
            day=date(2025,6,9)+timedelta(days=rand.randrange(0,549))  # 18 months ending 2026-12-09
            currency='USD' if ci==1 and j%5==0 else 'EGP'
            amount=rand.randrange(50,1200)*100
            # Fixed acceptance demonstration: one 500k PO and two partial invoices.
            if kind=='PO' and j==0: amount=500000
            if kind=='INVOICE' and j==0: amount=150000
            if kind=='INVOICE' and j==2: amount=200000
            pdf=pdf_bytes(f'DOCFLOW SYNTHETIC {kind} {j} {day.isoformat()} {currency} {amount}')
            status='APPROVED' if j%5<3 else ('REJECTED' if j%5==3 else 'PENDING_REVIEW')
            approver=f"'{owner}'" if status=='APPROVED' else 'NULL'
            approved_at=f"'{day.isoformat()} 12:00:00+00'" if status=='APPROVED' else 'NULL'
            rejector=f"'{owner}'" if status=='REJECTED' else 'NULL'
            rejected_at=f"'{day.isoformat()} 12:00:00+00'" if status=='REJECTED' else 'NULL'
            reject_reason=sqltext('Synthetic rejection for demo') if status=='REJECTED' else 'NULL'
            created=f"'{day.isoformat()} 10:00:00+00'"
            sha=hashlib.sha256(pdf).hexdigest()
            doc_sql=f"INSERT INTO documents(id,company_id,uploaded_by,doc_type,status,original_filename,mime_type,size_bytes,sha256,file_data,created_at,updated_at,approved_by,approved_at,rejected_by,rejected_at,rejection_reason) VALUES('{doc_id}','{c}','{owner}','{kind}','{status}',{sqltext(kind.lower()+str(j)+'.pdf')},'application/pdf',{len(pdf)},'{sha}',decode('{pdf.hex()}','hex'),{created},{created},{approver},{approved_at},{rejector},{rejected_at},{reject_reason}) ON CONFLICT(id) DO NOTHING;"
            lines.append(doc_sql)
            if kind=='INVOICE':
                lines.append(f"INSERT INTO invoices(id,company_id,document_id,invoice_number,supplier_name,invoice_date,currency,total_amount,supplier_id) VALUES('{entity_id}','{c}','{doc_id}','INV-{j:05d}',{sqltext(supplier_name)},'{day.isoformat()}','{currency}',{amount},'{supplier_id}') ON CONFLICT(id) DO NOTHING;")
                line_id=sid(seed,'invoice-line',j)
                lines.append(f"INSERT INTO invoice_items(id,company_id,invoice_id,line_no,description,quantity,unit_price,line_total) VALUES('{line_id}','{c}','{entity_id}',1,'Synthetic material',1,{amount},{amount}) ON CONFLICT(id) DO NOTHING;")
            else:
                lines.append(f"INSERT INTO purchase_orders(id,company_id,document_id,po_number,supplier_name,order_date,currency,total_amount,supplier_id) VALUES('{entity_id}','{c}','{doc_id}','PO-{j:05d}',{sqltext(supplier_name)},'{day.isoformat()}','{currency}',{amount},'{supplier_id}') ON CONFLICT(id) DO NOTHING;")
                line_id=sid(seed,'po-line',j)
                lines.append(f"INSERT INTO po_items(id,company_id,purchase_order_id,line_no,description,quantity,unit_price,line_total) VALUES('{line_id}','{c}','{entity_id}',1,'Synthetic material',1,{amount},{amount}) ON CONFLICT(id) DO NOTHING;")
    # D11: approved and audited-by-identity line allocations. Compensating credit follows.
    c = companies[0]
    owner = next(u for cc, rr, u in users if cc==0 and rr==0)
    po = sid(seed, 'PO', 0)
    version = sid(seed, 'po-version', 'D11-1')
    version_line = sid(seed, 'po-version-line', 'D11-1')
    lines.append('-- D11 baseline: 500,000 EGP effective PO, partial invoices 150,000 and 200,000.')
    lines.append(f"INSERT INTO po_versions(id,company_id,purchase_order_id,version_no,status,is_effective,effective_at,currency,created_by) VALUES('{version}','{c}','{po}',1,'EFFECTIVE',TRUE,'2026-11-01 00:00:00+00','EGP','{owner}') ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO po_version_lines(id,company_id,po_version_id,line_no,description,uom,quantity,unit_price) VALUES('{version_line}','{c}','{version}',1,'Five steel gates','EA',5,100000) ON CONFLICT(id) DO NOTHING;")
    for j, amount, quantity in ((0,150000,'1.500'),(2,200000,'2.000')):
        invoice = sid(seed, 'INVOICE', j)
        item = sid(seed, 'invoice-line', j)
        decision = sid(seed,'matching-decision',f'D11-{j}')
        allocation = sid(seed,'allocation',f'D11-{j}')
        event = sid(seed,'ledger-event',f'D11-{j}')
        key = f'D11-invoice-{j}'
        lines.append(f"INSERT INTO matching_decisions(id,company_id,invoice_id,po_version_id,decision,actor_user_id,document_revision,idempotency_key) VALUES('{decision}','{c}','{invoice}','{version}','CONFIRM','{owner}',1,'{key}-decision') ON CONFLICT(id) DO NOTHING;")
        lines.append(f"INSERT INTO invoice_po_line_allocations(id,company_id,invoice_item_id,po_version_line_id,matching_decision_id,state,quantity,uom,net_amount,gross_amount,currency,authorized_by,authorized_at,idempotency_key) VALUES('{allocation}','{c}','{item}','{version_line}','{decision}','POSTED',{quantity},'EA',{amount},{amount},'EGP','{owner}',now(),'{key}-allocation') ON CONFLICT(id) DO NOTHING;")
        lines.append(f"INSERT INTO reconciliation_events(id,company_id,source_event_id,po_version_id,allocation_id,event_kind,signed_quantity,signed_net,signed_gross,currency,actor_user_id,correlation_id) VALUES('{event}','{c}','{key}-event','{version}','{allocation}','INVOICE',{quantity},{amount},{amount},'EGP','{owner}','{sid(seed,'correlation',key)}') ON CONFLICT(id) DO NOTHING;")
    # D12 credit note: only an approved credit affects balances; 50,000 returned.
    credit_doc = sid(seed,'document','D12-credit')
    credit = sid(seed,'credit-note','D12')
    credit_line = sid(seed,'credit-line','D12')
    decision = sid(seed,'matching-decision','D12-credit')
    allocation = sid(seed,'allocation','D12-credit')
    event = sid(seed,'ledger-event','D12-credit')
    body = pdf_bytes('DOCFLOW SYNTHETIC CREDIT NOTE D12 50000 EGP')
    digest = hashlib.sha256(body).hexdigest()
    lines.append(f"INSERT INTO documents(id,company_id,uploaded_by,doc_type,status,original_filename,mime_type,size_bytes,sha256,file_data,approved_by,approved_at) VALUES('{credit_doc}','{c}','{owner}','CREDIT_NOTE','APPROVED','credit-d12.pdf','application/pdf',{len(body)},'{digest}',decode('{body.hex()}','hex'),'{owner}',now()) ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO credit_notes(id,company_id,document_id,source_invoice_id,currency,total_amount) VALUES('{credit}','{c}','{credit_doc}','{sid(seed,'INVOICE',2)}','EGP',50000) ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO credit_note_lines(id,company_id,credit_note_id,line_no,description,quantity,net_amount) VALUES('{credit_line}','{c}','{credit}',1,'Gate credit',0.5,50000) ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO matching_decisions(id,company_id,invoice_id,po_version_id,decision,actor_user_id,document_revision,idempotency_key) VALUES('{decision}','{c}','{sid(seed,'INVOICE',2)}','{version}','CONFIRM','{owner}',1,'D12-credit-decision') ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO invoice_po_line_allocations(id,company_id,credit_note_line_id,po_version_line_id,matching_decision_id,state,quantity,uom,net_amount,gross_amount,currency,authorized_by,authorized_at,idempotency_key) VALUES('{allocation}','{c}','{credit_line}','{version_line}','{decision}','POSTED',0.5,'EA',50000,50000,'EGP','{owner}',now(),'D12-credit-allocation') ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO reconciliation_events(id,company_id,source_event_id,po_version_id,allocation_id,event_kind,signed_quantity,signed_net,signed_gross,currency,actor_user_id,correlation_id) VALUES('{event}','{c}','D12-credit-event','{version}','{allocation}','CREDIT',-0.5,-50000,-50000,'EGP','{owner}','{sid(seed,'correlation','D12-credit')}') ON CONFLICT(id) DO NOTHING;")
    # D9: synthetic bilingual email thread with provider identities and provenance.
    gmail = sid(seed,'connection','D9-gmail')
    thread = sid(seed,'thread','D9-thread')
    message = sid(seed,'message','D9-message')
    attachment = sid(seed,'attachment','D9-attachment')
    invoice_doc = sid(seed,'document','INVOICE-0')
    lines.append('-- D9: mocked bilingual email-to-document source chain, not live Gmail.')
    lines.append(f"INSERT INTO external_connections(id,company_id,provider,account_label,consented_by,readiness) VALUES('{gmail}','{c}','GMAIL','synthetic-d9@example.invalid','{owner}','MOCK_VERIFIED') ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO email_threads(id,company_id,connection_id,provider_thread_id,subject) VALUES('{thread}','{c}','{gmail}','mock-thread-d9','PO steel gates / tawreed gates') ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO email_messages(id,company_id,connection_id,thread_id,provider_message_id,subject,direction,classification,body_storage_ref) VALUES('{message}','{c}','{gmail}','{thread}','mock-message-d9','Synthetic bilingual PO and invoice','INBOUND','PURCHASE_ORDER','demo://body/mock-message-d9') ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO email_attachments(id,company_id,email_message_id,provider_attachment_id,source_sha256,mime_type,size_bytes,normalized_filename,content_storage_ref,processing_result) VALUES('{attachment}','{c}','{message}','mock-attachment-d9','{hashlib.sha256(pdf_bytes('D9 attachment')).hexdigest()}','application/pdf',0,'invoice-d9.pdf','demo://attachment/d9','MOCK_VERIFIED') ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO source_links(id,company_id,document_id,source_kind,source_id) VALUES('{sid(seed,'source-link','D9-email')}','{c}','{invoice_doc}','EMAIL_ATTACHMENT','{attachment}') ON CONFLICT(id) DO NOTHING;")
    # Mock-only official invoice registry; official external status is separate from local APPROVED.
    eta = sid(seed,'eta-record','D9-invoice')
    lines.append(f"INSERT INTO external_invoice_records(id,company_id,authority,official_uuid,reported_currency,reported_total,record_type,external_status,canonical_document_id) VALUES('{eta}','{c}','ETA','DEMO-ETA-{seed}-00001','EGP',150000,'INVOICE','VALID','{invoice_doc}') ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO external_invoice_status_events(id,company_id,external_invoice_record_id,provider_event_key,new_status) VALUES('{sid(seed,'eta-event','D9-v1')}','{c}','{eta}','mock-status-v1','VALID') ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO source_links(id,company_id,document_id,source_kind,source_id) VALUES('{sid(seed,'source-link','D9-eta')}','{c}','{invoice_doc}','ETA','{eta}') ON CONFLICT(id) DO NOTHING;")
    # D10: competing PO suggestions are deliberately close and need human review.
    lines.append('-- D10: two competing POs; no automatic matching decision is posted.')
    for rank,po_index,score in ((1,0,'0.940'),(2,4,'0.910')):
        lines.append(f"INSERT INTO po_match_suggestions(id,company_id,invoice_document_id,po_document_id,rank,score,breakdown) VALUES('{sid(seed,'suggestion',f'D10-{rank}')}','{c}','{invoice_doc}','{sid(seed,'document',f'PO-{po_index}')}',{rank},{score},'{{}}'::jsonb) ON CONFLICT(id) DO NOTHING;")
    for j in range(8):
        doc = sid(seed,'document',f'INVOICE-{j*2}')
        flag = sid(seed,'anomaly',f'D9-A{j+1}')
        lines.append(f"INSERT INTO anomaly_flags(id,company_id,document_id,code,severity,explanation) VALUES('{flag}','{c}','{doc}','A{j+1}','HIGH','Synthetic labelled anomaly A{j+1}') ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO extraction_evidence(id,company_id,document_id,target,field_name,page,bbox_x0,bbox_y0,bbox_x1,bbox_y1,source_text,method,confidence) VALUES('{sid(seed,'evidence','D10-total')}','{c}','{invoice_doc}','FIELD','total',1,0.10000,0.10000,0.50000,0.20000,'150000 EGP','RULES',0.900) ON CONFLICT(id) DO NOTHING;")
    lines.append(f"INSERT INTO field_corrections(id,company_id,document_id,field_name,ai_value,ai_confidence,human_value,corrected_by) VALUES('{sid(seed,'correction','D10-total')}','{c}','{invoice_doc}','total','150000'::jsonb,0.900,'150000'::jsonb,'{owner}') ON CONFLICT(id) DO NOTHING;")
    lines.append('COMMIT;')
    return '\n'.join(lines)+'\n'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--seed',type=int,default=2026)
    parser.add_argument('--invoices',type=int,default=400)
    parser.add_argument('--pos',type=int,default=120)
    parser.add_argument('--output',type=Path,default=None)
    args=parser.parse_args()
    if args.invoices<0 or args.pos<0: parser.error('Counts must be nonnegative')
    output=args.output or Path(__file__).parent / f'generated_seed_{args.seed}.sql'
    output.parent.mkdir(parents=True,exist_ok=True)
    text=generate(args.seed,args.invoices,args.pos)
    output.write_text(text,encoding='utf-8')
    print(f'Wrote {output} ({args.invoices} invoices, {args.pos} POs). Synthetic only.')


if __name__=='__main__': main()
