"""Column-header table reader for line items (AI-02-B / AI-02-C).

Fallback for tables the text-based rules extractor cannot read, mainly
Arabic and bilingual tables: it works on word boxes, so the column of every
value is decided by where it is printed, in either reading direction.

1. The header row is a line holding at least two column labels from
   ``ai/lexicon`` (one of them a description label), English or Arabic; a
   bilingual header printed on two lines is read as one.
2. Every following line up to the summary (a subtotal / total / tax label)
   is a row. Numbers go to the nearest numeric column; letters go to the
   description. A line without numbers continues the description above.
3. A row is kept when it has a line total. quantity x unit price = line
   total is checked by the pipeline, as for every other row.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ai import lexicon
from ai.intelligence.normalize import parse_amount
from ai.layout import Line, PageLayout, union

NUMERIC = ("quantity", "unit_price", "line_total")
SUMMARY_FIELDS = ("subtotal", "tax_amount", "discount_amount", "total_amount")


@dataclass
class TableRow:
    page: int
    description: str | None
    quantity: str | None
    unit_price: str | None
    line_total: str | None
    bbox: tuple
    lines: list[int] = field(default_factory=list)


def _keys(line: Line) -> list[str]:
    return [w.key for w in line.words]


def _find(line: Line, labels) -> list[tuple[int, int]]:
    tokens = [(t, i) for i, w in enumerate(line.words) for t in w.key.split()]
    texts = [t for t, _ in tokens]
    found = []
    for key, _language in labels:
        parts = key.split()
        for s in range(len(texts) - len(parts) + 1):
            if texts[s:s + len(parts)] == parts:
                found.append((tokens[s][1], tokens[s + len(parts) - 1][1]))
    return found


def column_hits(line: Line) -> dict[str, tuple]:
    """column -> bbox of its label in this line."""

    hits: dict[str, tuple] = {}
    used: set[int] = set()
    columns = ("description", "unit_price", "quantity", "line_total")
    # longest labels first across all columns, so 'unit price' beats 'price'
    candidates = []
    for column in columns:
        for key, language in lexicon.column_labels(column):
            candidates.append((len(key), column, key, language))
    candidates.sort(key=lambda c: -c[0])
    for _length, column, key, language in candidates:
        if column in hits:
            continue
        for a, b in _find(line, ((key, language),)):
            span = set(range(min(a, b), max(a, b) + 1))
            if span & used:
                continue
            used |= span
            hits[column] = union(line.words[i].bbox for i in span)
            break
    return hits


def _is_summary(line: Line) -> bool:
    for name in SUMMARY_FIELDS:
        for a, b in _find(line, lexicon.field_labels(name)):
            # a summary label followed by an amount on the same line
            if any(parse_amount(w.norm) for w in line.words[max(a, b) + 1:]) or any(
                    parse_amount(w.norm) for w in line.words[:min(a, b)]):
                return True
    return False


def find_header(layout: PageLayout) -> tuple[int, dict[str, float]] | None:
    """(index of the last header line, column -> x centre) or None."""

    for index, line in enumerate(layout.lines):
        hits = column_hits(line)
        if "description" not in hits or len(hits) < 3:
            continue
        centres = {c: (b[0] + b[2]) / 2 for c, b in hits.items()}
        last = index
        nxt = index + 1
        if nxt < len(layout.lines):
            more = column_hits(layout.lines[nxt])
            if len(more) >= 2 and "description" in more:
                last = nxt
                for c, b in more.items():
                    centres.setdefault(c, (b[0] + b[2]) / 2)
        return last, centres
    return None


def _is_number(text: str) -> bool:
    return parse_amount(text) is not None and any(ch.isdigit() for ch in text) and not any(
        ch.isalpha() for ch in text)


def extract_rows(layouts: list[PageLayout]) -> list[TableRow]:
    rows: list[TableRow] = []
    for layout in layouts:
        header = find_header(layout)
        if header is None:
            continue
        start, centres = header
        numeric = {c: x for c, x in centres.items() if c in NUMERIC}
        if "line_total" not in numeric:
            continue
        previous_bottom = layout.lines[start].bbox[3]
        for index in range(start + 1, len(layout.lines)):
            line = layout.lines[index]
            box = line.bbox
            if _is_summary(line) or box[1] - previous_bottom > 0.08:
                break
            previous_bottom = box[3]
            values: dict[str, tuple[float, str]] = {}
            text_words = []
            numbers = [w for w in line.words if _is_number(w.norm)]
            ranked = _rank_assignment(numbers, numeric)
            if ranked is not None:
                values = ranked
                text_words = [w for w in line.words if not _is_number(w.norm)]
            for word in ([] if ranked is not None else line.words):
                if _is_number(word.norm):
                    column = min(numeric, key=lambda c: abs(numeric[c] - word.cx))
                    distance = abs(numeric[column] - word.cx)
                    if column in values and values[column][0] <= distance:
                        text_words.append(word)
                        continue
                    if column in values:
                        text_words.append(values[column][2])
                    values[column] = (distance, word.norm, word)
                else:
                    text_words.append(word)
            order = {id(w): i for i, w in enumerate(line.words)}
            description = " ".join(w.norm for w in sorted(text_words, key=lambda w: order[id(w)])).strip() or None
            if not values:
                if rows and description and rows[-1].page == layout.page and rows[-1].lines[-1] == index - 1:
                    rows[-1].description = f"{rows[-1].description or ''} {description}".strip()
                    rows[-1].bbox = union([rows[-1].bbox, box])
                    rows[-1].lines.append(index)
                continue
            if "line_total" not in values:
                continue
            quantity = values.get("quantity", (0, None))[1]
            rows.append(TableRow(
                page=layout.page,
                description=description,
                quantity=_quantity(quantity),
                unit_price=parse_amount(values["unit_price"][1]) if "unit_price" in values else None,
                line_total=parse_amount(values["line_total"][1]),
                bbox=box,
                lines=[index],
            ))
    return rows


def _rank_assignment(numbers: list, numeric: dict[str, float]) -> dict | None:
    """Numbers -> numeric columns by left-to-right order, when that is unambiguous.

    Nearest-centre assignment fails when headers and cells are aligned
    differently (left-aligned 'Qty' / 'Price' headers over right-aligned cells
    put the quantity nearer the Price header). When the row has exactly one
    number per numeric column and nearest-centre would put two numbers in one
    column, the i-th number from the left belongs to the i-th column from the
    left - on RTL pages too, since header and cells are mirrored together.
    Returns None when the plain nearest-centre rule should be used."""

    if len(numbers) < 2 or len(numbers) != len(numeric):
        return None
    nearest = [min(numeric, key=lambda c: abs(numeric[c] - w.cx)) for w in numbers]
    if len(set(nearest)) == len(nearest):
        return None                              # no collision: keep the nearest-centre result
    columns = sorted(numeric, key=numeric.get)
    words = sorted(numbers, key=lambda w: w.cx)
    return {c: (abs(numeric[c] - w.cx), w.norm, w) for c, w in zip(columns, words)}


def _quantity(text: str | None) -> str | None:
    if text is None:
        return None
    value = parse_amount(text)
    if value is None:
        return None
    whole, _, frac = value.partition(".")
    return whole if frac.strip("0") == "" else value.rstrip("0")
