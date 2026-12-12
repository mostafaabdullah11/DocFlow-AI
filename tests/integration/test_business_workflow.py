"""QA-01 §L–§R — validation, duplicates, PO matching, review/approval, export, dashboard.

All business data is entered through the same API an employee uses
(PUT /documents/{id}/data), on top of real uploads processed by the AI module.
"""
import csv
import io
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from qa_support import invoice_data, rules


@pytest.fixture
def invoice(tenant):
    return tenant.upload_ok("invoice_with_items_01.pdf")


# --------------------------------------------------------------------------
# Financial validation (R1–R6)
# --------------------------------------------------------------------------

def test_tc_val_01_correct_invoice_has_no_calculation_errors(tenant, invoice):
    tenant.save_ok(invoice["document_id"], invoice_data())
    open_rules = rules(tenant.checks(invoice["document_id"])["issues"])
    assert not open_rules & {"R1", "R2", "R3", "R4", "R5"}


def test_tc_val_02_wrong_total_raises_r1(tenant, invoice):
    tenant.save_ok(invoice["document_id"], invoice_data(total_amount="3500.00"))
    issues = tenant.checks(invoice["document_id"])["issues"]
    r1 = [i for i in issues if i["rule_code"] == "R1"]
    assert r1 and r1[0]["severity"] == "ERROR"


def test_tc_val_03_wrong_line_total_raises_r3_with_line_number(tenant, invoice):
    data = invoice_data()
    data["items"][1]["line_total"] = "999.00"
    tenant.save_ok(invoice["document_id"], data)
    r3 = [i for i in tenant.checks(invoice["document_id"])["issues"] if i["rule_code"] == "R3"]
    assert r3 and r3[0]["line_no"] == 2


def test_tc_val_04_wrong_subtotal_raises_r2(tenant, invoice):
    tenant.save_ok(invoice["document_id"], invoice_data(subtotal="2900.00", total_amount="3320.00"))
    assert "R2" in rules(tenant.checks(invoice["document_id"])["issues"])


def test_tc_val_05_missing_number_raises_r4(tenant, invoice):
    tenant.save_ok(invoice["document_id"], invoice_data(number=None))
    assert "R4" in rules(tenant.checks(invoice["document_id"])["issues"])


def test_tc_val_06_negative_quantity_is_rejected_or_flagged(tenant, invoice):
    data = invoice_data()
    data["items"][0]["quantity"] = "-10"
    response = tenant.save(invoice["document_id"], data)
    if response.status_code == 200:
        assert "R5" in rules(tenant.checks(invoice["document_id"])["issues"])
    else:
        assert response.status_code == 422


def test_tc_val_07_correction_reruns_validation_without_stale_duplicates(tenant, invoice):
    doc = invoice["document_id"]
    tenant.save_ok(doc, invoice_data(total_amount="3500.00"))
    tenant.save_ok(doc, invoice_data(total_amount="3500.00"))
    issues = tenant.checks(doc)["issues"]
    assert len([i for i in issues if i["rule_code"] == "R1"]) == 1   # not accumulated
    tenant.save_ok(doc, invoice_data())
    assert "R1" not in rules(tenant.checks(doc)["issues"])


def test_tc_val_08_acknowledgement_records_user_and_note(tenant, invoice, db):
    tenant.save_ok(invoice["document_id"], invoice_data(total_amount="3500.00"))
    issue = next(i for i in tenant.checks(invoice["document_id"])["issues"] if i["rule_code"] == "R1")
    response = tenant.client.post(f"/issues/{issue['id']}/acknowledge", headers=tenant.headers,
                                  json={"note": "Supplier confirmed rounding"})
    assert response.status_code == 200, response.text
    assert response.json()["acknowledged"] is True
    row = db.execute("SELECT is_acknowledged, acknowledged_by::text, acknowledged_at, note "
                     "FROM validation_issues WHERE id = %s", (issue["id"],)).fetchone()
    assert row[0] is True and row[1] == tenant.admin_id and row[2] is not None
    assert row[3] == "Supplier confirmed rounding"


# --------------------------------------------------------------------------
# Duplicate detection
# --------------------------------------------------------------------------

def _flags(tenant, document_id):
    response = tenant.client.get(f"/documents/{document_id}/duplicate-flags", headers=tenant.headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_tc_dup_01_same_file_is_flagged(tenant, invoice):
    second = tenant.upload_ok("invoice_with_items_01.pdf")
    flags = _flags(tenant, second["document_id"])
    assert any(f["matched_document_id"] == invoice["document_id"] for f in flags)
    assert any(b.startswith("SAME_FILE") for f in flags for b in f["basis"])


def test_tc_dup_02_same_supplier_and_number_is_flagged_ignoring_format(tenant):
    first = tenant.upload_ok("invoice_with_items_01.pdf")
    second = tenant.upload_ok("invoice_discount_04.pdf")
    tenant.save_ok(first["document_id"], invoice_data(number="INV-2026-105", supplier_name="ABC Supplies"))
    tenant.save_ok(second["document_id"], invoice_data(number="inv 2026 105", supplier_name="ABC Supplies"))
    flags = _flags(tenant, second["document_id"])
    assert any("SUPPLIER_AND_NUMBER" in f["basis"] for f in flags)


def test_tc_dup_03_same_number_different_supplier_is_not_flagged(tenant):
    first = tenant.upload_ok("invoice_with_items_01.pdf")
    second = tenant.upload_ok("invoice_discount_04.pdf")
    tenant.save_ok(first["document_id"], invoice_data(number="INV-7", supplier_name="Supplier One"))
    tenant.save_ok(second["document_id"], invoice_data(number="INV-7", supplier_name="Supplier Two"))
    assert not any("SUPPLIER_AND_NUMBER" in f["basis"] for f in _flags(tenant, second["document_id"]))


def test_tc_dup_04_other_company_documents_are_never_compared(tenant, other_tenant):
    tenant.upload_ok("invoice_with_items_01.pdf")
    theirs = other_tenant.upload_ok("invoice_with_items_01.pdf")
    assert _flags(other_tenant, theirs["document_id"]) == []


def test_tc_dup_05_confirm_marks_duplicate_and_blocks_editing(tenant, invoice, db):
    second = tenant.upload_ok("invoice_with_items_01.pdf")
    flag = _flags(tenant, second["document_id"])[0]
    response = tenant.client.post(f"/duplicate-flags/{flag['id']}/resolve", headers=tenant.headers,
                                  json={"resolution": "CONFIRMED", "note": "Same invoice uploaded twice"})
    assert response.status_code == 200, response.text
    assert tenant.get(second["document_id"])["status"] == "DUPLICATE"
    row = db.execute("SELECT resolution, resolved_by::text, resolved_at FROM duplicate_flags WHERE id = %s",
                     (flag["id"],)).fetchone()
    assert row[0] == "CONFIRMED" and row[1] == tenant.admin_id and row[2] is not None
    assert tenant.save(second["document_id"], invoice_data()).status_code == 409


def test_tc_dup_06_reprocessing_does_not_repeat_flags(tenant, invoice):
    second = tenant.upload_ok("invoice_with_items_01.pdf")
    before = len(_flags(tenant, second["document_id"]))
    assert tenant.reprocess(second["document_id"]).status_code == 202
    assert len(_flags(tenant, second["document_id"])) == before


# --------------------------------------------------------------------------
# Invoice – purchase order matching
# --------------------------------------------------------------------------

def _po_data(unit_price="50.00", quantity="100", total="5000.00", **changes):
    data = {
        "number": "PO-QA-100",
        "supplier_name": "ABC Supplies",
        "business_date": "2026-10-01",
        "currency": "EGP",
        "total_amount": total,
        "items": [{"description": "Product A", "quantity": quantity,
                   "unit_price": unit_price, "line_total": total}],
    }
    data.update(changes)
    return data


def _invoice_for_po(unit_price, total, **changes):
    data = invoice_data(
        supplier_name="ABC Supplies", subtotal=total, tax_amount="0.00", total_amount=total,
        items=[{"description": "Product A", "quantity": "100", "unit_price": unit_price,
                "line_total": total}])
    data.update(changes)
    return data


def _compare(tenant, invoice_id, po_id):
    revision = tenant.get(invoice_id)["updated_at"]
    return tenant.client.post("/matches", headers=tenant.headers, json={
        "revision": revision, "invoice_document_id": invoice_id, "po_document_id": po_id})


@pytest.fixture
def po(tenant):
    document = tenant.upload_ok("po_01.pdf", kind="PO")
    tenant.save_ok(document["document_id"], _po_data())
    return document


def test_tc_match_01_price_difference_50_vs_55(tenant, invoice, po):
    tenant.save_ok(invoice["document_id"], _invoice_for_po("55.00", "5500.00"))

    candidates = tenant.client.get(f"/documents/{invoice['document_id']}/po-candidates",
                                   headers=tenant.headers)
    assert candidates.status_code == 200
    assert po["document_id"] in str(candidates.json())

    response = _compare(tenant, invoice["document_id"], po["document_id"])
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["result"] == "HAS_DIFFERENCES"
    by_field = {d["field"]: d for d in result["differences"]}
    unit = next(d for name, d in by_field.items() if name.endswith("Unit price"))
    assert Decimal(unit["difference"]) == Decimal("5.00")
    assert Decimal(by_field["Total amount"]["difference"]) == Decimal("500.00")

    stored = tenant.client.get(f"/documents/{invoice['document_id']}/matches", headers=tenant.headers)
    assert stored.status_code == 200 and "HAS_DIFFERENCES" in stored.text


def test_tc_match_02_exact_match(tenant, invoice, po):
    tenant.save_ok(invoice["document_id"], _invoice_for_po("50.00", "5000.00"))
    response = _compare(tenant, invoice["document_id"], po["document_id"])
    assert response.status_code == 201, response.text
    assert response.json()["result"] == "MATCHED"


def test_tc_match_03_missing_product_and_currency_difference(tenant, invoice, po):
    data = _invoice_for_po("50.00", "5000.00", currency="USD")
    data["items"][0]["description"] = "Product Z"
    tenant.save_ok(invoice["document_id"], data)
    result = _compare(tenant, invoice["document_id"], po["document_id"]).json()
    fields = {d["field"] for d in result["differences"]}
    assert "Currency" in fields
    assert any(f.startswith("product a") or f.lower().startswith("product a") for f in fields)
    assert any(f.lower().startswith("product z") for f in fields)


def test_tc_match_04_cross_company_po_is_not_found(tenant, other_tenant, invoice):
    their_po = other_tenant.upload_ok("po_01.pdf", kind="PO")
    response = _compare(tenant, invoice["document_id"], their_po["document_id"])
    assert response.status_code == 404


# --------------------------------------------------------------------------
# Review and approval
# --------------------------------------------------------------------------

def test_tc_app_01_review_then_approve_records_identities(tenant, invoice, db):
    doc = invoice["document_id"]
    tenant.save_ok(doc, invoice_data())
    reviewed = tenant.review(doc)
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "REVIEWED"
    approved = tenant.approve(doc)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    row = db.execute("SELECT reviewed_by::text, reviewed_at, approved_by::text, approved_at "
                     "FROM documents WHERE id = %s", (doc,)).fetchone()
    assert row[0] == tenant.admin_id and row[1] is not None
    # separation of duties: the approver is a different, privileged user
    assert row[2] == tenant.approver["id"] and row[3] is not None


def test_tc_app_02_approved_document_is_read_only(tenant, invoice):
    doc = invoice["document_id"]
    tenant.save_ok(doc, invoice_data())
    assert tenant.review(doc).status_code == 200
    assert tenant.approve(doc).status_code == 200
    assert tenant.save(doc, invoice_data()).status_code == 409
    assert tenant.approve(doc).status_code == 409      # repeated approval is refused safely
    assert tenant.get(doc)["status"] == "APPROVED"


def test_tc_app_03_approval_requires_review_first(tenant, invoice):
    tenant.save_ok(invoice["document_id"], invoice_data())
    response = tenant.approve(invoice["document_id"])
    assert response.status_code == 409
    assert tenant.get(invoice["document_id"])["status"] == "PENDING_REVIEW"


def test_tc_app_04_missing_required_field_blocks_approval(tenant, invoice):
    doc = invoice["document_id"]
    tenant.save_ok(doc, invoice_data(supplier_name=None))
    review = tenant.review(doc)
    if review.status_code == 200:
        assert tenant.approve(doc).status_code in (409, 422)
    else:
        assert review.status_code in (409, 422)
    assert tenant.get(doc)["status"] != "APPROVED"


def test_tc_app_05_unacknowledged_error_blocks_until_acknowledged(tenant, invoice):
    doc = invoice["document_id"]
    tenant.save_ok(doc, invoice_data(total_amount="3500.00"))
    assert tenant.review(doc).status_code == 200
    assert tenant.approve(doc).status_code in (409, 422)
    issue = next(i for i in tenant.checks(doc)["issues"] if i["rule_code"] == "R1")
    ack = tenant.client.post(f"/issues/{issue['id']}/acknowledge", headers=tenant.headers,
                             json={"note": "Accepted by finance"})
    assert ack.status_code == 200, ack.text
    if tenant.get(doc)["status"] != "REVIEWED":
        assert tenant.review(doc).status_code == 200
    assert tenant.approve(doc).status_code == 200
    # acknowledgement does not erase the warning: it stays visible
    assert any(i["rule_code"] == "R1" and i["acknowledged"] for i in tenant.checks(doc)["issues"])


def test_tc_app_06_unresolved_duplicate_blocks_approval(tenant, invoice):
    second = tenant.upload_ok("invoice_with_items_01.pdf")
    doc = second["document_id"]
    tenant.save_ok(doc, invoice_data())
    assert tenant.review(doc).status_code == 200
    assert tenant.approve(doc).status_code in (409, 422)
    flag = _flags(tenant, doc)[0]
    assert tenant.client.post(f"/duplicate-flags/{flag['id']}/resolve", headers=tenant.headers,
                              json={"resolution": "DISMISSED", "note": "Different delivery"}
                              ).status_code == 200
    if tenant.get(doc)["status"] != "REVIEWED":
        assert tenant.review(doc).status_code == 200
    assert tenant.approve(doc).status_code == 200


def test_tc_app_07_failed_extraction_can_be_completed_manually(tenant):
    import pymupdf

    with pymupdf.open() as pdf:
        pdf.new_page()
        blank = pdf.tobytes()
    document = tenant.upload_ok(blank, filename="unreadable.pdf")
    assert document["extraction"]["outcome"] == "FAILED"
    doc = document["document_id"]
    saved = tenant.save_ok(doc, invoice_data())
    assert saved["extraction"]["invoice"]["total_amount"] in ("3420.00", "3420")
    assert tenant.review(doc).status_code == 200
    assert tenant.approve(doc).status_code == 200


def test_tc_app_08_stale_revision_is_conflict(tenant, invoice):
    doc = invoice["document_id"]
    old = tenant.get(doc)["updated_at"]
    tenant.save_ok(doc, invoice_data())
    response = tenant.client.post(f"/documents/{doc}/review", headers=tenant.headers,
                                  json={"revision": old})
    assert response.status_code == 409


# --------------------------------------------------------------------------
# Export
# --------------------------------------------------------------------------

def _approve(tenant, doc, data):
    tenant.save_ok(doc, data)
    assert tenant.review(doc).status_code == 200
    assert tenant.approve(doc).status_code == 200


def test_tc_exp_01_csv_contains_only_approved_documents_with_line_items(tenant, invoice):
    pending = tenant.upload_ok("invoice_discount_04.pdf")
    # A different supplier: same supplier + total + date with another number is,
    # correctly, a PROBABLE_DUPLICATE (AI-02-F) and would block the approval.
    tenant.save_ok(pending["document_id"],
                   invoice_data(number="INV-PENDING", supplier_name="QA Pending Supplier"))
    _approve(tenant, invoice["document_id"], invoice_data(number="INV-APPROVED"))

    response = tenant.export("csv")
    assert response.status_code == 200, response.text
    assert ".csv" in response.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert {row["Number"] for row in rows} == {"INV-APPROVED"}
    assert len(rows) == 3                                   # one row per line item
    assert sorted(Decimal(row["Line total"]) for row in rows) == [Decimal("1000.00")] * 3
    assert {row["Total"] for row in rows} == {"3420.00"}
    assert {(row["Subtotal"], row["Tax"], row["Discount"]) for row in rows} == {("3000.00", "420.00", "0.00")}


def test_tc_exp_02_xlsx_has_documents_and_line_items_sheets(tenant, invoice):
    _approve(tenant, invoice["document_id"], invoice_data(number="INV-XLSX"))
    response = tenant.export("xlsx")
    assert response.status_code == 200, response.text
    workbook = load_workbook(io.BytesIO(response.content))
    assert {"Documents", "Line Items"} <= set(workbook.sheetnames)
    values = [cell.value for row in workbook["Documents"].iter_rows() for cell in row]
    assert "INV-XLSX" in values
    assert workbook["Line Items"].max_row == 4               # header + 3 items


def test_tc_exp_03_formula_injection_is_neutralised(tenant, invoice):
    _approve(tenant, invoice["document_id"], invoice_data(supplier_name="=HYPERLINK(\"http://x\")"))
    text = tenant.export("csv").content.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    assert all(not row["Supplier"].startswith("=") for row in rows)
    assert rows[0]["Supplier"].startswith("'=")


def test_tc_exp_04_supplier_filter_and_other_company_excluded(tenant, other_tenant, invoice):
    _approve(tenant, invoice["document_id"], invoice_data(number="INV-MINE", supplier_name="Mine Ltd"))
    theirs = other_tenant.upload_ok("invoice_with_items_01.pdf")
    _approve(other_tenant, theirs["document_id"], invoice_data(number="INV-THEIRS"))

    rows = list(csv.DictReader(io.StringIO(tenant.export("csv").content.decode("utf-8-sig"))))
    assert {row["Number"] for row in rows} == {"INV-MINE"}
    filtered = tenant.export("csv", supplier="Nobody")
    assert list(csv.DictReader(io.StringIO(filtered.content.decode("utf-8-sig")))) == []


def test_tc_exp_05_invalid_format_is_rejected(tenant):
    assert tenant.export("pdf").status_code == 422


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------

def _dashboard(tenant):
    response = tenant.client.get("/dashboard", headers=tenant.headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_tc_dash_01_new_company_has_zero_counts(tenant):
    assert _dashboard(tenant) == {"uploaded": 0, "processed": 0, "awaiting_review": 0,
                                  "approved": 0, "potential_duplicates": 0, "with_warnings": 0}


def test_tc_dash_02_counts_follow_documents_without_double_counting(tenant, other_tenant, invoice):
    duplicate = tenant.upload_ok("invoice_with_items_01.pdf")                         # SAME_FILE flag
    data = invoice_data(total_amount="1.00")
    data["items"][0]["line_total"] = "1.00"                                          # several ERRORs
    tenant.save_ok(duplicate["document_id"], data)
    _approve(tenant, invoice["document_id"], invoice_data(number="INV-DASH"))
    low_quality = tenant.upload_ok("invoice_jpg_lowq_13.jpg")                          # OCR, low confidence
    other_tenant.upload_ok("po_01.pdf", kind="PO")                                    # other company

    # Expected values derived independently from the API, per documented definitions:
    # "with warnings" = documents having at least one WARNING-severity issue
    # (docs/database/db-review-decisions.md); ERRORs are reported separately.
    def has_warning(document_id):
        return any(i["severity"] == "WARNING" for i in tenant.checks(document_id)["issues"])

    warned = [d for d in (invoice["document_id"], duplicate["document_id"], low_quality["document_id"])
              if has_warning(d)]
    assert has_warning(low_quality["document_id"])            # R6 low-confidence warning exists

    counts = _dashboard(tenant)
    assert counts["uploaded"] == 3
    assert counts["processed"] == 3
    assert counts["approved"] == 1
    assert counts["awaiting_review"] == 2
    assert counts["potential_duplicates"] == 1                # one document, several flags/issues
    assert counts["with_warnings"] == len(warned)
