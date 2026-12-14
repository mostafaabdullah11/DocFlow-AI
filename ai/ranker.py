"""Layout-aware candidate ranker for header fields (AI-02-B).

For every field it generates candidate values from the page layout
(``ai.layout``), describes each candidate with a small, readable feature
vector and scores it with a per-field logistic regression
(``ai.mlcore.LogisticModel``, weights in ``ai/models/ranker_v1.json``).

Fields: number, date, supplier_name, currency, subtotal, tax_amount,
discount_amount, total_amount, po_reference.

Features (identical names for every field; each field learns its own
weights):

* label evidence, English and Arabic, from ``ai/lexicon``: a label of this
  field before the value on the same line (in reading order, so a right-to-
  left line has its value LEFT of the label), a label in the line above,
  the gap to that label, and a competing label (another field's, or a
  customer / due-date distractor) that is closer;
* position (page, vertical and horizontal centre), font size relative to the
  page's median word height;
* pattern quality for the field kind (identifier prefix, two-decimal amount,
  ISO currency code, legal suffix of a company name, ...);
* OCR word confidence (1.0 for a PDF text layer);
* arithmetic consistency of amounts (is the sum / difference / a tax-rate
  multiple of other amounts on the page; equals the sum of the line totals);
* agreement with the value the rules extractor chose.

The ranker never invents a value: every candidate is text that is printed on
the page, and its evidence is the words it was read from. Without a model
file, or without word boxes, it returns nothing and the rules result stands.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache
from itertools import combinations
from pathlib import Path

import numpy as np

from ai import lexicon
from ai.intelligence.normalize import (
    CURRENCY_MARKERS,
    arabic_ratio,
    matching_key,
    normalize_identifier,
    parse_amount,
    parse_currency,
    parse_date,
)
from ai.layout import Evidence, Line, PageLayout, Word, display_text, union
from ai.mlcore import LogisticModel, load_json

MODEL_PATH = Path(__file__).resolve().parent / "models" / "ranker_v1.json"
RANKER_VERSION = "ranker_v1"

FIELDS = (
    "number", "date", "supplier_name", "currency", "subtotal", "tax_amount",
    "discount_amount", "total_amount", "po_reference",
)
MONEY = ("subtotal", "tax_amount", "discount_amount", "total_amount")
KIND = {
    "number": "id", "po_reference": "id", "date": "date", "currency": "currency",
    "supplier_name": "text", **{name: "money" for name in MONEY},
}

FEATURES = (
    "label_before", "label_gap", "label_above", "label_above_gap", "competing_label",
    "distractor_label", "no_label",
    "page_first", "y", "x", "font_ratio", "rtl_line",
    "pattern", "n_words", "has_digit", "legal_suffix", "title_like",
    "ocr_conf", "text_layer",
    "money_is_max", "money_rank", "money_sum_of_two", "money_part_of_sum", "money_tax_rate",
    "money_equals_rows", "money_line_count", "money_rightmost",
    "date_rank", "date_count",
    "currency_iso", "currency_near_money", "currency_frequency",
    "id_prefix_doc", "id_prefix_po",
    "rule_agrees",
)

# Feature -> reason code (docs/ai/reason-codes.md) used to explain a choice.
# 'LABEL' becomes LABEL_MATCH_<FIELD> (plus LABEL_MATCH_AR on Arabic lines).
FEATURE_REASONS = {
    "label_before": "LABEL", "label_gap": "LABEL",
    "label_above": "LABEL_ABOVE", "label_above_gap": "LABEL_ABOVE",
    "competing_label": "COMPETING_LABEL", "distractor_label": "COMPETING_LABEL",
    "no_label": "NO_LABEL",
    "page_first": "POSITION_PRIOR", "y": "POSITION_PRIOR", "x": "POSITION_PRIOR",
    "font_ratio": "FONT_SIZE", "rtl_line": "RTL_LAYOUT",
    "pattern": "PATTERN_MATCH", "n_words": "PATTERN_MATCH", "has_digit": "PATTERN_MATCH",
    "legal_suffix": "LEGAL_SUFFIX", "title_like": "PATTERN_MATCH",
    "ocr_conf": "OCR_WORD_CONF_HIGH", "text_layer": "TEXT_LAYER",
    "money_is_max": "ARITHMETIC_CONSISTENT", "money_rank": "AMOUNT_RANK",
    "money_sum_of_two": "ARITHMETIC_CONSISTENT", "money_part_of_sum": "ARITHMETIC_CONSISTENT",
    "money_tax_rate": "TAX_RATE_MATCH", "money_equals_rows": "ARITHMETIC_CONSISTENT",
    "money_line_count": "PATTERN_MATCH", "money_rightmost": "POSITION_PRIOR",
    "date_rank": "DATE_ORDER", "date_count": "DATE_ORDER",
    "currency_iso": "PATTERN_MATCH", "currency_near_money": "CURRENCY_NEAR_AMOUNT",
    "currency_frequency": "PATTERN_MATCH",
    "id_prefix_doc": "PATTERN_MATCH", "id_prefix_po": "PATTERN_MATCH",
    "rule_agrees": "RULE_RANKER_AGREE",
}
LABEL_CODES = {
    "number": "LABEL_MATCH_NUMBER", "date": "LABEL_MATCH_DATE", "supplier_name": "LABEL_MATCH_SUPPLIER",
    "currency": "LABEL_MATCH_CURRENCY", "subtotal": "LABEL_MATCH_SUBTOTAL", "tax_amount": "LABEL_MATCH_TAX",
    "discount_amount": "LABEL_MATCH_DISCOUNT", "total_amount": "LABEL_MATCH_TOTAL",
    "po_reference": "LABEL_MATCH_PO_REFERENCE",
}

FILL_THRESHOLD = 0.50      # a missing rules value is filled when p >= this
DEFAULT_MARGIN = 0.30      # a rules value is replaced only when p_top - p_rule >= margin
TAX_RATES = (Decimal("0.14"), Decimal("0.15"), Decimal("0.05"), Decimal("0.10"), Decimal("0.05"))
DISCOUNT_RATES = (Decimal("0.05"), Decimal("0.10"))
CHUNK_GAP = 0.03           # a horizontal gap wider than this splits a line into chunks
_ID = re.compile(r"^#?[A-Z0-9][A-Z0-9\-/._]*[0-9][A-Z0-9\-/._]*$")
_COMPANY_WORDS = frozenset(matching_key(w) for w in (
    "شركة", "مؤسسة", "مصنع", "مجموعة", "مكتب", "مركز", "company", "group", "factory", "industries",
    "trading", "supplies", "services", "solutions", "works", "mills", "logistics", "foods",
))
_ISO = frozenset(CURRENCY_MARKERS)


def same_value(field_name: str, a: str | None, b: str | None) -> bool:
    """Whether two values of a field are the same (comparison used for labels and rules)."""

    if a is None or b is None:
        return False
    kind = KIND.get(field_name, "text")
    if kind == "money":
        return parse_amount(a) == parse_amount(b)
    if kind == "id":
        return normalize_identifier(a) == normalize_identifier(b) != ""
    if kind == "date":
        return (parse_date(a) or a) == (parse_date(b) or b)
    if kind == "currency":
        return a.upper() == b.upper()
    return matching_key(a) == matching_key(b) != ""


# ---------------------------------------------------------------------------
# Labels and chunks
# ---------------------------------------------------------------------------

@dataclass
class LabelHit:
    fields: frozenset[str]        # header fields (empty for a distractor)
    distractor: str | None
    start: int                    # word index in the line (reading order)
    end: int                      # exclusive
    bbox: tuple


@lru_cache(maxsize=1)
def _label_table() -> list[tuple[tuple[str, ...], frozenset[str], str | None]]:
    by_key: dict[str, set[str]] = {}
    for name in FIELDS:
        for key, _language in lexicon.field_labels(name):
            by_key.setdefault(key, set()).add(name)
    table = [(tuple(key.split()), frozenset(names), None) for key, names in by_key.items()]
    for key, kind in lexicon.distractor_labels():
        if key not in by_key:
            table.append((tuple(key.split()), frozenset(), kind))
    table.sort(key=lambda entry: -len(entry[0]))
    return table


@lru_cache(maxsize=1)
def label_vocabulary() -> frozenset[str]:
    """Every word of every label phrase (matching keys): 'رقم', 'invoice', 'date', ..."""

    return frozenset(token for key_tokens, _names, _d in _label_table() for token in key_tokens)


def is_label_only(words) -> bool:
    """True when every word of a text run is a label word: a leftover piece of a
    label ('رقم' of 'رقم أمر الشراء', 'No.') is never a supplier name."""

    tokens = [t for w in words for t in (w.key or "").split()]
    return bool(tokens) and all(t in label_vocabulary() for t in tokens)


_YEAR = re.compile(r"^(?:19|20)\d{2}$")
# Two number words form one amount only when the space is a thousands
# separator ('1 234.56'). Otherwise they are two numbers side by side: on
# Arabic scans the currency marker beside the total is often read as digits
# ('٢٠٠٤ ٧٥٬٣٤٣٫١٥' is not 200475343.15; AI-02-C, measured on train/dev only).
_SPACED_AMOUNT = re.compile(r"\d{1,3} \d{3}(?:[.,]\d{1,2})?")


def _tokens(line: Line) -> list[tuple[str, int]]:
    out = []
    for index, word in enumerate(line.words):
        for token in word.key.split():
            out.append((token, index))
    return out


def label_hits(line: Line) -> list[LabelHit]:
    """Non-overlapping label occurrences in a line, longest labels first."""

    tokens = _tokens(line)
    words_used: set[int] = set()
    hits: list[LabelHit] = []
    texts = [t for t, _ in tokens]
    for key_tokens, names, distractor in _label_table():
        n = len(key_tokens)
        for start in range(len(texts) - n + 1):
            if tuple(texts[start:start + n]) != key_tokens:
                continue
            word_ids = {tokens[i][1] for i in range(start, start + n)}
            if word_ids & words_used:
                continue
            # A label token must be the whole word ('no' inside 'INV-No-5' is not a label).
            if any(len(line.words[i].key.split()) > n for i in word_ids):
                continue
            words_used |= word_ids
            first, last = min(word_ids), max(word_ids) + 1
            hits.append(LabelHit(names, distractor, first, last,
                                 union(line.words[i].bbox for i in range(first, last))))
    hits.sort(key=lambda hit: hit.start)
    return hits


def chunks(line: Line) -> list[list[int]]:
    """Word-index runs of a line separated by wide horizontal gaps."""

    if not line.words:
        return []
    runs, current = [], [0]
    for i in range(1, len(line.words)):
        a, b = line.words[i - 1].bbox, line.words[i].bbox
        gap = (a[0] - b[2]) if line.rtl else (b[0] - a[2])
        if gap > CHUNK_GAP:
            runs.append(current)
            current = []
        current.append(i)
    runs.append(current)
    return runs


def join_words(words: list[Word]) -> str:
    """Text of a word run; fragments that touch are joined without a space
    ('INV' '-2026' '-3953' -> 'INV-2026-3953')."""

    if not words:
        return ""
    out = words[0].norm
    for prev, word in zip(words, words[1:]):
        height = max(prev.bbox[3] - prev.bbox[1], 1e-6)
        gap = min(abs(word.bbox[0] - prev.bbox[2]), abs(prev.bbox[0] - word.bbox[2]))
        touching = gap < 0.12 * height and (word.norm[:1] in "-/." or prev.norm[-1:] in "-/.")
        out += ("" if touching else " ") + word.norm
    return out.strip()


# ---------------------------------------------------------------------------
# Candidates
# ---------------------------------------------------------------------------

@dataclass
class Candidate:
    field: str
    value: str
    page: int
    line_index: int
    start: int
    end: int
    words: list[Word]
    features: dict[str, float] = field(default_factory=dict)

    @property
    def bbox(self):
        return union(word.bbox for word in self.words)

    def evidence(self) -> Evidence:
        confs = [w.conf for w in self.words if w.conf is not None]
        return Evidence(page=self.page, bbox=self.bbox, text=display_text(self.words),
                        ocr_confidence=min(confs) if confs else None)


def _value_of(kind: str, words: list[Word]) -> str | None:
    text = join_words(words).strip(" :;,")
    if not text:
        return None
    if kind == "money":
        if len(words) > 2:
            return None
        tokens = text.split()
        if (len(tokens) == 2 and all(any(ch.isdigit() for ch in t) for t in tokens)
                and any(t.isdigit() for t in tokens) and not _SPACED_AMOUNT.fullmatch(text)):
            return None
        value = parse_amount(text)
        if value is None:
            return None
        digits = re.sub(r"\D", "", text)
        if len(digits) < 3 and "." not in text and "," not in text:
            return None            # bare small integers are quantities, not amounts
        return value
    if kind == "date":
        if len(words) > 5:
            return None
        return parse_date(text)
    if kind == "currency":
        if len(words) > 2:
            return None
        code = parse_currency(text)
        key = matching_key(text)
        markers = {matching_key(m) for m in CURRENCY_MARKERS.get(code or "", ())} | {(code or "").lower()}
        if code and (key in markers or text.replace(" ", "") in CURRENCY_MARKERS.get(code, ()) or text in "$€£"):
            return code
        return None
    if kind == "id":
        if len(words) > 3:
            return None
        compact = text.upper().replace(" ", "") if len(words) > 1 else text.upper()
        compact = compact.lstrip("#")
        if not _ID.match(compact) or len(compact) < 3:
            return None
        if parse_date(text) or (re.fullmatch(r"[\d,.]+", compact) and ("." in compact or "," in compact)):
            return None
        if compact[0] in "-/._" or compact[-1] in "-/._":
            return None            # '09-' / '-2026': a fragment of a date or of a longer number
        if _YEAR.match(compact):
            return None            # a bare year ('2026' of a date or of '2026/123') is not a document number
        return text.lstrip("#").strip()
    return None


def _page_stats(layout: PageLayout) -> float:
    heights = sorted(w.bbox[3] - w.bbox[1] for w in layout.words) or [0.01]
    return heights[len(heights) // 2] or 0.01


def generate(layouts: list[PageLayout]) -> dict[str, list[Candidate]]:
    """Every candidate of every field (features filled in by ``featurize``)."""

    out: dict[str, list[Candidate]] = {name: [] for name in FIELDS}
    seen: set[tuple] = set()
    for layout in layouts:
        for li, line in enumerate(layout.lines):
            hits = label_hits(line)
            label_words = {i for hit in hits for i in range(hit.start, hit.end)}
            for run in chunks(line):
                free = [i for i in run if i not in label_words]
                # a chunk that reads as one date yields no identifier fragments ('03-09-2026' -> '09-2026')
                whole_date = bool(free) and len(free) <= 5 and parse_date(
                    join_words([line.words[i] for i in free]).strip(" :;,")) is not None
                # numeric / id / date / currency spans inside the chunk
                for a in range(len(free)):
                    for b in range(a + 1, min(len(free), a + 5) + 1):
                        idx = free[a:b]
                        if idx != list(range(idx[0], idx[-1] + 1)):
                            break
                        words = [line.words[i] for i in idx]
                        values: dict[str, str | None] = {}      # one parse per kind, shared by its fields
                        for name in FIELDS:
                            kind = KIND[name]
                            if kind == "text" or (kind == "id" and whole_date):
                                continue
                            if kind not in values:
                                values[kind] = _value_of(kind, words)
                            value = values[kind]
                            if value is None:
                                continue
                            key = (name, layout.page, li, idx[0], idx[-1] + 1)
                            if key in seen:
                                continue
                            seen.add(key)
                            out[name].append(Candidate(name, value, layout.page, li, idx[0], idx[-1] + 1, words))
                # supplier: label-free text runs in the top part of the first page
                if layout.page != layouts[0].page:
                    continue
                segments, current = [], []
                for i in run:
                    if i in label_words:
                        if current:
                            segments.append(current)
                        current = []
                    else:
                        current.append(i)
                if current:
                    segments.append(current)
                for seg in segments:
                    words = [line.words[i] for i in seg]
                    if words[0].bbox[1] > 0.45:
                        continue
                    text = " ".join(w.norm for w in words).strip(" :;,-/")
                    letters = sum(ch.isalpha() for ch in text)
                    if letters < 3 or len(words) > 8:
                        continue
                    if any(_value_of("money", [w]) or _value_of("date", [w]) for w in words) and len(words) == 1:
                        continue
                    if is_label_only(words):
                        continue
                    out["supplier_name"].append(
                        Candidate("supplier_name", text, layout.page, li, seg[0], seg[-1] + 1, words))
    return out


# ---------------------------------------------------------------------------
# Features
# ---------------------------------------------------------------------------

@dataclass
class DocumentContext:
    layouts: list[PageLayout]
    rules: dict[str, str | None]
    rows_total: str | None = None
    document_type: str = "INVOICE"
    hits: dict = field(default_factory=dict)          # (page, line) -> [LabelHit]
    medians: dict = field(default_factory=dict)       # page -> median word height
    money_values: list[Decimal] = field(default_factory=list)
    money_count: dict = field(default_factory=dict)   # (page, line) -> number of amounts
    dates: list[str] = field(default_factory=list)
    currencies: dict = field(default_factory=dict)
    money_cache: dict = field(default_factory=dict)   # value -> _money_features (per document)


def _context(layouts, rules, rows_total, document_type, candidates) -> DocumentContext:
    ctx = DocumentContext(layouts, dict(rules or {}), rows_total, document_type)
    for layout in layouts:
        ctx.medians[layout.page] = _page_stats(layout)
        for li, line in enumerate(layout.lines):
            ctx.hits[(layout.page, li)] = label_hits(line)
    money_seen = set()
    for c in candidates.get("total_amount", []):
        if len(c.words) == 1:
            ctx.money_count[(c.page, c.line_index)] = ctx.money_count.get((c.page, c.line_index), 0) + 1
        money_seen.add(Decimal(c.value))
    ctx.money_values = sorted(v for v in money_seen if v > 0)
    ctx.dates = sorted({c.value for c in candidates.get("date", [])})
    for c in candidates.get("currency", []):
        ctx.currencies[c.value] = ctx.currencies.get(c.value, 0) + 1
    return ctx


_NEAR = Decimal("0.011")


def _near(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= _NEAR


def _money_features(value: Decimal, ctx: DocumentContext) -> dict[str, float]:
    """Arithmetic relations of an amount to the document's other amounts. Depends
    only on the value and the document, so it is computed once per value (the four
    amount fields share their candidates' values)."""

    cached = ctx.money_cache.get(value)
    if cached is None:
        cached = ctx.money_cache[value] = _money_features_uncached(value, ctx)
    return dict(cached)


def _money_features_uncached(value: Decimal, ctx: DocumentContext) -> dict[str, float]:
    others = [v for v in ctx.money_values if v != value]
    f = {
        "money_is_max": float(bool(ctx.money_values) and value == ctx.money_values[-1]),
        "money_rank": (ctx.money_values.index(value) + 1) / len(ctx.money_values) if value in ctx.money_values else 0.0,
        "money_sum_of_two": 0.0, "money_part_of_sum": 0.0, "money_tax_rate": 0.0,
        "money_equals_rows": float(ctx.rows_total is not None and _near(value, Decimal(ctx.rows_total))),
    }
    small = others[-40:]
    for a, b in combinations(small, 2):
        if _near(a + b, value) or _near(a - b, value) or _near(b - a, value):
            f["money_sum_of_two"] = 1.0
            break
    for a in small:
        if any(_near(value + a, c) for c in small if c != a):
            f["money_part_of_sum"] = 1.0
        if any(_near(value, (a * r).quantize(Decimal("0.01"))) for r in TAX_RATES + DISCOUNT_RATES):
            f["money_tax_rate"] = 1.0
    return f


def _label_only(line: Line, hits: list[LabelHit]) -> bool:
    """Every word of the line belongs to a label or is punctuation ('/', ':')."""

    covered = {i for hit in hits for i in range(hit.start, hit.end)}
    return all(i in covered or not any(ch.isalnum() for ch in w.text) for i, w in enumerate(line.words))


def featurize(c: Candidate, ctx: DocumentContext) -> dict[str, float]:
    layout = next(l for l in ctx.layouts if l.page == c.page)
    line = layout.lines[c.line_index]
    hits = ctx.hits[(c.page, c.line_index)]
    box = c.bbox
    f = dict.fromkeys(FEATURES, 0.0)

    # label before the value on the same line (reading order)
    before = [h for h in hits if h.end <= c.start]
    nearest = before[-1] if before else None
    if nearest is not None:
        gap = abs((nearest.bbox[0] - box[2]) if line.rtl else (box[0] - nearest.bbox[2]))
        if c.field in nearest.fields:
            f["label_before"] = 1.0
            f["label_gap"] = max(0.0, 1.0 - min(gap, 0.5) * 2)
        elif nearest.distractor:
            f["distractor_label"] = 1.0
        else:
            f["competing_label"] = 1.0

    # label in a line above (stacked layouts), overlapping horizontally
    if nearest is None:
        for back in range(1, 3):
            li = c.line_index - back
            if li < 0:
                break
            above = layout.lines[li]
            ab = above.bbox
            if box[1] - ab[3] > 0.05:
                break
            above_hits = ctx.hits[(c.page, li)]
            if not above_hits:
                continue
            if min(ab[2], box[2]) - max(ab[0], box[0]) <= 0:
                # Stacked label row / value row in different columns (bilingual RTL forms put the
                # label on the right, the value on the next line at the left): accepted only when
                # the line above is nothing but labels and the value stands alone on its line.
                if back != 1 or not _label_only(above, above_hits) or (c.start, c.end) != (0, len(line.words)):
                    continue
            last = above_hits[-1]
            # the label must not already have its own value after it
            if c.field in last.fields:
                f["label_above"] = 1.0
                f["label_above_gap"] = max(0.0, 1.0 - (box[1] - ab[3]) * 20)
            elif last.distractor:
                f["distractor_label"] = 1.0
            else:
                f["competing_label"] = 1.0
            break
    if not any(f[k] for k in ("label_before", "label_above", "competing_label", "distractor_label")):
        f["no_label"] = 1.0

    f["page_first"] = float(c.page == ctx.layouts[0].page)
    f["y"] = (box[1] + box[3]) / 2
    f["x"] = (box[0] + box[2]) / 2
    height = box[3] - box[1]
    f["font_ratio"] = min(height / max(ctx.medians.get(c.page, 0.01), 1e-4), 3.0)
    f["rtl_line"] = float(line.rtl)
    f["n_words"] = min(len(c.words), 8) / 8
    raw = " ".join(w.norm for w in c.words)
    f["has_digit"] = float(any(ch.isdigit() for ch in raw))
    confs = [w.conf for w in c.words if w.conf is not None]
    f["ocr_conf"] = (min(confs) / 100.0) if confs else 1.0
    f["text_layer"] = float(not confs)

    kind = KIND[c.field]
    if kind == "money":
        value = Decimal(c.value)
        f.update(_money_features(value, ctx))
        f["pattern"] = float(bool(re.search(r"[.,]\d{2}$", raw.split()[0] if raw else "")))
        f["money_line_count"] = min(ctx.money_count.get((c.page, c.line_index), 0), 4) / 4
        amounts_after = [w for w in line.words[c.end:] if _value_of("money", [w])]
        f["money_rightmost"] = float(not amounts_after)
    elif kind == "date":
        f["pattern"] = 1.0
        f["date_rank"] = (ctx.dates.index(c.value) + 1) / len(ctx.dates) if c.value in ctx.dates else 0.0
        f["date_count"] = min(len(ctx.dates), 4) / 4
    elif kind == "currency":
        f["currency_iso"] = float(raw.upper().strip(" .") in _ISO)
        f["pattern"] = 1.0
        neighbours = line.words[max(0, c.start - 1):c.start] + line.words[c.end:c.end + 1]
        f["currency_near_money"] = float(any(_value_of("money", [w]) for w in neighbours))
        total = sum(ctx.currencies.values()) or 1
        f["currency_frequency"] = ctx.currencies.get(c.value, 0) / total
    elif kind == "id":
        upper = c.value.upper()
        f["id_prefix_doc"] = float(upper.startswith(("INV", "BILL", "CN")))
        f["id_prefix_po"] = float(upper.startswith(("PO", "P.O", "LPO", "ORD")))
        f["pattern"] = float(bool(re.search(r"[A-Z]", upper)) and bool(re.search(r"\d", upper)))
    else:   # supplier name
        keys = set(matching_key(c.value).split())
        f["legal_suffix"] = float(bool(keys & (lexicon.legal_suffixes() | _COMPANY_WORDS)))
        f["title_like"] = float(any(keys == {k} for k, _ in lexicon.title_labels("INVOICE") + lexicon.title_labels("PO")))
        f["pattern"] = float(arabic_ratio(c.value) > 0.5 or c.value[:1].isupper())

    f["rule_agrees"] = float(same_value(c.field, c.value, ctx.rules.get(c.field)))
    return f


# ---------------------------------------------------------------------------
# Model and ranking
# ---------------------------------------------------------------------------

@dataclass
class RankedField:
    field: str
    value: str
    probability: float
    runner_up: float
    rule_probability: float | None      # p of the candidate equal to the rules value (None: not a candidate)
    evidence: Evidence
    contributions: list[tuple[str, float]]
    candidates: int
    features: dict = field(default_factory=dict)


@lru_cache(maxsize=4)
def load_models(path: str | None = None) -> dict[str, LogisticModel]:
    source = Path(path) if path else MODEL_PATH
    if not source.is_file():
        return {}
    data = load_json(source)
    return {name: LogisticModel.from_dict(model) for name, model in data.get("fields", {}).items()}


def model_metadata(path: str | None = None) -> dict:
    source = Path(path) if path else MODEL_PATH
    if not source.is_file():
        return {}
    data = load_json(source)
    return {k: v for k, v in data.items() if k != "fields"}


def candidates_with_features(layouts, rules=None, rows_total=None, document_type="INVOICE"):
    candidates = generate(layouts)
    ctx = _context(layouts, rules, rows_total, document_type, candidates)
    for name, items in candidates.items():
        for c in items:
            c.features = featurize(c, ctx)
    return candidates


def vector(c: Candidate) -> list[float]:
    return [c.features[name] for name in FEATURES]


def rank(layouts: list[PageLayout], rules: dict | None = None, rows_total: str | None = None,
         document_type: str = "INVOICE", models: dict | None = None) -> dict[str, RankedField]:
    """Best candidate of each field (only fields with at least one candidate)."""

    models = load_models() if models is None else models
    if not models or not layouts:
        return {}
    candidates = candidates_with_features(layouts, rules, rows_total, document_type)
    rules = rules or {}
    out: dict[str, RankedField] = {}
    for name, items in candidates.items():
        model = models.get(name)
        if model is None or not items:
            continue
        X = np.asarray([vector(c) for c in items], dtype=float)
        p = model.predict_proba(X)
        # aggregate by value: a value printed twice is one answer (keep its best occurrence)
        best: dict[str, tuple[float, Candidate]] = {}
        for prob, c in zip(p, items):
            key = c.value if KIND[name] != "text" else matching_key(c.value)
            if key not in best or prob > best[key][0]:
                best[key] = (float(prob), c)
        ordered = sorted(best.values(), key=lambda pair: (-pair[0], pair[1].page, pair[1].bbox[1]))
        top_p, top = ordered[0]
        runner = ordered[1][0] if len(ordered) > 1 else 0.0
        rule_value = rules.get(name)
        rule_p = None
        if rule_value is not None:
            matches = [prob for prob, c in ordered if same_value(name, c.value, rule_value)]
            rule_p = max(matches) if matches else None
        out[name] = RankedField(
            field=name, value=top.value, probability=round(top_p, 4), runner_up=round(runner, 4),
            rule_probability=None if rule_p is None else round(rule_p, 4),
            evidence=top.evidence(), contributions=model.contributions(np.asarray(vector(top))),
            candidates=len(items), features=dict(top.features),
        )
    return out


def reasons_from(ranked: "RankedField", limit: int = 3) -> list[str]:
    """Top-3 positive feature contributions (weight x standardized value) of
    the chosen candidate as reason codes, plus MULTIPLE_CANDIDATES when the
    runner-up was close."""

    out: list[str] = []
    for name, value in sorted(ranked.contributions, key=lambda pair: -pair[1]):
        if value <= 0 or len(out) == limit:
            break
        if not ranked.features.get(name):
            continue        # an absent feature (value 0) is not a reason for the choice
        code = FEATURE_REASONS.get(name)
        if code == "LABEL":
            code = LABEL_CODES[ranked.field]
        if name == "ocr_conf" and ranked.features.get("text_layer"):
            code = "TEXT_LAYER"     # no OCR ran: the value came from the PDF text layer
        if code and code not in out:
            out.append(code)
    if any(c.startswith("LABEL_MATCH_") or c == "LABEL_ABOVE" for c in out) and ranked.features.get("rtl_line"):
        out.append("LABEL_MATCH_AR")
    if ranked.runner_up >= 0.3:
        out.append("MULTIPLE_CANDIDATES")
    return out
