"""Document storage and file validation tests."""

from io import BytesIO

import pytest

from fastapi import HTTPException

from PIL import Image

from pypdf import PdfWriter

from app.services.file_service import inspect_file


def create_pdf() -> bytes:

    output = BytesIO()

    writer = PdfWriter()

    writer.add_blank_page(
        width=595,
        height=842,
    )

    writer.write(output)

    return output.getvalue()


def create_image(
    image_format: str,
) -> bytes:

    output = BytesIO()

    with Image.new(
        "RGB",
        (100, 100),
        color="white",
    ) as image:

        image.save(
            output,
            format=image_format,
        )

    return output.getvalue()


def test_pdf_signature_accepted():

    pages = inspect_file(
        "invoice.pdf",
        "application/pdf",
        create_pdf(),
        max_pages=10,
    )

    assert pages == 1


def test_png_signature_accepted():

    pages = inspect_file(
        "order.png",
        "image/png",
        create_image("PNG"),
        max_pages=10,
    )

    assert pages == 1


def test_jpeg_signature_accepted():

    pages = inspect_file(
        "order.jpeg",
        "image/jpeg",
        create_image("JPEG"),
        max_pages=10,
    )

    assert pages == 1


@pytest.mark.parametrize(
    "name,mime,body",
    [
        (
            "order.pdf",
            "application/pdf",
            b"not a pdf",
        ),
        (
            "order.png",
            "image/png",
            b"not a png",
        ),
        (
            "order.jpg",
            "image/jpeg",
            b"not jpeg",
        ),
        (
            "invoice.txt",
            "text/plain",
            b"plain text",
        ),
        (
            "order.pdf",
            "image/png",
            b"%PDF-1.7\n",
        ),
    ],
)
def test_invalid_formats_rejected(
    name,
    mime,
    body,
):

    with pytest.raises(HTTPException) as caught:

        inspect_file(
            name,
            mime,
            body,
            max_pages=10,
        )

    assert caught.value.status_code == 415


def test_empty_document_rejected():

    with pytest.raises(HTTPException) as caught:

        inspect_file(
            "invoice.pdf",
            "application/pdf",
            b"",
            max_pages=10,
        )

    assert caught.value.status_code == 422


def test_pdf_page_limit_enforced():

    output = BytesIO()

    writer = PdfWriter()

    for _ in range(11):

        writer.add_blank_page(
            width=595,
            height=842,
        )

    writer.write(output)

    with pytest.raises(HTTPException) as caught:

        inspect_file(
            "invoice.pdf",
            "application/pdf",
            output.getvalue(),
            max_pages=10,
        )

    assert caught.value.status_code == 422