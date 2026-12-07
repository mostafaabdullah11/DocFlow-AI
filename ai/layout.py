"""Page layout: words with normalized boxes, grouped into lines (AI-02-B/E).

Built from the boxes that ``ai.text_extraction`` already captured (PyMuPDF
words for text layers, the Tesseract word pass for OCR pages), so no extra
reading or OCR happens here.

Coordinates are normalized to the page: 0-1, origin top-left. For OCR pages
they refer to the processed (preprocessed) page image; a deskew of at most a
few degrees shifts them slightly.

``locate`` finds where a value was printed and returns evidence; it never
invents a location: when the value cannot be found, it returns None.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ai.intelligence.normalize import (
    _COMMON_AR,
    arabic_ratio,
    matching_key,
    normalize_text,
    parse_amount,
    parse_date,
)

BBox = tuple[float, float, float, float]


@dataclass(frozen=True)
class Word:
    page: int
    text: str            # as read
    norm: str            # normalize_text(text)
    key: str             # matching_key(text)
    bbox: BBox
    conf: float | None   # OCR confidence 0-100, None for a PDF text layer
    line_id: tuple

    @property
    def cx(self) -> float:
        return (self.bbox[0] + self.bbox[2]) / 2

    @property
    def cy(self) -> float:
        return (self.bbox[1] + self.bbox[3]) / 2


@dataclass
class Line:
    page: int
    words: list[Word]            # logical (reading) order
    rtl: bool = False

    @property
    def bbox(self) -> BBox:
        return union(word.bbox for word in self.words)

    @property
    def text(self) -> str:
        return " ".join(word.norm for word in self.words)

    @property
    def key(self) -> str:
        return " ".join(word.key for word in self.words if word.key)


@dataclass
class PageLayout:
    page: int
    source: str                   # 'embedded' | 'ocr'
    words: list[Word] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)


def display_text(words) -> str:
    """Words as printed, for evidence: NFKC (Arabic presentation forms -> letters),
    bidi controls removed, soft hyphens / Unicode dashes -> '-'. Digits are kept
    as printed (Arabic-Indic digits stay Arabic-Indic)."""

    import unicodedata

    text = " ".join(unicodedata.normalize("NFKC", w.text if hasattr(w, "text") else str(w)) for w in words)
    text = re.sub("[‎‏‪-‮⁦-⁩؜]", "", text)
    return text.translate({ord(c): "-" for c in "­‐‑‒–—−"})


def union(boxes) -> BBox:
    boxes = list(boxes)
    if not boxes:
        return (0.0, 0.0, 0.0, 0.0)
    return (
        round(min(b[0] for b in boxes), 5), round(min(b[1] for b in boxes), 5),
        round(max(b[2] for b in boxes), 5), round(max(b[3] for b in boxes), 5),
    )


def iou(a: BBox, b: BBox) -> float:
    """Intersection over union of two normalized boxes."""

    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    area = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / area if area > 0 else 0.0


def _is_arabic_word(word: Word) -> bool:
    return arabic_ratio(word.norm) >= 0.5


def _has_letters_or_digits(word: Word) -> bool:
    return any(ch.isalnum() for ch in word.norm)


def reading_order(words: list[Word], rtl_page: bool) -> tuple[list[Word], bool]:
    """Words of one visual line in reading order (a light bidi reordering).

    Words are taken left to right and split into runs of Arabic words and of
    everything else (Latin words and numbers); punctuation joins the run
    before it. On a right-to-left line the runs are read from the right, and
    inside a non-Arabic run left to right; on a left-to-right line the other
    way round. The line is right-to-left when most of its words are Arabic,
    or, when the counts are equal, when the page is.
    """

    visual = sorted(words, key=lambda w: (w.cx, w.bbox[1]))
    arabic = sum(_is_arabic_word(w) for w in visual)
    latin = sum(_has_letters_or_digits(w) and not _is_arabic_word(w) and any(c.isalpha() for c in w.norm)
                for w in visual)
    rtl = arabic > latin or (arabic == latin and arabic > 0 and rtl_page) or (arabic and not latin and rtl_page)
    if not arabic:
        return visual, False
    runs: list[tuple[bool, list[Word]]] = []
    for word in visual:
        is_ar = _is_arabic_word(word) if _has_letters_or_digits(word) else (runs[-1][0] if runs else rtl)
        if runs and runs[-1][0] == is_ar:
            runs[-1][1].append(word)
        else:
            runs.append((is_ar, [word]))
    ordered: list[Word] = []
    sequence = reversed(runs) if rtl else runs
    for is_ar, run in sequence:
        ordered.extend(reversed(run) if is_ar else run)
    return ordered, bool(rtl)


def _group_lines(page: int, words: list[Word], rtl_page: bool = False) -> list[Line]:
    groups: dict[tuple, list[Word]] = {}
    for word in words:
        groups.setdefault(word.line_id, []).append(word)

    lines = []
    for members in groups.values():
        ordered, rtl = reading_order(members, rtl_page)
        lines.append(Line(page=page, words=ordered, rtl=rtl))

    # Merge fragments that share a baseline (PDF producers split lines into
    # several blocks, e.g. a label and its value placed separately).
    lines.sort(key=lambda line: (round(line.bbox[1], 3), line.bbox[0]))
    merged: list[Line] = []
    for line in lines:
        if merged:
            last = merged[-1]
            a, b = last.bbox, line.bbox
            height = max(a[3] - a[1], b[3] - b[1], 1e-6)
            overlap = min(a[3], b[3]) - max(a[1], b[1])
            if overlap > 0.6 * height:
                last.words, last.rtl = reading_order(last.words + line.words, rtl_page)
                continue
        merged.append(line)
    return merged


def _unreverse(text: str) -> str:
    """A word stored in visual order ('مقر' for 'رقم') back in logical order,
    when only the reversed form is a known label word."""

    if not any("ء" <= ch <= "ي" for ch in normalize_text(text)):
        return text
    norm = normalize_text(text)
    core = norm.strip(":.,")
    key, back = matching_key(core), matching_key(core[::-1])
    if back and key not in _LABEL_WORDS and back in _LABEL_WORDS:
        flipped = core[::-1]
        return (":" if norm.startswith(":") or norm.endswith(":") else "") and flipped + ":" or flipped
    return text


def _label_words() -> frozenset[str]:
    from ai import lexicon

    words = set(_COMMON_AR)
    for key in lexicon.all_label_keys():
        words.update(key.split())
    for key, _ in lexicon.distractor_labels():
        words.update(key.split())
    return frozenset(w for w in words if len(w) > 1)


_LABEL_WORDS: frozenset[str] = frozenset()


def page_layouts(text_result) -> list[PageLayout]:
    """Layouts of the pages that carry word boxes (may be empty)."""

    global _LABEL_WORDS
    if not _LABEL_WORDS:
        _LABEL_WORDS = _label_words()
    layouts = []
    for page in getattr(text_result, "pages", None) or []:
        boxes = getattr(page, "boxes", ()) or ()
        if not boxes:
            continue
        words = [
            Word(
                page=page.page_number,
                text=box["text"],
                norm=normalize_text(_unreverse(box["text"])),
                key=matching_key(_unreverse(box["text"])),
                bbox=tuple(box["bbox"]),
                conf=box.get("conf"),
                line_id=(page.page_number, *box.get("line", (0, 0, 0))),
            )
            for box in boxes
        ]
        arabic_words = sum(_is_arabic_word(w) for w in words)
        latin_words = sum(any(c.isalpha() for c in w.norm) and not _is_arabic_word(w) for w in words)
        layouts.append(PageLayout(
            page=page.page_number,
            source=page.source,
            words=words,
            lines=_group_lines(page.page_number, words, rtl_page=arabic_words > latin_words),
        ))
    return layouts


# ---------------------------------------------------------------------------
# Locating values
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Evidence:
    page: int
    bbox: BBox
    text: str
    ocr_confidence: float | None = None

    def as_dict(self) -> dict:
        return {"page": self.page, "bbox": list(self.bbox), "text": self.text}


def _spans(line: Line, max_words: int):
    words = line.words
    for start in range(len(words)):
        for end in range(start + 1, min(len(words), start + max_words) + 1):
            yield words[start:end]


def _span_matches(kind: str, span: list[Word], value: str) -> bool:
    text = " ".join(w.norm for w in span)
    if kind == "money":
        return parse_amount(text.strip(":;")) == value
    if kind == "date":
        return parse_date(text) == value and len(span) <= 4
    if kind == "number":
        return matching_key(text).replace(" ", "") == matching_key(value).replace(" ", "")
    return " ".join(w.key for w in span if w.key) == matching_key(value)


def kind_of(field_name: str) -> str:
    if field_name in {"subtotal", "tax_amount", "discount_amount", "total_amount", "unit_price", "line_total"}:
        return "money"
    if field_name == "date":
        return "date"
    if field_name in {"number", "po_reference", "quantity", "currency"}:
        return "number"
    return "text"


def locate(value: str | None, layouts: list[PageLayout], field_name: str,
           prefer: BBox | None = None) -> Evidence | None:
    """Where ``value`` of ``field_name`` was printed, or None.

    The shortest matching word span wins; with several occurrences the one
    nearest to ``prefer`` (e.g. a label) or else the lowest one on the page
    for totals and the highest one for everything else.
    """

    if value is None or not layouts:
        return None
    kind = kind_of(field_name)
    if field_name == "quantity":
        kind = "qty"
    value_key = matching_key(value)
    max_words = 3 if kind in ("money", "number", "qty") else 4 if kind == "date" else max(1, len(value_key.split()) + 1)
    found: list[tuple[int, list[Word]]] = []

    for layout in layouts:
        for line in layout.lines:
            for span in _spans(line, max_words):
                if kind == "qty":
                    text = " ".join(w.norm for w in span)
                    ok = parse_amount(text) is not None and parse_amount(text) == parse_amount(value)
                else:
                    ok = _span_matches(kind, span, value)
                if ok:
                    found.append((len(span), span))

    if not found:
        return None
    shortest = min(length for length, _ in found)
    spans = [span for length, span in found if length == shortest]

    def rank(span):
        box = union(w.bbox for w in span)
        if prefer is not None:
            return (0, abs(box[1] - prefer[1]) + abs(box[0] - prefer[0]))
        y = box[1]
        return (span[0].page if field_name != "total_amount" else -span[0].page,
                -y if field_name == "total_amount" else y)

    best = min(spans, key=rank)
    confs = [w.conf for w in best if w.conf is not None]
    return Evidence(
        page=best[0].page,
        bbox=union(w.bbox for w in best),
        text=display_text(best),
        ocr_confidence=min(confs) if confs else None,
    )


def locate_row(item, layouts: list[PageLayout]) -> Evidence | None:
    """Evidence for a whole line-item row: the line holding its line total
    and description (or the line total alone)."""

    total = getattr(item, "line_total", None)
    description = getattr(item, "description", None)
    if total is None and description is None:
        return None
    for layout in layouts:
        for line in layout.lines:
            amounts = {parse_amount(w.norm) for w in line.words}
            if total is not None and total not in amounts:
                continue
            if description is not None:
                first = matching_key(description).split()[:1]
                if first and first[0] not in line.key.split():
                    continue
            return Evidence(page=line.page, bbox=line.bbox, text=display_text(line.words))
    return None
