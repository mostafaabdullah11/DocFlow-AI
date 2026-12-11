"""QA-01 §I/§J/§K — upload, storage, processing lifecycle, search and details."""
import json

from qa_support import DOCUMENTS, ROOT, sha256

TRUTH = ROOT / "ai-eval" / "ground_truth"


def test_tc_up_01_searchable_pdf_is_stored_and_processed(tenant, db):
    content = (DOCUMENTS / "invoice_with_items_01.pdf").read_bytes()
    document = tenant.upload_ok("invoice_with_items_01.pdf")

    # Lifecycle: UPLOADED -> PROCESSING -> PENDING_REVIEW (durable worker completed)
    assert document["status"] == "PENDING_REVIEW"
    assert document["extraction"]["outcome"] == "SUCCESS"
    assert document["extraction"]["method"] == "PDF_TEXT"

    truth = json.loads((TRUTH / "invoice_with_items_01.json").read_text(encoding="utf-8"))
    invoice = document["extraction"]["invoice"]
    assert invoice["invoice_number"] == truth["header"]["number"]
    assert len(invoice["line_items"]) == len(truth["items"])

    row = db.execute(
        "SELECT company_id::text, uploaded_by::text, size_bytes, sha256, file_data, mime_type, "
        "original_filename, extraction_outcome, ocr_text FROM documents WHERE id = %s",
        (document["document_id"],),
    ).fetchone()
    company, uploader, size, digest, data, mime, filename, outcome, text = row
    assert (company, uploader) == (tenant.company_id, tenant.admin_id)
    assert (size, digest, bytes(data)) == (len(content), sha256(content), content)
    assert (mime, filename, outcome) == ("application/pdf", "invoice_with_items_01.pdf", "SUCCESS")
    assert truth["header"]["number"] in text


def test_tc_up_02_original_file_is_returned_unchanged(tenant):
    content = (DOCUMENTS / "invoice_png_clear_11.png").read_bytes()
    document = tenant.upload_ok("invoice_png_clear_11.png")
    response = tenant.client.get(f"/documents/{document['document_id']}/file", headers=tenant.headers)
    assert response.status_code == 200
    assert response.content == content
    assert response.headers["content-type"].startswith("image/png")
    assert "no-store" in response.headers["cache-control"]


def test_tc_up_03_image_is_processed_with_ocr(tenant):
    document = tenant.upload_ok("invoice_png_clear_11.png")
    assert document["status"] == "PENDING_REVIEW"
    assert document["extraction"]["method"] == "OCR"
    assert document["extraction"]["outcome"] in ("SUCCESS", "PARTIAL")


def test_tc_up_04_purchase_order_upload(tenant):
    document = tenant.upload_ok("po_01.pdf", kind="PO")
    assert document["document_type"] == "PO"
    assert document["extraction"]["purchase_order"]["po_number"]


def test_tc_proc_01_status_endpoint_and_reprocess(tenant):
    document = tenant.upload_ok("invoice_with_items_01.pdf")
    status = tenant.client.get(f"/documents/{document['document_id']}/status", headers=tenant.headers)
    assert status.status_code == 200
    assert status.json()["status"] == "PENDING_REVIEW"

    again = tenant.client.post(f"/documents/{document['document_id']}/reprocess", headers=tenant.headers)
    assert again.status_code == 202
    after = tenant.process_until_ready(document["document_id"])
    assert after["status"] == "PENDING_REVIEW"          # not stuck in PROCESSING
    assert after["extraction"]["outcome"] == "SUCCESS"


def test_tc_proc_02_unreadable_document_fails_safely_and_stays_reviewable(tenant):
    # A valid but blank PDF page: no text layer and nothing for OCR to read.
    import pymupdf

    with pymupdf.open() as pdf:
        pdf.new_page()
        blank = pdf.tobytes()
    document = tenant.upload_ok(blank, filename="blank.pdf")
    assert document["status"] == "PENDING_REVIEW"
    assert document["extraction"]["outcome"] == "FAILED"


def test_tc_doc_01_search_filters_and_pagination(tenant):
    invoice = tenant.upload_ok("invoice_with_items_01.pdf")
    po = tenant.upload_ok("po_01.pdf", kind="PO")
    number = invoice["extraction"]["invoice"]["invoice_number"]
    supplier = invoice["extraction"]["invoice"]["supplier_name"]

    def listing(**params):
        response = tenant.client.get("/documents", headers=tenant.headers, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    assert [d["document_id"] for d in listing(search=number)["items"]] == [invoice["document_id"]]
    assert invoice["document_id"] in [d["document_id"] for d in listing(search=supplier[:5])["items"]]
    assert {d["document_type"] for d in listing(document_type="PO")["items"]} == {"PO"}
    assert {d["status"] for d in listing(status="PENDING_REVIEW")["items"]} == {"PENDING_REVIEW"}
    assert listing(search="no-such-document-xyz")["total"] == 0

    first = listing(page=1, page_size=1)
    second = listing(page=2, page_size=1)
    assert first["total"] == second["total"] == 2
    assert {first["items"][0]["document_id"], second["items"][0]["document_id"]} == {
        invoice["document_id"], po["document_id"]}
    assert listing(page=3, page_size=1)["items"] == []

    bad = tenant.client.get("/documents", headers=tenant.headers,
                            params={"date_from": "2026-12-31", "date_to": "2026-01-01"})
    assert bad.status_code == 422
    assert tenant.client.get("/documents", headers=tenant.headers, params={"page": 0}).status_code == 422


def test_tc_doc_02_ocr_text_endpoint(tenant):
    document = tenant.upload_ok("invoice_with_items_01.pdf")
    response = tenant.client.get(f"/documents/{document['document_id']}/ocr-text", headers=tenant.headers)
    assert response.status_code == 200
    assert response.json()["text"].strip()
