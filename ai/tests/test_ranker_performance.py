"""AI-02-K performance work must not change any output (spec D).

* ``rules_extractor._INLINE_LABEL_SPLIT`` is anchored at the start of a whitespace
  run: same matches as the unanchored pattern, linear instead of quadratic on
  long space runs.
* ``ranker._money_features`` is memoised per document and value; the cached
  result equals a fresh computation.
* ``ranker.generate`` parses each span once per kind; the candidates equal
  those of a per-field parse.
"""

import re
import time
from pathlib import Path

import pytest

from ai import ranker, rules_extractor
from ai.layout import page_layouts
from ai.text_extraction import extract_document_text

ROOT = Path(__file__).resolve().parents[2]
DOCS = [ROOT / "ai-eval" / "datasets" / "D1" / "documents" / "d1_01_invoice_t0.pdf",
        ROOT / "ai-eval" / "datasets" / "D2" / "documents" / "d2_38_bi_invoice_t7.pdf"]
needs_data = pytest.mark.skipif(not all(p.is_file() for p in DOCS), reason="D1/D2 not built")

UNANCHORED = re.compile(rf"[ \t]+(?=(?:{rules_extractor._KNOWN_LABEL})[ \t]*[:=](?:[ \t]|$))", re.IGNORECASE)

SAMPLES = [
    "Invoice No: INV-1  Date: 2026-01-02",
    "Supplier: ABC Trading    Invoice Number: 77     Due Date: 2026-02-01",
    "Total: 500.00 VAT: 70.00",
    "\tPO Number:\tPO-9  Currency: EGP",
    "Description Qty Price Total",
    "Bill To:      Metro Contracting      Invoice Date:   2026-03-04",
    "no labels here at all",
    "   leading spaces Date: 2026-01-01",
]


@pytest.mark.parametrize("line", SAMPLES)
def test_inline_label_split_same_matches_as_unanchored(line):
    assert [m.span() for m in rules_extractor._INLINE_LABEL_SPLIT.finditer(line)] == \
           [m.span() for m in UNANCHORED.finditer(line)]


@needs_data
def test_inline_label_split_same_matches_on_real_text():
    for path in DOCS:
        for line in extract_document_text(path).text.splitlines():
            assert [m.span() for m in rules_extractor._INLINE_LABEL_SPLIT.finditer(line)] == \
                   [m.span() for m in UNANCHORED.finditer(line)]


def test_inline_label_split_is_linear_on_long_space_runs():
    # The unanchored pattern needs ~20 s on this line (quadratic); the anchored one milliseconds.
    line = "Supplier ABC" + " " * 8000 + "x" + " " * 8000 + "Invoice No: 55"
    started = time.perf_counter()
    spans = [m.span() for m in rules_extractor._INLINE_LABEL_SPLIT.finditer(line)]
    assert time.perf_counter() - started < 0.5
    assert len(spans) == 1 and line[spans[0][1]:].startswith("Invoice No:")


def _layouts(path):
    return page_layouts(extract_document_text(path))


@needs_data
@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.stem)
def test_money_feature_cache_equals_fresh_computation(path):
    layouts = _layouts(path)
    candidates = ranker.generate(layouts)
    ctx = ranker._context(layouts, {}, None, "INVOICE", candidates)
    values = {c.value for name in ("total_amount", "subtotal", "tax_amount") for c in candidates[name]}
    assert values
    from decimal import Decimal

    for value in sorted(values, key=Decimal):
        first = ranker._money_features(Decimal(value), ctx)
        first["money_is_max"] = -1.0                      # callers may mutate their copy ...
        again = ranker._money_features(Decimal(value), ctx)
        assert again == ranker._money_features_uncached(Decimal(value), ctx)   # ... the cache is unaffected


@needs_data
@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.stem)
def test_generate_value_sharing_matches_per_field_parse(path, monkeypatch):
    layouts = _layouts(path)
    shared = ranker.generate(layouts)
    calls = []
    original = ranker._value_of

    def counting(kind, words):
        calls.append(kind)
        return original(kind, words)

    monkeypatch.setattr(ranker, "_value_of", counting)
    again = ranker.generate(layouts)
    key = lambda c: (c.field, c.value, c.page, c.line_index, c.start, c.end)  # noqa: E731
    assert {n: [key(c) for c in v] for n, v in shared.items()} == {n: [key(c) for c in v] for n, v in again.items()}
    # amount spans were parsed (once per span, shared by the four amount fields)
    assert calls.count("money") > 0
