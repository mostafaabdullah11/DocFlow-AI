"""Builds the DocFlow AI manual test pack. Usage (from the repository root): python test-data/manual-test-pack/generate_pack.py test-data/manual-test-pack
All companies, numbers and amounts are fictional."""
import sys, os, json
from decimal import Decimal as D
sys.modules["pymupdf.layout"] = None
import pymupdf
import numpy as np
import cv2

OUT = sys.argv[1]; DOCS = os.path.join(OUT, "documents"); os.makedirs(DOCS, exist_ok=True)
PW, PH, M = 595.0, 842.0, 56.0
BUYER = "DocFlow Test Company"
S1 = "Papyrus Test Supplies"
S2 = "Oasis Test Electronics"


def money(v): return f"{D(v):,.2f}"


def build(spec):
    """spec: dict(type, title, number, number_label, date_label, date_text, supplier, currency,
    po_ref, rows[(desc, qty, unit)], tax_rate, printed_total(optional))"""
    rows = [(d, q, D(u), D(q) * D(u)) for d, q, u in spec["rows"]]
    sub = sum(r[3] for r in rows); tax = (sub * D(spec["tax_rate"]) / 100).quantize(D("0.01"))
    total = sub + tax
    printed_total = D(spec.get("printed_total", total))
    doc = pymupdf.open(); pg = doc.new_page(width=PW, height=PH); y = 70.0

    def t(s, x=M, size=11, font="helv", adv=1.7, right=False):
        nonlocal y
        xx = x - pymupdf.get_text_length(s, fontname=font, fontsize=size) if right else x
        pg.insert_text((xx, y), s, fontsize=size, fontname=font)
        if adv: y += size * adv

    t(spec["supplier"], size=16, font="hebo", adv=1.3)
    t("15 Example Road, Test City", size=9.5, adv=1.2)
    t("Phone: 000-000-0000   (fictional test data)", size=9.5, adv=2.6)
    t(spec["title"], size=20, font="hebo", adv=1.9)
    head = [(spec["number_label"], spec["number"]), (spec["date_label"], spec["date_text"]),
            ("Supplier Name", spec["supplier"]), ("Currency", spec["currency"])]
    if spec.get("po_ref"): head.append(("PO Number", spec["po_ref"]))
    head.append(("Customer", BUYER))
    for k, v in head: t(f"{k}: {v}")
    y += 16
    QR, UR, TR = 340, 440, PW - M
    rules = spec.get("rules", True)
    if rules: pg.draw_line((M, y - 18), (TR, y - 18), width=.8)
    t("Description", font="hebo", size=10.5, adv=0)
    for label, r in (("Qty", QR), ("Unit Price", UR), ("Amount", TR)): t(label, r, 10.5, "hebo", 0, True)
    y += 8
    if rules: pg.draw_line((M, y), (TR, y), width=.5)
    y += 20
    for d, q, u, a in rows:
        t(d, size=10.5, adv=0); t(str(q), QR, 10.5, "helv", 0, True); t(money(u), UR, 10.5, "helv", 0, True); t(money(a), TR, 10.5, "helv", 0, True)
        y += 19.5
    y -= 6
    if rules: pg.draw_line((M, y), (TR, y), width=.8)
    y += 24
    for k, v in (("Subtotal", sub), (f"VAT ({spec['tax_rate']}%)", tax), ("Total Amount", printed_total)):
        t(f"{k}:", 340, 11, "hebo" if k == "Total Amount" else "helv", 0); t(money(v), TR, 11, "hebo" if k == "Total Amount" else "helv", 1.8, True)
    pg.insert_text((M, PH - 40), "Fictional document generated for testing DocFlow AI. Not a real invoice or order.", fontsize=8, fontname="helv")
    expected = {
        "document_type": spec["type"],
        "header": {"number": spec["number"], "supplier_name": spec["supplier"], "date": spec["date_iso"],
                   "currency": spec["currency"], "subtotal": f"{sub:.2f}", "tax_amount": f"{tax:.2f}",
                   "discount_amount": None, "total_amount": f"{printed_total:.2f}"},
        "po_reference": spec.get("po_ref"),
        "items": [{"line_no": i + 1, "description": d, "quantity": str(q), "unit_price": f"{u:.2f}", "line_total": f"{a:.2f}"}
                  for i, (d, q, u, a) in enumerate(rows)],
    }
    return doc, expected


def scan(doc, angle, seed, sigma=9, darken=6):
    """Render page 1 like a slightly tilted, noisy scan. Returns a BGR image."""
    pix = doc[0].get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).copy()
    h, w = img.shape
    rot = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    img = cv2.warpAffine(img, rot, (w, h), borderValue=255)
    rng = np.random.default_rng(seed)
    img = np.clip(img.astype(np.int16) + rng.normal(0, sigma, img.shape).astype(np.int16) - darken, 0, 255).astype(np.uint8)
    img = cv2.GaussianBlur(img, (3, 3), 0)
    return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)


INV_ROWS_1 = [("A4 Copy Paper (box of 5 reams)", 10, "250.00"), ("Blue Ballpoint Pens (pack of 50)", 20, "35.00"), ("Heavy Duty Stapler", 5, "180.00")]
specs = {
    "01_PO-T-1001_purchase_order.pdf": dict(type="PO", title="PURCHASE ORDER", number="PO-T-1001", number_label="PO Number",
        date_label="Order Date", date_text="2026-12-01", date_iso="2026-12-01", supplier=S1, currency="EGP", rows=INV_ROWS_1, tax_rate=14),
    "02_INV-T-5001_invoice_matches_PO-T-1001.pdf": dict(type="INVOICE", title="INVOICE", number="INV-T-5001", number_label="Invoice Number",
        date_label="Invoice Date", date_text="2026-12-05", date_iso="2026-12-05", supplier=S1, currency="EGP", po_ref="PO-T-1001", rows=INV_ROWS_1, tax_rate=14),
    "03_PO-T-1002_purchase_order.pdf": dict(type="PO", title="PURCHASE ORDER", number="PO-T-1002", number_label="PO Number",
        date_label="Order Date", date_text="2026-12-02", date_iso="2026-12-02", supplier=S2, currency="EGP",
        rows=[("Wireless Mouse", 15, "220.00"), ("USB-C Charger 65W", 8, "450.00")], tax_rate=14),
    "04_INV-T-5002_invoice_price_differs_from_PO-T-1002.pdf": dict(type="INVOICE", title="INVOICE", number="INV-T-5002", number_label="Invoice Number",
        date_label="Invoice Date", date_text="2026-12-06", date_iso="2026-12-06", supplier=S2, currency="EGP", po_ref="PO-T-1002",
        rows=[("Wireless Mouse", 15, "240.00"), ("USB-C Charger 65W", 8, "450.00")], tax_rate=14),
    "06_INV-T-5003_invoice_wrong_total.pdf": dict(type="INVOICE", title="INVOICE", number="INV-T-5003", number_label="Invoice Number",
        date_label="Invoice Date", date_text="2026-12-08", date_iso="2026-12-08", supplier=S1, currency="EGP",
        rows=[("Whiteboard Markers (set of 4)", 12, "40.00"), ("Printer Toner Cartridge", 2, "1150.00")], tax_rate=14, printed_total="3269.20"),
    "07_INV-T-5004_scanned_invoice.pdf": dict(type="INVOICE", title="INVOICE", number="INV-T-5004", number_label="Invoice Number",
        date_label="Invoice Date", date_text="2026-12-10", date_iso="2026-12-10", supplier=S2, currency="EGP",
        rows=[("HDMI Cable 2m", 10, "75.00"), ("Laptop Stand", 4, "320.00")], tax_rate=14, rules=False),
}

expected = {}
built = {}
for name, spec in specs.items():
    doc, exp = build(spec); built[name] = doc
    if name.startswith("07_"):
        img = cv2.cvtColor(scan(doc, -0.6, 7, sigma=4, darken=0), cv2.COLOR_BGR2GRAY); ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90]); assert ok
        out = pymupdf.open(); p = out.new_page(width=PW, height=PH); p.insert_image(p.rect, stream=buf.tobytes())
        out.save(os.path.join(DOCS, name), garbage=3, deflate=True)
        exp["note"] = "Image-only PDF (no text layer): read with OCR."
    else:
        doc.save(os.path.join(DOCS, name), garbage=3, deflate=True)
    expected[name] = exp

# 05: the same invoice as 02, photographed/scanned as a JPG -> duplicate of INV-T-5001
img = scan(built["02_INV-T-5001_invoice_matches_PO-T-1001.pdf"], 0.8, 5)
cv2.imwrite(os.path.join(DOCS, "05_INV-T-5001_duplicate_scan.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 85])
dup = json.loads(json.dumps(expected["02_INV-T-5001_invoice_matches_PO-T-1001.pdf"]))
dup["note"] = "Same invoice as file 02, as a scanned JPG: read with OCR, and detected as a duplicate of INV-T-5001."
expected["05_INV-T-5001_duplicate_scan.jpg"] = dup

# 08: a text file with a .pdf name -> must be refused or fail in a controlled way
with open(os.path.join(DOCS, "08_not_a_real_pdf.pdf"), "w", encoding="ascii") as f:
    f.write("This is a plain text file with a .pdf name. DocFlow AI must not accept it as a PDF.\n")
expected["08_not_a_real_pdf.pdf"] = {"document_type": "INVOICE", "expected_outcome": "REJECTED_OR_FAILED",
                                     "note": "Content is not a PDF: the upload is refused or extraction fails with UNREADABLE_DOCUMENT."}

with open(os.path.join(OUT, "expected_results.json"), "w", encoding="utf-8") as f:
    json.dump(dict(sorted(expected.items())), f, indent=2, ensure_ascii=False)
print("\n".join(sorted(os.listdir(DOCS))))
