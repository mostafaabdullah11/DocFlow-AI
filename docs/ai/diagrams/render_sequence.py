"""Single source of the AI-01 processing sequence diagram.

Writes, from the SPEC below:
  docs/ai/diagrams/ai-sequence.mmd   Mermaid source (renders on GitHub)
  docs/ai/diagrams/ai-sequence.png   exported image (Pillow, no browser needed)

    python docs/ai/diagrams/render_sequence.py

Edit SPEC, rerun, commit both outputs.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent

PARTICIPANTS = [
    ("B", "Backend\n(caller)"),
    ("P", "Pipeline\nprocess_document"),
    ("V", "File validation\n(content-aware)"),
    ("R", "PDF reader\n(PyMuPDF)"),
    ("O", "Preprocessing\n+ Tesseract OCR"),
    ("X", "Rules / Regex\nheader + rows"),
    ("G", "Gemini adapter\n(external API)"),
    ("M", "Hybrid merge\n+ validation"),
    ("C", "Confidence\n+ outcome"),
]

# ("msg", from, to, text) solid call; ("ret", from, to, text) dashed reply;
# ("frame", kind, label, first, last) ... ("else", label) ... ("end",)
SPEC = [
    ("msg", "B", "P", "process_document(file_path, document_type, mode=None)"),
    ("msg", "P", "P", "check document_type / mode (bad call -> ValueError raised)"),
    ("msg", "P", "V", "validate: exists, size <= 10 MB, extension, signature, parses, pages <= 10"),
    ("frame", "alt", "document invalid", "B", "V"),
    ("ret", "V", "P", "DocumentError(code): FILE_NOT_FOUND, EMPTY_FILE, CORRUPT_FILE, FORMAT_MISMATCH, ENCRYPTED_PDF ..."),
    ("ret", "P", "B", "FAILED, UNREADABLE_DOCUMENT:<CODE>, execution NOT_EXECUTED, review"),
    ("end",),
    ("frame", "loop", "each PDF page / the image", "P", "O"),
    ("frame", "alt", "PDF page with a text layer (>= 20 chars)", "P", "R"),
    ("msg", "P", "R", "read embedded text (all pages of multi-page PDFs)"),
    ("ret", "R", "P", "page text (source PDF_TEXT)"),
    ("else", "scanned page, JPG or PNG"),
    ("msg", "P", "O", "render 200 dpi; gray, upscale ~300 dpi, median, Otsu; Tesseract (30 s limit)"),
    ("ret", "O", "P", "text + per-word confidence (low-quality scans: low confidence)"),
    ("else", "OCR unavailable / timeout / crash"),
    ("ret", "O", "P", "OCRError -> page failed (image: FAILED; PDF: OCR_PAGE_FAILED, PARTIAL)"),
    ("end",),
    ("end",),
    ("frame", "opt", "no text on any page", "B", "P"),
    ("ret", "P", "B", "FAILED, UNREADABLE_DOCUMENT:NO_TEXT_FOUND (or the OCR code)"),
    ("end",),
    ("msg", "P", "X", "all labelled header candidates; table rows by heading column order"),
    ("ret", "X", "P", "values + evidence, label strength, conflicts; rows (incomplete / wrapped flagged)"),
    ("frame", "opt", "HYBRID or GEMINI_ONLY requested", "P", "G"),
    ("frame", "alt", "authorized: DOCFLOW_ENABLE_LLM=1 or injected model", "P", "G"),
    ("msg", "P", "G", "one structured request (<= 24k chars; retries, budget, circuit breaker)"),
    ("ret", "G", "P", "fields + rows, each with verbatim evidence (untrusted)"),
    ("else", "Gemini error / timeout / invalid output"),
    ("ret", "G", "P", "LLM_FALLBACK -> rules result kept, execution HYBRID_DEGRADED"),
    ("else", "not authorized"),
    ("msg", "P", "P", "nothing sent: LLM_NOT_AUTHORIZED, HYBRID_DEGRADED / NOT_EXECUTED"),
    ("end",),
    ("end",),
    ("msg", "P", "M", "ground Gemini values in the text; merge field by field and row by row"),
    ("msg", "M", "M", "settle conflicts: wrong label -> arithmetic -> OCR word confidence"),
    ("ret", "M", "P", "header, rows, sources; unresolved -> FIELD_CONFLICT (kept, reviewed)"),
    ("msg", "P", "C", "amount checks, heuristic scores (label, OCR cap 0.80, arithmetic), review reasons"),
    ("ret", "C", "P", "field_confidence, warnings, outcome SUCCESS / PARTIAL, review_required"),
    ("ret", "P", "B", "ExtractionResult (Pydantic -> JSON): header, items, confidence, warnings, extraction"),
]


# ----------------------------------------------------------------------
# Mermaid
# ----------------------------------------------------------------------

def mermaid() -> str:
    lines = ["sequenceDiagram", "    autonumber"]
    for key, title in PARTICIPANTS:
        lines.append(f"    participant {key} as {title.replace(chr(10), '<br/>')}")
    depth = 1
    for event in SPEC:
        pad = "    " * depth
        kind = event[0]
        if kind in ("msg", "ret"):
            arrow = "->>" if kind == "msg" else "-->>"
            lines.append(f"{pad}{event[1]}{arrow}{event[2]}: {event[3].replace(';', ',')}")
        elif kind == "frame":
            lines.append(f"{pad}{event[1]} {event[2]}")
            depth += 1
        elif kind == "else":
            lines.append(f"{'    ' * (depth - 1)}else {event[1]}")
        elif kind == "end":
            depth -= 1
            lines.append(f"{'    ' * depth}end")
    return "\n".join(lines) + "\n"


# ----------------------------------------------------------------------
# PNG
# ----------------------------------------------------------------------

def _font(size: int, bold: bool = False):
    for name in (("arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else ("arial.ttf", "DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def png(path: Path) -> None:
    font, small, bold = _font(15), _font(13), _font(15, bold=True)
    column = 205
    left = 40
    xs = {key: left + column // 2 + i * column for i, (key, _) in enumerate(PARTICIPANTS)}
    width = left * 2 + column * len(PARTICIPANTS)
    box_h, row_h, top = 58, 34, 30

    # Pass 1: compute y positions.
    y = top + box_h + 30
    placed = []
    stack = []
    for event in SPEC:
        kind = event[0]
        if kind == "frame":
            stack.append(len(placed))
            placed.append((event, y))
            y += 48
        elif kind == "else":
            placed.append((event, y))
            y += 46
        elif kind == "end":
            placed.append((event, y))
            y += 14
            stack.pop()
        else:
            placed.append((event, y))
            y += row_h + (14 if event[1] == event[2] else 0)
    height = y + box_h + 40

    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)

    def boxes(y0):
        for key, title in PARTICIPANTS:
            x = xs[key]
            fill = "#fde7e7" if key == "G" else ("#e8f0fe" if key != "B" else "#eeeeee")
            draw.rounded_rectangle((x - 92, y0, x + 92, y0 + box_h), 8, fill=fill, outline="#333333", width=2)
            draw.multiline_text((x, y0 + box_h / 2), title, font=bold, fill="#111111",
                                anchor="mm", align="center", spacing=2)

    for key in xs:
        for y_dash in range(top + box_h, height - box_h - 30, 12):
            draw.line((xs[key], y_dash, xs[key], y_dash + 6), fill="#9e9e9e", width=1)

    # Frames (drawn first, under the arrows).
    open_frames = []
    depth_colors = ["#fff8e1", "#f1f8e9", "#e3f2fd"]
    frames = []
    for event, y0 in placed:
        if event[0] == "frame":
            open_frames.append([event, y0, []])
        elif event[0] == "else":
            open_frames[-1][2].append((event[1], y0))
        elif event[0] == "end":
            frame, start, elses = open_frames.pop()
            frames.append((len(open_frames), frame, start, y0, elses))
    for depth, frame, start, end, elses in sorted(frames, key=lambda f: f[0]):
        inset = depth * 10
        x0 = xs[frame[3]] - 100 + inset
        x1 = xs[frame[4]] + 100 - inset
        draw.rectangle((x0, start, x1, end + 6), fill=depth_colors[depth % 3], outline="#8d6e63", width=2)
        tag = f" {frame[1]} "
        tw = draw.textlength(tag, font=bold)
        draw.rectangle((x0, start, x0 + tw + 8, start + 22), fill="#8d6e63")
        draw.text((x0 + 4, start + 3), tag, font=bold, fill="white")
        draw.text((x0 + tw + 16, start + 4), f"[{frame[2]}]", font=small, fill="#4e342e")
        for label, y_else in elses:
            for x_dash in range(int(x0), int(x1), 14):
                draw.line((x_dash, y_else, x_dash + 7, y_else), fill="#8d6e63", width=2)
            draw.text((x0 + 8, y_else + 4), f"[else: {label}]", font=small, fill="#4e342e")

    # Lifelines over frames, then messages.
    for key in xs:
        for y_dash in range(top + box_h, height - box_h - 30, 12):
            draw.line((xs[key], y_dash, xs[key], y_dash + 6), fill="#9e9e9e", width=1)

    number = 0
    for event, y0 in placed:
        if event[0] not in ("msg", "ret"):
            continue
        number += 1
        kind, a, b, text = event
        label = f"{number}. {text}"
        color = "#1a237e" if kind == "msg" else "#2e7d32"
        if a == b:
            x = xs[a]
            draw.line((x, y0, x + 40, y0, x + 40, y0 + 16, x + 4, y0 + 16), fill=color, width=2)
            draw.polygon([(x + 2, y0 + 16), (x + 12, y0 + 11), (x + 12, y0 + 21)], fill=color)
            text_width = draw.textlength(label, font=font)
            text_x = x + 48 if x + 48 + text_width < width - 10 else x - 12 - text_width
            draw.text((text_x, y0 - 2), label, font=font, fill=color)
            continue
        x1, x2 = xs[a], xs[b]
        direction = 1 if x2 > x1 else -1
        if kind == "ret":
            for x_dash in range(min(x1, x2), max(x1, x2), 12):
                draw.line((x_dash, y0, min(x_dash + 7, max(x1, x2)), y0), fill=color, width=2)
        else:
            draw.line((x1, y0, x2, y0), fill=color, width=2)
        draw.polygon([(x2, y0), (x2 - 11 * direction, y0 - 6), (x2 - 11 * direction, y0 + 6)], fill=color)
        text_x = min(x1, x2) + 8
        draw.text((text_x, y0 - 19), label, font=font, fill=color)

    boxes(top)
    boxes(height - box_h - 30)
    draw.text((left, height - 22),
              "DocFlow AI - AI/OCR processing sequence (AI-01). Source: docs/ai/diagrams/render_sequence.py",
              font=small, fill="#555555")
    image.save(path, optimize=True)


def main() -> None:
    (HERE / "ai-sequence.mmd").write_text(mermaid(), encoding="utf-8")
    png(HERE / "ai-sequence.png")
    print("wrote ai-sequence.mmd and ai-sequence.png")


if __name__ == "__main__":
    main()
