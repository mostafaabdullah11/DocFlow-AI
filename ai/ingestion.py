"""Typed ingestion adapter with the extended procurement schema (AI-02-O).

``ingest(data, source_type, source_id, document_type=None, run_id=None) -> IngestedDocument``

Source types: ``email`` (RFC 822 bytes or a plain body), ``pdf`` (text or
scanned), ``image`` (scan / photo), ``xlsx``.

Every extended field is ``{value, evidence[]}``; a value that is not found is
``null`` with no evidence (never guessed). Evidence records::

    {source_type, source_id, part, page_or_sheet, bbox_or_cell, excerpt, confidence, ingestion_run}

XLSX safety (openpyxl): the file must really be an OOXML workbook (zip with
``xl/workbook.xml``); size and decompression limits are checked before
loading (zip-bomb guard); values are read with ``data_only=True`` (cached
results - formulas are NEVER executed; a formula without a cached value is
null + ``FORMULA_NOT_EVALUATED``); VBA macros and external links are not
loaded (``keep_vba=False``, ``keep_links=False``) and reported; hidden sheets
and rows are skipped and reported; merged cells take the top-left value.
"""
from __future__ import annotations

import io
import re
import uuid
import zipfile
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from ai import lexicon
from ai.intelligence.normalize import matching_key, normalize_text, parse_amount, parse_currency, parse_date

SOURCE_TYPES = ("email", "pdf", "image", "xlsx")
HEADER_FIELDS = (
    "po_number", "po_date", "invoice_number", "invoice_date", "supplier_name", "supplier_tax_registration",
    "customer_name", "customer_tax_registration", "currency", "subtotal", "discount_amount", "tax_amount",
    "net_amount", "gross_amount", "location", "project", "delivery_deadline", "payment_terms",
    "invoice_reference", "credit_reference",
)
LINE_FIELDS = ("item_code", "description", "quantity", "uom", "unit_price", "discount", "tax", "net_amount",
               "gross_amount")
MONEY_FIELDS = {"subtotal", "discount_amount", "tax_amount", "net_amount", "gross_amount"}
DATE_FIELDS = {"po_date", "invoice_date", "delivery_deadline"}

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100
MAX_SHEETS = 20
MAX_ROWS = 2000
MAX_COLS = 50


class SourceEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_type: str
    source_id: str
    part: str | None = None                 # 'body', 'attachment:<name>', 'page', 'sheet'
    page_or_sheet: str | None = None
    bbox_or_cell: list[float] | str | None = None
    excerpt: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    ingestion_run: str


class ExtValue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str | None = None
    evidence: list[SourceEvidence] = Field(default_factory=list)


class ExtLine(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_no: int = Field(ge=1)
    fields: dict[str, ExtValue] = Field(default_factory=dict)


class IngestedDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_type: str
    source_id: str
    ingestion_run: str
    document_type: str | None = None
    header: dict[str, ExtValue] = Field(default_factory=dict)
    lines: list[ExtLine] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    extraction: dict | None = None          # the v1/v2 ExtractionResult for pdf / image sources


class IngestionError(ValueError):
    """The input cannot be ingested (wrong type, over a limit). ``code`` is stable."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


# ---------------------------------------------------------------------------
# Label -> value on text lines
# ---------------------------------------------------------------------------

def _labels(section: str, name: str) -> list[str]:
    keys = set()
    for language in lexicon.LANGUAGES:
        for label in lexicon.load(language).get(section, {}).get(name, []):
            key = matching_key(label)
            if key:
                keys.add(key)
    return sorted(keys, key=len, reverse=True)


def _clean(field: str, raw: str) -> str | None:
    raw = normalize_text(raw).strip(" :：-–\t")
    if not raw:
        return None
    if field in MONEY_FIELDS:
        return parse_amount(raw.split()[0]) or parse_amount(raw)
    if field in DATE_FIELDS:
        return parse_date(raw)
    if field == "currency":
        return parse_currency(raw)
    return raw[:200]


def labeled_values(lines: list[tuple[str, dict]]) -> dict[str, tuple[str, dict, str]]:
    """``lines``: [(text, evidence_context)]. Returns field -> (value, context, excerpt).

    A label at the start of a line (either language) with its value after it
    (separator ':' optional) or, when the line holds only the label, on the
    next line. The longest label wins; the first occurrence of a field wins.
    """

    table = [(key, name) for name in HEADER_FIELDS for key in _labels("extended_fields", name)]
    table.sort(key=lambda kv: -len(kv[0]))
    found: dict[str, tuple[str, dict, str]] = {}
    for index, (text, ctx) in enumerate(lines):
        norm = normalize_text(text)
        key_line = matching_key(norm)
        for key, name in table:
            if name in found or not (key_line == key or key_line.startswith(key + " ")):
                continue
            words = len(key.split())
            # the value after the label words in the original text
            parts = re.split(r"[:：]", norm, maxsplit=1)
            if len(parts) == 2 and matching_key(parts[0]) == key:
                rest = parts[1]
            else:
                tokens = norm.split()
                rest = " ".join(tokens[words:])
            value = _clean(name, rest) if rest.strip(" :：") else None
            excerpt = text
            if value is None and index + 1 < len(lines) and not rest.strip(" :："):
                value = _clean(name, lines[index + 1][0])
                excerpt = f"{text} / {lines[index + 1][0]}"
                ctx = lines[index + 1][1]
            if value is not None:
                found[name] = (value, ctx, excerpt)
            break
    return found


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------

def _evidence(source_type, source_id, run, ctx: dict, excerpt: str | None, confidence=None) -> SourceEvidence:
    return SourceEvidence(source_type=source_type, source_id=source_id, part=ctx.get("part"),
                          page_or_sheet=ctx.get("page_or_sheet"), bbox_or_cell=ctx.get("bbox_or_cell"),
                          excerpt=(excerpt or "")[:300] or None, confidence=confidence, ingestion_run=run)


def _from_email(data, source_id, run, doc) -> None:
    from ai.intelligence.mail.parser import parse_message

    msg = parse_message(data)
    lines = [(line, {"part": "body", "page_or_sheet": None, "bbox_or_cell": f"line {i + 1}"})
             for i, line in enumerate(msg.body.splitlines()) if line.strip()]
    if msg.subject:
        lines.insert(0, (msg.subject, {"part": "subject"}))
    for name, (value, ctx, excerpt) in labeled_values(lines).items():
        doc.header[name] = ExtValue(value=value, evidence=[_evidence("email", source_id, run, ctx, excerpt, 0.6)])
    for attachment in msg.attachments:
        doc.warnings.append(f"ATTACHMENT_NOT_INGESTED:{attachment.filename}:{attachment.sha256[:12]}")


def _from_document(path: Path, source_type, source_id, run, doc, document_type) -> None:
    from ai.layout import page_layouts
    from ai.pipeline import process_document
    from ai.text_extraction import extract_document_text

    kind = (document_type or "INVOICE").upper()
    result = process_document(path, "PO" if kind in ("PO", "PURCHASE_ORDER") else "INVOICE")
    doc.extraction = result.model_dump(mode="json")
    fields = (result.extraction.fields if result.extraction else {}) or {}
    mapping = {"supplier_name": "supplier_name", "currency": "currency", "subtotal": "subtotal",
               "tax_amount": "tax_amount", "discount_amount": "discount_amount", "total_amount": "gross_amount"}
    if kind in ("PO", "PURCHASE_ORDER"):
        mapping.update({"number": "po_number", "date": "po_date"})
    else:
        mapping.update({"number": "invoice_number", "date": "invoice_date", "po_reference": "po_number"})
    stype = "pdf" if source_type == "pdf" else "image"
    for v2_name, name in mapping.items():
        detail = fields.get(v2_name)
        if detail is None or detail.value is None:
            continue
        evidence = [SourceEvidence(source_type=stype, source_id=source_id, part="page", page_or_sheet=str(e.page),
                                   bbox_or_cell=list(e.bbox), excerpt=e.text, confidence=detail.confidence,
                                   ingestion_run=run) for e in detail.evidence]
        doc.header[name] = ExtValue(value=detail.value, evidence=evidence)
    # extended fields the extractor does not cover: labelled lines of the page layout
    try:
        layouts = page_layouts(extract_document_text(path))
    except Exception:
        layouts = []
    lines = [(line.text, {"part": "page", "page_or_sheet": str(line.page), "bbox_or_cell": list(line.bbox)})
             for layout in layouts for line in layout.lines]
    for name, (value, ctx, excerpt) in labeled_values(lines).items():
        if name not in doc.header:
            doc.header[name] = ExtValue(value=value, evidence=[_evidence(stype, source_id, run, ctx, excerpt, 0.6)])
    for item, line_ev in zip(result.items, (result.extraction.line_evidence if result.extraction else []) or []):
        ev = [SourceEvidence(source_type=stype, source_id=source_id, part="page", page_or_sheet=str(e.page),
                             bbox_or_cell=list(e.bbox), excerpt=e.text, ingestion_run=run) for e in line_ev.evidence]
        doc.lines.append(ExtLine(line_no=item.line_no, fields={
            "description": ExtValue(value=item.description, evidence=ev),
            "quantity": ExtValue(value=item.quantity, evidence=ev),
            "unit_price": ExtValue(value=item.unit_price, evidence=ev),
            "gross_amount": ExtValue(value=item.line_total, evidence=ev),
        }))
    doc.warnings.extend(result.warnings)


def check_xlsx(data: bytes) -> list[str]:
    """Type and resource checks before openpyxl touches the bytes."""

    warnings = []
    if len(data) > MAX_FILE_BYTES:
        raise IngestionError("FILE_TOO_LARGE", f"workbook is larger than {MAX_FILE_BYTES} bytes")
    if not data.startswith(b"PK\x03\x04"):
        raise IngestionError("WRONG_FILE_TYPE", "not an OOXML (zip) workbook")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        infos = archive.infolist()
    except zipfile.BadZipFile as exc:
        raise IngestionError("CORRUPT_FILE", "damaged zip container") from exc
    names = {i.filename for i in infos}
    if "xl/workbook.xml" not in names:
        raise IngestionError("WRONG_FILE_TYPE", "zip file is not an Excel workbook")
    total = sum(i.file_size for i in infos)
    packed = sum(i.compress_size for i in infos) or 1
    if total > MAX_UNCOMPRESSED_BYTES or total / packed > MAX_COMPRESSION_RATIO:
        raise IngestionError("RESOURCE_LIMIT", "workbook decompresses beyond the allowed size (possible zip bomb)")
    if any(n.lower().endswith("vbaproject.bin") for n in names):
        warnings.append("MACROS_PRESENT_IGNORED")
    if any(n.startswith("xl/externalLinks/") for n in names):
        warnings.append("EXTERNAL_LINKS_IGNORED")
    return warnings


def _cell_value(cell):
    value = cell.value
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()[:10]
    return str(value)


def _from_xlsx(data: bytes, source_id, run, doc) -> None:
    import openpyxl

    doc.warnings.extend(check_xlsx(data))
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, keep_vba=False, keep_links=False)
    formulas = openpyxl.load_workbook(io.BytesIO(data), data_only=False, keep_vba=False, keep_links=False)
    if len(wb.worksheets) > MAX_SHEETS:
        raise IngestionError("RESOURCE_LIMIT", f"more than {MAX_SHEETS} sheets")
    column_labels = {name: _labels("columns", name) for name in
                     ("item_code", "description", "quantity", "uom", "unit_price", "discount", "tax", "net_amount",
                      "line_total")}
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            doc.warnings.append(f"HIDDEN_SHEET_SKIPPED:{ws.title}")
            continue
        fws = formulas[ws.title]
        if ws.max_row > MAX_ROWS or ws.max_column > MAX_COLS:
            doc.warnings.append(f"SHEET_TRUNCATED:{ws.title}")
        merged = {}
        for rng in ws.merged_cells.ranges:
            top = ws.cell(rng.min_row, rng.min_col)
            for row in range(rng.min_row, rng.max_row + 1):
                for col in range(rng.min_col, rng.max_col + 1):
                    merged[(row, col)] = (top, str(rng))
        rows = []
        for r in range(1, min(ws.max_row, MAX_ROWS) + 1):
            if ws.row_dimensions[r].hidden:
                doc.warnings.append(f"HIDDEN_ROW_SKIPPED:{ws.title}!{r}")
                continue
            cells = []
            for c in range(1, min(ws.max_column, MAX_COLS) + 1):
                cell, ref = merged.get((r, c), (ws.cell(r, c), None))
                value = _cell_value(cell)
                fcell = fws.cell(cell.row, cell.column)
                if value is None and isinstance(fcell.value, str) and fcell.value.startswith("="):
                    doc.warnings.append(f"FORMULA_NOT_EVALUATED:{ws.title}!{fcell.coordinate}")
                cells.append((value, ref or cell.coordinate))
            rows.append((r, cells))
        # header fields: label cell followed by the next non-empty cell (right), else the cell below
        lines = []
        for r, cells in rows:
            for i, (value, ref) in enumerate(cells):
                if value is None:
                    continue
                right = next(((v, rf) for v, rf in cells[i + 1:] if v is not None), None)
                text = f"{value}: {right[0]}" if right else str(value)
                lines.append((text, {"part": "sheet", "page_or_sheet": ws.title, "bbox_or_cell": right[1] if right else ref}))
                if right:
                    break
        for name, (value, ctx, excerpt) in labeled_values(lines).items():
            doc.header.setdefault(name, ExtValue(value=value, evidence=[_evidence("xlsx", source_id, run, ctx, excerpt, 0.9)]))
        # table: a row with >= 2 column labels including description
        header_row, columns = None, {}
        for r, cells in rows:
            found = {}
            for i, (value, _) in enumerate(cells):
                key = matching_key(str(value or ""))
                for name, labels in column_labels.items():
                    if key and key in labels and name not in found:
                        found[name] = i
                        break
            if "description" in found and len(found) >= 2:
                header_row, columns = r, found
                break
        if header_row is None:
            continue
        line_no = 0
        for r, cells in rows:
            if r <= header_row:
                continue
            values = {name: cells[i] for name, i in columns.items() if i < len(cells)}
            if all(v[0] is None for v in values.values()):
                continue
            desc = values.get("description", (None, None))[0]
            if desc is not None and matching_key(desc) in set(_labels("fields", "total_amount")) | set(_labels("fields", "subtotal")):
                break
            line_no += 1
            fields = {}
            for name, (value, ref) in values.items():
                out_name = "gross_amount" if name == "line_total" else name
                clean = value
                if value is not None and out_name in ("unit_price", "gross_amount", "net_amount", "discount", "tax", "quantity"):
                    clean = parse_amount(value)
                fields[out_name] = ExtValue(value=clean, evidence=[_evidence("xlsx", source_id, run, {
                    "part": "sheet", "page_or_sheet": ws.title, "bbox_or_cell": ref}, value, 0.9)] if clean is not None else [])
            doc.lines.append(ExtLine(line_no=line_no, fields=fields))


def ingest(data: bytes | str | Path, source_type: str, source_id: str, document_type: str | None = None,
           run_id: str | None = None) -> IngestedDocument:
    if source_type not in SOURCE_TYPES:
        raise IngestionError("UNSUPPORTED_SOURCE_TYPE", f"source_type must be one of {SOURCE_TYPES}")
    run = run_id or uuid.uuid4().hex
    doc = IngestedDocument(source_type=source_type, source_id=str(source_id), ingestion_run=run,
                           document_type=document_type)
    if source_type == "email":
        _from_email(data if not isinstance(data, Path) else data.read_bytes(), source_id, run, doc)
    elif source_type == "xlsx":
        raw = data.read_bytes() if isinstance(data, Path) else data
        if isinstance(raw, str):
            raise IngestionError("WRONG_FILE_TYPE", "xlsx input must be bytes")
        _from_xlsx(raw, source_id, run, doc)
    else:
        if isinstance(data, (bytes, bytearray)):
            import tempfile

            suffix = ".pdf" if source_type == "pdf" else (".png" if data[:4] == b"\x89PNG" else ".jpg")
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / f"document{suffix}"
                path.write_bytes(bytes(data))
                _from_document(path, source_type, source_id, run, doc, document_type)
        else:
            _from_document(Path(data), source_type, source_id, run, doc, document_type)
    for name in HEADER_FIELDS:
        doc.header.setdefault(name, ExtValue())
    return doc
