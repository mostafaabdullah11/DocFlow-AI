
"""Safe file validation and read-only document previews."""

from io import BytesIO
from pathlib import PurePath
from threading import RLock

import pypdfium2 as pdfium

from fastapi import HTTPException
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader

from app.integrations.extended_sources import (
    XLSX_MIME,
    spreadsheet,
    spreadsheet_pages,
)


SUPPORTED_MIME_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".xlsx": XLSX_MIME,
}

MAX_IMAGE_PIXELS = 30_000_000

PDF_RENDER_LOCK = RLock()


def clean_filename(filename: str) -> str:

    name = PurePath(
        filename.replace("\\", "/")
    ).name

    name = "".join(
        char
        for char in name
        if char.isprintable()
    ).strip()

    if (
        not name
        or name in (".", "..")
        or len(name) > 255
    ):
        raise HTTPException(
            422,
            "Invalid filename.",
        )

    return name


def inspect_file(
    name: str,
    mime: str,
    content: bytes,
    max_pages: int,
) -> int:

    extension = PurePath(name).suffix.lower()

    expected = SUPPORTED_MIME_TYPES.get(extension)

    if expected is None or mime != expected:
        raise HTTPException(
            415,
            "Unsupported file type.",
        )

    if not content:
        raise HTTPException(
            422,
            "Empty document.",
        )

    try:

        if mime == XLSX_MIME:

            sheets = spreadsheet_pages(content)

            if not 1 <= sheets <= max_pages:
                raise HTTPException(
                    422,
                    "Too many visible worksheets.",
                )

            return sheets

        if expected == "application/pdf":

            if not content.startswith(b"%PDF-"):
                raise ValueError("Invalid PDF signature.")

            reader = PdfReader(BytesIO(content))

            if reader.is_encrypted:
                raise HTTPException(
                    422,
                    "Encrypted PDFs are not supported.",
                )

            pages = len(reader.pages)

            if not 1 <= pages <= max_pages:
                raise HTTPException(
                    422,
                    f"PDF must contain 1 to {max_pages} pages.",
                )

            return pages

        with Image.open(BytesIO(content)) as image:

            expected_format = (
                "PNG"
                if expected == "image/png"
                else "JPEG"
            )

            if image.format != expected_format:
                raise ValueError("Image format mismatch.")

            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise HTTPException(
                    422,
                    "Image dimensions are too large.",
                )

            image.verify()

        return 1

    except HTTPException:
        raise

    except Exception as error:

        raise HTTPException(
            415,
            "Invalid or damaged document.",
        ) from error


def preview_font(size):

    try:
        return ImageFont.truetype(
            "DejaVuSans.ttf",
            size,
        )

    except OSError:
        return ImageFont.load_default()


def render_spreadsheet(
    content: bytes,
    page_number: int,
) -> bytes:

    with spreadsheet(content) as sheets:

        if not 1 <= page_number <= len(sheets):
            raise HTTPException(
                404,
                "Worksheet not found.",
            )

        sheet = sheets[page_number - 1]

        max_rows = min(
            sheet.max_row or 1,
            25,
        )

        max_cols = min(
            sheet.max_column or 1,
            8,
        )

        column_width = 210
        row_height = 44

        width = 70 + column_width * max_cols
        height = 120 + row_height * max_rows

        image = Image.new(
            "RGB",
            (width, height),
            "white",
        )

        draw = ImageDraw.Draw(image)

        heading = preview_font(20)
        font = preview_font(13)

        draw.text(
            (18, 15),
            f"Worksheet: {sheet.title}",
            font=heading,
            fill="#18232d",
        )

        draw.text(
            (18, 48),
            "Read-only preview - cached values only",
            font=font,
            fill="#425466",
        )

        from openpyxl.utils import get_column_letter

        for column in range(max_cols):

            left = 60 + column * column_width

            draw.rectangle(
                (left, 75, left + column_width, 110),
                fill="#e8eef2",
                outline="#aebbc4",
            )

            draw.text(
                (left + 8, 84),
                get_column_letter(column + 1),
                fill="#18232d",
                font=font,
            )

        for index, row in enumerate(
            sheet.iter_rows(
                min_row=1,
                max_row=max_rows,
                max_col=max_cols,
                values_only=True,
            )
        ):

            top = 110 + index * row_height

            draw.text(
                (10, top + 12),
                str(index + 1),
                fill="#425466",
                font=font,
            )

            for column, value in enumerate(row):

                left = 60 + column * column_width

                draw.rectangle(
                    (
                        left,
                        top,
                        left + column_width,
                        top + row_height,
                    ),
                    fill="white",
                    outline="#c9d2d9",
                )

                text_value = (
                    ""
                    if value is None
                    else str(value)
                )

                text_value = "".join(
                    char
                    for char in text_value
                    if char.isprintable()
                )

                while (
                    text_value
                    and draw.textlength(
                        text_value,
                        font=font,
                    ) > column_width - 16
                ):
                    text_value = text_value[:-1]

                draw.text(
                    (left + 8, top + 12),
                    text_value,
                    fill="#18232d",
                    font=font,
                )

        output = BytesIO()

        try:

            image.save(
                output,
                format="PNG",
            )

            return output.getvalue()

        finally:
            image.close()


def render_preview(
    content: bytes,
    mime: str,
    page_number: int,
) -> bytes:

    output = BytesIO()

    try:

        if mime == XLSX_MIME:
            return render_spreadsheet(
                content,
                page_number,
            )

        if mime == "application/pdf":

            with PDF_RENDER_LOCK:

                with pdfium.PdfDocument(content) as pdf:

                    if not 1 <= page_number <= len(pdf):
                        raise HTTPException(
                            404,
                            "Page not found.",
                        )

                    page = pdf[page_number - 1]

                    try:

                        width, height = page.get_size()

                        if width <= 0 or height <= 0:
                            raise ValueError("Invalid page.")

                        scale = min(
                            2.0,
                            1800 / max(width, height),
                        )

                        bitmap = page.render(scale=scale)

                        try:

                            image = bitmap.to_pil()

                            try:
                                image.save(
                                    output,
                                    format="PNG",
                                )
                            finally:
                                image.close()

                        finally:
                            bitmap.close()

                    finally:
                        page.close()

        else:

            if page_number != 1:
                raise HTTPException(
                    404,
                    "Page not found.",
                )

            with Image.open(BytesIO(content)) as image:

                converted = image.convert("RGB")

                try:

                    converted.thumbnail((1800, 1800))

                    converted.save(
                        output,
                        format="PNG",
                    )

                finally:
                    converted.close()

        return output.getvalue()

    except HTTPException:
        raise

    except Exception as error:

        raise HTTPException(
            422,
            "Unable to render this document.",
        ) from error
