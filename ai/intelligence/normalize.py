"""Arabic and English normalization shared by every AI-02 feature.

Two different outputs are produced and must not be confused:

* ``normalize_text`` keeps the text readable: Unicode NFKC (Arabic
  presentation forms become base letters), ASCII digits, standard
  separators, no tatweel/diacritics. Safe for display and for parsing.
* ``matching_key`` is for comparison only (alef/ya/ta-marbuta unification,
  case folding, punctuation removal). It is never shown to a user.

Everything here is deterministic and has no dependency beyond the standard
library.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

# Arabic-Indic (U+0660..) and Eastern Arabic-Indic / Persian (U+06F0..) digits.
_DIGITS = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
_DIGITS.update({ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")})

ARABIC_DECIMAL = "٫"     # ٫
ARABIC_THOUSANDS = "٬"   # ٬
ARABIC_COMMA = "،"       # ،
TATWEEL = "ـ"
_DIACRITICS = re.compile("[ؐ-ًؚ-ٰٟۖ-ۭ]")
_ARABIC_LETTER = re.compile("[ء-يٱ-ۓﭐ-﷿ﹰ-ﻼ]")
_LATIN_LETTER = re.compile("[A-Za-z]")
_BIDI_CONTROLS = re.compile("[‎‏‪-‮⁦-⁩؜]")

# Characters some PDF producers emit for '-' (soft hyphen, Unicode dashes).
_DASHES = {ord(c): "-" for c in "­‐‑‒–—−"}


def to_ascii_digits(text: str) -> str:
    """Arabic-Indic and Eastern Arabic-Indic digits -> ASCII digits."""

    return text.translate(_DIGITS)


def normalize_text(text: str) -> str:
    """Readable normalized text (see module docstring)."""

    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = _BIDI_CONTROLS.sub("", text)
    text = text.translate(_DASHES)
    text = to_ascii_digits(text)
    text = text.replace(TATWEEL, "")
    text = _DIACRITICS.sub("", text)
    text = text.replace(ARABIC_DECIMAL, ".").replace(ARABIC_THOUSANDS, ",")
    text = text.replace(ARABIC_COMMA, ",")
    return text


def arabic_ratio(text: str) -> float:
    """Share of letters that are Arabic (0 when there are no letters)."""

    arabic = len(_ARABIC_LETTER.findall(text or ""))
    latin = len(_LATIN_LETTER.findall(text or ""))
    total = arabic + latin
    return arabic / total if total else 0.0


def has_arabic(text: str) -> bool:
    return bool(_ARABIC_LETTER.search(text or ""))


def detect_language(text: str) -> str:
    """'en', 'ar' or 'mixed' from the script ratio of the letters.

    >= 70% Arabic letters -> 'ar'; <= 10% -> 'en'; otherwise 'mixed'. A text
    without letters is 'en' (nothing suggests Arabic).
    """

    ratio = arabic_ratio(text)
    if ratio >= 0.70:
        return "ar"
    if ratio <= 0.10:
        return "en"
    return "mixed"


_ALEF = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})
_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def matching_key(text: str) -> str:
    """Aggressive comparison key (never displayed)."""

    text = normalize_text(text).casefold().translate(_ALEF)
    text = _PUNCT.sub(" ", text)
    return " ".join(text.split())


# ---------------------------------------------------------------------------
# Visual-order repair
# ---------------------------------------------------------------------------

# Arabic words that, read backwards, are a strong sign of visual (reversed)
# storage. Used to decide whether a PDF line was stored right-to-left
# visually instead of in logical order.
_COMMON_AR = {
    "الفاتوره", "التاريخ", "المورد", "الاجمالي", "رقم", "الكميه", "الوصف",
    "الضريبه", "الخصم", "امر", "شراء", "شركه", "سعر", "الوحده", "العميل",
}


def _reversed_word_hits(line: str) -> tuple[int, int]:
    words = [matching_key(w) for w in line.split()]
    forward = sum(w in _COMMON_AR for w in words)
    backward = sum(w[::-1] in _COMMON_AR for w in words)
    return forward, backward


def fix_visual_order(line: str) -> str:
    """Repair an Arabic line stored in visual (reversed) order.

    Some PDF producers store right-to-left text as it appears on screen:
    characters reversed and words in reverse order. When common Arabic words
    are recognised only after reversal, the whole line is reversed back;
    embedded numbers and Latin runs are re-reversed so they read correctly.
    Lines without that evidence are returned unchanged.
    """

    if not has_arabic(line):
        return line
    forward, backward = _reversed_word_hits(line)
    if backward <= forward:
        return line
    reversed_line = line[::-1]
    # Numbers and Latin words were reversed too; turn each run back.
    return re.sub(r"[0-9A-Za-z.,:/\-]+", lambda m: m.group(0)[::-1], reversed_line)


# ---------------------------------------------------------------------------
# Amounts, dates, currencies
# ---------------------------------------------------------------------------

_MONEY_TOKEN = re.compile(r"^\(?-?[\d][\d,.\s ]*\)?$")


def parse_amount(value: str) -> str | None:
    """Canonical two-decimal amount string, or None.

    Accepts ASCII or Arabic digits, Arabic separators, US ('1,250.50'),
    European ('1.250,50') and plain notation. A single separator followed by
    exactly three digits is a thousands separator.
    """

    if value is None:
        return None
    s = normalize_text(str(value)).strip()
    s = re.sub(r"^(?:[A-Za-z]{3}|[$€£])\s*", "", s)
    s = re.sub(r"\s*(?:[A-Za-z]{3}|[$€£])$", "", s)
    negative = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace(" ", "").replace(" ", "")
    if s.startswith("-"):
        negative, s = True, s[1:]
    if not s or not re.fullmatch(r"[\d,.]+", s) or not s[0].isdigit():
        return None
    if "," in s and "." in s:
        decimal_sep = "," if s.rfind(",") > s.rfind(".") else "."
        group_sep = "." if decimal_sep == "," else ","
        s = s.replace(group_sep, "").replace(decimal_sep, ".")
    elif "," in s or s.count(".") > 1:
        sep = "," if "," in s else "."
        parts = s.split(sep)
        s = "".join(parts) if len(parts[-1]) == 3 else "".join(parts[:-1]) + "." + parts[-1]
    elif "." in s and len(s.split(".")[-1]) == 3:
        s = s.replace(".", "")
    try:
        amount = Decimal(s)
    except InvalidOperation:
        return None
    if not amount.is_finite():
        return None
    return f"{(-amount if negative else amount):.2f}"


EN_MONTHS = {
    m: i + 1 for i, names in enumerate([
        ("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"),
        ("may",), ("june", "jun"), ("july", "jul"), ("august", "aug"),
        ("september", "sep", "sept"), ("october", "oct"), ("november", "nov"),
        ("december", "dec"),
    ]) for m in names
}

# Egyptian/Gregorian month names (with common spelling variants) and the
# Levantine names, keyed by their matching_key.
AR_MONTHS = {
    matching_key(name): number for number, names in enumerate([
        ("يناير", "كانون الثاني"), ("فبراير", "شباط"), ("مارس", "آذار"),
        ("أبريل", "ابريل", "إبريل", "نيسان"), ("مايو", "أيار"), ("يونيو", "يونية", "حزيران"),
        ("يوليو", "يولية", "تموز"), ("أغسطس", "اغسطس", "آب"), ("سبتمبر", "أيلول"),
        ("أكتوبر", "اكتوبر", "تشرين الأول"), ("نوفمبر", "تشرين الثاني"),
        ("ديسمبر", "كانون الأول"),
    ], start=1) for name in names
}

_NUMERIC_DATE = re.compile(r"(?<!\d)(\d{1,4})[-/.](\d{1,2})[-/.](\d{1,4})(?!\d)")
_WORD_DATE = re.compile(
    r"(?<!\w)(?:(\d{1,2})\s+([^\W\d_]+(?:\s[^\W\d_]+)?)\s*,?\s+(\d{4})"
    r"|([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4}))(?!\w)",
    re.UNICODE,
)


def _safe_date(y: int, m: int, d: int) -> str | None:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def _month_number(name: str) -> int | None:
    key = matching_key(name)
    if key in AR_MONTHS:
        return AR_MONTHS[key]
    return EN_MONTHS.get(key.lower())


def parse_date(value: str, day_first: bool = True) -> str | None:
    """First date found in ``value`` as YYYY-MM-DD, or None.

    Supports ISO, day-first numeric (``15/03/2026``), English month names and
    Arabic month names (``15 مارس 2026``) with ASCII or Arabic digits.
    """

    if not value:
        return None
    s = normalize_text(value)
    m = _WORD_DATE.search(s)
    if m:
        if m.group(1):
            month = _month_number(m.group(2))
            if month is None and " " in m.group(2):
                month = _month_number(m.group(2).split()[0])
            if month:
                return _safe_date(int(m.group(3)), month, int(m.group(1)))
        else:
            month = _month_number(m.group(4))
            if month:
                return _safe_date(int(m.group(6)), month, int(m.group(5)))
    m = _NUMERIC_DATE.search(s)
    if not m:
        return None
    a, b, c = m.group(1), m.group(2), m.group(3)
    if len(a) == 4:
        return _safe_date(int(a), int(b), int(c))
    if len(c) == 2:
        c = "20" + c
    if len(c) != 4:
        return None
    first, second = (int(a), int(b)) if day_first else (int(b), int(a))
    return _safe_date(int(c), second, first) or _safe_date(int(c), first, second)


CURRENCY_MARKERS = {
    "EGP": ("egp", "ج.م", "جم", "جنيه", "جنيه مصري", "le", "l.e"),
    "SAR": ("sar", "ر.س", "ريال سعودي", "ريال"),
    "AED": ("aed", "د.إ", "درهم", "درهم اماراتي"),
    "USD": ("usd", "$", "us$", "دولار", "دولار امريكي"),
    "EUR": ("eur", "€", "يورو"),
    "GBP": ("gbp", "£", "جنيه استرليني"),
    "KWD": ("kwd", "د.ك", "دينار كويتي"),
}
_CURRENCY_KEYS = sorted(
    ((matching_key(marker) or marker, code) for code, markers in CURRENCY_MARKERS.items() for marker in markers),
    key=lambda pair: -len(pair[0]),
)


def parse_currency(value: str) -> str | None:
    """ISO code of the first currency marker in ``value`` (EN codes, symbols, Arabic)."""

    if not value:
        return None
    raw = normalize_text(value)
    for symbol, code in (("$", "USD"), ("€", "EUR"), ("£", "GBP")):
        if symbol in raw:
            return code
    m = re.search(r"\b([A-Z]{3})\b", raw)
    if m and m.group(1) in CURRENCY_MARKERS:
        return m.group(1)
    key = f" {matching_key(raw.replace('.', ' DOT '))} "
    key_plain = f" {matching_key(raw)} "
    for marker, code in _CURRENCY_KEYS:
        if len(marker) <= 1:
            continue
        if f" {marker} " in key_plain or f" {marker} " in key:
            return code
    # Arabic abbreviations keep their dots: 'ج.م', 'ر.س', 'د.إ'.
    compact = raw.replace(" ", "")
    for code, markers in CURRENCY_MARKERS.items():
        for marker in markers:
            if "." in marker and not marker.isascii() and marker in compact:
                return code
    return None


def normalize_identifier(value: str) -> str:
    """Comparison form of a document number: 'INV 2026/105' == 'inv-2026-105'."""

    s = normalize_text(value or "").upper()
    return re.sub(r"[^0-9A-Zء-ي]", "", s)


def tokens(text: str) -> list[str]:
    """Word tokens of the matching key."""

    return matching_key(text).split()
