"""Reproducible generator for the synthetic DocFlow AI evaluation fixtures.

Creates evaluation documents 6-21 (files in ``ai-eval/documents`` and matching
ground truth in ``ai-eval/ground_truth``) from the independent specification
in ``FIXTURES`` below:

* documents 6-15 are PDFs (searchable and image-only scans);
* documents 16-21 are standalone PNG and JPG images, three clear and three
  deliberately degraded (low resolution, blur, noise, tilt, uneven contrast,
  heavy JPEG compression), with table layouts the PDFs do not cover:
  quantity-first columns, price-before-quantity columns and descriptions that
  wrap onto a second line.

The specification is written by hand. Nothing here imports or calls the
extraction pipeline, so ground truth can never be derived from predictions.
``validate_spec`` checks every specification independently (schema, row
arithmetic, subtotal, total, date decoding) before anything is written.

Usage, from the project root:

    python ai-eval/generate_dataset.py            # create missing fixtures only
    python ai-eval/generate_dataset.py --check    # verify what exists, write nothing
    python ai-eval/generate_dataset.py --force    # regenerate these fixtures

Safety rules:
* Only the stems listed in ``FIXTURES`` are ever written. The five original
  evaluation documents are protected and the script refuses to touch them.
* Existing files are left untouched unless ``--force`` is given.
* Scan noise uses fixed seeds, so reruns produce the same pixels.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import textwrap
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageFilter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from ai.schemas import Header, LineItem  # noqa: E402  (schema only, no extraction)

DOCUMENTS_DIR = PROJECT_ROOT / "ai-eval" / "documents"
GROUND_TRUTH_DIR = PROJECT_ROOT / "ai-eval" / "ground_truth"

PROTECTED_STEMS = frozenset({
    "invoice_with_items_01",
    "invoice_scanned_02",
    "invoice_alt_layout_03",
    "po_01",
    "po_two_column_02",
})

PAGE_W, PAGE_H = 595, 842  # A4 in points
MARGIN = 56
SCAN_DPI = 300

HEADER_KEYS = (
    "number", "supplier_name", "date", "currency",
    "subtotal", "tax_amount", "discount_amount", "total_amount",
)

# Semantic order of a row's cells; ``Fixture.table_heading`` follows it.
DEFAULT_ORDER = ("description", "quantity", "unit_price", "line_total")
OUTPUT_SUFFIX = {"pdf": ".pdf", "png": ".png", "jpg": ".jpg"}


# --------------------------------------------------------------------------
# Specification
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Row:
    description: str
    quantity: str
    unit_price: str
    line_total: str


@dataclass(frozen=True)
class ScanProfile:
    """Deterministic scan degradation."""
    seed: int
    angle: float          # degrees, counter-clockwise
    noise_sigma: float    # gaussian pixel noise (0-255 scale)
    blur_radius: float
    contrast: float       # 1.0 = unchanged
    shade: float          # strength of uneven illumination (0 = none)
    specks: int           # dark dust specks
    jpeg_quality: int


@dataclass(frozen=True)
class Fixture:
    stem: str
    document_type: str
    header: dict                      # normalized ground truth
    rows: tuple[Row, ...]
    title: str
    header_block: tuple               # printed header lines (str) or (label, value) pairs
    table_heading: tuple[str, str, str, str]
    summary: tuple[tuple[str, str], ...]   # (printed label, amount) in print order
    date_printed: str
    date_format: str                  # strptime format that decodes date_printed
    layout: str = "text"              # text | stacked | columns | dense
    money_style: str = "us"           # us | eu
    page_rows: tuple[int, ...] = ()   # rows per page; empty = one page
    continuation_block: tuple = ()    # repeated at the top of pages 2+
    extra_lines: tuple[str, ...] = () # printed between the header block and the table
    scan: ScanProfile | None = None
    output: str = "pdf"               # pdf | png | jpg
    column_order: tuple[str, ...] = DEFAULT_ORDER   # printed left-to-right order
    wrap: int = 0                     # wrap descriptions longer than this (0 = never)
    raster_dpi: int = 200             # resolution of png/jpg outputs


def _header(number, supplier, date, currency, subtotal, tax, discount, total):
    return {
        "number": number,
        "supplier_name": supplier,
        "date": date,
        "currency": currency,
        "subtotal": subtotal,
        "tax_amount": tax,
        "discount_amount": discount,
        "total_amount": total,
    }


FIXTURES: tuple[Fixture, ...] = (
    # 6 - explicit discount, VAT, due date next to the issue date
    Fixture(
        stem="invoice_discount_04",
        document_type="INVOICE",
        header=_header("INV-DISC-004", "Horizon Office Goods", "2026-10-29",
                       "EUR", "180.00", "16.00", "20.00", "176.00"),
        rows=(
            Row("Desk Lamp", "2", "45.00", "90.00"),
            Row("Notebook Pack", "4", "12.50", "50.00"),
            Row("USB Cable", "5", "8.00", "40.00"),
        ),
        title="INVOICE",
        header_block=(
            "Invoice ID: INV-DISC-004",
            "Seller: Horizon Office Goods",
            "Issue Date: 29 Oct 2026",
            "Due Date: 12 Nov 2026",
            "Currency: EUR",
        ),
        table_heading=("Description", "Quantity", "Unit Price", "Line Total"),
        summary=(("Subtotal", "180.00"), ("Discount", "20.00"),
                 ("VAT", "16.00"), ("Amount Due", "176.00")),
        date_printed="29 Oct 2026", date_format="%d %b %Y",
    ),
    # 7 - labels and values on separate lines
    Fixture(
        stem="invoice_multiline_05",
        document_type="INVOICE",
        header=_header("INV-ML-005", "Blue River Trading", "2026-10-16",
                       "USD", "315.00", "31.50", None, "346.50"),
        rows=(
            Row("Ergonomic Chair", "2", "120.00", "240.00"),
            Row("Monitor Stand", "3", "25.00", "75.00"),
        ),
        title="INVOICE",
        header_block=(
            ("Invoice Reference:", "INV-ML-005"),
            ("Vendor:", "Blue River Trading"),
            ("Issued On:", "16/10/2026"),
            ("Currency:", "USD"),
        ),
        table_heading=("Description", "Quantity", "Unit Price", "Line Total"),
        summary=(("Subtotal", "315.00"), ("Tax", "31.50"),
                 ("Grand Total", "346.50")),
        date_printed="16/10/2026", date_format="%d/%m/%Y",
        layout="stacked",
    ),
    # 8 - European number formatting
    Fixture(
        stem="invoice_european_06",
        document_type="INVOICE",
        header=_header("EU-006", "Euro Parts BV", "2026-10-17", "EUR",
                       "1234.50", "246.90", None, "1481.40"),
        rows=(
            Row("Filter Assembly", "3", "250.00", "750.00"),
            Row("Coupling Set", "2", "242.25", "484.50"),
        ),
        title="INVOICE",
        header_block=(
            "Invoice Number: EU-006",
            "Supplier: Euro Parts BV",
            "Invoice Date: 17.10.2026",
            "Currency: EUR",
        ),
        extra_lines=("All amounts are stated in EUR.",),
        table_heading=("Description", "Qty", "Unit Price", "Line Total"),
        summary=(("Subtotal", "1234.50"), ("VAT", "246.90"),
                 ("Grand Total", "1481.40")),
        date_printed="17.10.2026", date_format="%d.%m.%Y",
        money_style="eu",
    ),
    # 9 - image-only scan, slight rotation and noise
    Fixture(
        stem="invoice_scanned_rotated_07",
        document_type="INVOICE",
        header=_header("INV-SCAN-007", "Nile Packaging", "2026-10-18", "EGP",
                       "250.00", "35.00", None, "285.00"),
        rows=(
            Row("Carton Box", "10", "15.00", "150.00"),
            Row("Packing Tape", "4", "25.00", "100.00"),
        ),
        title="INVOICE",
        header_block=(
            "Invoice No: INV-SCAN-007",
            "Supplier: Nile Packaging",
            "Invoice Date: 18/10/2026",
            "Currency: EGP",
        ),
        table_heading=("Description", "Qty", "Unit Price", "Line Total"),
        summary=(("Subtotal", "250.00"), ("VAT", "35.00"), ("Total", "285.00")),
        date_printed="18/10/2026", date_format="%d/%m/%Y",
        scan=ScanProfile(seed=20261018, angle=1.5, noise_sigma=9.0,
                         blur_radius=0.5, contrast=1.0, shade=0.0,
                         specks=120, jpeg_quality=82),
    ),
    # 10 - two pages, repeated table heading
    Fixture(
        stem="invoice_multipage_08",
        document_type="INVOICE",
        header=_header("INV-MP-008", "Metro Supplies", "2026-10-19", "USD",
                       "320.00", "32.00", None, "352.00"),
        rows=(
            Row("Keyboard", "2", "35.00", "70.00"),
            Row("Mouse", "5", "12.00", "60.00"),
            Row("Dock Station", "1", "110.00", "110.00"),
            Row("Webcam", "2", "40.00", "80.00"),
        ),
        title="INVOICE",
        header_block=(
            "Invoice No: INV-MP-008",
            "Supplier: Metro Supplies",
            "Invoice Date: 19/10/2026",
            "Currency: USD",
        ),
        continuation_block=(
            "Invoice No: INV-MP-008 (continued)",
            "Supplier: Metro Supplies",
        ),
        table_heading=("Description", "Qty", "Unit Price", "Line Total"),
        summary=(("Subtotal", "320.00"), ("Tax", "32.00"),
                 ("Total Amount", "352.00")),
        date_printed="19/10/2026", date_format="%d/%m/%Y",
        page_rows=(2, 2),
    ),
    # 11 - dense invoice with unrelated identifiers and metadata
    Fixture(
        stem="invoice_noisy_09",
        document_type="INVOICE",
        header=_header("INV-NOISE-009", "Sigma Works", "2026-10-20", "GBP",
                       "146.00", "28.00", "6.00", "168.00"),
        rows=(
            Row("Steel Bracket", "6", "18.00", "108.00"),
            Row("Bolt Kit", "4", "9.50", "38.00"),
        ),
        title="INVOICE",
        header_block=(
            "Bill To: Harbor Retail Ltd",
            "Customer Reference: CR-48213" + " " * 14 + "Shipping Reference: SHP-77120",
            "Billing Address: 14 Quay Street, Bristol BS1 4XY",
            "Email: accounts@sigmaworks.example" + " " * 14 + "Telephone: +44 20 7946 0321",
            "Invoice Reference: INV-NOISE-009" + " " * 14 + "Date Issued: 20/10/2026",
            "Vendor: Sigma Works" + " " * 14 + "Due Date: 03/11/2026",
            "Currency: GBP" + " " * 14 + "Payment Terms: Net 14 days",
        ),
        table_heading=("Description", "Quantity", "Unit Price", "Line Total"),
        summary=(("Total Quantity", "10"), ("Subtotal", "146.00"),
                 ("Discount", "6.00"), ("Tax", "28.00"),
                 ("Grand Total", "168.00")),
        date_printed="20/10/2026", date_format="%d/%m/%Y",
        layout="dense",
    ),
    # 12 - item table drawn with real column coordinates
    Fixture(
        stem="invoice_table_columns_10",
        document_type="INVOICE",
        header=_header("INV-COLS-010", "Future Labs", "2026-10-21", "USD",
                       "330.00", "33.00", None, "363.00"),
        rows=(
            Row("Optical Sensor", "3", "80.00", "240.00"),
            Row("Power Module", "2", "45.00", "90.00"),
        ),
        title="INVOICE",
        header_block=(
            "Invoice #: INV-COLS-010",
            "Supplier: Future Labs",
            "Invoice Date: 21/10/2026",
            "Currency: USD",
        ),
        table_heading=("Description", "Qty", "Unit Price", "Amount"),
        summary=(("Subtotal", "330.00"), ("Tax Amount", "33.00"),
                 ("Balance Due", "363.00")),
        date_printed="21/10/2026", date_format="%d/%m/%Y",
        layout="columns",
    ),
    # 13 - PO with discount and a delivery-date distractor
    Fixture(
        stem="po_discount_03",
        document_type="PO",
        header=_header("PO-DISC-003", "Apex Industrial", "2026-10-22", "USD",
                       "166.00", "15.00", "16.00", "165.00"),
        rows=(
            Row("Safety Helmet", "12", "8.00", "96.00"),
            Row("Work Gloves", "20", "3.50", "70.00"),
        ),
        title="PURCHASE ORDER",
        header_block=(
            "PO Reference: PO-DISC-003",
            "Supplier: Apex Industrial",
            "Order Date: 22/10/2026",
            "Delivery Date: 03/11/2026",
            "Currency: USD",
        ),
        table_heading=("Description", "Qty", "Unit Price", "Line Total"),
        summary=(("Subtotal", "166.00"), ("Discount", "16.00"),
                 ("Tax", "15.00"), ("Total Amount", "165.00")),
        date_printed="22/10/2026", date_format="%d/%m/%Y",
    ),
    # 14 - two-page PO, repeated heading and table heading
    Fixture(
        stem="po_multipage_04",
        document_type="PO",
        header=_header("PO-MP-004", "Greenfield Systems", "2026-10-23", "EGP",
                       "2700.00", "378.00", None, "3078.00"),
        rows=(
            Row("Network Switch", "2", "600.00", "1200.00"),
            Row("Patch Cable", "10", "25.00", "250.00"),
            Row("Wireless Access Point", "3", "350.00", "1050.00"),
            Row("Wall Mount Kit", "5", "40.00", "200.00"),
        ),
        title="PURCHASE ORDER",
        header_block=(
            "Purchase Order Number: PO-MP-004",
            "Supplier: Greenfield Systems",
            "Purchase Order Date: 23/10/2026",
            "Currency: EGP",
        ),
        continuation_block=(
            "Purchase Order Number: PO-MP-004 (continued)",
            "Supplier: Greenfield Systems",
        ),
        table_heading=("Description", "Qty", "Unit Price", "Line Total"),
        summary=(("Subtotal", "2700.00"), ("VAT", "378.00"),
                 ("Grand Total", "3078.00")),
        date_printed="23/10/2026", date_format="%d/%m/%Y",
        page_rows=(2, 2),
    ),
    # 15 - grayscale image-only PO with moderate scan artifacts
    Fixture(
        stem="po_scanned_05",
        document_type="PO",
        header=_header("PO-SCAN-005", "Al Noor Electronics", "2026-10-24",
                       "AED", "420.00", "21.00", None, "441.00"),
        rows=(
            Row("LED Panel", "4", "75.00", "300.00"),
            Row("Power Adapter", "6", "20.00", "120.00"),
        ),
        title="PURCHASE ORDER",
        header_block=(
            "PO No: PO-SCAN-005",
            "Vendor: Al Noor Electronics",
            "Order Date: 24/10/2026",
            "Currency: AED",
        ),
        table_heading=("Description", "Qty", "Unit Price", "Line Total"),
        summary=(("Subtotal", "420.00"), ("VAT", "21.00"), ("Total", "441.00")),
        date_printed="24/10/2026", date_format="%d/%m/%Y",
        scan=ScanProfile(seed=20261024, angle=-0.8, noise_sigma=14.0,
                         blur_radius=0.8, contrast=0.82, shade=0.14,
                         specks=260, jpeg_quality=78),
    ),
    # ---- Standalone images (AI-01 M2-4) ---------------------------------
    # 16 - clear PNG invoice, VAT with a printed rate
    Fixture(
        stem="invoice_png_clear_11",
        document_type="INVOICE",
        header=_header("INV-PNG-011", "Lotus Office Mart", "2026-11-02", "SAR",
                       "412.50", "61.88", None, "474.38"),
        rows=(
            Row("A4 Copy Paper", "5", "42.50", "212.50"),
            Row("Stapler", "4", "25.00", "100.00"),
            Row("Whiteboard Marker Set", "2", "50.00", "100.00"),
        ),
        title="INVOICE",
        header_block=(
            "Invoice No: INV-PNG-011",
            "Supplier: Lotus Office Mart",
            "Invoice Date: 02/11/2026",
            "Currency: SAR",
        ),
        table_heading=("Description", "Qty", "Unit Price", "Line Total"),
        summary=(("Subtotal", "412.50"), ("VAT (15%)", "61.88"),
                 ("Total Amount", "474.38")),
        date_printed="02/11/2026", date_format="%d/%m/%Y",
        output="png", raster_dpi=200,
    ),
    # 17 - clear JPG invoice, quantity-first table, written-out date
    Fixture(
        stem="invoice_jpg_clear_12",
        document_type="INVOICE",
        header=_header("INV-JPG-012", "Harbor Print Studio", "2026-11-03", "GBP",
                       "540.00", "108.00", None, "648.00"),
        rows=(
            Row("Flyer Printing", "3", "80.00", "240.00"),
            Row("Poster A2", "6", "35.00", "210.00"),
            Row("Banner Stand", "1", "90.00", "90.00"),
        ),
        title="INVOICE",
        header_block=(
            "Invoice Number: INV-JPG-012",
            "Seller: Harbor Print Studio",
            "Date of Issue: 3 Nov 2026",
            "Currency: GBP",
        ),
        table_heading=("Description", "Qty", "Unit Price", "Amount"),
        summary=(("Subtotal", "540.00"), ("VAT", "108.00"),
                 ("Balance Due", "648.00")),
        date_printed="3 Nov 2026", date_format="%d %b %Y",
        output="jpg", raster_dpi=200,
        column_order=("quantity", "description", "unit_price", "line_total"),
    ),
    # 18 - degraded JPG invoice: descriptions wrap onto a second line,
    #      discount, sales tax, a due-date distractor
    Fixture(
        stem="invoice_jpg_lowq_13",
        document_type="INVOICE",
        header=_header("INV-LQ-013", "Cedar Hardware Supply", "2026-11-04", "USD",
                       "286.00", "22.88", "10.00", "298.88"),
        rows=(
            Row("Heavy Duty Shelf Bracket with Mounting Screws", "4", "18.50", "74.00"),
            Row("Cordless Drill Battery Pack", "2", "64.00", "128.00"),
            Row("Galvanized Wall Anchor Kit (50 pcs)", "6", "14.00", "84.00"),
        ),
        title="INVOICE",
        header_block=(
            "Invoice Number: INV-LQ-013",
            "Vendor: Cedar Hardware Supply",
            "Invoice Date: 04/11/2026",
            "Due Date: 18/11/2026",
            "Currency: USD",
        ),
        table_heading=("Item Description", "Qty", "Unit Price", "Line Total"),
        summary=(("Subtotal", "286.00"), ("Discount", "10.00"),
                 ("Sales Tax", "22.88"), ("Grand Total", "298.88")),
        date_printed="04/11/2026", date_format="%d/%m/%Y",
        output="jpg", raster_dpi=140, wrap=24,
        scan=ScanProfile(seed=20261104, angle=1.2, noise_sigma=10.0,
                         blur_radius=0.6, contrast=0.9, shade=0.08,
                         specks=150, jpeg_quality=55),
    ),
    # 19 - degraded PNG invoice: price-before-quantity table, European amounts
    Fixture(
        stem="invoice_png_lowq_14",
        document_type="INVOICE",
        header=_header("INV-LQ-014", "Delta Lab Instruments", "2026-11-05", "EUR",
                       "1310.00", "248.90", None, "1558.90"),
        rows=(
            Row("Digital Thermometer", "10", "45.00", "450.00"),
            Row("pH Meter", "4", "215.00", "860.00"),
        ),
        title="INVOICE",
        header_block=(
            "Invoice No.: INV-LQ-014",
            "Supplier: Delta Lab Instruments",
            "Invoice Date: 05.11.2026",
            "Currency: EUR",
        ),
        table_heading=("Description", "Qty", "Unit Price", "Total"),
        summary=(("Subtotal", "1310.00"), ("VAT", "248.90"), ("Total", "1558.90")),
        date_printed="05.11.2026", date_format="%d.%m.%Y",
        money_style="eu",
        output="png", raster_dpi=120,
        column_order=("description", "unit_price", "quantity", "line_total"),
        scan=ScanProfile(seed=20261105, angle=-1.0, noise_sigma=16.0,
                         blur_radius=0.5, contrast=0.78, shade=0.12,
                         specks=220, jpeg_quality=100),
    ),
    # 20 - clear PNG purchase order, four rows, delivery-date distractor
    Fixture(
        stem="po_png_clear_06",
        document_type="PO",
        header=_header("PO-PNG-006", "Summit Industrial Parts", "2026-11-06", "AED",
                       "2650.00", "132.50", None, "2782.50"),
        rows=(
            Row("Hydraulic Hose 2m", "10", "85.00", "850.00"),
            Row("Pressure Gauge", "6", "120.00", "720.00"),
            Row("Seal Kit", "12", "40.00", "480.00"),
            Row("Ball Valve", "8", "75.00", "600.00"),
        ),
        title="PURCHASE ORDER",
        header_block=(
            "PO Number: PO-PNG-006",
            "Supplier: Summit Industrial Parts",
            "Order Date: 06/11/2026",
            "Delivery Date: 20/11/2026",
            "Currency: AED",
        ),
        table_heading=("Description", "Quantity", "Unit Price", "Line Total"),
        summary=(("Subtotal", "2650.00"), ("VAT", "132.50"),
                 ("Grand Total", "2782.50")),
        date_printed="06/11/2026", date_format="%d/%m/%Y",
        output="png", raster_dpi=200,
    ),
    # 21 - degraded JPG purchase order, wrapped descriptions, large quantities
    Fixture(
        stem="po_jpg_lowq_07",
        document_type="PO",
        header=_header("PO-LQ-007", "Riverside Food Packaging", "2026-11-07", "EGP",
                       "3360.00", "470.40", None, "3830.40"),
        rows=(
            Row("Food Grade Container 500ml", "200", "6.50", "1300.00"),
            Row("Kraft Paper Bag Large", "400", "2.75", "1100.00"),
            Row("Aluminium Tray with Lid", "160", "6.00", "960.00"),
        ),
        title="PURCHASE ORDER",
        header_block=(
            "PO #: PO-LQ-007",
            "Vendor: Riverside Food Packaging",
            "PO Date: 07/11/2026",
            "Currency: EGP",
        ),
        table_heading=("Description", "Qty", "Unit Price", "Line Total"),
        summary=(("Subtotal", "3360.00"), ("VAT", "470.40"), ("Total", "3830.40")),
        date_printed="07/11/2026", date_format="%d/%m/%Y",
        output="jpg", raster_dpi=150, wrap=22,
        scan=ScanProfile(seed=20261107, angle=0.9, noise_sigma=12.0,
                         blur_radius=0.8, contrast=0.85, shade=0.10,
                         specks=180, jpeg_quality=50),
    ),
)


# --------------------------------------------------------------------------
# Money / ground truth
# --------------------------------------------------------------------------

def fmt_money(value: str, style: str) -> str:
    amount = Decimal(value)
    if style == "eu":
        return f"{amount:,.2f}".translate(str.maketrans(",.", ".,"))
    return f"{amount:.2f}"


def ground_truth(fx: Fixture) -> dict:
    return {
        "document_type": fx.document_type,
        "header": {key: fx.header[key] for key in HEADER_KEYS},
        "items": [
            {
                "line_no": index,
                "description": row.description,
                "quantity": row.quantity,
                "unit_price": row.unit_price,
                "line_total": row.line_total,
            }
            for index, row in enumerate(fx.rows, start=1)
        ],
    }


def validate_spec(fx: Fixture) -> list[str]:
    """Independent consistency checks of the hand-written specification."""
    problems: list[str] = []
    h = fx.header

    if fx.stem in PROTECTED_STEMS:
        problems.append("stem collides with a protected original document")
    if fx.document_type not in {"INVOICE", "PO"}:
        problems.append(f"bad document_type {fx.document_type}")

    try:
        Header.model_validate(h)
        for index, row in enumerate(fx.rows, start=1):
            LineItem.model_validate({
                "line_no": index, "description": row.description,
                "quantity": row.quantity, "unit_price": row.unit_price,
                "line_total": row.line_total,
            })
    except Exception as error:  # schema violation in the spec itself
        problems.append(f"schema: {error}")
        return problems

    for index, row in enumerate(fx.rows, start=1):
        if Decimal(row.quantity) * Decimal(row.unit_price) != Decimal(row.line_total):
            problems.append(f"row {index}: quantity x unit_price != line_total")

    subtotal = Decimal(h["subtotal"])
    if sum(Decimal(r.line_total) for r in fx.rows) != subtotal:
        problems.append("sum of line totals != subtotal")

    discount = Decimal(h["discount_amount"] or "0")
    tax = Decimal(h["tax_amount"] or "0")
    if subtotal - discount + tax != Decimal(h["total_amount"]):
        problems.append("subtotal - discount + tax != total")

    printed_date = datetime.strptime(fx.date_printed, fx.date_format).date()
    if printed_date.isoformat() != h["date"]:
        problems.append("printed date does not decode to ground-truth date")

    if fx.page_rows and sum(fx.page_rows) != len(fx.rows):
        problems.append("page_rows does not cover every row")

    if fx.output not in OUTPUT_SUFFIX:
        problems.append(f"unknown output {fx.output!r}")
    if fx.output != "pdf" and fx.page_rows:
        problems.append("an image fixture has exactly one page")
    if sorted(fx.column_order) != sorted(DEFAULT_ORDER):
        problems.append("column_order must be a permutation of the four row cells")
    if fx.layout == "text":
        for row in fx.rows:
            if any(len(line) > _DESCRIPTION_WIDTH for line in description_lines(fx, row)):
                problems.append(f"description {row.description!r} overflows its column")

    return problems


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

class PageWriter:
    """Minimal top-down text cursor that refuses to clip or overflow."""

    def __init__(self, page: pymupdf.Page):
        self.page = page
        self.y = 70.0

    def text(self, s: str, *, size: float = 11, font: str = "helv",
             x: float = MARGIN, advance: float = 1.7) -> None:
        width = pymupdf.get_text_length(s, fontname=font, fontsize=size)
        if x + width > PAGE_W - MARGIN / 2:
            raise ValueError(f"text overflows the page width: {s!r}")
        if self.y > PAGE_H - 60:
            raise ValueError(f"text overflows the page height: {s!r}")
        self.page.insert_text((x, self.y), s, fontsize=size, fontname=font)
        self.y += size * advance

    def gap(self, points: float) -> None:
        self.y += points


_ROW_FORMAT = "{:<26}{:>10}{:>14}{:>14}"
_CELL_FORMAT = {
    "description": "{:<26}",
    "quantity": "{:>10}",
    "unit_price": "{:>14}",
    "line_total": "{:>14}",
}
_DESCRIPTION_WIDTH = 26


def _format_cells(fx: Fixture, cells: dict[str, str]) -> str:
    """One printed table line, columns in the fixture's order."""
    if fx.column_order == DEFAULT_ORDER:
        # The original format, so documents 6-15 regenerate byte-identically.
        return _ROW_FORMAT.format(*(cells[key] for key in DEFAULT_ORDER)).rstrip()
    return "  ".join(_CELL_FORMAT[key].format(cells[key]) for key in fx.column_order).rstrip()


def description_lines(fx: Fixture, row: Row) -> list[str]:
    """The printed lines of a description cell (wrapped when the spec says so)."""
    if fx.wrap and len(row.description) > fx.wrap:
        return textwrap.wrap(row.description, width=fx.wrap)
    return [row.description]


def _table_text_heading(pw: PageWriter, fx: Fixture) -> None:
    pw.text(_format_cells(fx, dict(zip(DEFAULT_ORDER, fx.table_heading))),
            size=10, font="cobo")


def _table_text_row(pw: PageWriter, fx: Fixture, row: Row) -> None:
    lines = description_lines(fx, row)
    cells = {
        "description": lines[0],
        "quantity": row.quantity,
        "unit_price": fmt_money(row.unit_price, fx.money_style),
        "line_total": fmt_money(row.line_total, fx.money_style),
    }

    for index, line in enumerate(lines):
        if index:
            cells = {key: "" for key in DEFAULT_ORDER} | {"description": line}
        # Lines of one cell sit close together; rows keep the usual spacing.
        advance = 1.7 if index == len(lines) - 1 else 1.2
        pw.text(_format_cells(fx, cells), size=10, font="cour", advance=advance)


# Column geometry for the coordinate-positioned table (right edges in points).
_COL_DESC_X = MARGIN
_COL_QTY_R = 330
_COL_UNIT_R = 430
_COL_TOTAL_R = PAGE_W - MARGIN


def _cell(pw: PageWriter, s: str, *, right: float | None, size: float, font: str) -> None:
    x = _COL_DESC_X if right is None else right - pymupdf.get_text_length(
        s, fontname=font, fontsize=size)
    pw.page.insert_text((x, pw.y), s, fontsize=size, fontname=font)


def _table_columns(pw: PageWriter, fx: Fixture) -> None:
    """Draw the item table with each cell placed at its own coordinates."""
    size = 10.5
    page = pw.page
    top = pw.y - size - 3
    page.draw_line((MARGIN, top), (_COL_TOTAL_R, top), width=0.8)

    desc, qty, unit, amount = fx.table_heading
    _cell(pw, desc, right=None, size=size, font="hebo")
    _cell(pw, qty, right=_COL_QTY_R, size=size, font="hebo")
    _cell(pw, unit, right=_COL_UNIT_R, size=size, font="hebo")
    _cell(pw, amount, right=_COL_TOTAL_R, size=size, font="hebo")
    pw.y += size + 6
    page.draw_line((MARGIN, pw.y - size + 4), (_COL_TOTAL_R, pw.y - size + 4), width=0.5)
    pw.y += 4

    for row in fx.rows:
        _cell(pw, row.description, right=None, size=size, font="helv")
        _cell(pw, row.quantity, right=_COL_QTY_R, size=size, font="helv")
        _cell(pw, fmt_money(row.unit_price, fx.money_style),
              right=_COL_UNIT_R, size=size, font="helv")
        _cell(pw, fmt_money(row.line_total, fx.money_style),
              right=_COL_TOTAL_R, size=size, font="helv")
        pw.y += size + 9
    bottom = pw.y - size + 4
    page.draw_line((MARGIN, bottom), (_COL_TOTAL_R, bottom), width=0.8)
    pw.y += 8


def _summary(pw: PageWriter, fx: Fixture) -> None:
    pw.gap(14)
    for label, amount in fx.summary:
        if label == "Total Quantity":
            printed = amount          # a count, not money
        else:
            printed = fmt_money(amount, fx.money_style)
        pw.text(f"{label}: {printed}", size=11, x=330)


def _header_block(pw: PageWriter, fx: Fixture, block: tuple, stacked: bool) -> None:
    for entry in block:
        if stacked:
            label, value = entry
            pw.text(label, size=9, font="hebo", advance=1.5)
            pw.text(value, size=12, advance=1.9)
        else:
            pw.text(entry, size=11)


def _draw_page(doc: pymupdf.Document, fx: Fixture, page_index: int,
               first_row: int, row_count: int, total_pages: int) -> None:
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    pw = PageWriter(page)
    first = page_index == 0
    last = page_index == total_pages - 1
    stacked = fx.layout == "stacked"

    title = fx.title if first else f"{fx.title} (continued)"
    pw.text(title, size=18, font="hebo", advance=2.2)
    pw.gap(8)

    block = fx.header_block if first else fx.continuation_block
    _header_block(pw, fx, block, stacked and first)
    for line in (fx.extra_lines if first else ()):
        pw.text(line, size=10)
    pw.gap(16)

    if fx.layout == "columns":
        _table_columns(pw, fx)
    else:
        _table_text_heading(pw, fx)
        for row in fx.rows[first_row:first_row + row_count]:
            _table_text_row(pw, fx, row)

    if last:
        _summary(pw, fx)

    if total_pages > 1:
        page.insert_text((MARGIN, PAGE_H - 36),
                         f"Page {page_index + 1} of {total_pages}",
                         fontsize=9, fontname="helv")


def build_text_pdf(fx: Fixture) -> pymupdf.Document:
    doc = pymupdf.open()
    counts = fx.page_rows or (len(fx.rows),)
    start = 0
    for index, count in enumerate(counts):
        _draw_page(doc, fx, index, start, count, len(counts))
        start += count
    return doc


def _degrade(gray: np.ndarray, profile: ScanProfile) -> Image.Image:
    rng = np.random.default_rng(profile.seed)
    image = Image.fromarray(gray, "L")

    if profile.angle:
        image = image.rotate(profile.angle, resample=Image.BICUBIC,
                             expand=False, fillcolor=255)
    if profile.blur_radius:
        image = image.filter(ImageFilter.GaussianBlur(profile.blur_radius))

    pixels = np.asarray(image, dtype=np.float32)

    if profile.contrast != 1.0:
        pixels = 255.0 - (255.0 - pixels) * profile.contrast
    if profile.shade:
        height, width = pixels.shape
        gradient = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
        pixels = pixels * (1.0 - profile.shade * gradient)
    if profile.noise_sigma:
        pixels = pixels + rng.normal(0.0, profile.noise_sigma, pixels.shape)
    for _ in range(profile.specks):
        cy = int(rng.integers(0, pixels.shape[0]))
        cx = int(rng.integers(0, pixels.shape[1]))
        radius = int(rng.integers(1, 3))
        pixels[max(cy - radius, 0):cy + radius, max(cx - radius, 0):cx + radius] *= 0.35

    return Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8), "L")


def build_scanned_pdf(fx: Fixture) -> pymupdf.Document:
    """Rasterize the clean layout, degrade it, and wrap it in an image-only PDF."""
    assert fx.scan is not None
    clean = build_text_pdf(fx)
    out = pymupdf.open()
    try:
        for page in clean:
            pixmap = page.get_pixmap(dpi=SCAN_DPI, colorspace=pymupdf.csGRAY, alpha=False)
            gray = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
                pixmap.height, pixmap.width).copy()
            scan = _degrade(gray, fx.scan)

            buffer = io.BytesIO()
            scan.save(buffer, format="JPEG", quality=fx.scan.jpeg_quality)

            target = out.new_page(width=PAGE_W, height=PAGE_H)
            target.insert_image(target.rect, stream=buffer.getvalue())
    finally:
        clean.close()
    return out


def render(fx: Fixture) -> pymupdf.Document:
    return build_scanned_pdf(fx) if fx.scan else build_text_pdf(fx)


def render_raster(fx: Fixture) -> bytes:
    """A standalone PNG/JPG of the clean layout, degraded when the spec has a scan profile."""
    assert fx.output in ("png", "jpg") and not fx.page_rows
    clean = build_text_pdf(fx)
    try:
        colorspace = pymupdf.csGRAY if fx.scan else pymupdf.csRGB
        pixmap = clean[0].get_pixmap(dpi=fx.raster_dpi, colorspace=colorspace, alpha=False)
        mode = "L" if fx.scan else "RGB"
        image = Image.frombytes(mode, (pixmap.width, pixmap.height), pixmap.samples)
    finally:
        clean.close()

    if fx.scan:
        image = _degrade(np.asarray(image, dtype=np.uint8).copy(), fx.scan)

    buffer = io.BytesIO()
    if fx.output == "png":
        image.save(buffer, format="PNG")
    else:
        quality = fx.scan.jpeg_quality if fx.scan else 90
        image.save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()


# --------------------------------------------------------------------------
# Verification of generated files
# --------------------------------------------------------------------------

def _printed_needles(fx: Fixture) -> list[str]:
    """Strings the rendered document must contain for its ground truth to hold."""
    return [
        fx.header["number"], fx.header["supplier_name"], fx.date_printed,
        *(line for row in fx.rows for line in description_lines(fx, row)),
        *(fmt_money(row.line_total, fx.money_style) for row in fx.rows),
        *(fmt_money(amount, fx.money_style)
          for label, amount in fx.summary if label != "Total Quantity"),
    ]


def _verify_image(fx: Fixture, path: Path) -> list[str]:
    """An image fixture: real PNG/JPEG content, A4 proportions, printed spec text."""
    problems: list[str] = []
    expected = {"png": ("PNG", b"\x89PNG\r\n\x1a\n"), "jpg": ("JPEG", b"\xff\xd8\xff")}
    name, signature = expected[fx.output]

    if not path.read_bytes().startswith(signature):
        problems.append(f"content is not {name}")
        return problems

    with Image.open(path) as image:
        if image.format != name:
            problems.append(f"Pillow reads {image.format}, not {name}")
        ratio = image.height / image.width
        if abs(ratio - PAGE_H / PAGE_W) > 0.02:
            problems.append(f"page proportions {ratio:.3f} are not A4")
        expected_width = PAGE_W * fx.raster_dpi / 72
        if abs(image.width - expected_width) > 2:
            problems.append(f"width {image.width}px does not match {fx.raster_dpi} dpi")

    # The image has no text layer; the clean layout it was rasterized from
    # must print every ground-truth value.
    clean = build_text_pdf(fx)
    try:
        flat = " ".join(" ".join(page.get_text() for page in clean).split())
    finally:
        clean.close()
    for needle in _printed_needles(fx):
        if needle not in flat:
            problems.append(f"printed text missing {needle!r}")

    return problems


def verify_files(fx: Fixture, pdf_path: Path, json_path: Path) -> list[str]:
    """Check a generated document/ground-truth pair against the spec."""
    problems: list[str] = []

    if json_path.is_file():
        try:
            actual = json.loads(json_path.read_text(encoding="utf-8"))
            if actual != ground_truth(fx):
                problems.append("ground-truth JSON differs from the specification")
        except (OSError, ValueError) as error:
            problems.append(f"ground-truth JSON unreadable: {error}")
    else:
        problems.append("ground-truth JSON missing")

    if not pdf_path.is_file():
        problems.append("document missing")
        return problems

    if fx.output != "pdf":
        try:
            problems.extend(_verify_image(fx, pdf_path))
        except Exception as error:  # damaged image
            problems.append(f"image unreadable: {error}")
        return problems

    try:
        with pymupdf.open(str(pdf_path)) as doc:
            expected_pages = len(fx.page_rows) if fx.page_rows else 1
            if doc.page_count != expected_pages:
                problems.append(f"expected {expected_pages} pages, found {doc.page_count}")

            raw_text = "\n".join(page.get_text() for page in doc)

            if fx.scan:
                for number, page in enumerate(doc, start=1):
                    if page.get_text().strip():
                        problems.append(f"scanned page {number} has selectable text")
                    if not page.get_images():
                        problems.append(f"scanned page {number} has no image")
                    if page.get_fonts():
                        problems.append(f"scanned page {number} references fonts")
            else:
                needles = [
                    fx.header["number"], fx.header["supplier_name"], fx.date_printed,
                    *(row.description for row in fx.rows),
                    *(fmt_money(row.line_total, fx.money_style) for row in fx.rows),
                    *(fmt_money(amount, fx.money_style)
                      for label, amount in fx.summary if label != "Total Quantity"),
                ]
                flat = " ".join(raw_text.split())
                for needle in needles:
                    if needle not in flat:
                        problems.append(f"printed text missing {needle!r}")
    except Exception as error:  # damaged PDF
        problems.append(f"PDF unreadable: {error}")

    return problems


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def _paths(fx: Fixture) -> tuple[Path, Path]:
    suffix = OUTPUT_SUFFIX.get(fx.output, ".pdf")
    return DOCUMENTS_DIR / f"{fx.stem}{suffix}", GROUND_TRUTH_DIR / f"{fx.stem}.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--force", action="store_true",
                        help="regenerate fixtures even if their files exist")
    parser.add_argument("--check", action="store_true",
                        help="verify existing files only; write nothing")
    args = parser.parse_args(argv)

    failures = 0
    stems = [fx.stem for fx in FIXTURES]
    assert len(set(stems)) == len(stems), "duplicate fixture stems"

    for fx in FIXTURES:
        spec_problems = validate_spec(fx)
        if spec_problems:
            failures += 1
            print(f"SPEC ERROR {fx.stem}: " + "; ".join(spec_problems))
            continue

        pdf_path, json_path = _paths(fx)

        if not args.check:
            existing = [p.name for p in (pdf_path, json_path) if p.exists()]
            if existing and not args.force:
                print(f"EXISTS   {fx.stem}: {', '.join(existing)} left untouched "
                      "(use --force to regenerate)")
            else:
                DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)
                GROUND_TRUTH_DIR.mkdir(parents=True, exist_ok=True)
                if fx.output == "pdf":
                    doc = render(fx)
                    try:
                        doc.save(str(pdf_path), garbage=3, deflate=True)
                    finally:
                        doc.close()
                else:
                    pdf_path.write_bytes(render_raster(fx))
                json_path.write_text(
                    json.dumps(ground_truth(fx), indent=2) + "\n", encoding="utf-8")
                print(f"WROTE    {fx.stem}")

        problems = verify_files(fx, pdf_path, json_path)
        if problems:
            failures += 1
            print(f"INVALID  {fx.stem}: " + "; ".join(problems))
        else:
            print(f"OK       {fx.stem}")

    rows = sum(len(fx.rows) for fx in FIXTURES)
    print(f"\n{len(FIXTURES)} fixtures, {rows} item rows, {failures} problem(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
