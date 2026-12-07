
"""OCR engine for extracting text from document images."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

import pytesseract
from PIL import Image

from ai.preprocessing import preprocess_image


# Characters that Tesseract produces for dust, specks and scan edges. A token
# made only of these is never business content.
_NOISE_CHARS = frozenset(".,;:'\"`’‘“”«»~_|^*•·¦°©®")

# Dashes and '=' are meaningful inside a line ('Qty - Price') but never at its
# very start or end, where they are scan edges or bullets.
_EDGE_NOISE_CHARS = frozenset("-–—−‒―=")
_TOKEN = re.compile(r"(\s*)(\S+)")


def _is_noise(token: str) -> bool:
    return all(char in _NOISE_CHARS for char in token)


def _is_edge_noise(token: str) -> bool:
    return all(char in _NOISE_CHARS | _EDGE_NOISE_CHARS for char in token)


def _clean_line(line: str) -> str:
    """One cleaning pass over a single line; returns it unchanged if clean."""

    tokens = [match.groups() for match in _TOKEN.finditer(line)]
    kept: list[str] = []
    previous = ""
    label_colon_seen = False
    removed = False

    for position, (space, token) in enumerate(tokens):
        at_edge = position == 0 or position == len(tokens) - 1

        if _is_noise(token):
            following = [t for _, t in tokens[position + 1:]]
            label_colon = (
                token == ":"
                and not label_colon_seen
                and previous[-1:].isalpha()
                and (not following or not all(map(_is_noise, following)))
            )

            if not label_colon:
                removed = True
                continue

            label_colon_seen = True

        elif at_edge and len(tokens) > 1 and _is_edge_noise(token):
            removed = True
            continue

        elif token.endswith(":"):
            label_colon_seen = True

        kept.append(space + token)
        previous = token

    return "".join(kept).strip() if removed else line


def clean_ocr_text(text: str) -> str:
    """Remove isolated punctuation tokens that scan noise leaves in OCR output.

    'Subtotal: 250.00 .' -> 'Subtotal: 250.00'
    ': VAT: 35.00'       -> 'VAT: 35.00'
    '- Total: 441.00'    -> 'Total: 441.00'

    Only whitespace-separated tokens made entirely of noise characters are
    dropped, so '250.00', 'Co.' and 'INV-1' are untouched. Dashes and '=' are
    dropped only at the start or end of a line. A lone ':' is kept when it is
    the line's first label separator, because OCR often renders 'Currency : AED'
    or 'Vendor :': it must follow a word and be followed by content or end the
    line. Lines without noise are returned unchanged, including their spacing.
    """

    cleaned: list[str] = []

    for line in text.splitlines():
        # Removing a token can expose a new line edge, so repeat until stable.
        for _ in range(3):
            shorter = _clean_line(line)

            if shorter == line:
                break

            line = shorter

        cleaned.append(line)

    return "\n".join(cleaned)


def _configure_tesseract() -> None:
    """Find the installed Tesseract executable."""

    custom_path = os.getenv("TESSERACT_CMD")

    if custom_path:
        pytesseract.pytesseract.tesseract_cmd = custom_path
        return

    detected_path = shutil.which("tesseract")

    if detected_path:
        pytesseract.pytesseract.tesseract_cmd = detected_path
        return

    windows_path = Path(
        r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    )

    if windows_path.is_file():
        pytesseract.pytesseract.tesseract_cmd = str(windows_path)


def extract_text_from_image(
    image: Image.Image,
    language: str = "eng",
    use_preprocessing: bool = True,
) -> str:
    """Extract text from a Pillow image using Tesseract.

    Args:
        image: Input document image.
        language: Installed Tesseract language code.
        use_preprocessing: Whether to clean the image first.

    Returns:
        Recognized text as a string.
    """

    if not isinstance(image, Image.Image):
        raise TypeError("Expected a Pillow Image")

    _configure_tesseract()

    processed_image = (
        preprocess_image(image)
        if use_preprocessing
        else image
    )

    try:
        text = pytesseract.image_to_string(
            processed_image,
            lang=language,
            config="--psm 6",
            timeout=30,
        )

    except pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError(
            "Tesseract OCR is not installed or cannot be found"
        ) from exc

    except RuntimeError as exc:
        raise RuntimeError(
            f"OCR processing failed: {exc}"
        ) from exc

    return clean_ocr_text(text).strip()


# ----------------------------------------------------------------------
# Per-word OCR confidence
# ----------------------------------------------------------------------

def extract_words_with_confidence(
    image: Image.Image,
    language: str = "eng",
    use_preprocessing: bool = True,
) -> list[tuple[str, float]]:
    """(word, Tesseract confidence 0-100) for every recognized word.

    Runs Tesseract a second time on the same preprocessed image. The confidence
    is the engine's own estimate, not a calibrated probability.
    """

    if not isinstance(image, Image.Image):
        raise TypeError("Expected a Pillow Image")

    _configure_tesseract()

    processed_image = (
        preprocess_image(image)
        if use_preprocessing
        else image
    )

    data = pytesseract.image_to_data(
        processed_image,
        lang=language,
        config="--psm 6",
        timeout=30,
        output_type=pytesseract.Output.DICT,
    )

    words: list[tuple[str, float]] = []

    for text, confidence in zip(data["text"], data["conf"]):
        word = str(text).strip()

        try:
            score = float(confidence)
        except (TypeError, ValueError):
            continue

        if word and score >= 0:
            words.append((word, score))

    return words


def build_confidence_index(words: list[tuple[str, float]]) -> dict[str, float]:
    """word -> best confidence among its occurrences.

    The best occurrence is used because a value that was read confidently
    somewhere on the page exists as that exact string. Plain amounts are also
    indexed under their canonical form, so '1.234,50' is found as '1234.50'.
    """

    from ai.rules_extractor import canonical_date, canonical_money

    index: dict[str, float] = {}

    def put(key: str | None, score: float) -> None:
        if key:
            index[key] = max(score, index.get(key, -1.0))

    for word, score in words:
        put(word, score)
        put(canonical_money(word), score)
        put(canonical_date(word), score)

    return index


def field_ocr_confidence(value: str, index: dict[str, float]) -> float | None:
    """Lowest OCR confidence among the words of `value`, or None if unknown.

    Words that cannot be located on the page (normalized dates, rewritten
    amounts) are ignored: nothing is inferred about them.
    """

    keys = [value] if value in index else value.split()
    found = [index[key] for key in keys if key in index]

    return min(found) if found else None
