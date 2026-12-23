# Manual test pack

Ready-made documents for testing DocFlow AI by hand in the running web app: upload, extraction, review, invoice-to-purchase-order comparison, duplicate detection, amount checks, scanned documents and file validation.

All companies, numbers and amounts are **fictional**. Every document says so in its footer.

## Contents

| File | Upload as | What it tests | Expected result in the app |
|---|---|---|---|
| `documents/01_PO-T-1001_purchase_order.pdf` | Purchase order | Clean purchase order (text PDF) | Pending review, all values correct, no review flag |
| `documents/02_INV-T-5001_invoice_matches_PO-T-1001.pdf` | Invoice | Invoice that matches PO-T-1001 | All values correct. Comparing it with PO-T-1001 gives **MATCHED** |
| `documents/03_PO-T-1002_purchase_order.pdf` | Purchase order | Second purchase order (text PDF) | Pending review, all values correct, no review flag |
| `documents/04_INV-T-5002_invoice_price_differs_from_PO-T-1002.pdf` | Invoice | Invoice whose price differs from PO-T-1002 | All values correct. Comparing it with PO-T-1002 gives **HAS_DIFFERENCES** |
| `documents/05_INV-T-5001_duplicate_scan.jpg` | Invoice | The same invoice as 02, as a scanned JPG | Read with OCR, **review required**, one OCR typo to correct; **duplicate warning** for INV-T-5001 |
| `documents/06_INV-T-5003_invoice_wrong_total.pdf` | Invoice | Invoice whose printed total is wrong | Outcome **PARTIAL**, warning HEADER_TOTAL_MISMATCH, review required |
| `documents/07_INV-T-5004_scanned_invoice.pdf` | Invoice | Scanned invoice (image-only PDF) | Read with OCR, all values correct |
| `documents/08_not_a_real_pdf.pdf` | Invoice | A text file renamed to .pdf | Upload **refused**: “Invalid or damaged document.” |

The correct values for every file are in [`expected_results.json`](expected_results.json) and in the tables at the end of this page.

## Before you start

1. Start the backend, the worker and the frontend, then open the web app (locally: http://127.0.0.1:5173).
2. Sign up a new company, or log in with your own account. The first account of a new company is the **Owner**, which can do every step below. Approving needs the Manager, Admin or Owner role.
3. If the app asks you to set up two-step verification, scan the QR code with an authenticator app.
4. When you upload, choose the document type shown in the table above (Invoice or Purchase order).

## Test steps

| # | Do this | You should see |
|---|---|---|
| 1 | Upload `01` as a purchase order. Wait for processing to finish. | Status **Pending review**. Values match the PO-T-1001 table below. Approve it. |
| 2 | Upload `02` as an invoice. Then compare it with PO-T-1001. | Values match the INV-T-5001 table. The comparison result is **MATCHED** (no differences). |
| 3 | Upload `03` as a purchase order and `04` as an invoice. Compare `04` with PO-T-1002. | **HAS_DIFFERENCES**: Wireless Mouse unit price 240.00 vs 220.00, its line total 3,600.00 vs 3,300.00, and the total amount 8,208.00 vs 7,866.00. |
| 4 | Upload `05` as an invoice (it is a JPG photo of invoice INV-T-5001). | Read with OCR and marked for review. Row 2 reads “Blue **Balipoint** Pens” instead of “Ballpoint”: correct it by hand. The app warns that it may be a **duplicate** of INV-T-5001 (same supplier and invoice number). |
| 5 | Upload `06` as an invoice. | Outcome **PARTIAL** and a total mismatch: the printed total is 3,269.20, but 2,780.00 + 389.20 VAT = 3,169.20. Correct the total or reject the document. |
| 6 | Upload `07` as an invoice. | Read with OCR (the PDF has no text layer). All values match the INV-T-5004 table. |
| 7 | Try to upload `08`. | The upload is refused with “Invalid or damaged document.” |
| 8 | Optional: upload [`../documents/blank_unreadable.pdf`](../documents/blank_unreadable.pdf) as an invoice. | Extraction fails (no text). Enter the values by hand. |
| 9 | Approve a few documents, then export them. | The CSV or Excel file contains the approved values. |

## Checked results

Each file was run through the project's own AI pipeline (`ai.pipeline.process_document`, Rules-only mode, Gemini off) and through the backend's upload check (`file_service.inspect_file`) on 23 December 2026:

| File | Upload check | Outcome | Review required | Text read from | Values compared with this page |
|---|---|---|---|---|---|
| `01_PO-T-1001_purchase_order.pdf` | Accepted | SUCCESS | No | PDF text | All correct |
| `02_INV-T-5001_invoice_matches_PO-T-1001.pdf` | Accepted | SUCCESS | No | PDF text | All correct |
| `03_PO-T-1002_purchase_order.pdf` | Accepted | SUCCESS | No | PDF text | All correct |
| `04_INV-T-5002_invoice_price_differs_from_PO-T-1002.pdf` | Accepted | SUCCESS | No | PDF text | All correct |
| `05_INV-T-5001_duplicate_scan.jpg` | Accepted | SUCCESS | Yes | OCR | Header correct; row 2 description has one OCR typo |
| `06_INV-T-5003_invoice_wrong_total.pdf` | Accepted | PARTIAL | Yes | PDF text | All values read as printed; total mismatch flagged |
| `07_INV-T-5004_scanned_invoice.pdf` | Accepted | SUCCESS | No | OCR | All correct |
| `08_not_a_real_pdf.pdf` | Refused | FAILED | Yes | None | Not a PDF (UNREADABLE_DOCUMENT) |

These are results of the extraction step on this computer. The full flow in the web app (comparison, duplicate warning, approval, export) has not been run with this pack yet: use the steps above to test it. Results can differ with Hybrid mode (Gemini on) or with another OCR set-up.

## Correct values

### PO-T-1001 (purchase order): `01_PO-T-1001_purchase_order.pdf`

Supplier **Papyrus Test Supplies**, date **2026-12-01**, currency **EGP**.

| # | Description | Qty | Unit price | Line total |
|---|---|---:|---:|---:|
| 1 | A4 Copy Paper (box of 5 reams) | 10 | 250.00 | 2,500.00 |
| 2 | Blue Ballpoint Pens (pack of 50) | 20 | 35.00 | 700.00 |
| 3 | Heavy Duty Stapler | 5 | 180.00 | 900.00 |

Subtotal **4,100.00**, VAT (14%) **574.00**, total **4,674.00**.

### INV-T-5001 (invoice): `02_INV-T-5001_invoice_matches_PO-T-1001.pdf`

Supplier **Papyrus Test Supplies**, date **2026-12-05**, currency **EGP**, PO reference **PO-T-1001**.

| # | Description | Qty | Unit price | Line total |
|---|---|---:|---:|---:|
| 1 | A4 Copy Paper (box of 5 reams) | 10 | 250.00 | 2,500.00 |
| 2 | Blue Ballpoint Pens (pack of 50) | 20 | 35.00 | 700.00 |
| 3 | Heavy Duty Stapler | 5 | 180.00 | 900.00 |

Subtotal **4,100.00**, VAT (14%) **574.00**, total **4,674.00**.

### PO-T-1002 (purchase order): `03_PO-T-1002_purchase_order.pdf`

Supplier **Oasis Test Electronics**, date **2026-12-02**, currency **EGP**.

| # | Description | Qty | Unit price | Line total |
|---|---|---:|---:|---:|
| 1 | Wireless Mouse | 15 | 220.00 | 3,300.00 |
| 2 | USB-C Charger 65W | 8 | 450.00 | 3,600.00 |

Subtotal **6,900.00**, VAT (14%) **966.00**, total **7,866.00**.

### INV-T-5002 (invoice): `04_INV-T-5002_invoice_price_differs_from_PO-T-1002.pdf`

Supplier **Oasis Test Electronics**, date **2026-12-06**, currency **EGP**, PO reference **PO-T-1002**.

| # | Description | Qty | Unit price | Line total |
|---|---|---:|---:|---:|
| 1 | Wireless Mouse | 15 | 240.00 | 3,600.00 |
| 2 | USB-C Charger 65W | 8 | 450.00 | 3,600.00 |

Subtotal **7,200.00**, VAT (14%) **1,008.00**, total **8,208.00**.

### INV-T-5001 (invoice): `05_INV-T-5001_duplicate_scan.jpg`

Supplier **Papyrus Test Supplies**, date **2026-12-05**, currency **EGP**, PO reference **PO-T-1001**.

| # | Description | Qty | Unit price | Line total |
|---|---|---:|---:|---:|
| 1 | A4 Copy Paper (box of 5 reams) | 10 | 250.00 | 2,500.00 |
| 2 | Blue Ballpoint Pens (pack of 50) | 20 | 35.00 | 700.00 |
| 3 | Heavy Duty Stapler | 5 | 180.00 | 900.00 |

Subtotal **4,100.00**, VAT (14%) **574.00**, total **4,674.00**.

### INV-T-5003 (invoice): `06_INV-T-5003_invoice_wrong_total.pdf`

Supplier **Papyrus Test Supplies**, date **2026-12-08**, currency **EGP**.

| # | Description | Qty | Unit price | Line total |
|---|---|---:|---:|---:|
| 1 | Whiteboard Markers (set of 4) | 12 | 40.00 | 480.00 |
| 2 | Printer Toner Cartridge | 2 | 1,150.00 | 2,300.00 |

Subtotal **2,780.00**, VAT (14%) **389.20**, total **3,269.20** (printed; the correct total would be 3,169.20).

### INV-T-5004 (invoice): `07_INV-T-5004_scanned_invoice.pdf`

Supplier **Oasis Test Electronics**, date **2026-12-10**, currency **EGP**.

| # | Description | Qty | Unit price | Line total |
|---|---|---:|---:|---:|
| 1 | HDMI Cable 2m | 10 | 75.00 | 750.00 |
| 2 | Laptop Stand | 4 | 320.00 | 1,280.00 |

Subtotal **2,030.00**, VAT (14%) **284.20**, total **2,314.20**.

## Regenerating the files

```powershell
.venv\Scripts\python.exe test-data/manual-test-pack/generate_pack.py test-data/manual-test-pack
```

This rewrites `documents/` and `expected_results.json` with the same content. It needs PyMuPDF, NumPy and OpenCV from `ai/requirements.txt`.

For more extraction tests, the AI evaluation set has 21 more documents in [`ai-eval/documents/`](../../ai-eval/documents) with their correct values in [`ai-eval/ground_truth/`](../../ai-eval/ground_truth).
