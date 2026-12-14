
"""OCR engine for extracting text from document images."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

import pytesseract
from PIL import Image

from ai.errors import OCR_FAILED, OCR_TIMEOUT, OCR_UNAVAILABLE, OCRError
from ai.preprocessing import preprocess_image

# Seconds Tesseract may spend on one page image before it is stopped.
DEFAULT_OCR_TIMEOUT_SECONDS = 30


def ocr_timeout_seconds() -> int:
    value = os.getenv("DOCFLOW_OCR_TIMEOUT_SECONDS", "").strip()

    return int(value) if value.isdigit() and int(value) > 0 else DEFAULT_OCR_TIMEOUT_SECONDS


def _ocr_error(exc: BaseException) -> OCRError:
    """Map a pytesseract failure to a typed OCRError with a stable code."""

    if isinstance(exc, pytesseract.TesseractNotFoundError):
        return OCRError(
            "Tesseract OCR is not installed or cannot be found", OCR_UNAVAILABLE
        )

    code = OCR_TIMEOUT if "timeout" in str(exc).lower() else OCR_FAILED

    return OCRError(f"OCR processing failed: {exc}", code)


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


def _config(tessdata_dir: str) -> str:
    """Tesseract options: page segmentation mode 6, plus a model folder when one is given."""

    from ai.arabic_ocr import tessdata_config

    extra = tessdata_config(tessdata_dir)
    return f"--psm 6 {extra}" if extra else "--psm 6"


def extract_text_from_image(
    image: Image.Image,
    language: str = "eng",
    use_preprocessing: bool = True,
    tessdata_dir: str = "",
) -> str:
    """Extract text from a Pillow image using Tesseract.

    Args:
        image: Input document image.
        language: Installed Tesseract language code.
        use_preprocessing: Whether to clean the image first.

    Returns:
        Recognized text as a string.

    Raises:
        OCRError (a RuntimeError) with code OCR_UNAVAILABLE when Tesseract is
        not installed, OCR_TIMEOUT when it exceeds the time limit, and
        OCR_FAILED for any other engine failure.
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
            config=_config(tessdata_dir),
            timeout=ocr_timeout_seconds(),
        )

    except (pytesseract.TesseractNotFoundError, RuntimeError) as exc:
        raise _ocr_error(exc) from exc

    return clean_ocr_text(text).strip()


# ----------------------------------------------------------------------
# Per-word OCR confidence
# ----------------------------------------------------------------------

def extract_words_with_confidence(
    image: Image.Image,
    language: str = "eng",
    use_preprocessing: bool = True,
    boxes_out: list | None = None,
    tessdata_dir: str = "",
) -> list[tuple[str, float]]:
    """(word, Tesseract confidence 0-100) for every recognized word.

    Runs Tesseract a second time on the same preprocessed image. The confidence
    is the engine's own estimate, not a calibrated probability.

    ``boxes_out`` (AI-02, contract v2): when a list is given, the same
    Tesseract call also appends one dict per word with its box normalized to
    the processed page (0-1, origin top-left) and its line key, so evidence
    needs no extra OCR pass. See ``ai.layout``.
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
        data = pytesseract.image_to_data(
            processed_image,
            lang=language,
            config=_config(tessdata_dir),
            timeout=ocr_timeout_seconds(),
            output_type=pytesseract.Output.DICT,
        )
    except (pytesseract.TesseractNotFoundError, RuntimeError) as exc:
        raise _ocr_error(exc) from exc

    words: list[tuple[str, float]] = []
    width, height = processed_image.size

    for index, (text, confidence) in enumerate(zip(data["text"], data["conf"])):
        word = str(text).strip()

        try:
            score = float(confidence)
        except (TypeError, ValueError):
            continue

        if word and score >= 0:
            words.append((word, score))

            if boxes_out is not None and width and height:
                left, top = data["left"][index], data["top"][index]
                right, bottom = left + data["width"][index], top + data["height"][index]
                boxes_out.append({
                    "text": word,
                    "conf": score,
                    "bbox": (
                        round(max(0.0, left / width), 5),
                        round(max(0.0, top / height), 5),
                        round(min(1.0, right / width), 5),
                        round(min(1.0, bottom / height), 5),
                    ),
                    "line": (
                        data["block_num"][index],
                        data["par_num"][index],
                        data["line_num"][index],
                    ),
                })

    return words


# ----------------------------------------------------------------------
# Languages and script detection (AI-02-C)
# ----------------------------------------------------------------------

_LANGUAGE_CACHE: dict[str, frozenset[str]] = {}


def installed_languages() -> frozenset[str]:
    """Tesseract language packs that are installed (empty if Tesseract is missing)."""

    _configure_tesseract()
    key = str(pytesseract.pytesseract.tesseract_cmd)

    if key not in _LANGUAGE_CACHE:
        try:
            _LANGUAGE_CACHE[key] = frozenset(pytesseract.get_languages(config=""))
        except Exception:
            _LANGUAGE_CACHE[key] = frozenset()

    return _LANGUAGE_CACHE[key]


def detect_script(image: Image.Image) -> str | None:
    """Dominant script of a page image ('Latin', 'Arabic', ...) via Tesseract OSD.

    Needs only ``osd.traineddata``, so Arabic pages are recognised even when
    the Arabic recognition model is not installed. None when OSD is unavailable
    or fails (e.g. too little text).
    """

    _configure_tesseract()

    if "osd" not in installed_languages():
        return None

    try:
        info = pytesseract.image_to_osd(
            preprocess_image(image), config="--psm 0", timeout=ocr_timeout_seconds(),
            output_type=pytesseract.Output.DICT,
        )
    except Exception:
        return None

    script = info.get("script")
    return str(script) if script else None


def ocr_languages_for(script: str | None, installed: frozenset[str] | None = None) -> tuple[str, str | None]:
    """(Tesseract language string, missing language or None) for a detected script.

    Latin or unknown -> 'eng'. Arabic -> 'ara+eng' when the Arabic model is
    installed, otherwise 'eng' plus the missing code 'ara' so the caller can
    flag the page instead of silently returning wrong text.
    """

    installed = installed_languages() if installed is None else installed

    if script == "Arabic":
        if "ara" in installed:
            return ("ara+eng" if "eng" in installed else "ara"), None
        return "eng", "ara"

    return "eng", None


# Bidi control marks (LRM, RLM, embeddings, isolates).
_BIDI_MARKS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069]")

# Arabic-Indic digits and the Arabic decimal and thousands separators.
_ARABIC_NUMBER_CHARS = frozenset("٠١٢٣٤٥٦٧٨٩٫٬")


def build_confidence_index(words: list[tuple[str, float]]) -> dict[str, float]:
    """word -> best confidence among its occurrences.

    The best occurrence is used because a value that was read confidently
    somewhere on the page exists as that exact string. Plain amounts are also
    indexed under their canonical form, so '1.234,50' is found as '1234.50'.
    """

    from ai.intelligence.normalize import normalize_text
    from ai.rules_extractor import canonical_date, canonical_money

    index: dict[str, float] = {}

    def put(key: str | None, score: float) -> None:
        if key:
            index[key] = max(score, index.get(key, -1.0))

    for word, score in words:
        # Bidi marks Tesseract attaches to words on right-to-left lines are
        # not part of the value ('INV-1' plus a right-to-left mark is the word 'INV-1').
        word = _BIDI_MARKS.sub("", word)
        put(word, score)
        put(canonical_money(word), score)
        put(canonical_date(word), score)

        # AI-02-C: a value printed in Arabic-Indic digits ('٣٦٬٩٩٥٫٢٧') is
        # extracted in ASCII ('36995.27'); without this its OCR confidence was
        # never found, so an unsure read of such a value was not flagged.
        if _ARABIC_NUMBER_CHARS.intersection(word):
            ascii_word = normalize_text(word)
            put(canonical_money(ascii_word), score)
            put(canonical_date(ascii_word), score)

    return index


def field_ocr_confidence(value: str, index: dict[str, float]) -> float | None:
    """Lowest OCR confidence among the words of `value`, or None if unknown.

    Words that cannot be located on the page (normalized dates, rewritten
    amounts) are ignored: nothing is inferred about them.
    """

    keys = [value] if value in index else value.split()
    found = [index[key] for key in keys if key in index]

    return min(found) if found else None


# Punctuation OCR glues to the edge of a word ('Adapter,', '(50'); the
# extracted value is cleaned the same way, so it is ignored when matching.
_WORD_EDGE = ".,;:_-|'\"`~()[]{}"


def _bare(word: str) -> str:
    return _BIDI_MARKS.sub("", word).strip(_WORD_EDGE)


def sequence_ocr_confidence(
    value: str,
    words: list[tuple[str, float]] | tuple[tuple[str, float], ...],
    max_gap: int = 4,
) -> float | None:
    """OCR confidence of `value` at the place it was actually read, or None.

    ``words`` are (word, confidence) in reading order. The value's words are
    looked for as one run in that order (up to ``max_gap`` other words between
    two of them: a wrapped description continues after the row's numbers).
    The score of an occurrence is its weakest word; with several occurrences
    the best one counts. Unlike field_ocr_confidence, a common word read well
    elsewhere on the page ('a', 'Box') cannot vouch for a misread here.
    """

    tokens = [_bare(token) for token in value.split()]
    tokens = [token for token in tokens if token]
    sequence = [(_bare(word), score) for word, score in words]

    if not tokens:
        return None

    best: float | None = None

    for start, (word, score) in enumerate(sequence):
        if word != tokens[0]:
            continue

        scores, position = [score], start

        for token in tokens[1:]:
            window = range(position + 1, min(len(sequence), position + 2 + max_gap))
            match = next((index for index in window if sequence[index][0] == token), None)

            if match is None:
                break

            scores.append(sequence[match][1])
            position = match
        else:
            weakest = min(scores)
            best = weakest if best is None else max(best, weakest)

    return best
