"""Bilingual label lexicon (English + Arabic), loaded once.

``field_labels(field)`` returns label keys (``matching_key`` form) for both
languages, longest first, so 'invoice date' wins over 'date'.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ai.intelligence.normalize import matching_key

_DIR = Path(__file__).resolve().parent
LANGUAGES = ("en", "ar")


@lru_cache(maxsize=None)
def load(language: str) -> dict:
    with open(_DIR / f"{language}.json", encoding="utf-8") as handle:
        return json.load(handle)


def _keys(section: str, name: str, languages=LANGUAGES) -> tuple[tuple[str, str], ...]:
    pairs = []
    for language in languages:
        for label in load(language).get(section, {}).get(name, []):
            key = matching_key(label)
            if key:
                pairs.append((key, language))
    return tuple(sorted(set(pairs), key=lambda pair: (-len(pair[0]), pair[0])))


@lru_cache(maxsize=None)
def field_labels(field: str) -> tuple[tuple[str, str], ...]:
    """((label_key, language), ...) for a header field, longest first."""

    return _keys("fields", field)


@lru_cache(maxsize=None)
def column_labels(column: str) -> tuple[tuple[str, str], ...]:
    return _keys("columns", column)


@lru_cache(maxsize=None)
def title_labels(document_type: str) -> tuple[tuple[str, str], ...]:
    return _keys("document_titles", document_type)


@lru_cache(maxsize=None)
def legal_suffixes() -> frozenset[str]:
    return frozenset(
        matching_key(s) for language in LANGUAGES for s in load(language).get("legal_suffixes", [])
    )


@lru_cache(maxsize=None)
def all_label_keys() -> frozenset[str]:
    """Every field and column label key (used to strip labels from values)."""

    keys = set()
    for language in LANGUAGES:
        data = load(language)
        for section in ("fields", "columns"):
            for labels in data.get(section, {}).values():
                keys.update(matching_key(label) for label in labels)
    return frozenset(k for k in keys if k)


@lru_cache(maxsize=None)
def distractor_labels() -> tuple[tuple[str, str], ...]:
    """((label_key, kind), ...) for labels of values that are NOT header fields
    (customer, due date, tax id); a value next to one is not e.g. the supplier."""

    pairs = set()
    for language in LANGUAGES:
        for kind, labels in load(language).get("distractors", {}).items():
            for label in labels:
                key = matching_key(label)
                if key:
                    pairs.add((key, kind))
    return tuple(sorted(pairs, key=lambda pair: (-len(pair[0]), pair[0])))
