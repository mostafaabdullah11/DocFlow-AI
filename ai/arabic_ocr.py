"""Arabic-page OCR corrections (AI-02-C).

Two measured defects of the Tesseract Arabic recognition models are handled
here. Both were diagnosed on the D2 train/dev scans only (never the test
split); see docs/ARABIC_OCR_AI_02_C_FINAL_FIX_REPORT.md.

1. **Dropped digit in Latin numbers.** On an Arabic page Tesseract reads with
   ``ara+eng`` and keeps, per word, the model with the higher score. For Latin
   numbers the ``ara`` model wins and systematically drops the first digit of
   the last group: ``2026-11-19`` is read as ``2026-11-9`` and ``12345`` as
   ``1315``. The ``eng`` model reads the same pixels correctly, and the page has
   already been read with ``eng`` (that pass is what triggers the Arabic
   retry). ``fuse_latin_numbers`` takes the ``eng`` reading of the same box,
   but only when the Arabic reading is the ``eng`` reading with one or two
   characters missing. Any other disagreement is left alone, so the fusion
   cannot invent a value: every replacement is a string Tesseract read at
   that position.

2. **Arabic-Indic digits.** The official ``ara`` models (``tessdata_fast``,
   ``tessdata`` and therefore ``tessdata_best``, which shares the character
   set) contain only ``٠`` and ``١`` of the ten Arabic-Indic digits, so
   amounts printed as ``٣٦٬٩٩٥٫٢٧`` cannot be recognised at all. The numeral
   model ``arnum`` (``ai/models/tessdata/arnum.traineddata``, trained on
   synthetic number lines only, see ``the numeral-model training script``) recognises
   both digit sets and the separators. It is added to the language set of
   Arabic pages (``ara+eng+arnum``) so Tesseract can choose it per word.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

# Bidi marks Tesseract attaches to words on right-to-left lines.
_MARKS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069]")

# A Latin number or identifier: ASCII letters/digits with number punctuation,
# at least one digit (dates, amounts, invoice and order numbers).
_LATIN_NUMBER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9./:,\-]*$")

# Largest number of digits the Arabic model is allowed to have dropped.
MAX_DROPPED_CHARS = 2
# Minimum overlap of the two word boxes (intersection over union).
MIN_BOX_IOU = 0.5


def strip_marks(word: str) -> str:
    return _MARKS.sub("", word)


def is_latin_number(word: str) -> bool:
    bare = strip_marks(word)
    return bool(_LATIN_NUMBER.match(bare)) and any("0" <= ch <= "9" for ch in bare)


def _is_subsequence(short: str, long: str) -> bool:
    remaining = iter(long)
    return all(ch in remaining for ch in short)


def _iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def fuse_latin_numbers(arabic_boxes, english_boxes) -> dict[int, tuple[str, float]]:
    """{index in arabic_boxes: (corrected word, its eng confidence)} for truncated Latin numbers.

    ``arabic_boxes`` and ``english_boxes`` are the word-box dicts of the two
    passes over the same preprocessed page (``ai.ocr_engine``). The corrected
    word keeps the bidi marks of the Arabic-pass word; its confidence is the
    one the ``eng`` model gave that reading.
    """

    replacements: dict[int, tuple[str, float]] = {}

    for index, box in enumerate(arabic_boxes):
        word = box["text"]

        if not is_latin_number(word):
            continue

        best, overlap = None, 0.0
        for other in english_boxes:
            score = _iou(box["bbox"], other["bbox"])
            if score > overlap:
                best, overlap = other, score

        if best is None or overlap < MIN_BOX_IOU or not is_latin_number(best["text"]):
            continue

        bare, english = strip_marks(word), strip_marks(best["text"])
        dropped = Counter(english) - Counter(bare)

        # Only dropped digits are restored: the eng pass also glues the
        # neighbouring label colon or a full stop to a number ('18/09/2026:'),
        # which is not a misreading of the Arabic pass.
        if (0 < sum(dropped.values()) <= MAX_DROPPED_CHARS
                and all("0" <= ch <= "9" for ch in dropped)
                and _is_subsequence(bare, english)):
            replacements[index] = (word.replace(bare, english, 1), best["conf"])

    return replacements


def apply_replacements(text: str, words, replacements: dict[int, tuple[str, float]]) -> str:
    """``text`` (Tesseract's page string) with replaced words substituted in place.

    The page string and the word list come from the same recognition and hold
    the same words in the same order; the string only lacks the isolated
    punctuation that ``clean_ocr_text`` removed and places bidi marks
    differently. Tokens are aligned on their mark-free form; a replaced word
    whose token cannot be aligned is left unchanged.
    """

    if not replacements:
        return text

    keys = [strip_marks(word) for word, _ in words]
    position = 0
    out: list[str] = []
    last = 0

    for match in re.finditer(r"\S+", text):
        token = match.group(0)
        bare = strip_marks(token)
        found = next((i for i in range(position, min(len(keys), position + 4)) if keys[i] == bare), None)

        if found is None:
            continue

        position = found + 1

        if found in replacements:
            new = strip_marks(replacements[found][0])
            out.append(text[last:match.start()])
            out.append(token.replace(bare, new, 1))
            last = match.end()

    out.append(text[last:])
    return "".join(out)


# ----------------------------------------------------------------------
# Numeral model (arnum)
# ----------------------------------------------------------------------

NUMERAL_LANGUAGE = "arnum"
NUMERAL_MODEL = Path(__file__).resolve().parent / "models" / "tessdata" / f"{NUMERAL_LANGUAGE}.traineddata"
_TESSDATA_CACHE: dict[str, str | None] = {}


def system_tessdata_dir(tesseract_cmd: str) -> Path | None:
    """Folder Tesseract loads language models from (TESSDATA_PREFIX or its own report)."""

    prefix = os.getenv("TESSDATA_PREFIX")
    if prefix and Path(prefix).is_dir():
        return Path(prefix)

    try:
        listing = subprocess.run([tesseract_cmd, "--list-langs"], check=False, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None

    match = re.search(r'"(.+?)"', listing.stdout + listing.stderr)
    folder = Path(match.group(1)) if match else None
    return folder if folder is not None and folder.is_dir() else None


def numeral_tessdata_dir(tesseract_cmd: str, languages: tuple[str, ...]) -> str | None:
    """Where Tesseract finds ``languages`` plus the numeral model.

    * ``""``: the numeral model is installed next to the system models, so no
      ``--tessdata-dir`` is needed;
    * a folder path: a private folder under the temp directory, assembled
      once per model version from links (or copies) of the system models and
      the repository's numeral model (Tesseract reads all languages of one
      call from a single folder);
    * None: the numeral model or a requested language is unavailable, and the
      caller reads without it.
    """

    if not NUMERAL_MODEL.is_file():
        return None

    system = system_tessdata_dir(tesseract_cmd)
    if system is None or not all((system / f"{lang}.traineddata").is_file() for lang in languages):
        return None

    if (system / f"{NUMERAL_LANGUAGE}.traineddata").is_file():
        return ""

    digest = hashlib.sha256(NUMERAL_MODEL.read_bytes()).hexdigest()[:16]
    key = f"{system}|{digest}|{'+'.join(languages)}"
    if key in _TESSDATA_CACHE:
        return _TESSDATA_CACHE[key]

    folder = Path(tempfile.gettempdir()) / f"docflow-tessdata-{digest}"
    if os.name == "nt" and " " in str(folder):   # cannot be passed through pytesseract unquoted
        _TESSDATA_CACHE[key] = None
        return None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        sources = {f"{lang}.traineddata": system / f"{lang}.traineddata" for lang in languages}
        sources[f"{NUMERAL_LANGUAGE}.traineddata"] = NUMERAL_MODEL
        for name, source in sources.items():
            target = folder / name
            if target.is_file() and target.stat().st_size == source.stat().st_size:
                continue
            staging = folder / f".{name}.{os.getpid()}.tmp"
            try:
                os.link(source, staging)
            except OSError:
                shutil.copyfile(source, staging)
            os.replace(staging, target)
        result: str | None = str(folder)
    except OSError:
        result = None

    _TESSDATA_CACHE[key] = result
    return result


def tessdata_config(folder: str, windows: bool | None = None) -> str:
    """The ``--tessdata-dir`` option for ``folder`` ('' when the default folder is used).

    pytesseract splits its config string with ``shlex`` (non-POSIX on
    Windows, where quotes would be kept), so a folder is passed with forward
    slashes and quoted only on POSIX systems.
    """

    if not folder:
        return ""
    windows = os.name == "nt" if windows is None else windows
    path = folder.replace("\\", "/")
    return f"--tessdata-dir {path}" if windows else f"--tessdata-dir '{path}'"
