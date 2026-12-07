"""Document renderer library for the AI-02 datasets (AI-02-A).

``render_document(spec, fmt) -> (bytes, ground_truth)``

* English, Arabic and bilingual invoices / purchase orders from a written
  specification (``make_spec`` draws one deterministically from a seed).
* Arabic is laid out right-to-left by MuPDF's HTML engine. Two render profiles
  (``DOCFLOW_RENDER_PROFILE``, recorded in the ground truth):

  - ``v2`` (default): the committed OFL font ``ai-eval/fonts/NotoNaskhArabic-Regular.ttf``
    (see ``ai-eval/fonts/README.md``), and Arabic is converted to presentation
    forms (``shape_arabic``) before drawing, so the PDF text layer maps every
    glyph back to a code point. Same bytes on every machine; no system font.
  - ``legacy``: the profile the frozen D1/D2 sets and the ranker training pool
    were rendered with (Arial from the Windows font folder, shaping left to
    MuPDF). Used only to rebuild those frozen artefacts byte-for-byte.

  ``DOCFLOW_AR_FONT`` (a .ttf path) overrides the font in either profile.
* Ground truth includes the normalized bounding box of every header value and
  of every line-item row, read back from where the value was actually drawn
  (never estimated), so evidence localization (RQ3) can be measured.
* ``fmt``: ``pdf`` (text layer), ``scan_pdf`` (image-only PDF), ``png``, ``jpg``.
  Raster formats are degraded deterministically (seeded noise, small tilt,
  JPEG compression, blur).

Nothing here imports the extraction pipeline: ground truth can never be
derived from predictions.
"""
from __future__ import annotations

import hashlib
import html
import io
import os
import random
import re
import sys
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageFilter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

PAGE_W, PAGE_H = 595.0, 842.0
RASTER_DPI = 200
AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"

# ---------------------------------------------------------------------------
# Vocabulary (fictional companies only)
# ---------------------------------------------------------------------------

SUPPLIERS_EN = [
    "Nile Valley Trading Co.", "Delta Office Supplies LLC", "Cairo Steel Works", "Alexandria Paper Mills",
    "Sinai Tech Solutions", "Pyramid Industrial Supply", "Red Sea Logistics Ltd", "Giza Furniture Factory",
    "Luxor Electrical Co.", "Aswan Building Materials", "Horizon IT Services", "Blue Lotus Printing",
    "Oasis Catering Supplies", "Falcon Safety Equipment", "Golden Wheat Foods", "Crescent Cables Ltd",
]
SUPPLIERS_AR = [
    "شركة النيل للتوريدات", "مؤسسة الدلتا للأدوات المكتبية", "مصنع القاهرة للحديد", "شركة الإسكندرية للورق",
    "سيناء للحلول التقنية", "الهرم للتوريدات الصناعية", "البحر الأحمر للخدمات اللوجستية", "مصنع الجيزة للأثاث",
    "الأقصر للأدوات الكهربائية", "أسوان لمواد البناء", "الأفق لخدمات تكنولوجيا المعلومات", "اللوتس الأزرق للطباعة",
    "الواحة لتوريدات التموين", "الصقر لمعدات السلامة", "القمح الذهبي للأغذية", "الهلال للكابلات",
]
CUSTOMERS_EN = ["Acme Retail Group", "Sunrise Hospital", "Metro Construction", "Unity School", "Bright Pharma"]
CUSTOMERS_AR = ["مجموعة أكمي للتجزئة", "مستشفى الشروق", "مترو للمقاولات", "مدرسة الوحدة", "برايت للأدوية"]

# (English description, Arabic description, typical unit price range)
ITEMS = [
    ("Steel gate supply and installation", "توريد وتركيب بوابة حديدية", (2500, 9000)),
    ("Office chair", "كرسي مكتب", (400, 2200)),
    ("Wooden desk", "مكتب خشبي", (1200, 5000)),
    ("Laptop computer", "حاسب محمول", (9000, 35000)),
    ("Laser printer", "طابعة ليزر", (3000, 12000)),
    ("A4 paper box", "صندوق ورق A4", (150, 400)),
    ("Network cable 305m", "كابل شبكة 305 متر", (900, 2500)),
    ("Cement bag 50kg", "شيكارة أسمنت 50 كجم", (90, 160)),
    ("Air conditioner maintenance", "صيانة مكيف هواء", (300, 1500)),
    ("Safety helmet", "خوذة سلامة", (80, 350)),
    ("LED lamp", "لمبة ليد", (35, 180)),
    ("Water pump", "مضخة مياه", (1500, 7000)),
    ("Ink cartridge", "خرطوشة حبر", (250, 900)),
    ("Steel door", "باب حديد", (2000, 8000)),
    ("Cleaning service (monthly)", "خدمة نظافة شهرية", (2000, 6000)),
    ("Electrical wire roll", "لفة سلك كهرباء", (600, 1800)),
]

EN_LABELS = {
    "number_INVOICE": ["Invoice No", "Invoice #", "Invoice Number", "Inv. No"],
    "number_PO": ["PO Number", "PO No", "Purchase Order No", "Order Number"],
    "date": ["Date", "Invoice Date", "Issue Date"],
    "date_PO": ["Date", "PO Date", "Order Date"],
    "supplier": ["Supplier", "Vendor", "From"],
    "customer": ["Bill To", "Customer", "Ship To"],
    "po_reference": ["PO Reference", "Your PO", "PO Ref"],
    "currency": ["Currency"],
    "subtotal": ["Subtotal", "Sub Total", "Net Amount"],
    "discount": ["Discount", "Less Discount"],
    "tax": ["VAT 14%", "Tax", "VAT"],
    "total": ["Total", "Grand Total", "Total Due", "Amount Due"],
    "due": ["Due Date", "Payment Due"],
    "cols": {"description": ["Description", "Item"], "quantity": ["Qty", "Quantity"],
             "unit_price": ["Unit Price", "Price", "Rate"], "line_total": ["Amount", "Line Total", "Total"]},
    "title_INVOICE": ["INVOICE", "TAX INVOICE"], "title_PO": ["PURCHASE ORDER"],
}
AR_LABELS = {
    "number_INVOICE": ["رقم الفاتورة", "فاتورة رقم"],
    "number_PO": ["رقم أمر الشراء", "أمر شراء رقم"],
    "date": ["التاريخ", "تاريخ الفاتورة", "تاريخ الإصدار"],
    "date_PO": ["التاريخ", "تاريخ أمر الشراء"],
    "supplier": ["المورد", "اسم المورد", "البائع"],
    "customer": ["العميل", "إلى", "السادة"],
    "po_reference": ["رقم أمر الشراء", "مرجع أمر الشراء"],
    "currency": ["العملة"],
    "subtotal": ["الإجمالي الفرعي", "المجموع الفرعي"],
    "discount": ["الخصم"],
    "tax": ["ضريبة القيمة المضافة", "الضريبة"],
    "total": ["الإجمالي", "الإجمالي المستحق", "المبلغ الإجمالي"],
    "due": ["تاريخ الاستحقاق"],
    "cols": {"description": ["الوصف", "البيان", "الصنف"], "quantity": ["الكمية"],
             "unit_price": ["سعر الوحدة", "السعر"], "line_total": ["الإجمالي", "القيمة"]},
    "title_INVOICE": ["فاتورة ضريبية", "فاتورة"], "title_PO": ["أمر شراء"],
}
AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
EN_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
             "October", "November", "December"]
CURRENCY_PRINT = {"EGP": ("EGP", "ج.م"), "USD": ("USD", "دولار"), "SAR": ("SAR", "ر.س"), "AED": ("AED", "د.إ")}
TAX_RATES = {"EGP": Decimal("0.14"), "USD": Decimal("0"), "SAR": Decimal("0.15"), "AED": Decimal("0.05")}

# Layout templates. Each is a set of independent layout choices; templates
# 0-4 are training templates, 5-6 development, 7-9 test (split by template).
TEMPLATES = [
    {"header": "inline", "supplier": "top", "cols": ("description", "quantity", "unit_price", "line_total"), "grid": True},
    {"header": "stacked", "supplier": "labeled", "cols": ("quantity", "description", "unit_price", "line_total"), "grid": False},
    {"header": "grid", "supplier": "top", "cols": ("description", "unit_price", "quantity", "line_total"), "grid": True},
    {"header": "inline", "supplier": "labeled", "cols": ("description", "quantity", "unit_price", "line_total"), "grid": False},
    {"header": "stacked", "supplier": "top", "cols": ("description", "quantity", "unit_price", "line_total"), "grid": True},
    {"header": "grid", "supplier": "labeled", "cols": ("quantity", "description", "unit_price", "line_total"), "grid": True},
    {"header": "inline", "supplier": "top", "cols": ("description", "unit_price", "quantity", "line_total"), "grid": False},
    {"header": "stacked", "supplier": "labeled", "cols": ("description", "quantity", "unit_price", "line_total"), "grid": True},
    {"header": "grid", "supplier": "top", "cols": ("quantity", "description", "unit_price", "line_total"), "grid": False},
    {"header": "inline", "supplier": "labeled", "cols": ("description", "unit_price", "quantity", "line_total"), "grid": True},
]
SPLIT_OF_TEMPLATE = {**{t: "train" for t in range(5)}, 5: "dev", 6: "dev", 7: "test", 8: "test", 9: "test"}


def money(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# ---------------------------------------------------------------------------
# Specification
# ---------------------------------------------------------------------------

def make_spec(seed: int, language: str, template: int, document_type: str | None = None,
              stem: str | None = None) -> dict:
    """A complete, arithmetically valid document specification (deterministic)."""

    rng = random.Random(seed)
    document_type = document_type or rng.choice(["INVOICE", "INVOICE", "PO"])
    currency = rng.choice(["EGP", "EGP", "EGP", "USD", "SAR", "AED"])
    supplier_index = rng.randrange(len(SUPPLIERS_EN))
    arabic_names = language == "ar" or (language == "bi" and rng.random() < 0.5)
    supplier = SUPPLIERS_AR[supplier_index] if arabic_names else SUPPLIERS_EN[supplier_index]
    customer = rng.choice(CUSTOMERS_AR if arabic_names else CUSTOMERS_EN)
    year = 2026
    month = rng.randint(1, 12)
    day = rng.randint(1, 28)
    rows = []
    for line_no, index in enumerate(rng.sample(range(len(ITEMS)), rng.randint(2, 5)), start=1):
        en, ar, (lo, hi) = ITEMS[index]
        qty = Decimal(rng.choice([1, 1, 2, 3, 4, 5, 6, 10, 12, 20]))
        price = Decimal(rng.randint(lo * 100, hi * 100)) / 100
        description = ar if (language == "ar" or (language == "bi" and arabic_names)) else en
        rows.append({"line_no": line_no, "description": description, "quantity": str(qty),
                     "unit_price": money(price), "line_total": money(qty * price), "concept": index})
    subtotal = sum(Decimal(r["line_total"]) for r in rows)
    discount = (subtotal * Decimal(rng.choice([5, 10])) / 100).quantize(Decimal("0.01")) if rng.random() < 0.25 else None
    taxable = subtotal - (discount or 0)
    tax = (taxable * TAX_RATES[currency]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total = taxable + tax
    prefix = "INV" if document_type == "INVOICE" else "PO"
    number_style = rng.choice(["dash", "slash", "plain"])
    serial = rng.randint(10, 9999)
    number = {"dash": f"{prefix}-{year}-{serial:04d}", "slash": f"{year}/{serial}",
              "plain": f"{prefix}{serial:05d}"}[number_style]
    po_reference = f"PO-{year}-{rng.randint(10, 999):03d}" if document_type == "INVOICE" and rng.random() < 0.6 else None
    return {
        "stem": stem or f"{language}_{document_type.lower()}_t{template}_{seed}",
        "seed": seed, "language": language, "template": template,
        "split": SPLIT_OF_TEMPLATE[template % 10],
        "document_type": document_type,
        "header": {
            "number": number, "supplier_name": supplier, "date": f"{year}-{month:02d}-{day:02d}",
            "currency": currency, "subtotal": money(subtotal), "tax_amount": money(tax),
            "discount_amount": money(discount) if discount is not None else None, "total_amount": money(total),
        },
        "po_reference": po_reference,
        "customer": customer,
        "due_date": f"{year}-{(month % 12) + 1:02d}-{day:02d}",
        "items": rows,
        "money_style": rng.choice(["us", "us", "eu"]) if language == "en" else rng.choice(["us", "ar"]),
        "date_style": rng.choice(["iso", "dmy", "long"]),
        "digits": "arabic" if language == "ar" and rng.random() < 0.4 else "latin",
        "label_choice": rng.randint(0, 10),
    }


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def _digits(text: str, spec: dict) -> str:
    if spec["digits"] != "arabic":
        return text
    return "".join(AR_DIGITS[int(c)] if c.isdigit() else c for c in text)


def fmt_money(value: str, spec: dict) -> str:
    q = Decimal(value)
    whole, frac = f"{q:,.2f}".split(".")
    if spec["money_style"] == "eu":
        return whole.replace(",", ".") + "," + frac
    if spec["money_style"] == "ar":
        return _digits(whole.replace(",", "٬") + "٫" + frac, {**spec, "digits": "arabic"})
    return _digits(f"{whole}.{frac}", spec)


def fmt_date(iso: str, spec: dict, arabic: bool) -> str:
    y, m, d = iso.split("-")
    style = spec["date_style"]
    if style == "iso":
        return _digits(iso, spec)
    if style == "dmy":
        return _digits(f"{d}/{m}/{y}", spec)
    if arabic:
        return _digits(f"{int(d)} {AR_MONTHS[int(m) - 1]} {y}", spec)
    return f"{int(d)} {EN_MONTHS[int(m) - 1]} {y}"


def fmt_qty(value: str, spec: dict) -> str:
    return _digits(value, spec)


def _pick(options: list[str], spec: dict, salt: int = 0) -> str:
    return options[(spec["label_choice"] + salt) % len(options)]


def _label(key: str, spec: dict, salt: int = 0) -> str:
    language = spec["language"]
    if language == "en":
        return _pick(EN_LABELS[key], spec, salt)
    if language == "ar":
        return _pick(AR_LABELS[key], spec, salt)
    return f"{_pick(EN_LABELS[key], spec, salt)} / {_pick(AR_LABELS[key], spec, salt)}"


def _col_label(column: str, spec: dict) -> str:
    language = spec["language"]
    en = _pick(EN_LABELS["cols"][column], spec)
    ar = _pick(AR_LABELS["cols"][column], spec)
    return en if language == "en" else ar if language == "ar" else f"{en}<br/>{ar}"


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------

FONT_DIR = Path(__file__).resolve().parent / "fonts"
COMMITTED_FONT = FONT_DIR / "NotoNaskhArabic-Regular.ttf"
LEGACY_FONTS = (r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/msttcorefonts/Arial.ttf")


def render_profile() -> str:
    profile = os.getenv("DOCFLOW_RENDER_PROFILE", "v2").strip().lower()
    if profile not in ("v2", "legacy"):
        raise ValueError(f"DOCFLOW_RENDER_PROFILE must be 'v2' or 'legacy', not {profile!r}")
    return profile


def _arabic_font() -> tuple[str, pymupdf.Archive | None, str]:
    path = os.getenv("DOCFLOW_AR_FONT")
    if path:
        candidates = [path]
    elif render_profile() == "legacy":
        candidates = list(LEGACY_FONTS)
    else:
        candidates = [str(COMMITTED_FONT)]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            folder, name = os.path.split(candidate)
            css = f"@font-face {{font-family: docar; src: url({name});}}"
            return css, pymupdf.Archive(folder), Path(candidate).stem
    if render_profile() == "v2" and not path:
        raise FileNotFoundError(f"committed font missing: {COMMITTED_FONT}")
    return "", None, "MuPDF built-in Noto Naskh Arabic"


# ---------------------------------------------------------------------------
# Arabic shaping (v2 profile)
# ---------------------------------------------------------------------------
# Contextual forms come from the Unicode presentation-form blocks themselves
# (their decomposition names the base letter and the form), so the table is
# complete for every letter Unicode gives presentation forms to.

def _form_table() -> tuple[dict, dict]:
    import unicodedata

    forms: dict[tuple[str, str], str] = {}
    lam_alef: dict[tuple[str, str], str] = {}
    for cp in list(range(0xFB50, 0xFDFF)) + list(range(0xFE70, 0xFEFF)):
        parts = unicodedata.decomposition(chr(cp)).split()
        if len(parts) < 2 or not parts[0].startswith("<"):
            continue
        form, bases = parts[0].strip("<>"), [chr(int(x, 16)) for x in parts[1:]]
        if form not in ("isolated", "final", "initial", "medial"):
            continue
        if len(bases) == 1:
            forms.setdefault((bases[0], form), chr(cp))
        elif len(bases) == 2 and bases[0] == "ل" and bases[1] in "آأإا":
            lam_alef[(bases[1], form)] = chr(cp)
    return forms, lam_alef


_FORMS, _LAM_ALEF = _form_table()
_TATWEEL = "ـ"


def _transparent(ch: str) -> bool:
    import unicodedata

    return unicodedata.category(ch) == "Mn"


def _joins(ch: str) -> bool:
    return (ch, "isolated") in _FORMS or ch == _TATWEEL


def _dual(ch: str) -> bool:
    return (ch, "initial") in _FORMS or ch == _TATWEEL


def shape_arabic(text: str) -> str:
    """Logical-order Arabic -> presentation forms (isolated / initial / medial /
    final, plus the mandatory lam-alef ligatures). Non-Arabic text is unchanged.
    The result is still in logical order; bidi stays with the layout engine."""

    chars = list(text)
    n = len(chars)

    def neighbour(i: int, step: int) -> str | None:
        j = i + step
        while 0 <= j < n and _transparent(chars[j]):
            j += step
        return chars[j] if 0 <= j < n else None

    out: list[str] = []
    i = 0
    while i < n:
        ch = chars[i]
        if not _joins(ch) or ch == _TATWEEL:
            out.append(ch)
            i += 1
            continue
        prev = neighbour(i, -1)
        joins_prev = prev is not None and _dual(prev)
        nxt_index = i + 1
        while nxt_index < n and _transparent(chars[nxt_index]):
            nxt_index += 1
        nxt = chars[nxt_index] if nxt_index < n else None
        if ch == "ل" and nxt is not None and (nxt, "isolated") in _LAM_ALEF:
            out.append(_LAM_ALEF[(nxt, "final" if joins_prev else "isolated")])
            out.extend(chars[i + 1:nxt_index])        # keep marks between lam and alef
            i = nxt_index + 1
            continue
        joins_next = _dual(ch) and nxt is not None and _joins(nxt)
        form = ("medial" if joins_prev and joins_next else "final" if joins_prev
                else "initial" if joins_next else "isolated")
        out.append(_FORMS.get((ch, form)) or _FORMS.get((ch, "isolated")) or ch)
        i += 1
    return "".join(out)


@dataclass
class Canvas:
    page: pymupdf.Page
    rtl: bool
    font_css: str
    archive: pymupdf.Archive | None
    boxes: dict

    def text(self, rect, content: str, size: float = 10, bold: bool = False, align: str | None = None,
             key: str | None = None, raw_html: bool = False) -> None:
        align = align or ("right" if self.rtl else "left")
        family = "docar, sans-serif" if self.font_css else "sans-serif"
        css = (f"{self.font_css} * {{font-family: {family}; font-size: {size}px; "
               f"font-weight: {'bold' if bold else 'normal'}; text-align: {align}; margin: 0;}}")
        arabic_letters = sum("ء" <= ch <= "ي" for ch in content)
        latin_letters = sum(ch.isascii() and ch.isalpha() for ch in content)
        # Paragraph direction follows the text, as a word processor would set it.
        direction = "rtl" if (arabic_letters and arabic_letters >= latin_letters) or (self.rtl and raw_html) else "ltr"
        if render_profile() == "v2":
            content = shape_arabic(content)      # tags and entities are ASCII: unchanged
        body = content if raw_html else html.escape(content)
        x0, y0, x1, y1 = rect
        r = pymupdf.Rect(x0, y0, x1, max(y1, y0 + 60))   # room to grow; never scaled up
        def visible():
            return {tuple(w[:5]) for w in self.page.get_text("words", clip=r)}

        before = visible() if key is not None else set()
        self.page.insert_htmlbox(r, f'<div dir="{direction}">{body}</div>', css=css, archive=self.archive,
                                 scale_low=1)
        if key is not None:
            words = [w for w in visible() if w not in before]
            if words:
                x0 = min(w[0] for w in words); y0 = min(w[1] for w in words)
                x1 = max(w[2] for w in words); y1 = max(w[3] for w in words)
                self.boxes[key] = {"page": 1, "bbox": [round(x0 / PAGE_W, 5), round(y0 / PAGE_H, 5),
                                                       round(x1 / PAGE_W, 5), round(y1 / PAGE_H, 5)]}


def _x(rtl: bool, x0: float, x1: float) -> tuple[float, float]:
    """Mirror a horizontal span for right-to-left pages."""

    return (PAGE_W - x1, PAGE_W - x0) if rtl else (x0, x1)


def _r(rtl: bool, x0: float, x1: float, y0: float, y1: float) -> tuple[float, float, float, float]:
    """Rect (x0, y0, x1, y1) with the horizontal span mirrored on RTL pages."""

    a, b = _x(rtl, x0, x1)
    return (a, y0, b, y1)


def _draw(spec: dict) -> tuple[pymupdf.Document, dict, str]:
    language = spec["language"]
    rtl = language == "ar"
    font_css, archive, font_name = _arabic_font()
    template = TEMPLATES[spec["template"] % len(TEMPLATES)]
    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    boxes: dict = {}
    c = Canvas(page, rtl, font_css, archive, boxes)
    h = spec["header"]
    dt = spec["document_type"]
    cur_en, cur_ar = CURRENCY_PRINT[h["currency"]]
    currency_print = cur_ar if language == "ar" and spec["label_choice"] % 2 else cur_en
    y = 50.0

    # Supplier block / title
    if template["supplier"] == "top":
        c.text(_r(rtl, 50, 330, y, y + 30), h["supplier_name"], size=16, bold=True, key="supplier_name")
        c.text(_r(rtl, 50, 330, y + 26, y + 40), "12 Industrial Zone, Cairo" if not rtl else "١٢ المنطقة الصناعية، القاهرة", size=8)
        c.text(_r(rtl, 360, 545, y, y + 26), _label(f"title_{dt}", spec), size=15, bold=True,
               align="left" if rtl else "right")
        y += 60
    else:
        c.text(_r(rtl, 50, 545, y, y + 26), _label(f"title_{dt}", spec), size=16, bold=True)
        y += 34

    pairs = []
    if template["supplier"] == "labeled":
        pairs.append(("supplier", h["supplier_name"], "supplier_name"))
    # Identifiers keep Latin digits (as on real Arabic invoices): with
    # Arabic-Indic digits the bidi algorithm reorders 'INV-2026-0012' visually.
    pairs.append((f"number_{dt}", h["number"], "number"))
    pairs.append(("date_PO" if dt == "PO" else "date", fmt_date(h["date"], spec, arabic=language != "en"), "date"))
    if spec.get("po_reference"):
        pairs.append(("po_reference", spec["po_reference"], "po_reference"))
    if spec["label_choice"] % 3 == 0:
        pairs.append(("currency", currency_print, "currency"))
    distractors = [("customer", spec["customer"], None)]
    if dt == "INVOICE":
        distractors.append(("due", fmt_date(spec["due_date"], spec, arabic=language != "en"), None))
    pairs = pairs[:1] + distractors[:1] + pairs[1:] + distractors[1:]

    style = template["header"]
    if style == "inline":
        for i, (label, value, key) in enumerate(pairs):
            c.text(_r(rtl, 50, 200, y, y + 16), f"{_label(label, spec, i)}:", size=10, bold=True)
            c.text(_r(rtl, 205, 470, y, y + 16), value, size=10, key=key)
            y += 18
    elif style == "stacked":
        for i, (label, value, key) in enumerate(pairs):
            c.text(_r(rtl, 50, 400, y, y + 14), _label(label, spec, i), size=8, bold=True)
            c.text(_r(rtl, 50, 400, y + 13, y + 29), value, size=10, key=key)
            y += 32
    else:  # grid: two columns of label/value pairs
        half = (len(pairs) + 1) // 2
        for i, (label, value, key) in enumerate(pairs):
            col = 0 if i < half else 1
            row = i if i < half else i - half
            x0 = 50 + col * 250
            yy = y + row * 18
            c.text(_r(rtl, x0, x0 + 95, yy, yy + 16), f"{_label(label, spec, i)}:", size=9, bold=True)
            c.text(_r(rtl, x0 + 98, x0 + 245, yy, yy + 16), value, size=10, key=key)
        y += half * 18
    y += 16

    # Line-item table
    widths = {"description": 235, "quantity": 55, "unit_price": 100, "line_total": 105}
    columns = template["cols"]
    xs, x = {}, 50.0
    for column in columns:
        xs[column] = (x, x + widths[column])
        x += widths[column]
    head_h = 30 if language == "bi" else 18
    for column in columns:
        x0, x1 = _x(rtl, *xs[column])
        align = None if column == "description" else ("center" if rtl else "right")
        c.text((x0 + 2, y, x1 - 2, y + head_h), _col_label(column, spec), size=9, bold=True, align=align,
               raw_html=True)
    if template["grid"]:
        page.draw_line((50, y + head_h), (PAGE_W - 50, y + head_h), width=0.8)
    y += head_h + 4
    rows_gt = []
    for row in spec["items"]:
        cells = {"description": row["description"], "quantity": fmt_qty(row["quantity"], spec),
                 "unit_price": fmt_money(row["unit_price"], spec), "line_total": fmt_money(row["line_total"], spec)}
        for column in columns:
            x0, x1 = _x(rtl, *xs[column])
            align = None if column == "description" else ("center" if rtl else "right")
            c.text((x0 + 2, y, x1 - 2, y + 16), cells[column], size=9, align=align, key=f"_row{row['line_no']}_{column}")
        row_boxes = [boxes.pop(f"_row{row['line_no']}_{col}") for col in columns if f"_row{row['line_no']}_{col}" in boxes]
        if row_boxes:
            b = [min(r["bbox"][0] for r in row_boxes), min(r["bbox"][1] for r in row_boxes),
                 max(r["bbox"][2] for r in row_boxes), max(r["bbox"][3] for r in row_boxes)]
            rows_gt.append({"line_no": row["line_no"], "page": 1, "bbox": b})
        if template["grid"]:
            page.draw_line((50, y + 17), (PAGE_W - 50, y + 17), width=0.3)
        y += 19
    y += 14

    # Summary block
    summary = [("subtotal", h["subtotal"], "subtotal")]
    if h["discount_amount"] is not None:
        summary.append(("discount", h["discount_amount"], "discount_amount"))
    summary.append(("tax", h["tax_amount"], "tax_amount"))
    summary.append(("total", h["total_amount"], "total_amount"))
    for i, (label, value, key) in enumerate(summary):
        text = fmt_money(value, spec)
        if key == "total_amount" and spec["label_choice"] % 3 != 0:
            text = f"{text} {currency_print}"
            key_currency = True
        else:
            key_currency = False
        c.text(_r(rtl, 300, 430, y, y + 16), f"{_label(label, spec, i)}:", size=10, bold=key == "total_amount",
               align="left" if rtl else "right")
        c.text(_r(rtl, 435, 545, y, y + 16), fmt_money(value, spec), size=10, bold=key == "total_amount",
               align="left" if rtl else "right", key=key)
        if key_currency:
            c.text(_r(rtl, 545, 580, y, y + 16), currency_print, size=8, key="currency")
        y += 18
    y += 20
    note = ("Payment within 30 days. Thank you for your business." if language == "en" else
            "يتم السداد خلال ٣٠ يوما. شكرا لتعاملكم معنا.")
    c.text(_r(rtl, 50, 545, y, y + 30), note, size=8)

    truth = {
        "document_type": dt,
        "header": dict(h),
        "items": [{k: r[k] for k in ("line_no", "description", "quantity", "unit_price", "line_total")}
                  for r in spec["items"]],
        "extra": {"po_reference": spec.get("po_reference"), "customer": spec["customer"]},
        "language": "mixed" if language == "bi" else language,
        "boxes": {k: v for k, v in boxes.items() if not k.startswith("_")},
        "rows": rows_gt,
        "meta": {"template": spec["template"], "split": spec["split"], "seed": spec["seed"],
                 "font": font_name,
                 "money_style": spec["money_style"], "date_style": spec["date_style"], "digits": spec["digits"],
                 "synthetic": True},
    }
    if render_profile() != "legacy":            # legacy ground truth stays byte-identical to the frozen sets
        truth["meta"]["render_profile"] = render_profile()
    return doc, truth, font_name


# ---------------------------------------------------------------------------
# Rasterizing and degradation
# ---------------------------------------------------------------------------

def degrade(image: Image.Image, seed: int, angle: float = 0.0, sigma: float = 0.0, blur: float = 0.0,
            scale: float = 1.0) -> Image.Image:
    if angle:
        image = image.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=(255, 255, 255))
    if scale != 1.0:
        image = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
    if blur:
        image = image.filter(ImageFilter.GaussianBlur(blur))
    if sigma:
        pixels = np.asarray(image, dtype=np.float32)
        noise = np.random.default_rng(seed).normal(0.0, sigma, pixels.shape[:2])
        image = Image.fromarray(np.clip(pixels + noise[:, :, None], 0, 255).astype(np.uint8), "RGB")
    return image


def _raster(doc: pymupdf.Document, seed: int, profile: str) -> Image.Image:
    pix = doc[0].get_pixmap(dpi=RASTER_DPI, colorspace=pymupdf.csRGB, alpha=False)
    image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    rng = random.Random(seed)
    if profile == "clean":
        return image
    return degrade(image, seed, angle=rng.uniform(-1.2, 1.2), sigma=rng.uniform(4, 10),
                   blur=rng.choice([0, 0.4, 0.6]))


# The trailer /ID: two PDF strings, hex <...> or literal (...) with escapes.
_PDF_STRING = rb"(?:<[0-9A-Fa-f\s]*>|\((?:\\.|[^\\)])*\))"
_ID = re.compile(rb"/ID\s*\[\s*" + _PDF_STRING + rb"\s*" + _PDF_STRING + rb"\s*\]", re.DOTALL)


def stable_pdf_id(data: bytes) -> bytes:
    """Replace MuPDF's random trailer /ID with one derived from the content, so
    the same spec gives the same bytes on every run and machine. The trailer
    comes after the cross-reference table, so no object offset moves."""

    match = _ID.search(data)
    if match is None:
        return data
    digest = hashlib.sha256(data[:match.start()] + data[match.end():]).hexdigest().upper().encode()
    return data[:match.start()] + b"/ID[<" + digest[:32] + b"><" + digest[32:] + b">]" + data[match.end():]


def without_pdf_id(data: bytes) -> bytes:
    """PDF bytes with the trailer /ID blanked, for comparing renders."""

    return _ID.sub(b"/ID[]", data)


def render_document(spec: dict, fmt: str = "pdf", profile: str = "degraded") -> tuple[bytes, dict]:
    """Render one document. Returns (file bytes, ground truth)."""

    doc, truth, _ = _draw(spec)
    truth["meta"]["format"] = fmt
    truth["meta"]["profile"] = profile if fmt != "pdf" else "clean"
    if fmt == "pdf":
        doc.subset_fonts()
        data = doc.tobytes(garbage=3, deflate=True)
        if render_profile() == "v2":
            data = stable_pdf_id(data)
    else:
        image = _raster(doc, spec["seed"], profile)
        buffer = io.BytesIO()
        if fmt == "png":
            image.save(buffer, format="PNG")
        elif fmt == "jpg":
            image.save(buffer, format="JPEG", quality=random.Random(spec["seed"]).choice([55, 70, 85]))
        elif fmt == "scan_pdf":
            jpeg = io.BytesIO()
            image.save(jpeg, format="JPEG", quality=80)
            scan = pymupdf.open()
            page = scan.new_page(width=PAGE_W, height=PAGE_H)
            page.insert_image(page.rect, stream=jpeg.getvalue())
            buffer.write(scan.tobytes(garbage=3, deflate=True))
        else:
            raise ValueError(f"unknown format {fmt!r}")
        data = buffer.getvalue()
        if fmt == "scan_pdf" and render_profile() == "v2":
            data = stable_pdf_id(data)
    doc.close()
    return data, truth


SUFFIX = {"pdf": ".pdf", "scan_pdf": ".pdf", "png": ".png", "jpg": ".jpg"}
