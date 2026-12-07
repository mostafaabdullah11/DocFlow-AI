"""String and document similarity primitives (stdlib + numpy, deterministic).

``token_set_ratio`` follows rapidfuzz's token-set definition (0-1 here). If
``rapidfuzz`` is installed it is used for speed; results are identical in
definition, and tests pin the values of the built-in implementation.
"""
from __future__ import annotations

from difflib import SequenceMatcher

from ai.intelligence.normalize import matching_key

try:  # optional accelerator (approved dependency, not required)
    from rapidfuzz import fuzz as _fuzz  # type: ignore
except Exception:  # pragma: no cover - depends on the environment
    _fuzz = None


def ratio(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def token_set_ratio(a: str, b: str, use_accelerator: bool = False) -> float:
    """Similarity of two names ignoring word order and repeated words (0-1)."""

    if use_accelerator and _fuzz is not None:
        return _fuzz.token_set_ratio(a, b) / 100.0
    ta, tb = set(a.split()), set(b.split())
    if not ta or not tb:
        return 0.0
    inter = " ".join(sorted(ta & tb))
    da = " ".join(sorted(ta - tb))
    db = " ".join(sorted(tb - ta))
    sa = f"{inter} {da}".strip()
    sb = f"{inter} {db}".strip()
    if inter and (not da or not db):
        return 1.0
    return max(ratio(inter, sa) if inter else 0.0, ratio(inter, sb) if inter else 0.0, ratio(sa, sb))


def name_similarity(a: str, b: str) -> float:
    return token_set_ratio(matching_key(a), matching_key(b))


def shingles(text: str, n: int = 5) -> set[str]:
    """Character n-gram shingles (n = 5) of the matching key, spaces collapsed.

    Character shingles keep near-identical rescans together: one OCR-flipped
    character changes at most n shingles out of hundreds, whereas a word
    5-gram scheme loses five of a few dozen shingles per changed word."""

    key = " ".join(matching_key(text).split())
    if len(key) < n:
        return {key} if key else set()
    return {key[i:i + n] for i in range(len(key) - n + 1)}


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def dhash(image, size: int = 8) -> int:
    """Difference hash (64 bits for size 8) of a Pillow image."""

    from PIL import Image

    gray = image.convert("L").resize((size + 1, size), Image.LANCZOS)
    pixels = list(gray.get_flattened_data() if hasattr(gray, "get_flattened_data") else gray.getdata())
    bits = 0
    for row in range(size):
        for col in range(size):
            left = pixels[row * (size + 1) + col]
            right = pixels[row * (size + 1) + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return bits


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")
