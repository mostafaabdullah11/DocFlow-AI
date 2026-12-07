"""Bilingual answer templates for the copilot (AI-02-J / AI-02-R).

``render(intent, language, result) -> {text, chart_spec?, citations_note}``

``result`` is what the backend's whitelisted query for the intent returned
(plain dicts). Numbers use Western digits in both languages and the currency
is always shown. Every data answer states the period and how it was
calculated; citations (document ids or the aggregate filter) are passed
through from ``result['citations']``.
"""
from __future__ import annotations

EXAMPLES = {
    "total_spend": {"en": "How much did we spend last quarter?", "ar": "كم أنفقنا في الربع الأخير؟"},
    "top_suppliers": {"en": "Top 5 suppliers this year", "ar": "أكبر ٥ موردين هذا العام"},
    "monthly_trend": {"en": "Show monthly spending for 2026", "ar": "اعرض الإنفاق الشهري لعام ٢٠٢٦"},
    "forecast": {"en": "What will we spend next month?", "ar": "ما المتوقع إنفاقه الشهر القادم؟"},
    "compare_periods": {"en": "Compare March and April spending", "ar": "قارن إنفاق مارس وأبريل"},
    "supplier_profile": {"en": "Tell me about Nile Supplies", "ar": "معلومات عن مورد النيل للتوريدات"},
    "price_change": {"en": "Did any prices increase this month?", "ar": "هل زادت أي أسعار هذا الشهر؟"},
    "anomalies": {"en": "Show high-risk invoices", "ar": "اعرض الفواتير عالية المخاطر"},
    "duplicates": {"en": "Any suspected duplicates?", "ar": "هل توجد فواتير مكررة؟"},
    "unmatched_invoices": {"en": "Which invoices have no PO?", "ar": "ما الفواتير بدون أمر شراء؟"},
    "documents_by_status": {"en": "How many invoices are waiting for approval?", "ar": "كم فاتورة تنتظر الاعتماد؟"},
    "find_documents": {"en": "Invoices from Delta over 5,000 in May", "ar": "فواتير دلتا أكثر من ٥٠٠٠ في مايو"},
    "my_tasks": {"en": "What is waiting for me?", "ar": "ما المهام المطلوبة مني؟"},
    "order_status": {"en": "What is the status of PO-2026-031?", "ar": "ما حالة أمر الشراء PO-2026-031؟"},
    "remaining_to_invoice": {"en": "How much is left to invoice on PO-2026-031?", "ar": "كم المتبقي للفوترة على أمر الشراء PO-2026-031؟"},
    "overdue_invoices": {"en": "Which invoices are overdue?", "ar": "ما الفواتير المتأخرة عن السداد؟"},
    "unlinked_invoices": {"en": "Which invoices are not linked to an order?", "ar": "ما الفواتير غير المرتبطة بأمر شراء؟"},
    "missing_documents": {"en": "Which documents are missing for PO-2026-031?", "ar": "ما المستندات الناقصة لأمر الشراء PO-2026-031؟"},
    "amendment_history": {"en": "Show the amendment history of PO-2026-031", "ar": "اعرض سجل تعديلات أمر الشراء PO-2026-031"},
    "payment_outstanding": {"en": "How much do we still owe suppliers?", "ar": "كم المبلغ المستحق للموردين؟"},
}

TEMPLATES = {
    "total_spend": ("Total spend {period}: {amount} {currency} across {count} documents.",
                    "إجمالي الإنفاق {period}: {amount} {currency} في {count} مستند."),
    "top_suppliers": ("Top {n} suppliers {period}: {list}.", "أكبر {n} موردين {period}: {list}."),
    "monthly_trend": ("Monthly spending {period} ({currency}): {list}.", "الإنفاق الشهري {period} ({currency}): {list}."),
    "forecast": ("Forecast for {month}: {amount} {currency} (80% range {low}-{high}). {explanation}",
                 "المتوقع لشهر {month}: {amount} {currency} (نطاق 80٪: {low}-{high}). {explanation}"),
    "compare_periods": ("{a_label}: {a} {currency}; {b_label}: {b} {currency} ({change}).",
                        "{a_label}: {a} {currency}؛ {b_label}: {b} {currency} ({change})."),
    "supplier_profile": ("{supplier}: {count} documents, total {amount} {currency}, average {average} {currency}, last on {last}.",
                         "{supplier}: {count} مستند، الإجمالي {amount} {currency}، المتوسط {average} {currency}، آخرها في {last}."),
    "price_change": ("{count} price changes {period}: {list}.", "{count} تغييرات في الأسعار {period}: {list}."),
    "anomalies": ("{count} documents with {level} risk {period}: {list}.", "{count} مستندات بمخاطر {level} {period}: {list}."),
    "duplicates": ("{count} suspected duplicates: {list}.", "{count} حالات تكرار مشتبه بها: {list}."),
    "unmatched_invoices": ("{count} invoices without a purchase order: {list}.", "{count} فواتير بدون أمر شراء: {list}."),
    "documents_by_status": ("{count} documents with status {status}.", "{count} مستندات بالحالة {status}."),
    "find_documents": ("{count} documents found: {list}.", "تم العثور على {count} مستندات: {list}."),
    "my_tasks": ("{count} items are waiting for you: {list}.", "{count} عناصر بانتظارك: {list}."),
    "order_status": ("{po}: {status}; invoiced {invoiced} of {total} {currency}. {note}",
                     "{po}: {status}؛ تمت فوترة {invoiced} من {total} {currency}. {note}"),
    "remaining_to_invoice": ("{po}: {remaining} {currency} left to invoice (of {total}).",
                             "{po}: المتبقي للفوترة {remaining} {currency} (من {total})."),
    "overdue_invoices": ("{count} overdue invoices: {list}.", "{count} فواتير متأخرة: {list}."),
    "unlinked_invoices": ("{count} invoices not linked to an order: {list}.", "{count} فواتير غير مرتبطة بأمر شراء: {list}."),
    "missing_documents": ("{po} is missing: {list}.", "المستندات الناقصة لـ {po}: {list}."),
    "amendment_history": ("{po} has {count} recorded events: {list}.", "لدى {po} {count} أحداث مسجلة: {list}."),
    "payment_outstanding": ("Outstanding: {amount} {currency} on {count} open invoices (unapplied credits {credits}).",
                            "المستحق: {amount} {currency} على {count} فواتير مفتوحة (أرصدة دائنة غير مطبقة {credits})."),
}
NOTES = {
    "en": "How this was calculated: {how}. Period: {period}. Currency: {currency}.",
    "ar": "طريقة الحساب: {how}. الفترة: {period}. العملة: {currency}.",
}
UNSUPPORTED = {
    "en": "I can answer questions about spending, suppliers, forecasts, anomalies, duplicates, purchase orders and documents. Try: {s}",
    "ar": "يمكنني الإجابة عن أسئلة الإنفاق والموردين والتوقعات والمخاطر والتكرار وأوامر الشراء والمستندات. جرّب: {s}",
}
READ_ONLY = {
    "en": "I can't do that: the copilot is read-only and cannot approve, reject, cancel, change, delete or pay "
          "anything. Please do it in DocFlow, where your permissions and the approval workflow apply. "
          "I can help you look things up, for example: {s}",
    "ar": "لا يمكنني تنفيذ ذلك: المساعد للقراءة فقط ولا يمكنه اعتماد أو رفض أو إلغاء أو تعديل أو حذف أو دفع أي شيء. "
          "يرجى تنفيذ ذلك من داخل DocFlow حيث تُطبَّق صلاحياتك ومسار الاعتماد. "
          "يمكنني مساعدتك في الاستعلام، مثلاً: {s}",
}
NO_DATA = {"en": "No matching data for this question {period}.", "ar": "لا توجد بيانات مطابقة لهذا السؤال {period}."}


def money(value) -> str:
    try:
        return f"{float(value):,.2f}"
    except (TypeError, ValueError):
        return str(value)


class _Safe(dict):
    def __missing__(self, key):
        return "-"


def _list(items, language: str, limit: int = 5) -> str:
    items = [str(i) for i in (items or [])][:limit]
    return ("، " if language == "ar" else ", ").join(items) or "-"


def render(intent: str, language: str, result: dict | None) -> dict:
    language = "ar" if language == "ar" else "en"
    result = dict(result or {})
    if intent == "UNSUPPORTED":
        suggestions = result.get("suggestions") or [EXAMPLES[i][language] for i in ("total_spend", "top_suppliers", "anomalies")]
        sep = " | "
        template = READ_ONLY if result.get("reason") == "ACTION_REQUEST" else UNSUPPORTED
        return {"text": template[language].format(s=sep.join(suggestions[:3])), "chart_spec": None,
                "citations_note": None}
    period = (result.get("period") or {}).get("label") if isinstance(result.get("period"), dict) else result.get("period")
    period = period or ("all time" if language == "en" else "كل الفترات")
    currency = result.get("currency") or "EGP"
    if result.get("count", 1) == 0 and intent not in ("forecast", "order_status", "remaining_to_invoice"):
        return {"text": NO_DATA[language].format(period=period), "chart_spec": None,
                "citations_note": _note(language, result, period, currency)}
    values = _Safe({k: v for k, v in result.items() if not isinstance(v, (list, dict))})
    values.update(period=period, currency=currency)
    for key in ("amount", "total", "remaining", "invoiced", "average", "a", "b", "low", "high", "credits"):
        if key in result:
            values[key] = money(result[key])
    if "items" in result:
        values["list"] = _list(result["items"], language)
        values.setdefault("n", len(result["items"]))
        values.setdefault("count", len(result["items"]))
    template = TEMPLATES.get(intent)
    if template is None:
        raise ValueError(f"unknown intent {intent!r}")
    text = (template[1] if language == "ar" else template[0]).format_map(values)
    chart = None
    if intent in ("monthly_trend", "forecast", "top_suppliers", "compare_periods") and result.get("series"):
        chart = {"type": "bar" if intent in ("top_suppliers", "compare_periods") else "line",
                 "x": [p[0] for p in result["series"]], "y": [p[1] for p in result["series"]], "currency": currency}
    return {"text": text, "chart_spec": chart, "citations_note": _note(language, result, period, currency),
            "citations": result.get("citations", [])}


def _note(language: str, result: dict, period: str, currency: str) -> str:
    how = result.get("how") or ("sum of approved document totals" if language == "en" else "مجموع إجماليات المستندات المعتمدة")
    return NOTES[language].format(how=how, period=period, currency=currency)
