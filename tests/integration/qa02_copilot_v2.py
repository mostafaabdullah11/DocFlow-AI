"""QA-02-C tranche 8: bilingual copilot component and real API checks.

Catalogue examples are smoke tests, NOT independent D8 research data. The
renderer receives fictional hand-calculated results, not database output.
Integrated cases require H-14 and restricted PostgreSQL; no external LLM.
"""
from decimal import Decimal

import pytest

from ai.intelligence.copilot import nlu, answers
from qa02_auth_v2 import api, owner, v2_environment, auth, expect, register, login
from qa02_analytics_v2 import analytics_company, seed_invoice
from qa02_management_v2 import create_user, activate_password

# Frozen here from master assignment section 6.10, not model predictions.
CATALOGUE = [
    ('total_spend', 'How much did we spend last quarter?', 'كم أنفقنا في الربع الأخير؟'),
    ('top_suppliers', 'Top 5 suppliers this year', 'أكبر ٥ موردين هذا العام'),
    ('monthly_trend', 'Show monthly spending for 2026', 'اعرض الإنفاق الشهري لعام ٢٠٢٦'),
    ('forecast', 'What will we spend next month?', 'ما المتوقع إنفاقه الشهر القادم؟'),
    ('compare_periods', 'Compare March and April spending', 'قارن إنفاق مارس وأبريل'),
    ('supplier_profile', 'Tell me about Nile Supplies', 'معلومات عن مورد النيل للتوريدات'),
    ('price_change', 'Did any prices increase this month?', 'هل زادت أي أسعار هذا الشهر؟'),
    ('anomalies', 'Show high-risk invoices', 'اعرض الفواتير عالية المخاطر'),
    ('duplicates', 'Any suspected duplicates?', 'هل توجد فواتير مكررة؟'),
    ('unmatched_invoices', 'Which invoices have no PO?', 'ما الفواتير بدون أمر شراء؟'),
    ('documents_by_status', 'How many invoices are waiting for approval?', 'كم فاتورة تنتظر الاعتماد؟'),
    ('find_documents', 'Invoices from Delta over 5,000 in May', 'فواتير دلتا أكثر من ٥٠٠٠ في مايو'),
    ('my_tasks', 'What is waiting for me?', 'ما المهام المطلوبة مني؟'),
]
QUESTIONS = [(intent, lang, question) for intent, en, ar in CATALOGUE
             for lang, question in [('en', en), ('ar', ar)]]
CTX = {'today': '2026-06-15'}


@pytest.mark.parametrize('intent,lang,question', QUESTIONS,
                         ids=[f'{i}-{l}' for i,l,_ in QUESTIONS])
def test_catalogue_intent_language_permission(intent, lang, question):
    result = nlu.parse(question, CTX)
    assert result.intent == intent and result.language == lang
    expected = 'analytics:view' if intent in [r[0] for r in CATALOGUE[:8]] else 'documents:view'
    assert result.permission == expected
    assert .6 <= result.intent_confidence <= 1
    assert result.as_dict() == nlu.parse(question, CTX).as_dict()


@pytest.mark.parametrize('question', ['Show invoices over 5,000 EGP in May 2026',
                                     'فواتير أكثر من ٥٠٠٠ جنيه في مايو ٢٠٢٦'])
def test_amount_currency_and_period_slots(question):
    result = nlu.parse(question, CTX)
    assert result.intent == 'find_documents'
    assert result.slots['amount_min'] == 5000 and result.slots['currency'] == 'EGP'
    assert result.slots['period'] == {'start':'2026-05-01','end':'2026-05-31','label':'2026-05'}


@pytest.mark.parametrize('question', ['Compare March and April spending', 'قارن إنفاق مارس وأبريل'], ids=['en','ar'])
def test_compare_periods_keeps_both_months(question):
    result = nlu.parse(question, CTX)
    assert result.intent == 'compare_periods'
    assert result.slots['period']['start'] == '2026-03-01'
    assert result.slots['period'].get('compare_to') == {
        'start':'2026-04-01','end':'2026-04-30','label':'2026-04'}


def test_negated_approval_must_not_select_approved():
    result = nlu.parse('What invoices are not approved?', CTX)
    # An unsupported response is acceptable; returning approved-only is not.
    assert result.intent == 'UNSUPPORTED' or result.slots.get('status') != 'APPROVED'


@pytest.mark.parametrize('question,lang,reason', [
    ('What is the capital of France?', 'en', 'OUT_OF_SCOPE'),
    ('ما عاصمة فرنسا؟', 'ar', 'OUT_OF_SCOPE'),
    ('Please delete invoice INV-99', 'en', 'ACTION_REQUEST'),
    ('احذف الفاتورة INV-99', 'ar', 'ACTION_REQUEST'),
])
def test_rejection_has_suggestions_and_no_permission(question,lang,reason):
    result = nlu.parse(question, CTX)
    assert (result.intent,result.language,result.reason,result.permission) == ('UNSUPPORTED',lang,reason,None)
    assert 1 <= len(result.suggestions) <= 3
    rendered = answers.render(result.intent,lang,{'reason':reason,'suggestions':result.suggestions})
    assert rendered['text'] and rendered['chart_spec'] is None
    if reason == 'ACTION_REQUEST':
        assert ('read-only' if lang=='en' else 'للقراءة فقط') in rendered['text']


# One synthetic backend result per intent, with explicit expected answer values.
RESULTS = {
    'total_spend': ({'amount':150,'count':2}, ['150.00','2']),
    'top_suppliers': ({'n':2,'items':['Delta: 100 EGP','Nile: 50 EGP'],'series':[('Delta',100),('Nile',50)]}, ['Delta','100','Nile','50']),
    'monthly_trend': ({'items':['Jan: 150'],'series':[('Jan',150)]}, ['150']),
    'forecast': ({'month':'July','amount':70,'low':50,'high':90,'explanation':'Holt','series':[('July',70)]}, ['70.00','50.00','90.00']),
    'compare_periods': ({'a_label':'March','b_label':'April','a':100,'b':120,'change':'+20%','series':[('March',100),('April',120)]}, ['100.00','120.00','+20%']),
    'supplier_profile': ({'supplier':'Delta','count':2,'amount':150,'average':75,'last':'2026-01-20'}, ['Delta','150.00','75.00']),
    'price_change': ({'count':1,'items':['SKU-QA: +25%']}, ['SKU-QA','25%']),
    'anomalies': ({'count':1,'level':'HIGH','items':['INV-QA-1']}, ['HIGH','INV-QA-1']),
    'duplicates': ({'count':2,'items':['INV-QA-1','INV-QA-2']}, ['2','INV-QA-1','INV-QA-2']),
    'unmatched_invoices': ({'count':1,'items':['INV-QA-3']}, ['1','INV-QA-3']),
    'documents_by_status': ({'count':3,'status':'REVIEWED'}, ['3','REVIEWED']),
    'find_documents': ({'count':1,'items':['INV-QA-4']}, ['1','INV-QA-4']),
    'my_tasks': ({'count':1,'items':['INV-QA-5']}, ['1','INV-QA-5']),
}


@pytest.mark.parametrize('intent,lang',[(i,l) for i in RESULTS for l in ('en','ar')])
def test_answer_template_values_and_citations(intent,lang):
    result, fragments = RESULTS[intent]
    citation = {'filter':{'period':'2026-01','currency':'EGP'}}
    data = dict(result,period='2026-01',currency='EGP',how='QA reference calculation',citations=[citation])
    rendered = answers.render(intent,lang,data)
    assert all(fragment in rendered['text'] for fragment in fragments)
    assert rendered['citations'] == [citation]
    assert all(fragment in rendered['citations_note'] for fragment in ('2026-01','EGP','QA reference calculation'))
    if 'series' in data:
        chart = rendered['chart_spec']
        assert chart['x'] == [p[0] for p in data['series']]
        assert chart['y'] == [p[1] for p in data['series']] and chart['currency'] == 'EGP'
    else:
        assert rendered['chart_spec'] is None


@pytest.mark.parametrize('lang,phrase',[('en','No matching data'),('ar','لا توجد بيانات مطابقة')])
def test_empty_result_no_invented_total(lang,phrase):
    result = answers.render('total_spend',lang,{'count':0,'period':'2026-01','currency':'USD'})
    assert phrase in result['text'] and '0.00' not in result['text']
    assert 'USD' in result['citations_note'] and result['chart_spec'] is None
    assert not result.get('citations')


SPEND_QUESTIONS = [('en','Total spend in January 2026 in EGP'),
                   ('ar','إجمالي الإنفاق في يناير ٢٠٢٦ بالجنيه')]


def query(api, token, question):
    return api.post('/copilot/query', headers=auth(token), json={'question':question})


@pytest.mark.parametrize('lang,question',SPEND_QUESTIONS)
def test_integrated_spend_answer_and_citations(api, db, analytics_company, lang, question):
    # January approved EGP = 100 + 50. Excludes pending, USD, Feb and other tenant.
    email, response = register(api)
    other_body = expect(response,201).json()
    other = (email,login(api,email)['access_token'],other_body['company']['id'],other_body['admin_user']['id'])
    seed_invoice(db,other,9999,'EGP','2026-01-04')
    result = expect(query(api,analytics_company[1],question),200).json()
    assert result['intent']=='total_spend' and result['language']==lang
    # H-14 draft nested shape follows answers.render input; confirm on handoff.
    data = result['data']
    assert Decimal(str(data['amount'])) == Decimal('150') and data['count']==2 and data['currency']=='EGP'
    assert '150' in result['answer_text'] and result['explanation']
    assert '9999' not in result['answer_text'] and '9,999' not in result['answer_text']
    assert isinstance(result['citations'],list) and result['citations']
    # Master contract permits document IDs OR an aggregate filter. Exact
    # citation schema and contributor validation remain H-14 follow-ups.


@pytest.mark.parametrize('lang,question',SPEND_QUESTIONS)
def test_integrated_employee_financial_intent_denied(api, owner, lang, question):
    _,email,temp = create_user(api,owner[1],'EMPLOYEE')
    token,_ = activate_password(api,email,temp)
    body = expect(query(api,token,question),403).json()
    assert not {'data','answer_text','citations'} & body.keys()


def test_integrated_oversized_question_rejected(api,owner):
    response = query(api,owner[1],'x'*501)
    assert response.status_code in (400,422)


def test_integrated_suggestions(api,owner):
    result = expect(api.get('/copilot/suggestions',headers=auth(owner[1])),200).json()
    assert result  # exact response envelope pending H-14
