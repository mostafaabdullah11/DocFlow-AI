"""Reject unsafe XML in every workbook XML part."""

from io import BytesIO
from zipfile import ZipFile

import pytest
from openpyxl import Workbook

from app.integrations import extended_sources as sources


@pytest.fixture
def workbook(monkeypatch):
    monkeypatch.setattr(
        sources, "load_ai_ingestion", lambda: (None, lambda _: [])
    )

    book = Workbook()
    book.active["A1"] = "safe value"

    output = BytesIO()
    book.save(output)
    book.close()

    return output.getvalue()


def replace_part(content, part, payload):
    output = BytesIO()

    with ZipFile(BytesIO(content)) as original, ZipFile(output, "w") as changed:
        assert part in original.namelist()

        for name in original.namelist():
            changed.writestr(
                name,
                payload if name == part else original.read(name),
            )

    return output.getvalue()


def test_safe_xml_accepted(workbook):
    sources.validate_spreadsheet(workbook)


@pytest.mark.parametrize("part", [
    "xl/worksheets/sheet1.xml",
    "xl/workbook.xml",
    "_rels/.rels",
])
@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_dtd_rejected(workbook, part, encoding):

    payload = '<?xml version="1.0"?><!DOCTYPE root><root/>'.encode(encoding)

    with pytest.raises(
        ValueError,
        match="Invalid or unsafe workbook XML",
    ):
        sources.validate_spreadsheet(
            replace_part(workbook, part, payload)
        )


def test_malformed_relationship_xml_rejected(workbook):

    with pytest.raises(
        ValueError,
        match="Invalid or unsafe workbook XML",
    ):
        sources.validate_spreadsheet(
            replace_part(workbook, "_rels/.rels", b"<root>")
        )
