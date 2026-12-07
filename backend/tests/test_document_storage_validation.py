"""Document storage validation tests."""

import pytest

from fastapi import HTTPException

from app.api.documents import (
    check_signature
)


# ==========================================
# VALID FILE SIGNATURES
# ==========================================

def test_pdf_signature_accepted():

    check_signature(
        "invoice.pdf",
        "application/pdf",
        b"%PDF-1.7\n",
    )


def test_png_signature_accepted():

    check_signature(
        "order.png",
        "image/png",
        b"\x89PNG\r\n\x1a\nrest",
    )


def test_jpeg_signature_accepted():

    check_signature(
        "order.jpeg",
        "image/jpeg",
        b"\xff\xd8\xffrest",
    )


# ==========================================
# INVALID FILE SIGNATURES
# ==========================================

@pytest.mark.parametrize(
    "name,mime,body",
    [
        (
            "order.pdf",
            "application/pdf",
            b"not a pdf"
        ),
        (
            "order.png",
            "image/png",
            b"not a png"
        ),
        (
            "order.jpg",
            "image/jpeg",
            b"not jpeg"
        ),
        (
            "invoice.txt",
            "text/plain",
            b"plain text"
        ),
        (
            "order.pdf",
            "image/png",
            b"%PDF-1.7\n"
        ),
    ]
)
def test_invalid_formats_rejected(
    name,
    mime,
    body
):

    with pytest.raises(
        HTTPException
    ) as caught:

        check_signature(
            name,
            mime,
            body,
        )

    assert (
        caught.value.status_code
        == 415
    )