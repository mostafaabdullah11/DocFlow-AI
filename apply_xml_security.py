
from pathlib import Path

root = Path.cwd()

source = root / "backend/app/integrations/extended_sources.py"
requirements = root / "backend/requirements.txt"
test = root / "backend/tests/test_spreadsheet_xml_security.py"

old = '''            if not lower.endswith(".xml"):
                continue

            raw = archive.read(name)

            upper = raw.upper()

            if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
                raise ValueError("Unsafe XML declaration.")

            if not (
                lower.startswith("xl/worksheets/")
                and "/_rels/" not in lower
            ):
                continue

            root = ElementTree.fromstring(raw)'''

new = '''            if not lower.endswith((".xml", ".rels")):
                continue

            raw = archive.read(name)

            try:
                root = ElementTree.fromstring(
                    raw,
                    forbid_dtd=True,
                    forbid_entities=True,
                    forbid_external=True,
                )
            except (ElementTree.ParseError, DefusedXmlException) as exc:
                raise ValueError("Invalid or unsafe workbook XML.") from exc

            if not (
                lower.startswith("xl/worksheets/")
                and lower.endswith(".xml")
                and "/_rels/" not in lower
            ):
                continue'''

original = source.read_text(encoding="utf-8")

imports = "from xml.etree import ElementTree"

replacement = (
    "from defusedxml import ElementTree\n"
    "from defusedxml.common import DefusedXmlException"
)

assert original.count(old) == 1
assert original.count(imports) == 1

req = requirements.read_text(encoding="utf-8")

assert req.count("openpyxl>=3.1,<4.0") == 1
assert "defusedxml" not in req
assert not test.exists()

updated = original.replace(
    imports, replacement
).replace(old, new)

compile(updated, str(source), "exec")

new_tests = '''"""Reject unsafe XML in every workbook XML part."""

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
'''

compile(new_tests, str(test), "exec")

source.write_text(updated, encoding="utf-8")

requirements.write_text(
    req.replace(
        "openpyxl>=3.1,<4.0",
        "openpyxl>=3.1,<4.0\ndefusedxml>=0.7.1,<1.0",
    ),
    encoding="utf-8",
)

test.write_text(new_tests, encoding="utf-8")

print("XML security patch applied.")
