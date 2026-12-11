"""Read-only reporting over the existing local ledger and document adapter.

Never mix extracted invoice amounts with posted ledger amounts. The current
ledger is synthetic; dates are posting dates, not dates of actual payments.
"""
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from typing import Literal

from app.api import financial_operations as ops
from app.api import order_intelligence as intel
from app.core.exceptions import AppException
from app.services.financial_ledger import fail
from app.services.workspace_service import business_date

D = Decimal
ReportType = Literal['spend-by-supplier', 'monthly-spend', 'approval-turnaround',
                     'extraction-quality', 'anomalies', 'po-matching']
REPORTS = ('spend-by-supplier', 'monthly-spend', 'approval-turnaround',
           'extraction-quality', 'anomalies', 'po-matching')
LEDGER_REPORTS = {'spend-by-supplier', 'monthly-spend', 'po-matching'}


def check_period(start, end):
    if start and end and start > end:
        fail('INVALID_PERIOD', 'Start date must not follow end date.', 422)


def in_period(value, start=None, end=None):
    if not start and not end:
        return True
    return value is not None and (not start or value >= start) and (not end or value <= end)


def documents(user, fixture, start=None, end=None):
    for entry in ops.workspace._company(user.company_id):
        doc = entry.document
        if doc.is_fixture != fixture or not in_period(business_date(doc), start, end):
            continue
        meta = ops.company(user).documents.get(doc.document_id, ops.DocumentActivity())
        yield doc, meta, ops.describe(user, doc, meta)


def posted(ledger, currency=None, supplier=None, start=None, end=None):
    rows = []
    for event in ledger.events.values():
        order = ledger.orders[event.order]
        day = datetime.fromisoformat(event.at).date()
        if currency and order.currency != currency:
            continue
        if supplier and order.supplier != supplier:
            continue
        if not in_period(day, start, end):
            continue
        rows.append({'reference': event.key, 'date': day.isoformat(),
                     'supplier': order.supplier, 'currency': order.currency,
                     'order': order.id, 'invoice': event.invoice,
                     'gross': event.gross, 'quantity': event.quantity, 'kind': event.kind})
    return rows


def aggregate(rows, field):
    groups = defaultdict(lambda: {'gross': D(0), 'references': []})
    for row in rows:
        key = (row['currency'], row[field])
        groups[key]['gross'] += row['gross']
        groups[key]['references'].append(row['reference'])
    return [{'currency': currency, field: value, **group}
            for (currency, value), group in sorted(groups.items())]


def monthly(rows):
    return aggregate([{**row, 'month': row['date'][:7]} for row in rows], 'month')


def forecast_rows(rows, currency):
    intel.ai_modules()  # Resolve the existing AI package; no new model.
    from ai.intelligence.forecasting import forecast, monthly_totals

    selected = [row for row in rows if row['currency'] == currency]
    series = monthly_totals([{'date': row['date'], 'total_amount': row['gross']} for row in selected])
    # Do not extrapolate a negative net-posting month with a nonnegative spend model.
    if any(value < 0 for _, value in series):
        return {'status': 'INSUFFICIENT_DATA', 'forecast': [],
                'explanation': 'Negative net-posting months require a different model.'}
    return forecast(series)


def risk_report(user, doc):
    try:
        result = intel.report(user, doc.document_id)
    except AppException as exc:
        if exc.code not in {'INVALID_DOCUMENT', 'INVALID_EVIDENCE', 'ANALYSIS_LIMIT'}:
            raise
        return {'risk_level': 'NOT_EVALUATED', 'risk_score': None, 'signals': []}
    return {key: result[key] for key in ('risk_level', 'risk_score', 'signals')}


def report(user, kind, currency=None, supplier=None, start=None, end=None, fixture=True):
    ops.admin(user)
    check_period(start, end)
    if kind in LEDGER_REPORTS:
        ledger = ops.ledger_for(user)
        events = posted(ledger, currency, supplier, start, end)
        if kind == 'spend-by-supplier':
            rows = aggregate(events, 'supplier')
        elif kind == 'monthly-spend':
            rows = monthly(events)
        else:
            rows = events
        return {'source': 'SYNTHETIC_LEDGER', 'date_basis': 'posting_date',
                'rows': rows, 'references': [r['reference'] for r in events]}
    rows = []
    for doc, meta, view in documents(user, fixture, start, end):
        if currency and currency != view['currency'] or supplier and supplier != view['supplier']:
            continue
        base = {'document_id': str(doc.document_id), 'number': view['number'],
                'currency': view['currency'], 'status': view['status']}
        if kind == 'approval-turnaround':
            reviewed = None
            for event in meta.timeline:
                if event['action'] == 'review':
                    reviewed = event['at']
                elif event['action'] in ('reject', 'reopen'):
                    reviewed = None
            approvals = [event for event in meta.timeline if event['action'] == 'approve']
            if doc.status == 'APPROVED' and reviewed and approvals and approvals[-1]['at'] >= reviewed:
                rows.append({**base, 'review_to_approval_seconds': int((approvals[-1]['at'] - reviewed).total_seconds())})
        elif kind == 'extraction-quality':
            rows.append({**base, 'validation_errors': view['validation_errors'],
                         'low_confidence': view['low_confidence'],
                         'extraction_outcome': str(getattr(getattr(doc.extraction, 'outcome', None), 'value', 'UNKNOWN'))})
        elif kind == 'anomalies' and doc.document_type == 'INVOICE':
            risk = risk_report(user, doc)
            rows.append({**base, 'risk_score': risk['risk_score'], 'risk_level': risk['risk_level'],
                         'open_signals': sum(not x['resolved'] for x in risk['signals'])})
    return {'source': 'FIXTURE_DOCUMENTS' if fixture else 'WORKSPACE_DOCUMENTS',
            'date_basis': 'document_date', 'rows': rows,
            'references': [row['document_id'] for row in rows]}