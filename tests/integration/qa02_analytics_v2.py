"""QA-02-C tranche 7: independent arithmetic and real analytics integration.

Direct checks use synthetic data, not frozen D7. Integrated checks use a
fresh fictional tenant and restricted test DB; API JSON shape is provisional
until H-14. Seeded approved rows isolate analytics from approval/OCR behavior.
"""
from decimal import Decimal
import csv
import io
import math
from uuid import uuid4

import pytest

from ai.intelligence import forecasting as f
from qa02_auth_v2 import api, owner, v2_environment, auth, expect, register, login
from qa02_processing_v2 import tenant_db
from qa_support import DOCUMENTS, sha256


@pytest.mark.parametrize('months', [0, 1, 5])
def test_insufficient_data(months):
    result = f.forecast([100] * months)
    assert result['status'] == 'INSUFFICIENT_DATA'
    assert result['months_available'] == months
    assert result['months_required'] == 6
    assert result['forecast'] == [] and result['explanation']


def test_baseline_and_moving_average_arithmetic():
    assert f.last_value([10, 20, 30, 40]) == [40, 40, 40]
    assert f.moving_average_3([10, 20, 30, 40]) == [30, 30, 30]
    assert f.holt([10, 20, 30, 40], alpha=.4, beta=.1) == pytest.approx([50, 60, 70])


def test_rolling_backtest_reference():
    # One origin predicts 40, 50 as 30, 30; next origin predicts 50 as 40.
    smape, mae, residuals = f.backtest([10, 20, 30, 40, 50], 'last_value')
    assert mae == pytest.approx(40/3)
    assert smape == pytest.approx((20/70 + 40/80 + 20/90)*100/3)
    assert residuals == {0: [10, 10], 1: [20], 2: []}


@pytest.mark.parametrize('series', [[100]*6, [0]*6, [100,200,300,400,500,600],
                                   [500,200,450,250,600,400,700,300]])
def test_selection_and_determinism(series):
    result = f.forecast(series, start='2026-07')
    assert result == f.forecast(series, start='2026-07')
    assert result['status'] == 'OK' and result['explanation']
    assert len(result['forecast']) == 3
    assert result['backtest_smape'] <= result['baseline_smape']
    assert math.isfinite(result['backtest_mae']) and result['backtest_mae'] >= 0
    for row in result['forecast']:
        assert all(math.isfinite(row[k]) for k in ('forecast','lower_80','upper_80'))
        assert 0 <= row['lower_80'] <= row['upper_80']


def test_linear_trend_crosses_year():
    result = f.forecast([100,200,300,400,500,600], start='2026-07')
    assert result['method'] == 'holt'
    assert result['backtest_smape'] == 0
    assert [r['month'] for r in result['forecast']] == ['2027-01','2027-02','2027-03']
    assert [r['forecast'] for r in result['forecast']] == pytest.approx([700,800,900])


def test_interval_bounds_after_spend_drops_to_zero():
    # A prediction interval must be ordered, even after clipping its lower end.
    result = f.forecast([100,100,100,100,100,0], start='2026-01')
    for row in result['forecast']:
        assert 0 <= row['lower_80'] <= row['upper_80'], row


def test_monthly_totals_fill_missing_months():
    docs = [{'date':'2026-01-03','total_amount':'100.25'},
            {'date':'2026-01-20','total_amount':'49.75'},
            {'date':'2026-03-01','total_amount':'60'},
            {'date':None,'total_amount':'900'},
            {'date':'2026-02-05','total_amount':None}]
    assert f.monthly_totals(docs) == [('2026-01',150),('2026-02',0),('2026-03',60)]
    assert f.monthly_totals([]) == []


def test_month_over_month_handles_zero_base():
    rows = f.month_over_month([('2026-01',100),('2026-02',150),('2026-03',0),('2026-04',50)])
    assert rows == [{'month':'2026-02','change':50,'change_pct':.5},
                    {'month':'2026-03','change':-150,'change_pct':-1},
                    {'month':'2026-04','change':50,'change_pct':None}]


def test_supplier_pareto_and_average():
    docs = [{'supplier_name':name,'total_amount':value} for name,value in
            [('Delta',100),('Delta',50),('Nile',80),('Cairo',50),('Giza',20)]]
    result = f.supplier_shares(docs)
    assert [r['total'] for r in result['suppliers']] == [150,80,50,20]
    assert result['suppliers'][0]['share'] == .5
    assert result['suppliers'][-1]['cumulative_share'] == 1
    assert result['top3_share'] == pytest.approx(280/300, abs=.00005)
    assert result['average_invoice_value'] == 60 and result['documents'] == 5


def test_zero_spend_supplier_shares():
    result = f.supplier_shares([{'supplier_name':'Delta','total_amount':0}])
    assert result['suppliers'][0]['share'] == 0
    assert result['top3_share'] == result['average_invoice_value'] == 0


def seed_invoice(db, actor, amount, currency, business_date, status='APPROVED', archived=False):
    # Test-only fixture, NOT evidence of approval workflow correctness.
    assert status in ('APPROVED','PENDING_REVIEW')
    company, user = actor[2:4]
    content = (DOCUMENTS / 'invoice_with_items_01.pdf').read_bytes()
    with tenant_db(db, company) as conn:
        doc = conn.execute('''INSERT INTO documents
            (company_id,uploaded_by,doc_type,status,original_filename,mime_type,size_bytes,sha256,file_data,
             approved_by,approved_at,archived_by,archived_at)
            VALUES (%s,%s,'INVOICE',%s,%s,'application/pdf',%s,%s,%s,
             %s,CASE WHEN %s THEN now() END,%s,CASE WHEN %s THEN now() END) RETURNING id''',
            (company,user,status,f'qa-{uuid4().hex}.pdf',len(content),sha256(content),content,
             user if status=='APPROVED' else None,status=='APPROVED',user if archived else None,archived)).fetchone()[0]
        conn.execute('''INSERT INTO invoices (company_id,document_id,invoice_number,supplier_name,invoice_date,
            currency,subtotal,tax_amount,total_amount) VALUES (%s,%s,%s,'QA Analytics Supplier',%s,%s,%s,0,%s)''',
            (company,doc,f'QA-{uuid4().hex}',business_date,currency,amount,amount))


@pytest.fixture
def analytics_company(api, db, owner):
    # Hand-calculated expected approved spend: EGP Jan=150, Feb=70; USD Jan=30.
    for amount,currency,day,status,archived in [
        (100,'EGP','2026-01-04','APPROVED',False),(50,'EGP','2026-01-20','APPROVED',False),
        (70,'EGP','2026-02-08','APPROVED',False),(30,'USD','2026-01-05','APPROVED',False),
        (900,'EGP','2026-01-12','PENDING_REVIEW',False),(800,'EGP','2026-01-14','PENDING_REVIEW',True)]:
        seed_invoice(db, owner, amount, currency, day, status, archived)
    return owner


def test_integrated_view_currency_month_status_and_isolation(api, db, analytics_company):
    actor = analytics_company
    email, response = register(api)
    body = expect(response, 201).json()
    other = (email, login(api,email)['access_token'],body['company']['id'],body['admin_user']['id'])
    seed_invoice(db, other, 9999, 'EGP', '2026-01-04')
    with tenant_db(db, actor[2]) as conn:
        rows = conn.execute('SELECT company_id::text,currency,to_char(spend_month,\'YYYY-MM\'),approved_total,document_count '
                            'FROM v_monthly_spend ORDER BY currency,spend_month').fetchall()
    assert rows == [(actor[2],'EGP','2026-01',Decimal('150'),2),
                    (actor[2],'EGP','2026-02',Decimal('70'),1),
                    (actor[2],'USD','2026-01',Decimal('30'),1)]


def test_integrated_monthly_api_currency_filter(api, analytics_company):
    # Draft H-14 response: rows under a data array, matching view field names.
    for currency, expected in [('EGP',{'2026-01':Decimal('150'),'2026-02':Decimal('70')}),
                               ('USD',{'2026-01':Decimal('30')})]:
        body = expect(api.get('/analytics/spend/monthly',headers=auth(analytics_company[1]),
                              params={'currency':currency}),200).json()
        rows = body['data']
        assert all(r['currency']==currency for r in rows)
        actual = {r['spend_month'][:7]:Decimal(str(r['approved_total'])) for r in rows}
        assert len(actual)==len(rows) and actual==expected


def test_integrated_forecast_insufficient_currency_history(api, analytics_company):
    for currency in ('EGP','USD'):
        body = expect(api.get('/analytics/forecast',headers=auth(analytics_company[1]),
                              params={'currency':currency}),200).json()
        assert body['status']=='INSUFFICIENT_DATA' and body['forecast']==[] and body['explanation']


def test_integrated_monthly_csv_report(api, analytics_company):
    # Draft H-14 CSV header contract follows v_monthly_spend.
    response = expect(api.get('/reports/monthly-spend',headers=auth(analytics_company[1]),
                              params={'from':'2026-01-01','to':'2026-01-31','format':'csv'}),200)
    assert 'text/csv' in response.headers['content-type']
    rows = list(csv.DictReader(io.StringIO(response.content.decode('utf-8-sig'))))
    actual = {(r['currency'],r['spend_month'][:7]):(Decimal(r['approved_total']),int(r['document_count'])) for r in rows}
    assert len(actual)==len(rows)
    assert actual=={('EGP','2026-01'):(Decimal('150'),2),('USD','2026-01'):(Decimal('30'),1)}
