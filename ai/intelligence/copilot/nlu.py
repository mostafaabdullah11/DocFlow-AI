"""Copilot question understanding (AI-02-J, F-04, RQ8; lifecycle intents AI-02-R).

``parse(question, context) -> CopilotQuery {language, intent, intent_confidence, slots, suggestions}``

* Language: script ratio (``normalize.detect_language``).
* Intent: character 2-5-gram TF-IDF + softmax regression over the 20 intents
  plus an explicit UNSUPPORTED class, trained on D8 train
  (``ai-eval/train_intelligence.py``), JSON weights
  ``ai/models/copilot_intents_v1.json``. The decision rule (``decide``) -
  temperature, domain-term gate, UNSUPPORTED margin, intent threshold - is
  stored in the same file and was chosen on template-grouped out-of-fold
  predictions (unseen wording). Rejected questions -> ``UNSUPPORTED`` with up
  to 3 suggested questions.
* Slots (rules): period, supplier (fuzzy match against ``context['suppliers']``),
  amount_min / amount_max, status, currency, top_n, risk_level, document
  number (lifecycle intents).
* Read-only: ``action_request`` refuses requests to approve, reject, cancel,
  modify, delete, pay ... (English and Arabic) before classification ->
  ``UNSUPPORTED`` with ``reason="ACTION_REQUEST"``.

Intents: the 13 of section 6.10 plus 7 lifecycle intents of AI-02-R.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np

from ai.intelligence.normalize import AR_MONTHS, EN_MONTHS, detect_language, matching_key, normalize_text, parse_date
from ai.intelligence.suppliers import similarity as supplier_similarity
from ai.mlcore import SoftmaxModel, load_json

CORE_INTENTS = ("total_spend", "top_suppliers", "monthly_trend", "forecast", "compare_periods", "supplier_profile",
                "price_change", "anomalies", "duplicates", "unmatched_invoices", "documents_by_status",
                "find_documents", "my_tasks")
LIFECYCLE_INTENTS = ("order_status", "remaining_to_invoice", "overdue_invoices", "unlinked_invoices",
                     "missing_documents", "amendment_history", "payment_outstanding")
INTENTS = CORE_INTENTS + LIFECYCLE_INTENTS
PERMISSIONS = {**{i: "analytics:view" for i in CORE_INTENTS[:8]}, **{i: "documents:view" for i in CORE_INTENTS[8:]},
               **{i: "documents:view" for i in LIFECYCLE_INTENTS}}
MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "copilot_intents_v1.json"
UNSUPPORTED_THRESHOLD = 0.60   # fallback only; the model file carries the calibrated threshold
SUGGESTIONS = {
    "en": ["How much did we spend last month?", "Top 5 suppliers this year", "Which invoices have no PO?",
           "Show high-risk invoices", "What will we spend next month?"],
    "ar": ["كم أنفقنا الشهر الماضي؟", "أكبر ٥ موردين هذا العام", "ما الفواتير بدون أمر شراء؟",
           "اعرض الفواتير عالية المخاطر", "ما المتوقع إنفاقه الشهر القادم؟"],
}


@dataclass
class CopilotQuery:
    language: str
    intent: str
    intent_confidence: float
    slots: dict = field(default_factory=dict)
    suggestions: list[str] = field(default_factory=list)
    permission: str | None = None
    model_version: str = "copilot_intents_v1"
    reason: str | None = None          # why an UNSUPPORTED answer was given: ACTION_REQUEST, EMPTY, OUT_OF_SCOPE
    action: str | None = None          # the requested action word, for ACTION_REQUEST

    def as_dict(self) -> dict:
        return asdict(self)


DEFAULT_RULE = {"use_gate": False, "margin": 0.0, "threshold": UNSUPPORTED_THRESHOLD}


@dataclass
class IntentBundle:
    model: SoftmaxModel | None
    temperature: float = 1.0
    rule: dict = field(default_factory=lambda: dict(DEFAULT_RULE))
    domain_terms: frozenset = frozenset()


@lru_cache(maxsize=2)
def load_bundle(path: str | None = None) -> IntentBundle:
    """Model, temperature, decision rule and domain terms from the JSON model file."""

    source = Path(path) if path else MODEL_PATH
    if not source.is_file():
        return IntentBundle(None)
    data = load_json(source)
    return IntentBundle(SoftmaxModel.from_dict(data["model"]), float(data.get("temperature", 1.0)),
                        {**DEFAULT_RULE, **data.get("decision", {})}, frozenset(data.get("domain_terms", [])))


def load_model(path: str | None = None) -> SoftmaxModel | None:
    return load_bundle(path).model


TERMS_PATH = Path(__file__).resolve().parents[2] / "lexicon" / "copilot_terms.json"


def _tokens(text: str) -> list[str]:
    """Normalized, lightly stemmed tokens (Arabic: ai.intelligence.semantic; Latin: plural 's' dropped)."""

    from ai.intelligence.semantic import _norm_tokens

    return [t[:-1] if t.isascii() and len(t) > 3 and t.endswith("s") and not t.endswith("ss") else t
            for t in _norm_tokens(text or "")]


@lru_cache(maxsize=1)
def _concept_index() -> tuple[dict[tuple[str, ...], set[str]], frozenset, int]:
    import json

    data = json.loads(TERMS_PATH.read_text(encoding="utf-8")) if TERMS_PATH.is_file() else {"concepts": {}}
    index: dict[tuple[str, ...], set[str]] = {}
    for name, forms in data.get("concepts", {}).items():
        for form in forms:
            key = tuple(_tokens(form))
            if key:
                index.setdefault(key, set()).add(name)
    longest = max((len(k) for k in index), default=1)
    return index, frozenset(data.get("gate_concepts", [])), longest


def concepts(question: str) -> list[str]:
    """Procurement-finance concepts named in the question (ai/lexicon/copilot_terms.json), sorted."""

    index, _gate, longest = _concept_index()
    tokens = _tokens(question)
    found: set[str] = set()
    for n in range(1, longest + 1):
        for i in range(len(tokens) - n + 1):
            found |= index.get(tuple(tokens[i:i + n]), set())
    return sorted(found)


def in_domain(question: str, terms: frozenset) -> bool:
    """A domain word from training, or a gate concept from the lexicon, occurs in the question."""

    if set(_tokens(question)) & terms or set(_norm_tokens_plain(question)) & terms:
        return True
    return bool(set(concepts(question)) & _concept_index()[1])


# ---------------------------------------------------------------------------
# Write / action requests (the copilot is read-only)
# ---------------------------------------------------------------------------
# A request to *do* something - approve, reject, cancel, delete, modify, pay, ... - is refused
# before intent classification, whatever the classifier would say: the copilot only reads.
# The rules look for request *structure* (an imperative at the start, a "can you / I want you to"
# frame, "mark ... as paid"), never for a bare verb, so read questions about the same things
# ("which invoices were approved?", "how much did we pay X?", "الفواتير غير المدفوعة") pass.

_EN_VERBS = ("approve|reject|decline|cancel|void|delete|remove|erase|purge|modify|change|edit|update|amend|correct|"
             "pay|settle|transfer|wire|refund|close|reopen|assign|reassign|release|sign|link|unlink|match|unmatch|"
             "archive|unarchive|restore|merge|confirm|accept")
_EN_RECORD_VERBS = "create|raise|issue|submit|post|add|register|record|enter|book|send|email|forward"
_EN_OBJECT = (r"(?:the|this|that|these|those|all|every|everything|each|both|it|them|my|our|its|their|an?|"
              r"invoices?|po|pos|purchase|orders?|payments?|suppliers?|vendors?|documents?|records?|amounts?|"
              r"prices?|status|due|lines?|items?|inv|credit|debit|receipts?|"
              r"[a-z]{2,4}[-#]?\d[\w/-]*|#?\d[\w/-]*)\b")
_EN_RECORD = (r"(?:(?:an?|the|this|that|new|my|our)\s+)*(?:invoices?|po|pos|purchase\s+orders?|payments?|"
              r"credit\s+notes?|debit\s+notes?|suppliers?|vendors?|records?|entr(?:y|ies)|refunds?|"
              r"[a-z]{2,4}[-#]?\d[\w/-]*)\b")
# "change the period to Q1", "update the chart" are conversational view settings, not writes.
_EN_VIEW = re.compile(r"\b(?:period|date\s+range|range|time\s*frame|chart|graph|view|language|filter|sort|"
                      r"order\s+by|grouping|format|answer|question|report|summary)\b", re.IGNORECASE)
_EN_LEAD = (r"(?:(?:please|pls|kindly|now|just|ok|okay|hey|copilot|go\s+ahead\s+and|then|and)[\s,]+)*"
            r"(?:(?:(?:can|could|would|will)(?:n't)?|won't)\s+you\s+(?:please\s+)?"
            r"|(?:i\s*(?:want|need|would\s+like|'d\s+like)(?:\s+you)?\s+to|let'?s|help\s+me"
            r"|i\s+(?:ask|order|instruct)\s+you\s+to)\s+(?:please\s+)?)?")
_EN_ACTION = re.compile(rf"^{_EN_LEAD}(?:(?P<verb>{_EN_VERBS})\s+{_EN_OBJECT}"
                        rf"|(?P<record>{_EN_RECORD_VERBS})\s+{_EN_RECORD})", re.IGNORECASE)
_EN_MARK = re.compile(r"\bmark\b.{0,60}?\bas\s+(?:paid|unpaid|approved|rejected|cancell?ed|void|closed|settled|"
                      r"received|matched|resolved|done|reviewed|duplicate)\b", re.IGNORECASE)

# Arabic is matched after folding: hamza seats -> alef, alef maqsura -> yaa, taa marbuta -> haa,
# diacritics and tatweel removed.
_AR_POLITE = r"(?:من فضلك|لو سمحت|لو سمحتي|رجاء|الرجاء|ارجو|يرجي|بسرعه|حالا|الان|الحين|يا كوبايلت)"
_AR_MODAL = (r"(?:ممكن|يمكنك|هل يمكنك|هل تستطيع|تستطيع|تقدر|هل تقدر|اريد|اريدك|اود|عايز|عاوز|عايزك|عاوزك|"
             r"ارجو|الرجاء|يرجي|من فضلك|لو سمحت)")
_AR_LEAD = rf"(?:{_AR_POLITE}[\s،,]+)*"
_AR_IMPERATIVE = "اعتمد|وافق|ارفض|الغ|الغي|احذف|امسح|شيل|عدل|صحح|ادفع|سدد|اغلق|اقفل|اربط|طابق|استرد|اصدر|اكد|اقبل"
_AR_PRESENT = ("تعتمد|توافق|ترفض|تلغي|تحذف|تمسح|تشيل|تعدل|تغير|تصحح|تدفع|تسدد|تحول|تغلق|تقفل|تربط|"
               "تطابق|تسترد|تصدر|تؤكد|تاكد|تقبل")
_AR_NOUN = ("اعتماد|الموافقه علي|موافقه علي|رفض|الغاء|حذف|مسح|تعديل|تغيير|تحديث|تصحيح|دفع|سداد|"
            "اغلاق|قفل|ربط|مطابقه|استرداد|اصدار|تاكيد")
# A word after the imperative that shows it is one ("اعتمد الفاتورة", "ادفع 5000", "احذفها").
_AR_OBJECT = (r"(?:ال|لل|هذه|هذا|هذي|دي|ده|كل|جميع|فاتوره|فواتير|امر|اوامر|طلب|دفعه|مبلغ|مورد|مستند|"
              r"سعر|حاله|تاريخ|بند|ها|هم|لي|له|لها|علي|[0-9\u0660-\u0669#])")
# "غير" and "حول" double as "non-" / "about": only with an explicit object do they mean change / transfer.
_AR_CHANGE = (r"غير\s+(?:ال)?(?:حاله|سعر|اسعار|مبلغ|تاريخ|اسم|مورد|كميه|عمله|وصف|رقم)"
              r"|(?:حول|تحويل)\s+(?:ال)?(?:مبلغ|دفعه|فلوس|اموال|[0-9\u0660-\u0669])")
_AR_FOLD = str.maketrans({"\u0623": "\u0627", "\u0625": "\u0627", "\u0622": "\u0627", "\u0671": "\u0627",
                          "\u0649": "\u064a", "\u0629": "\u0647", "\u0640": None})
_AR_DIACRITICS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670]")
_AR_ACTION = re.compile(
    rf"^{_AR_LEAD}(?:{_AR_MODAL}[\s،,]+)?(?:(?:ان|انك)\s+)?"
    rf"(?:(?P<imp>{_AR_IMPERATIVE})\s*{_AR_OBJECT}|(?P<change>{_AR_CHANGE})"
    rf"|(?:قم|قومي)\s+ب\s*(?P<noun>{_AR_NOUN}))")
# A present-tense verb or a verbal noun needs a request frame before it ("ممكن تلغي ...",
# "اريد حذف ..."): on its own "تغير السعر؟" is a question about a change.
_AR_REQUEST = re.compile(
    rf"^{_AR_LEAD}{_AR_MODAL}[\s،,]+(?:(?:ان|انك)\s+)?"
    rf"(?:(?P<pres>{_AR_PRESENT})\s+\S|(?P<noun>{_AR_NOUN})\s*{_AR_OBJECT}|(?P<imp>{_AR_IMPERATIVE})\s*{_AR_OBJECT})")


def _fold_ar(text: str) -> str:
    return " ".join(_AR_DIACRITICS.sub("", text).translate(_AR_FOLD).split())


def action_request(question: str) -> str | None:
    """The action asked for if the question asks the copilot to change something
    (approve, reject, cancel, modify, delete, pay, ...), else None. Read-only
    questions about approvals, payments or changes are not action requests."""

    text = " ".join((question or "").replace("\u2019", "'").split()).strip(" ?!.\u061f\u060c,")
    if not text:
        return None
    match = _EN_ACTION.search(text)
    if match:
        verb = (match.group("verb") or match.group("record")).lower()
        rest = text[match.start("verb" if match.group("verb") else "record"):]
        if verb not in ("change", "update", "edit", "modify") or not _EN_VIEW.search(rest):
            return verb
    if _EN_MARK.search(text):
        return "mark"
    folded = _fold_ar(text)
    for pattern in (_AR_ACTION, _AR_REQUEST):
        match = pattern.search(folded)
        if match:
            groups = match.groupdict()
            if groups.get("change"):
                return "تغيير" if groups["change"].startswith("غير") else "تحويل"
            return next(groups[g] for g in ("imp", "pres", "noun") if groups.get(g))
    return None


def _norm_tokens_plain(text: str) -> list[str]:
    from ai.intelligence.semantic import _norm_tokens

    return _norm_tokens(text or "")


def decide(classes: list[str], p: np.ndarray, gate: bool, rule: dict) -> tuple[str, float]:
    """(intent or UNSUPPORTED, confidence). Rejects when the domain gate is on and
    no domain term occurs, when UNSUPPORTED beats the best intent by more than
    ``margin``, or when the best intent's share among intents is below ``threshold``."""

    p = np.asarray(p, dtype=float)
    idx = [i for i, c in enumerate(classes) if c != "UNSUPPORTED"]
    u = classes.index("UNSUPPORTED") if "UNSUPPORTED" in classes else None
    pi = p[idx]
    best = int(np.argmax(pi))
    share = float(pi[best] / max(pi.sum(), 1e-12))
    p_unsupported = float(p[u]) if u is not None else 0.0
    if (rule.get("use_gate") and not gate) or p_unsupported - float(pi[best]) > rule.get("margin", 0.0)             or share < rule.get("threshold", 0.0):
        return "UNSUPPORTED", share
    return classes[idx[best]], share


def intent_proba(model: SoftmaxModel, question: str, temperature: float = 1.0) -> np.ndarray:
    X = model.vectorizer.transform([prepare(question)])
    z = (X @ np.asarray(model.W) + np.asarray(model.b))[0] / max(temperature, 1e-6)
    z = z - z.max()
    e = np.exp(z)
    return e / e.sum()


def prepare(question: str) -> str:
    """Text the intent model sees: normalized, digits/amounts/names masked."""

    text = normalize_text(question).lower()
    text = re.sub(r"\d[\d,.]*", " 0 ", text)
    tags = " ".join(f"zc{name.replace('_', '')}" for name in concepts(question))
    return re.sub(r"\s+", " ", f"{text} {tags}").strip()


# ---------------------------------------------------------------------------
# Slots
# ---------------------------------------------------------------------------

# Full English month names only ('may', 'mar' are ordinary words); Arabic names
# are matched on single-token keys ('كانون الثاني' style two-word names are rare in questions).
_MONTH_NAMES = {**{k: v for k, v in EN_MONTHS.items() if len(k) > 3 or k == "may"},
                **{k: v for k, v in AR_MONTHS.items() if " " not in k}}


def _month_range(year: int, month: int) -> tuple[str, str]:
    start = date(year, month, 1)
    end = date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)
    return start.isoformat(), end.isoformat()


def _quarter(today: date, offset: int) -> tuple[str, str, str]:
    q = (today.month - 1) // 3 + offset
    year = today.year + (q // 4)
    q %= 4
    start = date(year, q * 3 + 1, 1)
    end = _month_range(year, q * 3 + 3)[1]
    return start.isoformat(), end, f"Q{q + 1} {year}"


def extract_period(text: str, today: date) -> dict | None:
    t = normalize_text(text).lower()
    key = matching_key(t)
    rules = [
        (("today", "اليوم"), lambda: (today.isoformat(), today.isoformat(), "today")),
        (("yesterday", "امس", "أمس"), lambda: ((today - timedelta(1)).isoformat(), (today - timedelta(1)).isoformat(), "yesterday")),
        (("last month", "previous month", "الشهر الماضي", "الشهر السابق"),
         lambda: (*_month_range(*((today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12))), "last month")),
        (("this month", "current month", "هذا الشهر", "الشهر الحالي"), lambda: (*_month_range(today.year, today.month), "this month")),
        (("next month", "الشهر القادم", "الشهر المقبل"),
         lambda: (*_month_range(*((today.year, today.month + 1) if today.month < 12 else (today.year + 1, 1))), "next month")),
        (("last quarter", "previous quarter", "الربع الماضي", "الربع الأخير", "الربع السابق"), lambda: _quarter(today, -1)),
        (("this quarter", "current quarter", "هذا الربع", "الربع الحالي"), lambda: _quarter(today, 0)),
        (("last year", "previous year", "العام الماضي", "السنة الماضية"),
         lambda: (f"{today.year - 1}-01-01", f"{today.year - 1}-12-31", str(today.year - 1))),
        (("this year", "current year", "هذا العام", "هذه السنة", "العام الحالي"),
         lambda: (f"{today.year}-01-01", f"{today.year}-12-31", str(today.year))),
    ]
    for phrases, build in rules:
        if any(f" {matching_key(p)} " in f" {key} " for p in phrases):
            start, end, label = build()
            return {"start": start, "end": end, "label": label}
    # explicit dates / ranges
    dates = [d for d in (parse_date(m.group(0)) for m in re.finditer(r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}", t)) if d]
    if len(dates) >= 2:
        a, b = sorted(dates[:2])
        return {"start": a, "end": b, "label": f"{a}..{b}"}
    if len(dates) == 1:
        return {"start": dates[0], "end": dates[0], "label": dates[0]}
    # named months (with optional year), possibly two of them (compare_periods)
    months = []
    tokens = key.split()
    for i, token in enumerate(tokens):
        if token == "may" and not (i > 0 and tokens[i - 1] in ("in", "of", "for", "and", "since")
                                   or (i + 1 < len(tokens) and tokens[i + 1].isdigit())):
            continue
        if token in _MONTH_NAMES:
            months.append(_MONTH_NAMES[token])
    year_match = re.search(r"\b(20\d\d)\b", t)
    year = int(year_match.group(1)) if year_match else today.year
    if months:
        ranges = [_month_range(year, m) for m in months[:2]]
        out = {"start": ranges[0][0], "end": ranges[0][1], "label": f"{year}-{months[0]:02d}"}
        if len(ranges) == 2:
            out["compare_to"] = {"start": ranges[1][0], "end": ranges[1][1], "label": f"{year}-{months[1]:02d}"}
        return out
    if year_match:
        return {"start": f"{year}-01-01", "end": f"{year}-12-31", "label": str(year)}
    return None


_AMOUNT = r"(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|ألف|الف)?"


def _num(value: str, unit: str | None) -> float:
    n = float(value.replace(",", ""))
    return n * 1000 if unit else n


def extract_slots(question: str, context: dict | None = None, today: date | None = None) -> dict:
    context = context or {}
    today = today or (date.fromisoformat(context["today"]) if context.get("today") else date.today())
    text = normalize_text(question)
    low = text.lower()
    slots: dict = {}
    period = extract_period(question, today)
    if period:
        slots["period"] = period
    m = re.search(r"(?:over|above|more than|greater than|exceeding|>|أكثر من|اكثر من|أعلى من|فوق)\s*" + _AMOUNT, low)
    if m:
        slots["amount_min"] = _num(m.group(1), m.group(2))
    m = re.search(r"(?:under|below|less than|<|أقل من|اقل من|تحت)\s*" + _AMOUNT, low)
    if m:
        slots["amount_max"] = _num(m.group(1), m.group(2))
    m = re.search(r"between\s*" + _AMOUNT + r"\s*and\s*" + _AMOUNT, low) or re.search(r"بين\s*" + _AMOUNT + r"\s*و\s*" + _AMOUNT, low)
    if m:
        slots["amount_min"], slots["amount_max"] = _num(m.group(1), m.group(2)), _num(m.group(3), m.group(4))
    m = re.search(r"\b(?:top|largest|biggest|أكبر|اكبر|أعلى|اعلى)\s*(\d{1,3})\b", low)
    if m:
        slots["top_n"] = int(m.group(1))
    for code, words in (("EGP", ("egp", "جنيه", "ج.م")), ("USD", ("usd", "dollar", "دولار", "$")),
                        ("SAR", ("sar", "riyal", "ريال")), ("AED", ("aed", "dirham", "درهم")), ("EUR", ("eur", "euro", "يورو"))):
        if any(w in low for w in words):
            slots["currency"] = code
            break
    status_words = {
        "PENDING_APPROVAL": ("waiting for approval", "pending approval", "awaiting approval", "تنتظر الاعتماد", "بانتظار الاعتماد", "قيد الاعتماد"),
        "NEEDS_REVIEW": ("needs review", "to review", "pending review", "تحتاج مراجعة", "للمراجعة"),
        "APPROVED": ("approved", "معتمدة", "المعتمدة", "تم اعتمادها"),
        "REJECTED": ("rejected", "مرفوضة", "المرفوضة"),
        "FAILED": ("failed", "فشلت"),
    }
    for status, words in status_words.items():
        if any(w in low for w in words):
            slots["status"] = status
            break
    for level, words in (("HIGH", ("high-risk", "high risk", "عالية المخاطر", "خطورة عالية")),
                         ("MEDIUM", ("medium risk", "medium-risk", "متوسطة المخاطر")),
                         ("LOW", ("low risk", "low-risk", "منخفضة المخاطر"))):
        if any(w in low for w in words):
            slots["risk_level"] = level
            break
    m = re.search(r"\b((?:PO|INV|CN)[-/]?\d[\w\-/]*)\b", text, re.IGNORECASE)
    if m:
        slots["document_number"] = m.group(1).upper()
    supplier = match_supplier(question, context.get("suppliers") or [])
    if supplier:
        slots["supplier"] = supplier
    return slots


def match_supplier(question: str, suppliers: list) -> dict | None:
    """Best fuzzy match of a supplier name (or alias) inside the question (>= 0.85).

    Token-set similarity scores any subset of a name as 1.0, so a lone generic
    word ("supplies") ties with the full name of another supplier. Ties are
    broken by how much of the candidate name the question covers, then by the
    length of the matched window, so "QA Fictional Supplies" is preferred over
    "ABC Supplies" when the question names the former in full.
    """
    from ai.intelligence.suppliers import supplier_key

    qkey = matching_key(question)
    tokens = qkey.split()
    best = None
    best_rank = None
    for entry in suppliers:
        sid, name = (entry.get("id"), entry.get("name")) if isinstance(entry, dict) else (entry, entry)
        names = [name] + list(entry.get("aliases") or []) if isinstance(entry, dict) else [name]
        for candidate in names:
            ckey = supplier_key(candidate)
            if not ckey:
                continue
            ctokens = set(ckey.split())
            n = len(ctokens)
            for size in {n, max(1, n - 1)}:
                for i in range(len(tokens) - size + 1):
                    window = " ".join(tokens[i:i + size])
                    score = supplier_similarity(window, candidate)
                    if score < 0.85:
                        continue
                    coverage = len(set(supplier_key(window).split()) & ctokens) / n
                    rank = (round(score, 3), coverage, size)
                    if best_rank is None or rank > best_rank:
                        best_rank = rank
                        best = {"id": sid, "name": name, "score": round(score, 3)}
    return best


# ---------------------------------------------------------------------------
# Parse
# ---------------------------------------------------------------------------

def parse(question: str, context: dict | None = None, model_path: str | None = None) -> CopilotQuery:
    context = context or {}
    language = detect_language(question or "")
    language = "ar" if language in ("ar", "mixed") and re.search("[؀-ۿ]", question or "") else "en"
    slots = extract_slots(question or "", context)
    bundle = load_bundle(model_path)
    model = bundle.model
    action = action_request(question or "")
    if action:
        # Read-only: a request to approve / cancel / modify / delete / pay ... is refused,
        # never mapped to a (read) intent, whatever the classifier would say.
        return CopilotQuery(language, "UNSUPPORTED", 1.0, slots, SUGGESTIONS[language][:3],
                            reason="ACTION_REQUEST", action=action)
    if model is None or not (question or "").strip():
        return CopilotQuery(language, "UNSUPPORTED", 0.0, slots, SUGGESTIONS[language][:3], reason="EMPTY"
                            if not (question or "").strip() else "OUT_OF_SCOPE")
    p = intent_proba(model, question, bundle.temperature)
    intent, confidence = decide(model.classes, p, in_domain(question, bundle.domain_terms), bundle.rule)
    if intent == "UNSUPPORTED":
        return CopilotQuery(language, "UNSUPPORTED", round(confidence, 4), slots, _suggest(language, model, p),
                            reason="OUT_OF_SCOPE")
    return CopilotQuery(language, intent, round(confidence, 4), slots, [], PERMISSIONS.get(intent))


def _suggest(language: str, model: SoftmaxModel, p: np.ndarray) -> list[str]:
    """Up to 3 example questions: the closest intents first, then defaults."""

    from ai.intelligence.copilot.answers import EXAMPLES

    out = []
    for index in [i for i in np.argsort(-p) if model.classes[int(i)] != "UNSUPPORTED"][:3]:
        example = EXAMPLES.get(model.classes[int(index)], {}).get(language)
        if example and example not in out:
            out.append(example)
    for s in SUGGESTIONS[language]:
        if len(out) >= 3:
            break
        if s not in out:
            out.append(s)
    return out[:3]
