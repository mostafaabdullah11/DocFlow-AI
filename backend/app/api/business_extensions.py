"""Local extension of Abd's existing business APIs. No external provider writes."""
from copy import deepcopy
from hashlib import sha256
import json
import logging
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from app.api import business_completion as business
from app.api import financial_operations as ops
from app.api import order_intelligence as intel
from app.api.auth import AuthServiceDep
from app.api.workspace import CurrentUser, private_response
from app.core.exceptions import AppException
from app.integrations.fake_ai_adapter import FakeAIAdapter
from app.schemas.workflow import SaveDocumentRequest
from app.schemas.workspace import StoredExtraction, StoredInvoice, StoredPurchaseOrder
from app.services import business_reporting as reports
from app.services.export_service import generate_export
from app.services.financial_ledger import fail
from app.services.notification_service import emit
from app.services.order_views import change_group, exception_rows, group_for, grouped_orders, order_metrics
from app.services.validation_service import get_extracted_data
from app.services.workspace_service import business_date, now

router = APIRouter(tags=['Local business extensions'], dependencies=[Depends(ops.memory_only)])
D = Decimal


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class Revision(Contract):
    revision: str = Field(min_length=64, max_length=64)
    reason: str = Field(default='', max_length=1000)


def action(document_id, body, user, service, name):
    return ops.document_action(document_id, ops.Action(action=name, revision=body.revision, reason=body.reason), user, service)


@router.get('/documents/{document_id}/approval')
def approval(document_id: UUID, user: CurrentUser):
    with ops.workspace.lock:
        entry, meta = ops.activity(user, document_id)
        return ops.encode(ops.describe(user, entry.document, meta))


@router.post('/documents/{document_id}/review')
def review(document_id: UUID, body: Revision, user: CurrentUser, service: AuthServiceDep):
    return action(document_id, body, user, service, 'review')


@router.post('/documents/{document_id}/approve')
def approve(document_id: UUID, body: Revision, user: CurrentUser, service: AuthServiceDep):
    return action(document_id, body, user, service, 'approve')


@router.post('/documents/{document_id}/reject')
def reject(document_id: UUID, body: Revision, user: CurrentUser, service: AuthServiceDep):
    return action(document_id, body, user, service, 'reject')


@router.post('/documents/{document_id}/reopen')
def reopen(document_id: UUID, body: Revision, user: CurrentUser, service: AuthServiceDep):
    return action(document_id, body, user, service, 'reopen')


@router.post('/documents/{document_id}/archive')
def archive(document_id: UUID, body: Revision, user: CurrentUser, service: AuthServiceDep):
    return action(document_id, body, user, service, 'archive')


@router.post('/documents/{document_id}/restore')
def restore(document_id: UUID, body: Revision, user: CurrentUser, service: AuthServiceDep):
    return action(document_id, body, user, service, 'restore')


@router.get('/documents/{document_id}/comments')
def comments(document_id: UUID, user: CurrentUser):
    return approval(document_id, user)['comments']


@router.post('/documents/{document_id}/comments')
def comment(document_id: UUID, body: Revision, user: CurrentUser, service: AuthServiceDep):
    return action(document_id, body, user, service, 'comment')


@router.get('/documents/{document_id}/timeline')
def timeline(document_id: UUID, user: CurrentUser):
    view = approval(document_id, user)
    return view['timeline']


@router.get('/notifications/unread-count')
@router.get('/operations/notifications/unread-count')
def unread_count(user: CurrentUser, response: Response):
    response.headers['Cache-Control'] = 'private, no-store'
    with ops.workspace.lock:
        return {'unread': sum(not n['read'] for n in ops.company(user).notifications if n['recipient'] == user.id)}


def language_of(doc):
    data = get_extracted_data(doc)
    if data is None:
        return 'UNKNOWN'
    content = ' '.join([getattr(data, 'supplier_name', '') or '', *(item.description or '' for item in data.line_items)])
    arabic = any('\u0600' <= c <= '\u06ff' and c.isalpha() for c in content)
    english = any(c.isascii() and c.isalpha() for c in content)
    return 'MIXED' if arabic and english else 'AR' if arabic else 'EN' if english else 'UNKNOWN'


def evidence(user, doc):
    if doc.document_type != 'INVOICE':
        return None
    try:
        return intel.report(user, doc.document_id)
    except AppException as exc:
        if exc.code in {'INVALID_DOCUMENT', 'INVALID_EVIDENCE', 'ANALYSIS_LIMIT', 'AI_UNAVAILABLE'}:
            return None
        raise


@router.get('/operations/extended/documents')
def document_queue(user: CurrentUser, response: Response, search: str = Query('', max_length=150),
                   status: str = 'ALL', fixture: bool = True, currency: str | None = None,
                   supplier: str | None = None, start: date | None = None, end: date | None = None,
                   amount_min: Decimal | None = Query(None, ge=0), amount_max: Decimal | None = Query(None, ge=0),
                   risk: Literal['ALL', 'LOW', 'MEDIUM', 'HIGH', 'NOT_EVALUATED'] = 'ALL',
                   language: Literal['ALL', 'AR', 'EN', 'MIXED', 'UNKNOWN'] = 'ALL',
                   flags: bool = False, uploader: UUID | None = None, mine: bool = False,
                   archive: Literal['ALL', 'ACTIVE', 'ARCHIVED'] = 'ACTIVE',
                   sort: Literal['DATE', 'AMOUNT', 'STATUS', 'RISK'] = 'DATE', page: int = Query(1, ge=1),
                   size: int = Query(10, ge=1, le=100)):
    response.headers['Cache-Control'] = 'private, no-store'
    reports.check_period(start, end)
    if amount_min is not None and amount_max is not None and amount_min > amount_max:
        fail('INVALID_RANGE', 'Minimum amount exceeds maximum.', 422)
    if sort == 'AMOUNT' and not currency:
        fail('CURRENCY_REQUIRED', 'Choose one currency before sorting amounts.', 422)
    with ops.workspace.lock:
        rows = []
        counters = dict.fromkeys(('validation_errors', 'low_confidence', 'approval_queue', 'my_uploads_in_progress', 'my_needing_review', 'my_rejected'), 0)
        for doc, meta, view in reports.documents(user, fixture, start, end):
            if not meta.archived:
                counters['validation_errors'] += view['validation_errors']
                counters['low_confidence'] += view['low_confidence']
                counters['approval_queue'] += int(view['can_approve'])
                if doc.uploaded_by == user.id:
                    counters['my_uploads_in_progress'] += int(doc.status in ('UPLOADED', 'PROCESSING'))
                    counters['my_needing_review'] += int(view['can_review'])
                    counters['my_rejected'] += int(view['status'] == 'REJECTED')
            if archive != 'ALL' and meta.archived != (archive == 'ARCHIVED'):
                continue
            if mine and not view['can_approve'] or status != 'ALL' and view['status'] != status:
                continue
            if uploader and uploader != doc.uploaded_by or currency and currency != view['currency'] or supplier and supplier.casefold() != (view['supplier'] or '').casefold():
                continue
            amount = view['amount']
            if amount_min is not None or amount_max is not None:
                if amount is None or not amount.is_finite() or amount_min is not None and amount < amount_min or amount_max is not None and amount > amount_max:
                    continue
            if search.casefold() not in f"{view['name']} {view['number']} {view['supplier']}".casefold():
                continue
            detected = language_of(doc)
            if language != 'ALL' and detected != language:
                continue
            result = evidence(user, doc)
            level = result['risk_level'] if result else 'NOT_EVALUATED'
            score = result['risk_score'] if result else None
            opened = any(d['resolution'] == 'UNRESOLVED' for d in view['duplicates']) or bool(result and any(not s['resolved'] for s in result['signals']))
            if risk != 'ALL' and level != risk or flags and not opened:
                continue
            rows.append(dict(view, date=business_date(doc), uploaded_by=doc.uploaded_by, document_type=doc.document_type,
                             language=detected, language_source='EXTRACTED_TEXT_HEURISTIC', risk_level=level, risk_score=score, has_open_flags=opened))
        key = {'DATE': lambda r: r['date'] or date.min, 'RISK': lambda r: r['risk_score'] if r['risk_score'] is not None else -1,
               'STATUS': lambda r: r['status'], 'AMOUNT': lambda r: r['amount'] if r['amount'] is not None and r['amount'].is_finite() else D(-1)}[sort]
        rows.sort(key=lambda r: (key(r), str(r['id'])), reverse=sort != 'STATUS')
        return ops.encode({'items': rows[(page - 1) * size:page * size], 'total': len(rows), 'page': page, 'size': size, 'counters': counters})


@router.get('/approvals/queue')
def approval_queue(user: CurrentUser, response: Response, page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100), fixture: bool = True):
    return document_queue(user, response, search='', mine=True, fixture=fixture, page=page, size=size,
                          amount_min=None, amount_max=None)


def processing_event(user, service, doc):
    """Trusted in-app hook: called after a fixture extraction has been saved."""
    state = ops.company(user)
    stamp = doc.updated_at.isoformat()
    failed = doc.status == 'FAILED'
    emit(state, [doc.uploaded_by], doc.document_id, 'N2' if failed else 'N1',
         'Processing failed' if failed else 'Processing finished', stamp)
    risk_event(user, service, doc)


def risk_event(user, service, doc):
    state = ops.company(user)
    result = evidence(user, doc)
    if not result:
        return
    members = []
    offset = 0
    while True:
        page, total = service.repository.list_users_by_company(user.company_id, offset, 100)
        members.extend(m for m in page if m.is_active)
        offset += len(page)
        if not page or offset >= total:
            break
    if result['duplicates']:
        emit(state, [doc.uploaded_by, *(m.id for m in members if ops.role_of(m) == 'MANAGER')], doc.document_id, 'N7', 'Suspected duplicate', result['evidence'])
    if result['risk_level'] == 'HIGH' or any(s['severity'] == 'HIGH' and not s['resolved'] for s in result['signals']):
        emit(state, [m.id for m in members if ops.role_of(m) in ('ADMIN', 'OWNER')], doc.document_id, 'N8', 'High-risk evidence requires review', result['evidence'])


@router.put('/documents/{document_id}/data')
def save(document_id: UUID, body: SaveDocumentRequest, user: CurrentUser, service: AuthServiceDep):
    with ops.workspace.lock:
        entry, meta = ops.activity(user, document_id)
        doc = entry.document
        if doc.updated_at != body.revision:
            fail('CONFLICT', 'Document changed. Reload before editing.')
        if meta.archived or doc.status in ('APPROVED', 'PROCESSING', 'DUPLICATE'):
            fail('DOCUMENT_LOCKED', 'This document cannot be edited.')
        data = body.data
        common = dict(supplier_name=data.supplier_name, currency=data.currency, total_amount=data.total_amount,
                      line_items=[i.model_dump() for i in data.items])
        if doc.document_type == 'INVOICE':
            invoice = StoredInvoice(**common, invoice_number=data.number, invoice_date=data.business_date,
                                    subtotal=data.subtotal, tax_amount=data.tax_amount, discount_amount=data.discount_amount)
            po = None
        else:
            invoice = None
            po = StoredPurchaseOrder(**common, po_number=data.number, order_date=data.business_date)
        updated = doc.model_copy(update={'extraction': StoredExtraction(document_type=doc.document_type, outcome='PARTIAL',
                                method=getattr(doc.extraction, 'method', None), invoice=invoice, purchase_order=po),
                                'status': 'PENDING_REVIEW', 'updated_at': now()})
        old_state = deepcopy(ops.company(user))
        try:
            entry.document = updated
            meta.approvals.clear()
            meta.review_hash = ''
            meta.reviewer = None
            meta.rejected = False
            meta.approval_context = ''
            ops.record(meta, user, 'edit', body.note)
            risk_event(user, service, updated)
        except Exception:
            entry.document = doc
            ops.companies[user.company_id] = old_state
            raise
        return ops.encode(updated)


class Batch(Contract):
    action: Literal['archive', 'restore', 'reprocess', 'export']
    items: list[business.BulkItem] = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=10, max_length=500)


@router.post('/operations/extended/documents/bulk')
def batch(body: Batch, user: CurrentUser, service: AuthServiceDep):
    ops.admin(user)
    if len({i.id for i in body.items}) != len(body.items):
        fail('INVALID_BULK', 'Duplicate document IDs.', 422)
    rows, exported = [], []
    with ops.workspace.lock:
        for item in body.items:
            try:
                entry, meta = ops.activity(user, item.id)
                doc = entry.document
                view = ops.describe(user, doc, meta)
                if view['revision'] != item.revision:
                    fail('CONFLICT', 'Document changed.')
                if body.action in ('archive', 'restore'):
                    action(item.id, Revision(revision=item.revision, reason=body.reason), user, service, body.action)
                elif body.action == 'export':
                    if meta.archived or doc.status != 'APPROVED' or get_extracted_data(doc) is None:
                        fail('EXPORT_BLOCKED', 'Only active approved extracted documents may be exported.')
                    exported.append(str(doc.document_id))
                else:
                    if not doc.is_fixture or meta.archived or doc.status in ('APPROVED', 'PROCESSING', 'DUPLICATE'):
                        fail('REPROCESS_BLOCKED', 'Only editable synthetic fixtures may be reprocessed here.')
                    extraction = FakeAIAdapter().extract(entry.content, doc.file_name, doc.document_type)
                    # Roll back the entire local item if the intelligence hook fails.
                    old_doc, old_state = doc, deepcopy(ops.company(user))
                    try:
                        updated = ops.workspace.attach_extraction(user.company_id, item.id, extraction)
                        meta.approvals.clear()
                        meta.review_hash = ''
                        meta.reviewer = None
                        meta.rejected = False
                        meta.approval_context = ''
                        ops.record(meta, user, 'reprocess', body.reason)
                        processing_event(user, service, updated)
                    except Exception:
                        entry.document = old_doc
                        ops.companies[user.company_id] = old_state
                        raise
                rows.append({'id': item.id, 'ok': True, 'code': 'OK'})
            except AppException as exc:
                rows.append({'id': item.id, 'ok': False, 'code': exc.code})
            except HTTPException as exc:
                if exc.status_code not in (404, 409, 422):
                    raise
                rows.append({'id': item.id, 'ok': False, 'code': {404: 'NOT_FOUND', 409: 'CONFLICT', 422: 'INVALID_DOCUMENT'}[exc.status_code]})
    return ops.encode({'results': rows, 'export_ids': exported})


class ExportSelection(Contract):
    ids: list[UUID] = Field(min_length=1, max_length=100)
    format: Literal['csv', 'xlsx'] = 'csv'


@router.post('/operations/extended/documents/export')
def selected_export(body: ExportSelection, user: CurrentUser):
    ops.admin(user)
    with ops.workspace.lock:
        docs = []
        for item in dict.fromkeys(body.ids):
            entry, meta = ops.activity(user, item)
            if meta.archived or entry.document.status != 'APPROVED' or get_extracted_data(entry.document) is None:
                fail('EXPORT_BLOCKED', 'Select active approved documents.')
            docs.append(entry.document)
        result = generate_export(docs, body.format)
    media = 'text/csv; charset=utf-8' if body.format == 'csv' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    return private_response(result, media, 'docflow-selection.' + body.format)


@router.get('/operations/extended/compare/{left}/{right}')
def compare(left: UUID, right: UUID, user: CurrentUser):
    ops.admin(user)
    with ops.workspace.lock:
        a = intel.canonical(ops.workspace._entry(user.company_id, left))
        b = intel.canonical(ops.workspace._entry(user.company_id, right))
        if a is None or b is None:
            fail('INVALID_DOCUMENT', 'Both documents need extracted fields.', 422)
        fields = ('number', 'supplier_name', 'date', 'currency', 'total_amount', 'tax_amount', 'discount_amount')
        rows = [{'field': key, 'left': a[key], 'right': b[key], 'different': a[key] != b[key]} for key in fields]
        return {'left': a, 'right': b, 'fields': rows, 'line_comparison_basis': 'ROW_INDEX_NOT_SEMANTIC_MATCH', 'source': 'EXTRACTED_NOT_POSTED'}


@router.get('/operations/extended/orders')
def orders(user: CurrentUser, q: str = Query('', max_length=150), currency: str | None = None,
           status: str = 'ALL', invoicing: str = 'ALL', source: str = 'ALL',
           page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100)):
    with ops.workspace.lock:
        rows = grouped_orders(ops.ledger_for(user))
        rows = [r for r in rows if (not currency or r['currency'] == currency) and
                (status == 'ALL' or r['order_status'] == status) and
                (invoicing == 'ALL' or r['invoicing_status'] == invoicing) and
                (source == 'ALL' or any(ref.startswith('["' + source + '",') for line in r['lines'] for ref in line['source_references'])) and
                q.casefold() in str((r['number'], r['supplier'], r['tax_identity'], [p['invoice'] for line in r['lines'] for p in line['postings']])).casefold()]
        rows.sort(key=lambda r: (r['number'], r['id']))
        return ops.encode({'items': rows[(page - 1) * size:page * size], 'total': len(rows), 'source': 'SYNTHETIC_LEDGER'})


@router.get('/operations/extended/orders/{key}')
def order(user: CurrentUser, key: str):
    with ops.workspace.lock:
        return ops.encode(group_for(ops.ledger_for(user), key))


class LineChange(Contract):
    quantity: Decimal
    gross: Decimal
    net: Decimal
    tax: Decimal
    discount: Decimal


class GroupChange(Revision):
    changes: dict[str, LineChange] = Field(default_factory=dict, max_length=100)
    cancel: bool = False


@router.post('/operations/extended/orders/{key}/change/{mode}')
def change(key: str, mode: Literal['preview', 'apply'], body: GroupChange, user: CurrentUser, service: AuthServiceDep):
    with ops.workspace.lock:
        ledger = ops.ledger_for(user)
        trial, result = change_group(ledger, key, body.revision, {k: v.model_dump() for k, v in body.changes.items()}, body.cancel, str(user.id), body.reason)
        if mode == 'apply':
            state = ops.company(user)
            recipients = administrators(user, service)
            state.ledger = trial
            code = 'PO_CANCELLED' if body.cancel else 'PO_CHANGED'
            emit(state, recipients, None, code, f"{result['after']['number']} — {code.replace('_', ' ').lower()}", key + ':' + result['after']['revision'])
            result['applied'] = True
        return ops.encode(result)


@router.get('/operations/extended/metrics')
def metrics(user: CurrentUser):
    with ops.workspace.lock:
        ledger = ops.ledger_for(user)
        return ops.encode({'source': 'SYNTHETIC_LEDGER', 'currencies': order_metrics(ledger), 'exceptions': exception_rows(ledger, now().date()),
                           'receivables': ledger.snapshot()['outstanding']})


@router.get('/operations/extended/suppliers')
def suppliers(user: CurrentUser, currency: str = Query(min_length=3, max_length=3), supplier: str | None = None):
    with ops.workspace.lock:
        ledger = ops.ledger_for(user)
        rows = reports.posted(ledger, currency, supplier)
        profiles = reports.aggregate(rows, 'supplier')
        profiles.sort(key=lambda r: (-r['gross'], r['supplier']))
        total = sum((p['gross'] for p in profiles), D(0))
        cumulative = D(0)
        for profile in profiles:
            cumulative += profile['gross']
            profile['share'] = profile['gross'] / total if total > 0 else None
            profile['cumulative_share'] = cumulative / total if total > 0 else None
            profile['monthly'] = reports.monthly([r for r in rows if r['supplier'] == profile['supplier']])
            profile['orders'] = [r['id'] for r in grouped_orders(ledger) if r['currency'] == currency and r['supplier'] == profile['supplier']]
        return ops.encode({'source': 'SYNTHETIC_LEDGER', 'profiles': profiles, 'forecast': reports.forecast_rows(rows, currency)})


def administrators(user, service):
    offset, recipients = 0, []
    while True:
        members, total = service.repository.list_users_by_company(user.company_id, offset, 100)
        recipients.extend(m.id for m in members if m.is_active and ops.role_of(m) in ('ADMIN', 'OWNER'))
        offset += len(members)
        if not members or offset >= total:
            return recipients


@router.post('/operations/extended/alerts/evaluate')
def alerts(user: CurrentUser, service: AuthServiceDep):
    ops.admin(user)
    with ops.workspace.lock:
        ledger = ops.ledger_for(user)
        state = ops.company(user)
        recipients = administrators(user, service)
        before = len(state.notifications)
        for row in exception_rows(ledger, now().date()):
            key = sha256(json.dumps(ops.encode(row), sort_keys=True).encode()).hexdigest()
            emit(state, recipients, None, 'ORDER_EXCEPTION', row['code'].replace('_', ' ') + ': ' + str(row.get('number') or row.get('invoice') or ''), key + ':' + now().date().isoformat())
        return {'created': len(state.notifications) - before}


@router.get('/operations/extended/price-changes')
def price_changes(user: CurrentUser, start: date | None = None, end: date | None = None, fixture: bool = True, supplier: str | None = None):
    ops.admin(user)
    reports.check_period(start, end)
    with ops.workspace.lock:
        rows = []
        for doc, _, view in reports.documents(user, fixture, start, end):
            if doc.document_type != 'INVOICE' or view['archived'] or supplier and supplier != view['supplier']:
                continue
            result = evidence(user, doc)
            if result:
                rows.extend(dict(signal, document_id=str(doc.document_id), supplier=view['supplier'], currency=view['currency']) for signal in result['signals'] if signal['code'] == 'A2')
        return {'source': 'EXTRACTED_DOCUMENT_HISTORY', 'rows': rows}


@router.get('/operations/extended/backfill-preview')
def backfill(user: CurrentUser):
    """Dry run only. Legacy extraction has no verified canonical issuer ID."""
    ops.admin(user)
    with ops.workspace.lock:
        rows = []
        for entry in ops.workspace._company(user.company_id):
            doc = entry.document
            if doc.status == 'APPROVED':
                rows.append({'document_id': str(doc.document_id), 'status': 'IDENTITY_REVIEW_REQUIRED', 'kind': doc.document_type, 'number': ops.document_number(doc), 'fixture': doc.is_fixture})
        return {'applied': False, 'rows': rows, 'source': 'LOCAL_LEGACY_DOCUMENTS'}


@router.post('/operations/extended/copilot')
def copilot(body: business.CopilotRequest, user: CurrentUser, response: Response):
    result = business.copilot(body, user, response)
    # Local audit adapter: never log the raw question or document contents.
    logging.getLogger('docflow.business').info('copilot.query company=%s actor=%s intent=%s', user.company_id, user.id, result['intent'])
    return result


@router.get('/documents/{document_id}/anomalies')
def anomalies(document_id: UUID, user: CurrentUser):
    ops.admin(user)
    with ops.workspace.lock:
        result = intel.report(user, document_id)
        return {key: result[key] for key in ('risk_score', 'risk_level', 'signals', 'revision', 'evidence')}


@router.get('/documents/{document_id}/po-suggestions')
def po_suggestions(document_id: UUID, user: CurrentUser):
    ops.admin(user)
    with ops.workspace.lock:
        result = intel.report(user, document_id)
        return {key: result[key] for key in ('revision', 'candidates', 'recommendation', 'decisions')}


@router.get('/exceptions')
def exceptions(user: CurrentUser):
    with ops.workspace.lock:
        return ops.encode(exception_rows(ops.ledger_for(user), now().date()))


router.add_api_route('/notifications', business.notifications, methods=['GET'])
router.add_api_route('/notifications/{notification_id}/read', ops.mark_read, methods=['POST'])
router.add_api_route('/notifications/read-all', ops.mark_all, methods=['POST'])
router.add_api_route('/purchase-orders', orders, methods=['GET'])
router.add_api_route('/purchase-orders/{key}', order, methods=['GET'])
router.add_api_route('/analytics/orders', metrics, methods=['GET'])