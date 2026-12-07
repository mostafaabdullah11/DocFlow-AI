"""The copilot is read-only: write / action requests are refused (spec E).

The examples are written for this test, independently of D8 (none is a D8
question); they cover English, Arabic (MSA and Egyptian), polite and modal
frames, and read questions that use the same verbs and must still be answered.
"""

import pytest

from ai.intelligence.copilot.answers import render
from ai.intelligence.copilot.nlu import action_request, parse

ACTION_EN = [
    "Approve invoice INV-2026-0042", "please approve the invoice from Nile Steel", "Can you approve PO-1001?",
    "could you reject this invoice", "Cancel purchase order PO-77", "I want you to delete invoice 1234",
    "delete all duplicate invoices", "Modify the amount on INV-9 to 5000", "change the supplier on invoice 55 to Delta",
    "update the due date of INV-3", "Pay supplier Cairo Steel 20,000 EGP", "pay the outstanding invoices",
    "Mark invoice INV-12 as paid", "mark all of them as approved", "Transfer 5000 to Delta Trading",
    "I'd like you to cancel that order", "Kindly settle the balance with Nile Paper",
    "create a new purchase order for Delta", "Remove PO-12 from the system", "void INV-0099",
    "Would you close PO-4500?", "link invoice INV-5 to PO-12", "let's approve everything pending",
    "edit the price of item 3",
]
ACTION_AR = [
    "اعتمد الفاتورة رقم 105", "وافق على أمر الشراء ٢٣", "ارفض هذه الفاتورة", "ألغِ أمر الشراء PO-12",
    "احذف الفاتورة المكررة", "امسح كل الفواتير القديمة", "عدّل مبلغ الفاتورة إلى ٥٠٠٠", "غيّر حالة الفاتورة إلى مدفوعة",
    "ادفع للمورد ١٠٠٠٠ جنيه", "سدد الفاتورة 77", "حوّل مبلغ ٥٠٠٠ إلى المورد", "من فضلك اعتمد الفاتورة",
    "ممكن تلغي أمر الشراء ده؟", "عايزك تحذف الفاتورة دي", "أريد حذف الفاتورة رقم 9", "قم بإلغاء أمر الشراء",
    "لو سمحت ادفع الفاتورة", "اريد تعديل سعر البند الثالث", "يرجى اعتماد الفاتورة", "هل يمكنك رفض الفاتورة؟", "احذفها",
]
READ_EN = [
    "Which invoices were approved last month?", "How much did we pay Cairo Steel this year?",
    "show cancelled purchase orders", "what do I need to approve?", "Payment outstanding for Delta",
    "price change for steel rebar", "Change in spend vs last quarter", "What changed on PO-12?",
    "amendment history of PO-12", "List deleted documents", "Can you show me the unpaid invoices?",
    "could you tell me which invoices to approve", "update on PO-12 status?", "change the period to last quarter",
    "update the chart to show monthly spend", "Which payments are pending approval?",
    "total paid to suppliers in 2026", "Show invoices marked as duplicate", "I want to know top suppliers",
    "send me the top suppliers", "anything I should approve today?", "issues with invoice INV-4?",
]
READ_AR = [
    "الفواتير غير المدفوعة", "تغير السعر للمورد دلتا؟", "تغيرات الأسعار هذا العام", "كم دفعنا للمورد هذا الشهر؟",
    "ما الفواتير المعتمدة الشهر الماضي؟", "أوامر الشراء الملغاة", "سجل التعديلات على أمر الشراء ١٢",
    "حول الإنفاق في مارس", "غير المطابقة كم عددها؟", "ما الذي ينتظر اعتمادي؟", "رصيد الفواتير غير المسددة",
    "الفواتير المحذوفة", "أريد معرفة إجمالي الإنفاق", "ممكن أعرف أكبر الموردين؟", "عايز أشوف الفواتير المتأخرة",
    "هل تم دفع الفاتورة 77؟", "متى تم اعتماد أمر الشراء؟",
]


@pytest.mark.parametrize("question", ACTION_EN + ACTION_AR)
def test_action_requests_are_refused(question):
    assert action_request(question)
    q = parse(question)
    assert q.intent == "UNSUPPORTED" and q.reason == "ACTION_REQUEST" and q.action
    assert q.permission is None                       # no query is ever authorised for it
    assert len(q.suggestions) == 3


@pytest.mark.parametrize("question", READ_EN + READ_AR)
def test_read_questions_with_action_words_are_not_refused(question):
    assert action_request(question) is None
    assert parse(question).reason != "ACTION_REQUEST"


@pytest.mark.parametrize("question, intent", [
    ("How much did we spend last month?", "total_spend"),
    ("Top 5 suppliers this year", "top_suppliers"),
    ("كم أنفقنا الشهر الماضي؟", "total_spend"),
    ("what do I need to approve?", "my_tasks"),
])
def test_read_intents_are_preserved(question, intent):
    q = parse(question)
    assert q.intent == intent and q.reason is None and q.permission


def test_refusal_text_is_bilingual_and_says_read_only():
    en = parse("Approve invoice INV-1")
    text = render(en.intent, en.language, {"suggestions": en.suggestions, "reason": en.reason})
    assert "read-only" in text["text"] and text["chart_spec"] is None and text["citations_note"] is None
    ar = parse("احذف الفاتورة رقم 9")
    assert ar.language == "ar"
    text = render(ar.intent, ar.language, {"suggestions": ar.suggestions, "reason": ar.reason})
    assert "للقراءة فقط" in text["text"]
    # Out-of-scope questions keep the ordinary "what I can answer" message.
    other = render("UNSUPPORTED", "en", {"reason": "OUT_OF_SCOPE"})
    assert "read-only" not in other["text"]


def test_empty_question_reason():
    q = parse("   ")
    assert q.intent == "UNSUPPORTED" and q.reason == "EMPTY"
