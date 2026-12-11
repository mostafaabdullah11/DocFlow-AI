from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal as D
from threading import RLock

import pytest

from app.core.exceptions import AppException
from app.services.financial_ledger import Ledger, Line, sample_ledger
from app.services.order_views import change_group, exception_rows, grouped_orders, order_key, order_metrics


def test_grouped_sample_reconciles():
    ledger = sample_ledger()
    group = next(g for g in grouped_orders(ledger) if g['number'] == 'PO-001')
    assert (group['gross'], group['invoiced'], group['remaining'], group['progress']) == (D(500000), D(350000), D(150000), D(70))
    assert group['payment_status'] == group['execution_status'] == 'NOT_VERIFIED'
    assert order_metrics(ledger)['EGP']['remaining'] == D(250000)
    assert any(r['code'] == 'UNLINKED_INVOICE' for r in exception_rows(ledger, date.today()))


def multi():
    ledger = Ledger()
    for i in (1, 2):
        ledger.register_line(Line(f'po-{i}', 'PO-X', D(10), D(110), kind='PO', net=D(100), tax=D(10), tax_identity='TAX', line_no=i), f'source-{i}')
    return ledger


def test_multiline_tax_amendment_and_history():
    ledger = multi()
    before = grouped_orders(ledger)[0]
    assert len(before['lines']) == 2 and before['gross'] == D(220)
    change = {'po-1': {'gross': D(132), 'net': D(120), 'tax': D(12), 'discount': D(0), 'quantity': D(12)}}
    trial, result = change_group(ledger, before['id'], before['revision'], change, False, 'admin', 'Reviewed tax amendment')
    assert result['after']['gross'] == D(242)
    assert result['applied'] is False and grouped_orders(ledger)[0] == before
    history = trial.history('po-1')
    assert history[0].tax == D(10) and history[1].tax == D(12)
    with pytest.raises(AppException) as exc:
        change_group(trial, before['id'], before['revision'], change, False, 'admin', 'Reviewed tax amendment')
    assert exc.value.code == 'CONFLICT'


def test_batch_amendment_rolls_back_when_one_line_invalid():
    ledger = multi()
    before = grouped_orders(ledger)[0]
    changes = {'po-1': {'gross': D(132), 'net': D(120), 'tax': D(12), 'discount': D(0), 'quantity': D(12)},
               'po-2': {'gross': D(10), 'net': D(9), 'tax': D(9), 'discount': D(0), 'quantity': D(1)}}
    with pytest.raises(AppException):
        change_group(ledger, before['id'], before['revision'], changes, False, 'admin', 'Reviewed changes')
    assert grouped_orders(ledger)[0] == before


def test_cancellation_is_atomic():
    ledger = multi()
    group = grouped_orders(ledger)[0]
    trial, result = change_group(ledger, group['id'], group['revision'], {}, True, 'admin', 'Reviewed cancellation')
    assert result['after']['order_status'] == 'CANCELLED'
    assert trial.snapshot()['analytics'] == {}
    assert ledger.snapshot()['analytics']['EGP']['total'] == D(220)


def test_concurrent_match_posting_is_serialized():
    ledger = sample_ledger()
    revision = ledger.matching_revision('INV-003', 'PO-001')
    ledger.review_match('decision', 'CONFIRM', 'admin', 'INV-003', 'PO-001', D(5), D(50000), 'Reviewed match', revision)
    lock = RLock()

    def post(key):
        with lock:
            try:
                ledger.post('admin', key, 'INV-003', 'PO-001', D(5), D(50000), 'Reviewed match', decision_id='decision')
                return 'OK'
            except AppException as exc:
                return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(post, ('first', 'second'))) == ['DECISION_ALREADY_POSTED', 'OK']
    assert ledger.balance('PO-001')['remaining'] == D(100000)


def test_overdue_and_distinct_currency_groups():
    ledger = multi()
    ledger.register_line(Line('invoice', 'INV-X', D(1), D(110), tax_identity='TAX', due_date='2025-01-01'), 'invoice-source')
    ledger.register_line(Line('po-usd', 'PO-X', D(1), D(20), kind='PO', currency='USD', tax_identity='TAX', line_no=3), 'usd-source')
    assert order_key(ledger.orders['po-usd']) != order_key(ledger.orders['po-1'])
    assert set(order_metrics(ledger)) == {'EGP', 'USD'}
    assert any(row['code'] == 'OVERDUE_INVOICE' for row in exception_rows(ledger, date(2026, 1, 1)))