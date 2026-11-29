"""Regression tests for DB-01 review fixes."""

from datetime import datetime

from conftest import (
    mkdoc,
    mkinvoice,
    mkpo,
    require_failure,
)


def test_creation_timestamps(db, tenants):
    company = tenants["a"]
    user = tenants["ua"]

    invoice_doc = mkdoc(db, company, user)
    invoice = mkinvoice(db, company, invoice_doc)

    po_doc = mkdoc(db, company, user, kind="PO")
    po = mkpo(db, company, po_doc)

    checks = [
        ("SELECT created_at FROM companies WHERE id=%s", company),
        ("SELECT created_at FROM users WHERE id=%s", user),
        ("SELECT created_at FROM documents WHERE id=%s", invoice_doc),
        ("SELECT created_at FROM invoices WHERE id=%s", invoice),
        ("SELECT created_at FROM purchase_orders WHERE id=%s", po),
        ("SELECT updated_at FROM documents WHERE id=%s", invoice_doc),
    ]

    for query, record_id in checks:
        value = db.execute(query, (record_id,)).fetchone()[0]
        assert isinstance(value, datetime)
        assert value.tzinfo is not None
        assert value.utcoffset() is not None


def test_valid_extraction_outcomes(db, tenants):
    for outcome in (None, "SUCCESS", "PARTIAL", "FAILED"):
        doc_id = mkdoc(
            db,
            tenants["a"],
            tenants["ua"],
            extraction_outcome=outcome,
        )

        actual = db.execute(
            "SELECT extraction_outcome FROM documents WHERE id=%s",
            (doc_id,),
        ).fetchone()[0]

        assert actual == outcome


def test_invalid_extraction_outcome_rejected(db, tenants):
    doc_id = mkdoc(db, tenants["a"], tenants["ua"])

    require_failure(
        db,
        "UPDATE documents SET extraction_outcome=%s WHERE id=%s",
        ("UNKNOWN", doc_id),
        "23514",
    )
