"""Train the Arabic/Latin numeral OCR model ``arnum`` (AI-02-C).

    python ai-eval/train_arnum.py --work <scratch folder>          # full run (about 1-2 h on CPU)
    python ai-eval/train_arnum.py --work <scratch folder> --install  # also copy the model into ai/models/tessdata

Why: the official Tesseract ``ara`` models (tessdata_fast, tessdata and
tessdata_best share one character set) contain only two of the ten
Arabic-Indic digits (٠ and ١). Amounts printed as ``٣٦٬٩٩٥٫٢٧`` cannot be
recognised by any of them. ``arnum`` is a small LSTM model that knows both
digit sets and the number separators (, . / - ٫ ٬). It is loaded next to
``ara`` and ``eng`` (``ara+eng+arnum``), and Tesseract keeps it only for the
words it reads better than the other two models.

Training data: synthetic one-line images of random numbers (amounts, dates,
integers) drawn in 11 Windows system fonts and the committed Noto Naskh
Arabic font, with generic scan degradation (tilt, blur, noise, JPEG) and,
for 70% of the lines, the production preprocessing (upscale, median, Otsu).
No dataset document, layout, ground-truth label or value is used: the
model never sees D0-D3. The line images and texts are fully determined by
the seeds below; ``lstmtraining`` itself is not guaranteed to be bit-for-bit
reproducible. The shipped model (SHA-256 in docs/ai/arabic.md) was trained
on these lines in segments continued from checkpoints (6k, 30k, 60k, 100k
iterations), so a fresh run gives an equivalent, not byte-identical, model.

Steps (all local, no network):
1. render the lines and their ground-truth text;
2. write the character set (unicharset), an identity recoder and a starter
   traineddata container (``combine_lang_model`` is not needed);
3. convert each line to Tesseract's ``.lstmf`` training format
   (``tesseract <png> <base> --psm 13 lstm.train``);
4. ``lstmtraining`` from scratch, then ``--stop_training --convert_to_int``;
5. the version component is set to VERSION.

Requires the Tesseract training tool ``lstmtraining`` (shipped with the
Windows installer and the ``tesseract-ocr`` Debian/Ubuntu packages).
"""
from __future__ import annotations

import argparse
import io
import os
import random
import shutil
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TARGET = ROOT / "ai" / "models" / "tessdata" / "arnum.traineddata"
NOTO = HERE / "fonts" / "NotoNaskhArabic-Regular.ttf"

AR = "٠١٢٣٤٥٦٧٨٩"
WINDOWS_FONTS = ("arial", "arialbd", "times", "timesbd", "tahoma", "tahomabd", "segoeui", "segoeuib",
                 "cour", "courbd", "micross")
NET_SPEC = "[1,36,0,1 Ct3,3,16 Mp3,3 Lfys48 Lfx96 Lrx96 Lfx192 O1c{outputs}]"
TRAIN_LINES, EVAL_LINES = 6000, 400
TRAIN_SEED, EVAL_SEED = 11, 9973
VERSION = "docflow-arnum:1.0"


# ---------------------------------------------------------------------------
# 1. Synthetic lines
# ---------------------------------------------------------------------------

def _arabic_digits(text: str) -> str:
    return "".join(AR[int(c)] if c.isdigit() else c for c in text)


def _money(rng: random.Random) -> str:
    value = round(10 ** rng.uniform(-1, 6.2), 2)
    whole, frac = f"{value:,.2f}".split(".")
    style = rng.random()
    if style < 0.40:
        return _arabic_digits(whole.replace(",", "٬") + "٫" + frac)   # Arabic separators
    if style < 0.60:
        return _arabic_digits(f"{whole}.{frac}")                       # Arabic digits, ASCII separators
    if style < 0.70:
        return _arabic_digits(whole.replace(",", ".") + "," + frac)
    if style < 0.88:
        return f"{whole}.{frac}"
    return whole.replace(",", ".") + "," + frac


def _date(rng: random.Random) -> str:
    y, m, d = rng.randint(2019, 2031), rng.randint(1, 12), rng.randint(1, 31)
    text = rng.choice([f"{y}-{m:02d}-{d:02d}", f"{d:02d}/{m:02d}/{y}", f"{d}/{m}/{y}", f"{y}/{m:02d}/{d:02d}"])
    return _arabic_digits(text) if rng.random() < 0.6 else text


def _integer(rng: random.Random) -> str:
    text = str(rng.choice([rng.randint(0, 99), rng.randint(100, 9999), rng.randint(2019, 2031)]))
    return _arabic_digits(text) if rng.random() < 0.65 else text


def line_text(rng: random.Random) -> str:
    parts = [rng.choice([_money, _money, _date, _integer])(rng) for _ in range(rng.choice([1, 1, 1, 2, 3]))]
    return " ".join(parts)


def render_line(rng: random.Random, text: str, font_path: str, production: bool) -> Image.Image:
    font = ImageFont.truetype(font_path, rng.randint(15, 34))
    left, top, right, bottom = font.getbbox(text)
    pad = rng.randint(3, 12)
    image = Image.new("L", (right - left + 2 * pad, bottom - top + 2 * pad), 255)
    ImageDraw.Draw(image).text((pad - left, pad - top), text, font=font, fill=rng.randint(0, 70))
    if rng.random() < 0.8:
        image = image.rotate(rng.uniform(-1.2, 1.2), resample=Image.BICUBIC, expand=True, fillcolor=255)
    if rng.random() < 0.6:
        image = image.filter(ImageFilter.GaussianBlur(rng.choice([0.3, 0.5, 0.7])))
    pixels = np.asarray(image, dtype=np.float32)
    noise = np.random.default_rng(rng.randint(0, 2**31)).normal(0, rng.uniform(0, 12), pixels.shape)
    image = Image.fromarray(np.clip(pixels + noise, 0, 255).astype(np.uint8))
    if rng.random() < 0.7:
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=rng.choice([50, 65, 80, 90]))
        image = Image.open(buffer).convert("L")
    if production:   # the production default (ai.preprocessing): upscale, 3x3 median, Otsu
        gray = cv2.resize(np.asarray(image), None, fx=1.45, fy=1.45, interpolation=cv2.INTER_CUBIC)
        gray = cv2.medianBlur(gray, 3)
        _, gray = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        image = Image.fromarray(gray)
    return image


def fonts() -> list[str]:
    folder = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    found = [str(folder / f"{name}.ttf") for name in WINDOWS_FONTS if (folder / f"{name}.ttf").is_file()]
    if len(found) != len(WINDOWS_FONTS):
        raise SystemExit(f"missing system fonts: need {WINDOWS_FONTS} in {folder} to reproduce the model")
    return found + [str(NOTO)]


def write_lines(folder: Path, split: str, count: int, seed: int) -> list[Path]:
    rng = random.Random(seed)
    folder.mkdir(parents=True, exist_ok=True)
    choices = fonts()
    stems = []
    for index in range(count):
        text = line_text(rng)
        image = render_line(rng, text, rng.choice(choices), production=rng.random() < 0.7)
        stem = folder / f"{split}_{index:05d}"
        image.save(f"{stem}.png")
        width, height = image.size
        Path(f"{stem}.gt.txt").write_text(text + "\n", encoding="utf-8")
        # one box for the whole line (WordStr format), as tesstrain does for line images
        Path(f"{stem}.box").write_text(f"WordStr 0 0 {width} {height} 0 #{text}\n\t 0 0 {width} {height} 0\n",
                                       encoding="utf-8")
        stems.append(stem)
    return stems


# ---------------------------------------------------------------------------
# 2. Character set, recoder and starter container
# ---------------------------------------------------------------------------

def unicharset() -> str:
    """Same line format as the official models; bidi class EN for 0-9, AN for Arabic-Indic."""

    rows = ([(c, 8, "Common", 2) for c in "0123456789"] + [(c, 8, "Arabic", 5) for c in AR]
            + [(",", 0x10, "Common", 6), (".", 0x10, "Common", 6), ("/", 0x10, "Common", 6),
               ("-", 0x10, "Common", 3), ("٫", 0x10, "Arabic", 5), ("٬", 0x10, "Arabic", 5)])
    lines = ["NULL 0 Common 0",
             "Joined 7 0,255,0,255,0,0,0,0,0,0 Latin 1 0 1 Joined\t# Joined [4a 6f 69 6e 65 64 ]a",
             "|Broken|0|1 f 0,255,0,255,0,0,0,0,0,0 Common 2 10 2 |Broken|0|1\t# Broken"]
    for index, (char, flags, script, direction) in enumerate(rows, start=3):
        lines.append(f"{char} {flags:x} 0,255,0,255,0,0,0,0,0,0 {script} {index} {direction} {index} {char}"
                     f"\t# {char} [{ord(char):x} ]")
    return f"{len(lines)}\n" + "\n".join(lines) + "\n"


# Component indices of the traineddata container (tesseract/src/ccutil/tessdatamanager.h).
COMPONENTS = {"config": 0, "lstm": 17, "lstm-unicharset": 21, "lstm-recoder": 22, "version": 23}


def pack_traineddata(parts: dict[str, bytes], target: Path) -> None:
    """int32 entry count (24), 24 int64 absolute offsets (-1 = absent), then the components."""

    offsets, blobs, position = [-1] * 24, [], 4 + 8 * 24
    for name, index in sorted(COMPONENTS.items(), key=lambda item: item[1]):
        if name in parts:
            offsets[index] = position
            blobs.append(parts[name])
            position += len(parts[name])
    target.write_bytes(struct.pack("<i", 24) + struct.pack("<24q", *offsets) + b"".join(blobs))


def unpack_traineddata(source: Path) -> dict[str, bytes]:
    data = source.read_bytes()
    (count,) = struct.unpack_from("<i", data, 0)
    offsets = struct.unpack_from(f"<{count}q", data, 4)
    present = sorted((offset, index) for index, offset in enumerate(offsets) if offset >= 0)
    names = {index: name for name, index in COMPONENTS.items()}
    parts = {}
    for position, (offset, index) in enumerate(present):
        end = present[position + 1][0] if position + 1 < len(present) else len(data)
        if index not in names:
            raise ValueError(f"unexpected component {index} in {source}")
        parts[names[index]] = data[offset:end]
    return parts


def stamp_version(model: Path) -> None:
    """Replace the version component ('...:starter', inherited from the starter) by VERSION."""

    parts = unpack_traineddata(model)
    parts["version"] = VERSION.encode()
    pack_traineddata(parts, model)


def starter(folder: Path) -> tuple[Path, int]:
    charset = unicharset()
    size = int(charset.split("\n", 1)[0])
    # identity recoder: unichar i -> code (i), as in the official non-CJK models
    recoder = struct.pack("<I", size) + b"".join(struct.pack("<bii", 1, 1, i) for i in range(size))
    target = folder / "arnum-starter.traineddata"
    pack_traineddata({"config": b"tessedit_ocr_engine_mode\t1\n", "lstm-unicharset": charset.encode("utf-8"),
                      "lstm-recoder": recoder, "version": f"{VERSION}:starter".encode()}, target)
    return target, size


# ---------------------------------------------------------------------------
# 3-4. lstmf files and training
# ---------------------------------------------------------------------------

def tool(name: str) -> str:
    found = shutil.which(name)
    windows = Path(r"C:\Program Files\Tesseract-OCR") / f"{name}.exe"
    if found:
        return found
    if windows.is_file():
        return str(windows)
    raise SystemExit(f"{name} not found (Tesseract with training tools is required)")


def to_lstmf(stems: list[Path], workers: int) -> list[Path]:
    tesseract = tool("tesseract")

    def one(stem: Path) -> None:
        subprocess.run([tesseract, f"{stem}.png", str(stem), "--psm", "13", "lstm.train"],
                       check=True, capture_output=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(one, stems))
    return [Path(f"{stem}.lstmf") for stem in stems]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work", required=True, help="scratch folder for images and checkpoints")
    parser.add_argument("--iterations", type=int, default=100000)   # the shipped model: 100k
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    parser.add_argument("--install", action="store_true", help=f"copy the result to {TARGET}")
    args = parser.parse_args(argv)

    work = Path(args.work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    train = to_lstmf(write_lines(work / "train", "train", TRAIN_LINES, TRAIN_SEED), args.workers)
    evaluation = to_lstmf(write_lines(work / "eval", "eval", EVAL_LINES, EVAL_SEED), args.workers)
    (work / "train.list").write_text("\n".join(map(str, train)) + "\n", encoding="utf-8")
    (work / "eval.list").write_text("\n".join(map(str, evaluation)) + "\n", encoding="utf-8")
    traineddata, outputs = starter(work)

    (work / "ckpt").mkdir(exist_ok=True)
    trainer = tool("lstmtraining")
    subprocess.run([trainer, "--traineddata", str(traineddata), "--net_spec", NET_SPEC.format(outputs=outputs),
                    "--model_output", str(work / "ckpt" / "arnum"), "--learning_rate", "0.002",
                    "--train_listfile", str(work / "train.list"), "--eval_listfile", str(work / "eval.list"),
                    "--max_iterations", str(args.iterations), "--target_error_rate", "0.003"], check=True)
    result = work / "arnum.traineddata"
    subprocess.run([trainer, "--stop_training", "--convert_to_int", "--continue_from",
                    str(work / "ckpt" / "arnum_checkpoint"), "--traineddata", str(traineddata),
                    "--model_output", str(result)], check=True)
    stamp_version(result)
    print(f"model written to {result}")
    if args.install:
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(result, TARGET)
        print(f"installed to {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
