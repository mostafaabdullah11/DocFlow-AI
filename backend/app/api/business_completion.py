"""Independent local business APIs, sharing the existing workspace and ledger."""
import csv
import json
from collections import defaultdict, deque
from datetime import date
from decimal import Decimal
from io import BytesIO, StringIO
from time import monotonic
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from openpyxl import Workbook
from pydantic import BaseModel, ConfigDict, Field

from app.api import financial_operations as ops
from app.api import order_intelligence as intel
from app.api.auth import AuthServiceDep
from app.api.workspace import CurrentUser, private_response
from app.core.exceptions import AppException
from app.services import business_reporting as reports
from app.services.export_service import safe_cell
from app.services.financial_ledger import fail
from app.services.workspace_service import business_date, now
from app.services.notification_service import CODES, emit
from app.services.approval_policy import role_of

router = APIRouter(prefix='/operations', tags=['Business reports and work queues'],
                   dependencies=[Depends(ops.memory_only)])
D = Decimal
rate: dict[tuple[UUID, UUID], deque] = {}


@router.get('/work-queue')
def work_queue(user: CurrentUser, response: Response, search: str = Query('', max_length=150),
               status: str = Query('ALL', max_length=40), fixture: bool = True,
               currency: str | None = Query(None, max_length=3),
               supplier: str | None = Query(None, max_length=150),
               start: date | None = None, end: date | None = None,
               amount_min: Decimal | None = Query(None, ge=0),
               amount_max: Decimal | None = Query(None, ge=0),
               archive: Literal['ACTIVE', 'ARCHIVED', 'ALL'] = 'ACTIVE',
               sort: Literal['DATE', 'AMOUNT', 'STATUS'] = 'DATE',
               mine: bool = False, page: int = Query(1, ge=1),
               size: int = Query(10, ge=1, le=100)):
    reports.check_period(start, end)
    if amount_min is not None and amount_max is not None and amount_min > amount_max:
        fail('INVALID_RANGE', 'Minimum amount exceeds maximum.', 422)
    if sort == 'AMOUNT' and not currency:
        fail('CURRENCY_REQUIRED', 'Select a currency before sorting by amount.', 422)
    response.headers['Cache-Control'] = 'private, no-store'
    with ops.workspace.lock:
        rows = []
        counters = {'documents': 0, 'validation_errors': 0, 'low_confidence': 0, 'my_approvals': 0}
        for doc, _, view in reports.documents(user, fixture, start, end):
            if not view['archived']:
                counters['documents'] += 1
                counters['validation_errors'] += view['validation_errors']
                counters['low_confidence'] += view['low_confidence']
                counters['my_approvals'] += int(view['can_approve'])
            if archive != 'ALL' and view['archived'] != (archive == 'ARCHIVED'):
                continue
            if status != 'ALL' and view['status'] != status or mine and not view['can_approve']:
                continue
            if currency and currency != view['currency'] or supplier and supplier != view['supplier']:
                continue
            amount = view['amount']
            if (amount_min is not None or amount_max is not None) and (
                amount is None or not amount.is_finite() or
                amount_min is not None and amount < amount_min or amount_max is not None and amount > amount_max
            ):
                continue
            if search.casefold() not in f"{view['name']} {view['number']} {view['supplier']}".casefold():
                continue
            rows.append({**view, 'date': business_date(doc), 'uploaded_by': doc.uploaded_by, 'document_type': doc.document_type})
        if sort == 'DATE':
            rows.sort(key=lambda row: (row['date'] or date.min, str(row['id'])), reverse=True)
        elif sort == 'STATUS':
            rows.sort(key=lambda row: (row['status'], str(row['id'])))
        else:
            rows.sort(key=lambda row: (row['amount'] if row['amount'] is not None and row['amount'].is_finite() else D(-1), str(row['id'])), reverse=True)
        return ops.encode({'items': rows[(page - 1) * size:page * size], 'total': len(rows),
                           'page': page, 'size': size, 'counters': counters})


class BulkItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: UUID
    revision: str = Field(min_length=64, max_length=64)


class Bulk(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: Literal['archive', 'restore']
    items: list[BulkItem] = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=10, max_length=500)


@router.post('/work-queue/bulk')
def bulk(body: Bulk, user: CurrentUser, service: AuthServiceDep):
    ops.admin(user)
    if len(body.reason.strip()) < 10 or len({item.id for item in body.items}) != len(body.items):
        fail('INVALID_BULK', 'Provide a reason and unique documents.', 422)
    results = []
    with ops.workspace.lock:
        for item in body.items:
            try:
                ops.document_action(item.id, ops.Action(action=body.action, revision=item.revision,
                                    reason=body.reason), user, service)
            except AppException as exc:
                results.append({'id': item.id, 'ok': False, 'code': exc.code})
            except HTTPException as exc:
                if exc.status_code != 404:
                    raise
                results.append({'id': item.id, 'ok': False, 'code': 'NOT_FOUND'})
            else:
                results.append({'id': item.id, 'ok': True, 'code': 'OK'})
    return ops.encode({'results': results})


@router.get('/notifications')
def notifications(user: CurrentUser, response: Response, unread_only: bool = False,
                  code: str | None = Query(None, max_length=32), page: int = Query(1, ge=1),
                  size: int = Query(20, ge=1, le=100)):
    response.headers['Cache-Control'] = 'private, no-store'
    with ops.workspace.lock:
        notes = [{k: v for k, v in note.items() if k != 'recipient'} for note in ops.company(user).notifications
                 if note['recipient'] == user.id]
        unread = sum(not note['read'] for note in notes)
        found = [note for note in notes if (not unread_only or not note['read']) and (not code or code == note['code'])]
        found.sort(key=lambda note: note['at'], reverse=True)
        return ops.encode({'items': found[(page - 1) * size:page * size], 'total': len(found), 'unread': unread})


@router.get('/analytics/overview')
def analytics(user: CurrentUser, response: Response, currency: str | None = Query(None, max_length=3),
              supplier: str | None = Query(None, max_length=150), start: date | None = None, end: date | None = None):
    ops.admin(user)
    reports.check_period(start, end)
    response.headers['Cache-Control'] = 'private, no-store'
    with ops.workspace.lock:
        ledger = ops.ledger_for(user)
        rows = reports.posted(ledger, currency, supplier, start, end)
        snapshot = ledger.snapshot()
        orders = [order for order in snapshot['orders'] if (not currency or order['currency'] == currency)
                  and (not supplier or order['supplier'] == supplier)]
        groups = defaultdict(lambda: {'total': D(0), 'invoiced': D(0), 'remaining': D(0)})
        for order in orders:
            if order['order_status'] == 'ACTIVE':
                for key, field in [('total', 'gross'), ('invoiced', 'invoiced'), ('remaining', 'remaining')]:
                    groups[order['currency']][key] += order[field]
        return ops.encode({'source': 'SYNTHETIC_LEDGER', 'balances_as_of_now': dict(groups),
                           'monthly': reports.monthly(rows), 'suppliers': reports.aggregate(rows, 'supplier'),
                           'orders': orders, 'references': [r['reference'] for r in rows],
                           'outstanding': [row for row in snapshot['outstanding'] if (not currency or currency == row['currency']) and (not supplier or ledger.invoices[row['invoice']].supplier == supplier)],
                           'verifications': snapshot['verifications'] if not currency and not supplier else [],
                           'payment_verification': 'SYNTHETIC_HUMAN_ATTESTATION', 'delivery_verification': 'SYNTHETIC_HUMAN_ATTESTATION'})


@router.get('/analytics/forecast')
def forecast(user: CurrentUser, response: Response, currency: str = Query(min_length=3, max_length=3),
             supplier: str | None = Query(None, max_length=150)):
    ops.admin(user)
    response.headers['Cache-Control'] = 'private, no-store'
    with ops.workspace.lock:
        rows = reports.posted(ops.ledger_for(user), currency, supplier)
    return ops.encode({'source': 'SYNTHETIC_LEDGER', 'currency': currency,
                       'references': [r['reference'] for r in rows], **reports.forecast_rows(rows, currency)})


def export_rows(result, fmt):
    rows = result['rows']
    headers = sorted({key for row in rows for key in row}) or ['No matching records']

    def cells(row):
        return [safe_cell(json.dumps(ops.encode(row[key]), ensure_ascii=False) if isinstance(row.get(key), (list, dict)) else row.get(key)) for key in headers]

    metadata = [['Source', result['source']], ['Date basis', result['date_basis']]]
    if fmt == 'csv':
        stream = StringIO(newline='')
        writer = csv.writer(stream)
        writer.writerows(metadata)
        writer.writerow(headers)
        writer.writerows(cells(row) for row in rows)
        return stream.getvalue().encode('utf-8-sig'), 'text/csv; charset=utf-8'

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Report'
    for row in metadata:
        sheet.append(row)
    sheet.append(headers)
    for row in rows:
        sheet.append(cells(row))
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue(), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


@router.get('/reports/{kind}')
def report(kind: reports.ReportType, user: CurrentUser, response: Response,
           format: Literal['json', 'csv', 'xlsx'] = 'json', currency: str | None = Query(None, max_length=3),
           supplier: str | None = Query(None, max_length=150), start: date | None = None,
           end: date | None = None, fixture: bool = True):
    with ops.workspace.lock:
        result = reports.report(user, kind, currency, supplier, start, end, fixture)
    if format == 'json':
        response.headers['Cache-Control'] = 'private, no-store'
        return ops.encode(result)
    data, media = export_rows(result, format)
    return private_response(data, media, f'{kind}.{format}')


@router.get('/reconciliation')
def reconciliation(user: CurrentUser, response: Response):
    ops.admin(user)
    response.headers['Cache-Control'] = 'private, no-store'
    with ops.workspace.lock:
        ledger = ops.ledger_for(user)
        snapshot = ledger.snapshot()
        rows = []
        for order in snapshot['orders']:
            total = sum((event.gross for event in ledger.events.values() if event.order == order['id']), D(0))
            expected = D(0) if order['order_status'] == 'CANCELLED' else order['gross'] - total
            rows.append({'order': order['id'], 'currency': order['currency'], 'posted': total,
                         'remaining': order['remaining'], 'balanced': total == order['invoiced'] and expected == order['remaining'],
                         'references': order['provenance']})
        return ops.encode({'source': 'SYNTHETIC_LEDGER', 'rows': rows, 'balanced': all(row['balanced'] for row in rows),
                           'cross_source_verification': 'SYNTHETIC_CANONICAL_IDENTITIES_ONLY', 'backfill_verification': 'NOT_AVAILABLE'})


class CopilotRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=500)
    fixture: bool = True


def limit(user):
    now = monotonic()
    # Remove expired buckets as well as expired requests.
    for key in list(rate):
        if not rate[key] or now - rate[key][-1] >= 60:
            del rate[key]
    bucket = rate.setdefault((user.company_id, user.id), deque())
    while bucket and now - bucket[0] >= 60:
        bucket.popleft()
    if len(bucket) >= 30:
        fail('RATE_LIMIT', 'At most 30 Copilot questions per minute.', 429)
    bucket.append(now)


@router.get('/copilot/suggestions')
def suggestions(user: CurrentUser):
    intel.ai_modules()
    from ai.intelligence.copilot.answers import EXAMPLES
    from ai.intelligence.copilot.nlu import PERMISSIONS, LIFECYCLE_INTENTS
    return [{'intent': key, **value} for key, value in EXAMPLES.items()
            if role_of(user) in ('OWNER', 'ADMIN') or (PERMISSIONS[key] == 'documents:view' and key not in LIFECYCLE_INTENTS)]


def available(query, data, source, refs, explanation):
    return ops.encode({'language': query.language, 'intent': query.intent, 'intent_confidence': query.intent_confidence,
                       'source': source, 'slots': query.slots, 'data': data, 'citations': refs,
                       'explanation': explanation, 'suggestions': query.suggestions})


@router.post('/copilot/query')
def copilot(body: CopilotRequest, user: CurrentUser, response: Response):
    intel.ai_modules()
    from ai.intelligence.copilot import nlu, answers
    response.headers['Cache-Control'] = 'private, no-store'
    with ops.workspace.lock:
        limit(user)
        ledger = ops.company(user).ledger if role_of(user) in ('OWNER', 'ADMIN') else None
        docs = list(reports.documents(user, body.fixture))
        names = {v['supplier'] for _, _, v in docs if v['supplier']}
        if ledger:
            names.update(order.supplier for order in ledger.orders.values())
        query = nlu.parse(body.question, {'suppliers': sorted(names)})
        intent, slots = query.intent, query.slots
        if intent == 'UNSUPPORTED' or query.intent_confidence < .6:
            rendered = answers.render('UNSUPPORTED', query.language, {'suggestions': query.suggestions, 'reason': query.reason})
            return {**available(query, [], 'NONE', [], rendered['text']), 'intent': 'UNSUPPORTED', 'answer_text': rendered['text'], 'chart_spec': None}
        if query.permission == 'analytics:view' or intent in nlu.LIFECYCLE_INTENTS:
            ops.admin(user)
        period = slots.get('period') or {}
        start = date.fromisoformat(period['start']) if period.get('start') else None
        end = date.fromisoformat(period['end']) if period.get('end') else None
        currency = slots.get('currency')
        supplier = (slots.get('supplier') or {}).get('name')
        number = slots.get('document_number')
        doc_intents = {'anomalies', 'price_change', 'duplicates', 'documents_by_status', 'find_documents', 'my_tasks'}
        if intent in doc_intents:
            rows = []
            for doc, _, view in docs:
                if not reports.in_period(business_date(doc), start, end) or (currency and currency != view['currency']) or (supplier and supplier != view['supplier']):
                    continue
                if number and number.upper() != str(view['number']).upper():
                    continue
                amount = view['amount']
                if any(key in slots for key in ('amount_min', 'amount_max')) and (amount is None or not amount.is_finite() or
                    'amount_min' in slots and amount < D(str(slots['amount_min'])) or
                    'amount_max' in slots and amount > D(str(slots['amount_max']))):
                    continue
                if view['archived']:
                    continue
                if intent == 'my_tasks' and not (view['can_approve'] or view['can_review']):
                    continue
                if intent == 'documents_by_status':
                    wanted = {'PENDING_APPROVAL': 'REVIEWED', 'NEEDS_REVIEW': 'PENDING_REVIEW'}.get(slots.get('status'), slots.get('status'))
                    if wanted and view['status'] != wanted:
                        continue
                if intent == 'duplicates' and not any(x['resolution'] != 'DISMISSED' for x in view['duplicates']):
                    continue
                row = {'document_id': str(doc.document_id), 'number': view['number'], 'name': view['name'], 'status': view['status']}
                if intent in {'anomalies', 'price_change'}:
                    if doc.document_type != 'INVOICE':
                        continue
                    risk = reports.risk_report(user, doc)
                    if intent == 'anomalies':
                        if risk['risk_level'] != slots.get('risk_level', 'HIGH'):
                            continue
                        row.update(risk_score=risk['risk_score'], risk_level=risk['risk_level'])
                    else:
                        changes = [x for x in risk['signals'] if x['code'] == 'A2' and not x['resolved']]
                        if not changes:
                            continue
                        row['price_signals'] = changes
                rows.append(row)
            source = 'FIXTURE_DOCUMENTS' if body.fixture else 'WORKSPACE_DOCUMENTS'
            refs = [row['document_id'] for row in rows]
            explanation = 'Company-scoped document records; my tasks includes eligible reviews and approvals.'
            if intent == 'price_change':
                explanation = 'A2 price-increase signals from approved document history; not posted financial totals.'
        else:
            ledger = ops.ledger_for(user)
            if any(k in slots for k in ('amount_min', 'amount_max', 'status', 'risk_level')):
                return ops.encode({**available(query, [], 'UNAVAILABLE', [], 'The requested filter is not supported by this ledger query.'),
                                   'answer_text': 'Requested filter is not supported.' if query.language == 'en' else 'هذا المرشح غير مدعوم.', 'chart_spec': None})
            if period and (intent in nlu.LIFECYCLE_INTENTS or intent == 'unmatched_invoices'):
                return ops.encode({**available(query, [], 'UNAVAILABLE', [], 'This query describes current balances; historical state is not supported.'), 'answer_text': 'Historical state is unavailable.' if query.language == 'en' else 'الحالة التاريخية غير متاحة.', 'chart_spec': None})
            events = reports.posted(ledger, currency, supplier, start, end)
            source = 'SYNTHETIC_LEDGER'
            refs = [r['reference'] for r in events]
            explanation = 'Net signed ledger postings, grouped by currency; not proof of payment.'
            if intent in {'total_spend', 'top_suppliers', 'supplier_profile', 'monthly_trend'}:
                if intent == 'total_spend':
                    rows = reports.aggregate([{**r, 'period': period.get('label', 'all time')} for r in events], 'period')
                elif intent == 'monthly_trend':
                    rows = reports.monthly(events)
                else:
                    rows = reports.aggregate(events, 'supplier')
                    if intent == 'top_suppliers':
                        rows.sort(key=lambda row: (row['currency'], -row['gross'], row['supplier']))
                        counts = defaultdict(int)
                        selected = []
                        for row in rows:
                            if counts[row['currency']] < max(1, min(100, slots.get('top_n', 5))):
                                selected.append(row)
                                counts[row['currency']] += 1
                        rows = selected
                    else:
                        for row in rows:
                            selected = [r for r in events if r['supplier'] == row['supplier'] and r['currency'] == row['currency']]
                            row['posting_count'] = len(selected)
                            row['average_per_posting'] = row['gross'] / len(selected)
                            row['last_posting'] = max(r['date'] for r in selected)
            elif intent == 'forecast':
                history = reports.posted(ledger, currency, supplier)
                currencies = sorted({r['currency'] for r in history})
                rows = [{'currency': c, **reports.forecast_rows(history, c)} for c in currencies]
                refs = [r['reference'] for r in history]
                explanation = 'Forecast of historical net postings; minimum six months, not cash-flow prediction.'
            elif intent == 'compare_periods':
                other = period.get('compare_to')
                if not other:
                    rows, refs, source = [], [], 'UNAVAILABLE'
                    explanation = 'Specify two months or explicit comparison periods.'
                else:
                    second = reports.posted(ledger, currency, supplier, date.fromisoformat(other['start']), date.fromisoformat(other['end']))
                    rows = reports.aggregate([{**r, 'period': period['label']} for r in events] +
                                             [{**r, 'period': other['label']} for r in second], 'period')
                    refs += [r['reference'] for r in second]
            elif intent in {'overdue_invoices', 'payment_outstanding'}:
                rows = [row for row in ledger.snapshot()['outstanding'] if (not currency or row['currency'] == currency)
                        and (not supplier or ledger.invoices[row['invoice']].supplier == supplier)
                        and (not number or number == ledger.invoices[row['invoice']].number)]
                if intent == 'overdue_invoices':
                    rows = [row for row in rows if row['due_date'] and date.fromisoformat(row['due_date']) < now().date() and row['outstanding'] > 0]
                refs = [row['invoice'] for row in rows]
                explanation = 'Synthetic invoice gross less recorded credits and verified-fixture payments; unknown due dates are excluded from overdue.'
            elif intent == 'missing_documents':
                rows = [{'order': o['id'], 'missing_evidence': (['INVOICE_ALLOCATION'] if not o['linked_invoice_payment'] else []) +
                         (['DELIVERY_ATTESTATION'] if not o['verified_delivered_quantity'] else [])}
                        for o in ledger.snapshot()['orders'] if (not number or number == o['number']) and
                        (not currency or currency == o['currency']) and (not supplier or supplier == o['supplier']) and o['order_status'] == 'ACTIVE']
                refs = [row['order'] for row in rows]
                explanation = 'Missing synthetic allocation and delivery-attestation evidence; this does not establish real document completeness.'
            elif intent in {'unmatched_invoices', 'unlinked_invoices'}:
                rows = [{'invoice': line.id, 'currency': line.currency, 'supplier': line.supplier}
                        for line in ledger.invoices.values() if line.kind == 'INVOICE' and
                        (not currency or currency == line.currency) and (not supplier or supplier == line.supplier) and
                        not any(e.invoice == line.id and e.kind == 'INVOICE' and ledger.active(e) for e in ledger.events.values())]
                refs = [r['invoice'] for r in rows]
                explanation = 'Current fixture invoice lines with no active allocation; not a historical period query.'
            elif intent in {'order_status', 'remaining_to_invoice', 'amendment_history'}:
                rows = [o for o in ledger.snapshot()['orders'] if (not number or number == o['number']) and
                        (not currency or currency == o['currency']) and (not supplier or supplier == o['supplier'])]
                refs = [o['id'] for o in rows]
                if intent == 'amendment_history':
                    rows = [{'order': o['id'], **version} for o in rows for version in o['history']]
                else:
                    rows = [{key: o[key] for key in ('id', 'currency', 'gross', 'invoiced', 'remaining', 'order_status', 'invoicing_status', 'payment_status', 'execution_status', 'document_status')} for o in rows]
                explanation = 'Current fixture balances and versions; no payment or delivery is verified.'
            else:
                fail('UNSUPPORTED_INTENT', 'Unknown read query.', 422)
        answer = (f'عدد النتائج: {len(rows)}' if query.language == 'ar' else f'{len(rows)} matching result(s).') if source != 'UNAVAILABLE' else ('البيانات اللازمة غير متاحة.' if query.language == 'ar' else 'Required evidence is unavailable.')
        charts = []
        if intent in {'monthly_trend', 'top_suppliers', 'compare_periods'} and source == 'SYNTHETIC_LEDGER':
            field = {'monthly_trend': 'month', 'top_suppliers': 'supplier', 'compare_periods': 'period'}[intent]
            for c in sorted({row['currency'] for row in rows}):
                selected = [row for row in rows if row['currency'] == c]
                charts.append({'currency': c, 'x': [row[field] for row in selected], 'y': [row['gross'] for row in selected]})
        if intent == 'total_spend' and rows:
            answer += ' ' + '; '.join(f"{row['gross']:,.2f} {row['currency']}" for row in rows)
        return ops.encode({**available(query, rows, source, refs, explanation), 'answer_text': answer,
                           'chart_spec': charts or None})


class Preferences(BaseModel):
    model_config = ConfigDict(extra='forbid')
    disabled: set[str] = Field(max_length=10)


@router.get('/notification-preferences')
def preferences(user: CurrentUser, response: Response):
    response.headers['Cache-Control'] = 'private, no-store'
    with ops.workspace.lock:
        return {'disabled': sorted(ops.company(user).notification_preferences.get(user.id, set())),
                'mandatory': ['N9']}


@router.put('/notification-preferences')
def set_preferences(body: Preferences, user: CurrentUser):
    if body.disabled - (CODES - {'N9'}):
        fail('INVALID_PREFERENCE', 'Unknown event or mandatory security notice.', 422)
    with ops.workspace.lock:
        ops.company(user).notification_preferences[user.id] = set(body.disabled)
    return {'disabled': sorted(body.disabled), 'mandatory': ['N9']}


class CommentChange(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    document_id: UUID
    revision: str = Field(min_length=64, max_length=64)
    text: str | None = Field(default=None, min_length=1, max_length=1000)


def change_comment(comment_id, body, user, deleting):
    with ops.workspace.lock:
        entry, meta = ops.activity(user, body.document_id)
        view = ops.describe(user, entry.document, meta)
        if view['revision'] != body.revision:
            fail('CONFLICT', 'Document changed. Refresh first.')
        if meta.archived:
            fail('ARCHIVED', 'Restore the document before editing comments.')
        comment = next((c for c in meta.comments if c['id'] == str(comment_id) and not c.get('deleted_at')), None)
        if comment is None:
            fail('NOT_FOUND', 'Comment not found.', 404)
        if comment.get('author_id') != str(user.id):
            fail('PERMISSION_DENIED', 'Only the comment author can edit or delete it.', 403)
        if deleting:
            comment['deleted_at'] = now()
        else:
            if not body.text:
                fail('COMMENT_REQUIRED', 'Enter a comment.', 422)
            comment['body'] = body.text
            comment['edited_at'] = now()
        ops.record(meta, user, 'comment_deleted' if deleting else 'comment_edited', str(comment_id))
        return ops.encode(ops.describe(user, entry.document, meta))


@router.patch('/comments/{comment_id}')
def edit_comment(comment_id: UUID, body: CommentChange, user: CurrentUser):
    return change_comment(comment_id, body, user, False)


@router.delete('/comments/{comment_id}')
def delete_comment(comment_id: UUID, body: CommentChange, user: CurrentUser):
    return change_comment(comment_id, body, user, True)


@router.post('/intelligence/documents/{document_id}/notify')
def notify_risks(document_id: UUID, user: CurrentUser, service: AuthServiceDep):
    ops.admin(user)
    with ops.workspace.lock:
        view = intel.report(user, document_id)
        entry = ops.workspace._entry(user.company_id, document_id)
        users = []
        offset = 0
        while True:
            page, total = service.repository.list_users_by_company(user.company_id, offset, 100)
            users.extend(member for member in page if member.is_active)
            offset += len(page)
            if not page or offset >= total:
                break
        state = ops.company(user)
        before = len(state.notifications)

        # Stable key: evidence only, not read status or review revision.
        if any(not any(d['kind'] == 'duplicate' and d['target'] == flag['candidate_id']
                       for d in view['decisions']) for flag in view['duplicates']):
            emit(state, [entry.document.uploaded_by, *[m.id for m in users if role_of(m) == 'MANAGER']],
                 document_id, 'N7', 'Suspected duplicate needs review', view['evidence'])
        if view['risk_level'] == 'HIGH' or any(s['severity'] == 'HIGH' and not s['resolved'] for s in view['signals']):
            emit(state, [m.id for m in users if role_of(m) in {'ADMIN', 'OWNER'}],
                 document_id, 'N8', 'High-risk evidence needs review', view['evidence'])
        return {'created': len(state.notifications) - before, 'risk_level': view['risk_level']}


class CanonicalFixture(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    id: str = Field(min_length=1, max_length=80, pattern=r'^[A-Za-z0-9_-]+$')
    number: str = Field(min_length=1, max_length=80)
    kind: Literal['PO', 'INVOICE', 'CREDIT']
    supplier: str = Field(min_length=1, max_length=150)
    tax_identity: str = Field(min_length=1, max_length=80)
    source_type: Literal['MANUAL', 'EMAIL', 'ETA']
    source_id: str = Field(min_length=1, max_length=150)
    line_no: int = Field(ge=1, le=1000)
    currency: str = Field(pattern=r'^[A-Z]{3}$')
    uom: str = Field(min_length=1, max_length=20)
    quantity: Decimal
    gross: Decimal
    net: Decimal
    tax: Decimal = D(0)
    discount: Decimal = D(0)
    due_date: date | None = None
    reason: str = Field(min_length=10, max_length=500)


@router.post('/financial/canonical-fixtures')
def import_fixture(body: CanonicalFixture, user: CurrentUser):
    from app.services.financial_ledger import Line
    with ops.workspace.lock:
        ledger = ops.ledger_for(user)
        line = Line(id=body.id, number=body.number, quantity=body.quantity, gross=body.gross,
                    supplier=body.supplier, currency=body.currency, uom=body.uom, kind=body.kind,
                    net=body.net, tax=body.tax, discount=body.discount, tax_identity=body.tax_identity,
                    line_no=body.line_no, due_date=body.due_date.isoformat() if body.due_date else None)
        source = json.dumps([body.source_type, body.source_id, body.line_no], separators=(',', ':'))
        canonical = ledger.register_line(line, source, str(user.id), body.reason)
        return {'canonical_id': canonical, 'source_references': ledger.sources[canonical], 'mode': 'SYNTHETIC'}


class Verification(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    key: UUID
    kind: Literal['PAYMENT', 'DELIVERY']
    target: str = Field(min_length=1, max_length=80)
    amount: Decimal
    evidence: str = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=10, max_length=500)


@router.post('/financial/verified-fixtures')
def verification(body: Verification, user: CurrentUser):
    with ops.workspace.lock:
        return ops.ledger_for(user).verify(str(body.key), body.kind, body.target, body.amount,
                                          body.evidence, str(user.id), body.reason)


class MatchPreview(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    invoice: str = Field(min_length=1, max_length=80)
    order: str = Field(min_length=1, max_length=80)
    quantity: Decimal
    gross: Decimal
    reason: str = Field(min_length=10, max_length=500)
    target: str | None = Field(default=None, max_length=80)


class MatchDecision(MatchPreview):
    key: UUID
    revision: str = Field(min_length=64, max_length=64)
    action: Literal['CONFIRM', 'REJECT']


@router.post('/financial/match-preview')
def match_preview(body: MatchPreview, user: CurrentUser):
    with ops.workspace.lock:
        return ops.encode(ops.ledger_for(user).preview_allocation(str(user.id), body.invoice, body.order, body.quantity, body.gross, body.reason, body.target))


@router.post('/financial/match-decisions')
def match_decision(body: MatchDecision, user: CurrentUser):
    with ops.workspace.lock:
        return ops.encode(ops.ledger_for(user).review_match(str(body.key), body.action, str(user.id), body.invoice, body.order, body.quantity, body.gross, body.reason, body.revision, body.target))