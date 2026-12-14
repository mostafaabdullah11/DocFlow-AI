"""Arabic-page OCR corrections (AI-02-C).

Measured defects of the Tesseract Arabic recognition models are handled
here. All were diagnosed and every threshold was chosen on the D2 train/dev
scans and a separate synthetic development pool (train/dev templates only),
never on the D2 test split; see docs/ARABIC_OCR_AI_02_C_FINAL_FIX_REPORT.md.

1. **Arabic-Indic digits.** The official ``ara`` models (``tessdata_fast``,
   ``tessdata`` and therefore ``tessdata_best``, which shares the character
   set) contain only ``٠`` and ``١`` of the ten Arabic-Indic digits, so
   amounts printed as ``٣٦٬٩٩٥٫٢٧`` cannot be recognised at all. The numeral
   model ``arnum`` (``ai/models/tessdata/arnum.traineddata``, trained on

=======
   synthetic number lines only, see ``ai/models/tessdata/README.md``) recognises

   both digit sets and the separators. It is added to the language set of
   Arabic pages (``ara+eng+arnum``) so Tesseract can choose it per word.

2. **Split Arabic-digit amounts** (``merge_split_numbers``). Wide digit side
   bearings make Tesseract cut one amount into several words; neighbours
   closer than MAX_SPLIT_GAP line heights are joined, and an unambiguous
   digit grouping fixes mixed-up ``٫`` / ``٬`` separators.

3. **Latin numbers misread by the Arabic models** (``fuse_latin_numbers``).
   Tesseract keeps, per word, the model with the higher score. For Latin
   numbers the ``ara`` model often wins and drops the first digit of the
   last group (``2026-11-19`` read as ``2026-11-9``), or writes digits for
   letters it does not know (``20-2026-6085`` for ``PO-2026-6085``). The
   page has already been read with ``eng`` (that pass triggers the Arabic
   retry), so the ``eng`` reading of the same box is taken, but only for
   these two exact patterns. Every replacement is a string Tesseract read at
   that position; nothing is invented.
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

ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"
# Number separators as OCR returns them on Arabic pages: Arabic decimal and
# thousands separators and their ASCII look-alikes.
_SEPARATORS = "٫٬,."
_SEPARATOR_SPLIT = re.compile("[٫٬,.]")

# Largest number of digits the Arabic model is allowed to have dropped.
MAX_DROPPED_CHARS = 2
# Minimum horizontal overlap of the two word boxes, relative to the narrower.
MIN_BOX_OVERLAP = 0.6
# Two Arabic-digit words closer than this (in line heights) are one number
# that Tesseract split at a wide glyph gap. Measured on train/dev and the
# development pool: split numbers 0.0-0.9, separate numbers 1.5 and more.
MAX_SPLIT_GAP = 1.0

# An edit of one word of the Arabic pass: (new text, confidence, new box or
# None). An empty text removes the word (it was merged into its neighbour).
Edit = tuple[str, float, tuple | None]


def strip_marks(word: str) -> str:
    return _MARKS.sub("", word)


def is_latin_number(word: str) -> bool:
    bare = strip_marks(word)
    return bool(_LATIN_NUMBER.match(bare)) and any("0" <= ch <= "9" for ch in bare)


def is_arabic_number(word: str) -> bool:
    """Arabic-Indic digits with number separators only (an amount or a plain number)."""

    bare = strip_marks(word)
    return (bool(bare) and all(ch in ARABIC_DIGITS or ch in _SEPARATORS for ch in bare)
            and any(ch in ARABIC_DIGITS for ch in bare))


def _is_subsequence(short: str, long: str) -> bool:
    remaining = iter(long)
    return all(ch in remaining for ch in short)


def _same_place(a, b) -> float:
    """Horizontal overlap relative to the narrower box, 0 when not on the same line."""

    height = min(a[3] - a[1], b[3] - b[1])
    iy = min(a[3], b[3]) - max(a[1], b[1])
    if height <= 0 or iy < 0.5 * height:
        return 0.0
    width = min(a[2] - a[0], b[2] - b[0])
    ix = min(a[2], b[2]) - max(a[0], b[0])
    return max(0.0, ix) / width if width > 0 else 0.0


def _dropped_digits(arabic: str, english: str) -> bool:
    """The Arabic reading is the English one with one or two digits missing.

    Only dropped digits count: the eng pass also glues the neighbouring label
    colon or a full stop to a number ('18/09/2026:'), which is not a
    misreading of the Arabic pass.
    """

    dropped = Counter(english) - Counter(arabic)
    return (0 < sum(dropped.values()) <= MAX_DROPPED_CHARS
            and all("0" <= ch <= "9" for ch in dropped)
            and _is_subsequence(arabic, english))


def _letters_replaced(arabic: str, english: str) -> bool:
    """The Arabic reading has digits exactly where the English one has Latin letters.

    The ``ara`` character set holds two Latin letters and the numeral model
    none, so a word they read without letters cannot be right where the
    English model, which knows the alphabet, reads letters ('20-2026-6085'
    for 'PO-2026-6085'). Same length, and every differing position is a
    letter of the English reading's leading prefix and a digit in the Arabic one.
    """

    if len(arabic) != len(english) or arabic == english or any(ch.isalpha() for ch in arabic):
        return False
    # Only a leading letter prefix ('PO', 'INV'): a letter inside a digit run
    # ('2O26') is the English model misreading a zero, not the other way round.
    prefix = len(english) - len(english.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"))
    return all(a == e or (i < prefix and a.isdigit()) for i, (a, e) in enumerate(zip(arabic, english)))


def fuse_latin_numbers(arabic_boxes, english_boxes) -> dict[int, Edit]:
    """Edits restoring Latin numbers the Arabic models misread, from the English pass.

    Two measured defects are corrected: digits the ``ara`` model dropped
    (``_dropped_digits``) and Latin letters it replaced by digits
    (``_letters_replaced``).

    ``arabic_boxes`` and ``english_boxes`` are the word-box dicts of the two
    passes over the same preprocessed page (``ai.ocr_engine``). A truncated
    reading covers only part of the glyphs, so the boxes are compared by
    their overlap relative to the narrower box, on the same line. An
    English word that would correct two Arabic-pass words is not used. The
    corrected word keeps the bidi marks of the Arabic-pass word; its
    confidence is the one the ``eng`` model gave that reading.
    """

    candidates: dict[int, tuple[int, str, float]] = {}

    for index, box in enumerate(arabic_boxes):
        word = box["text"]

        if not is_latin_number(word):
            continue

        best, overlap = None, 0.0
        for position, other in enumerate(english_boxes):
            score = _same_place(box["bbox"], other["bbox"])
            if score > overlap:
                best, overlap = position, score

        if best is None or overlap < MIN_BOX_OVERLAP or not is_latin_number(english_boxes[best]["text"]):
            continue

        bare, english = strip_marks(word), strip_marks(english_boxes[best]["text"])

        if _dropped_digits(bare, english) or _letters_replaced(bare, english):
            candidates[index] = (best, word.replace(bare, english, 1), english_boxes[best]["conf"])

    used = Counter(source for source, _, _ in candidates.values())
    return {index: (text, conf, None) for index, (source, text, conf) in candidates.items() if used[source] == 1}


def regroup_arabic_amount(word: str) -> str:
    """``word`` with its separators rewritten when the digit grouping leaves no doubt.

    An amount has at most one decimal separator, and Arabic thousands and
    decimal separators (``٬`` ``٫``) look alike in print, so OCR mixes them up
    (``١٫٨٢٦٫٨٢``). With two or more separators, a first group of 1-3
    digits, middle groups of exactly 3 and a last group of 2, the number can
    only be ``١٬٨٢٦٫٨٢``. Anything else is returned unchanged.
    """

    if not is_arabic_number(word):
        return word

    bare = strip_marks(word)
    groups = _SEPARATOR_SPLIT.split(bare)

    if (len(groups) < 3 or not 1 <= len(groups[0]) <= 3 or len(groups[-1]) != 2
            or any(len(group) != 3 for group in groups[1:-1])):
        return word

    return word.replace(bare, "٬".join(groups[:-1]) + "٫" + groups[-1], 1)


def merge_split_numbers(arabic_boxes) -> dict[int, Edit]:
    """Edits joining Arabic-digit numbers that Tesseract split into several words.

    Arabic-Indic digits have wide side bearings, so the page segmentation
    sometimes cuts one amount into two or three words (``١ ١٬٩ ٥٥٫٧٠`` for
    ``١١٬٩٥٥٫٧٠``), and the extractor then reads only the last piece.
    Neighbouring words of the same line that are both Arabic-digit numbers
    and closer than MAX_SPLIT_GAP line heights are joined left to right
    (numbers read left to right in Arabic text too). The joined word gets
    the union box and the lowest confidence of its pieces, and its
    separators are regrouped (``regroup_arabic_amount``). Isolated Arabic-
    digit words only get the regrouping.
    """

    edits: dict[int, Edit] = {}
    groups: list[list[int]] = []

    for index, box in enumerate(arabic_boxes):
        if not is_arabic_number(box["text"]):
            continue
        if groups and groups[-1][-1] == index - 1:
            previous = arabic_boxes[index - 1]
            left, right = sorted((previous["bbox"], box["bbox"]), key=lambda b: b[0])
            height = max(box["bbox"][3] - box["bbox"][1], previous["bbox"][3] - previous["bbox"][1])
            if (previous["line"] == box["line"] and height > 0
                    and (right[0] - left[2]) / height < MAX_SPLIT_GAP):
                groups[-1].append(index)
                continue
        groups.append([index])

    for group in groups:
        pieces = sorted((arabic_boxes[i] for i in group), key=lambda b: b["bbox"][0])
        first = arabic_boxes[group[0]]
        bare = "".join(strip_marks(piece["text"]) for piece in pieces)
        text = regroup_arabic_amount(first["text"].replace(strip_marks(first["text"]), bare, 1))

        if len(group) == 1:
            if text != first["text"]:
                edits[group[0]] = (text, first["conf"], None)
            continue

        bbox = (min(p["bbox"][0] for p in pieces), min(p["bbox"][1] for p in pieces),
                max(p["bbox"][2] for p in pieces), max(p["bbox"][3] for p in pieces))
        edits[group[0]] = (text, min(p["conf"] for p in pieces), bbox)
        for other in group[1:]:
            edits[other] = ("", first["conf"], None)

    return edits


def apply_edits(text: str, words, boxes, edits: dict[int, Edit]):
    """(text, words, boxes) with ``edits`` applied to all three consistently.

    The page string and the word list come from the same recognition and hold
    the same words in the same order; the string only lacks the isolated
    punctuation that ``clean_ocr_text`` removed and places bidi marks
    differently. Tokens are aligned on their mark-free form. A removed word
    disappears from the string together with the space before it. An edit
    whose token cannot be aligned changes the words and boxes but not the
    string.
    """

    if not edits:
        return text, words, boxes

    keys = [strip_marks(word) for word, _ in words]
    position, last = 0, 0
    out: list[str] = []

    for match in re.finditer(r"\S+", text):
        token = match.group(0)
        bare = strip_marks(token)
        found = next((i for i in range(position, min(len(keys), position + 4)) if keys[i] == bare), None)

        if found is None:
            continue

        position = found + 1

        if found in edits:
            new = strip_marks(edits[found][0])
            if new:
                out.append(text[last:match.start()])
                out.append(token.replace(bare, new, 1))
            else:   # merged into the previous word: drop it and the space before it
                out.append(text[last:match.start()].rstrip(" \t"))
            last = match.end()

    out.append(text[last:])

    new_words, new_boxes = [], []
    for index, (pair, box) in enumerate(zip(words, boxes)):
        if index not in edits:
            new_words.append(pair)
            new_boxes.append(box)
            continue
        new_text, conf, bbox = edits[index]
        if not new_text:
            continue
        new_words.append((new_text, conf))
        new_boxes.append({**box, "text": new_text, "conf": conf, "bbox": bbox or box["bbox"]})

    return "".join(out), tuple(new_words), tuple(new_boxes)


def correct_arabic_page(text: str, words, boxes, english_boxes, *, fuse: bool = True, merge: bool = True):
    """(text, words, boxes) of an Arabic-pass page after the measured corrections.

    ``merge``: split Arabic-digit numbers are joined and their separators
    regrouped. ``fuse``: Latin numbers the Arabic model truncated are restored
    from the English pass. The two touch disjoint words (Arabic-digit versus
    Latin tokens). Nothing is changed when the word list and the boxes are
    not aligned.
    """

    if not boxes or len(boxes) != len(words):
        return text, words, boxes

    edits: dict[int, Edit] = {}
    if merge:
        edits.update(merge_split_numbers(boxes))
    if fuse and english_boxes:
        edits.update(fuse_latin_numbers(boxes, english_boxes))
    return apply_edits(text, words, boxes, edits)


# ----------------------------------------------------------------------
# Repository models: the pinned Arabic model and the numeral model
# ----------------------------------------------------------------------

MODELS_DIR = Path(__file__).resolve().parent / "models" / "tessdata"
NUMERAL_LANGUAGE = "arnum"
NUMERAL_MODEL = MODELS_DIR / f"{NUMERAL_LANGUAGE}.traineddata"
# The Arabic recognition model the measurements were made with: the standard
# tessdata 'ara' (4.00.00alpha:ara:best2int20180322, the integer build of
# tessdata_best). It replaces the system's 'ara' on Arabic pages, so the
# result does not depend on the variant a distribution installs (the Debian
# and Ubuntu 'tesseract-ocr-ara' package is tessdata_fast, measured lower).
ARABIC_MODEL = MODELS_DIR / "ara.traineddata"
_TESSDATA_CACHE: dict[str, tuple[str, bool] | None] = {}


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


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def arabic_tessdata_dir(tesseract_cmd: str, languages: tuple[str, ...],
                        numeral: bool = True) -> tuple[str, bool] | None:
    """(``--tessdata-dir`` folder, numeral model included) for the Arabic pass, or None.

    Arabic OCR is available only when the system provides every language in
    ``languages`` (the deployment installs ``ara``); otherwise None, and the
    caller keeps its existing behaviour, including ``OCR_LANGUAGE_MISSING``.
    On top of the system models the repository's ``ara`` (ARABIC_MODEL)
    replaces the system's, and with ``numeral`` the numeral model is added.

    * folder ``""``: the system folder already holds identical copies;
    * a folder path: a private folder under the temp directory, assembled once
      per model set from links (or copies), since Tesseract reads all
      languages of one call from a single folder;
    * None: no repository model applies, or a language is unavailable, so the
      caller reads with the system models as before.
    """

    system = system_tessdata_dir(tesseract_cmd)
    if system is None or not all((system / f"{lang}.traineddata").is_file() for lang in languages):
        return None

    sources = {f"{lang}.traineddata": system / f"{lang}.traineddata" for lang in languages}
    if "ara" in languages and ARABIC_MODEL.is_file():
        sources["ara.traineddata"] = ARABIC_MODEL
    with_numeral = numeral and NUMERAL_MODEL.is_file()
    if with_numeral:
        sources[f"{NUMERAL_LANGUAGE}.traineddata"] = NUMERAL_MODEL
    if all(source.parent == system for source in sources.values()):
        return None

    key = f"{system}|{'+'.join(languages)}|{with_numeral}|{ARABIC_MODEL}|{NUMERAL_MODEL}"
    if key in _TESSDATA_CACHE:
        return _TESSDATA_CACHE[key]

    hashes = {name: _sha256(source) for name, source in sorted(sources.items())}
    if all((system / name).is_file() and _sha256(system / name) == digest for name, digest in hashes.items()):
        _TESSDATA_CACHE[key] = ("", with_numeral)
        return _TESSDATA_CACHE[key]

    digest = hashlib.sha256("|".join(f"{n}:{h}" for n, h in hashes.items()).encode()).hexdigest()[:16]
    folder = Path(tempfile.gettempdir()) / f"docflow-tessdata-{digest}"
    if os.name == "nt" and " " in str(folder):   # cannot be passed through pytesseract unquoted
        _TESSDATA_CACHE[key] = None
        return None
    try:
        folder.mkdir(parents=True, exist_ok=True)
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
        result: tuple[str, bool] | None = (str(folder), with_numeral)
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
