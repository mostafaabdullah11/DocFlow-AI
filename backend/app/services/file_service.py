from io import BytesIO
from pathlib import PurePath
from threading import RLock

import pypdfium2 as pdfium

from fastapi import HTTPException
from PIL import Image
from pypdf import PdfReader


SUPPORTED_MIME_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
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

    expected = SUPPORTED_MIME_TYPES.get(
        extension
    )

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

        if expected == "application/pdf":

            if not content.startswith(b"%PDF-"):
                raise ValueError("Invalid PDF signature.")

            reader = PdfReader(
                BytesIO(content)
            )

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

        with Image.open(
            BytesIO(content)
        ) as image:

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


def render_preview(
    content: bytes,
    mime: str,
    page_number: int,
) -> bytes:

    output = BytesIO()

    try:

        if mime == "application/pdf":

            with PDF_RENDER_LOCK:

                with pdfium.PdfDocument(
                    content
                ) as pdf:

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

                        bitmap = page.render(
                            scale=scale
                        )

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

            with Image.open(
                BytesIO(content)
            ) as image:

                converted = image.convert("RGB")

                try:

                    converted.thumbnail(
                        (1800, 1800)
                    )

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