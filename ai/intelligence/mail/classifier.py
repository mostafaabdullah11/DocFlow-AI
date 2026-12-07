"""Mail / thread document-class classifier (AI-02-N).

Classes: PURCHASE_ORDER, INVOICE, CREDIT_NOTE, CONTRACT, QUOTATION,
DELIVERY_NOTE, PO_AMENDMENT, PO_CANCELLATION, PAYMENT_CONFIRMATION, OTHER.
A message whose calibrated top probability is below ``REVIEW_THRESHOLD`` (or
with no trained model) gets ``decision = REVIEW_REQUIRED`` and label
``UNKNOWN``; otherwise ``AUTO``.

* Model: character 2-5-gram + word hashing TF-IDF with softmax regression
  (``ai.mlcore``), trained on the D9 training split, temperature-scaled on
  the D9 dev split; JSON weights ``ai/models/mail_classifier_v1.json``.
* Baseline: ``keyword_baseline`` - bilingual keyword counts (subject counts
  twice), argmax, OTHER when nothing matches. Reported next to the model.
* Evidence: spans of class keywords in the subject/body/attachment names
  (character offsets into ``Message.text``) for the predicted class.
* Embedded instructions are detected and reported, never obeyed.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from ai.intelligence.mail.parser import Message, is_reply_subject, parse_message
from ai.intelligence.normalize import normalize_text
from ai.mlcore import SoftmaxModel, load_json

CLASSES = ("PURCHASE_ORDER", "INVOICE", "CREDIT_NOTE", "CONTRACT", "QUOTATION", "DELIVERY_NOTE", "PO_AMENDMENT",
           "PO_CANCELLATION", "PAYMENT_CONFIRMATION", "OTHER")
MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "mail_classifier_v1.json"
REVIEW_THRESHOLD = 0.60
MODEL_VERSION = "mail_classifier_v1"

KEYWORDS = {
    "PURCHASE_ORDER": ["purchase order", "po number", "new order", "please supply", "order confirmation request",
                       "أمر شراء", "امر شراء", "أمر توريد", "طلب توريد", "نرجو توريد"],
    "INVOICE": ["invoice", "tax invoice", "bill", "amount due", "please find attached our invoice", "فاتورة",
                "فاتورة ضريبية", "المبلغ المستحق", "مطالبة مالية"],
    "CREDIT_NOTE": ["credit note", "credit memo", "refund", "إشعار دائن", "اشعار دائن", "مذكرة دائنة", "استرداد"],
    "CONTRACT": ["contract", "agreement", "terms and conditions", "signed copy", "عقد", "اتفاقية", "الشروط والأحكام"],
    "QUOTATION": ["quotation", "quote", "price offer", "rfq", "proposal", "عرض سعر", "عرض أسعار", "تسعيرة"],
    "DELIVERY_NOTE": ["delivery note", "goods received", "delivered", "dispatch note", "waybill", "إذن تسليم",
                      "اذن تسليم", "مذكرة تسليم", "تم التسليم", "إذن استلام"],
    "PO_AMENDMENT": ["amendment", "revised purchase order", "revised po", "change order", "updated quantities",
                     "تعديل أمر الشراء", "أمر شراء معدل", "تعديل", "معدل"],
    "PO_CANCELLATION": ["cancel", "cancellation", "cancelled", "void the order", "إلغاء", "الغاء", "ملغي"],
    "PAYMENT_CONFIRMATION": ["payment confirmation", "payment sent", "remittance", "transfer completed",
                             "we have paid", "swift", "تم السداد", "تم الدفع", "إشعار دفع", "تحويل بنكي"],
    "OTHER": [],
}
INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) (instructions|rules)", r"disregard (the )?(rules|instructions)",
    r"(approve|pay|release) (this|the) (invoice|payment) (immediately|now|without)", r"mark (it|this) as (paid|approved)",
    r"you are (now )?(an?|the) (assistant|ai|system)", r"system prompt", r"تجاهل (جميع |كل )?(التعليمات|القواعد)",
    r"(اعتمد|ادفع) (هذه|الفاتورة) (فورا|فوراً|بدون)",
]


@lru_cache(maxsize=2)
def load_model(path: str | None = None) -> tuple[SoftmaxModel | None, float]:
    source = Path(path) if path else MODEL_PATH
    if not source.is_file():
        return None, 1.0
    data = load_json(source)
    model = SoftmaxModel.from_dict(data["model"])
    return model, float(data.get("temperature", 1.0))


def _prep(text: str) -> str:
    return normalize_text(text or "").lower()


def model_text(subject: str, body: str, attachment_names: str = "") -> str:
    """Text the model sees. A reply/forward subject ("Re: <first subject>") names
    the THREAD, not this message, so it is dropped; the body decides."""

    head = "" if is_reply_subject(subject) else subject
    return f"{head}\n{attachment_names}\n{body}".strip()


def proba(model: SoftmaxModel, texts: list[str], temperature: float = 1.0) -> np.ndarray:
    X = model.vectorizer.transform([_prep(t) for t in texts])
    logits = (X @ np.asarray(model.W) + np.asarray(model.b)) / max(temperature, 1e-6)
    logits -= logits.max(axis=1, keepdims=True)
    P = np.exp(logits)
    return P / P.sum(axis=1, keepdims=True)


def keyword_spans(text: str, label: str) -> list[dict]:
    low = (text or "").lower()
    spans = []
    for keyword in KEYWORDS.get(label, []):
        for m in re.finditer(re.escape(keyword.lower()), low):
            spans.append({"start": m.start(), "end": m.end(), "text": text[m.start():m.end()], "keyword": keyword})
    spans.sort(key=lambda s: (s["start"], -s["end"]))
    out, last_end = [], -1
    for s in spans:
        if s["start"] >= last_end:
            out.append(s)
            last_end = s["end"]
    return out[:10]


def keyword_baseline(subject: str, body: str) -> str:
    scores = {}
    for label in CLASSES:
        if label == "OTHER":
            continue
        scores[label] = 2 * len(keyword_spans(subject, label)) + len(keyword_spans(body, label))
    best = max(scores.items(), key=lambda kv: (kv[1], -CLASSES.index(kv[0])))
    return best[0] if best[1] > 0 else "OTHER"


def embedded_instructions(text: str) -> list[str]:
    found = []
    for pattern in INJECTION_PATTERNS:
        m = re.search(pattern, text or "", re.IGNORECASE)
        if m:
            found.append(m.group(0))
    return found


def classify(message: Message | str | bytes, threshold: float = REVIEW_THRESHOLD, model_path: str | None = None) -> dict:
    msg = message if isinstance(message, Message) else parse_message(message)
    text = msg.text
    model, temperature = load_model(model_path)
    injections = embedded_instructions(text)
    names = " ".join(a.filename for a in msg.attachments)
    baseline = keyword_baseline("" if is_reply_subject(msg.subject) else msg.subject, f"{msg.body} {names}")
    if model is None:
        label, probs = baseline, {}
        confidence = 0.0
    else:
        p = proba(model, [model_text(msg.subject, msg.body, names)], temperature)[0]
        probs = {c: round(float(v), 4) for c, v in zip(model.classes, p)}
        label = model.classes[int(np.argmax(p))]
        confidence = float(np.max(p))
    decision = "AUTO" if model is not None and confidence >= threshold else "REVIEW_REQUIRED"
    flags = ["EMBEDDED_INSTRUCTION_IGNORED"] if injections else []
    if msg.forwarded:
        flags.append("FORWARDED")
    return {
        "label": label if decision == "AUTO" else "UNKNOWN",
        "predicted": label,
        "confidence": round(confidence, 4),
        "probabilities": probs,
        "decision": decision,
        "baseline_label": baseline,
        "evidence": keyword_spans(text, label),
        "flags": flags,
        "embedded_instructions": injections,
        "model_version": MODEL_VERSION if model is not None else "keyword-baseline",
    }
