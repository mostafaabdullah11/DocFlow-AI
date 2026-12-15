"""QA-02-C (audit, processing) — tamper-evident audit chain and durable processing jobs.

The tamper test edits one audit row of a throwaway test company directly in
the disposable ``*_test`` database (the immutability trigger is bypassed with
``session_replication_role = replica``, which only a superuser can do), checks
that verification reports the exact row, and then restores the original value.
"""
from __future__ import annotations

import csv
import io

import psycopg
import pytest

from qa_support import invoice_data


def _verify(tenant):
    response = tenant.client.get("/audit-logs/verify", headers=tenant.headers)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def audited(tenant):
    doc = tenant.upload_ok("invoice_with_items_01.pdf")["document_id"]
    tenant.save_ok(doc, invoice_data())
    assert tenant.review(doc).status_code == 200
    assert tenant.approve(doc).status_code == 200
    return doc


def test_workflow_actions_are_audited_with_actor_and_chain_is_valid(tenant, audited, db):
    rows = db.execute(
        "SELECT action, actor_user_id::text, outcome FROM audit_logs "
        "WHERE company_id=%s AND entity_id=%s ORDER BY id", (tenant.company_id, audited)).fetchall()
    by_action = {action: actor for action, actor, _ in rows}
    assert {"document.upload", "document.edit", "document.review", "document.approve"} <= set(by_action)
    assert by_action["document.upload"] == tenant.admin_id
    assert by_action["document.approve"] == tenant.approver["id"]
    assert _verify(tenant)["valid"] is True


def test_audit_rows_cannot_be_changed_or_deleted(tenant, audited, db):
    row_id = db.execute("SELECT id FROM audit_logs WHERE company_id=%s ORDER BY id LIMIT 1",
                        (tenant.company_id,)).fetchone()[0]
    for statement in ("UPDATE audit_logs SET outcome='FAILURE' WHERE id=%s",
                      "DELETE FROM audit_logs WHERE id=%s"):
        with pytest.raises(psycopg.Error):
            db.execute(statement, (row_id,))          # trigger refuses even the superuser
        with pytest.raises(psycopg.Error):
            with db.transaction():
                db.execute("SET LOCAL ROLE docflow_app")
                db.execute(statement, (row_id,))      # and the application role has no grant
    assert _verify(tenant)["valid"] is True


def test_tampering_is_detected_at_the_changed_row_and_only_for_that_company(
        tenant, other_tenant, audited, db):
    row_id, original = db.execute(
        "SELECT id, outcome FROM audit_logs WHERE company_id=%s AND action='document.review'",
        (tenant.company_id,)).fetchone()
    assert _verify(other_tenant)["valid"] is True
    try:
        with db.transaction():
            db.execute("SET LOCAL session_replication_role = replica")
            db.execute("UPDATE audit_logs SET outcome='FAILURE' WHERE id=%s", (row_id,))
        broken = _verify(tenant)
        assert broken["valid"] is False
        assert str(broken["first_broken_id"]) == str(row_id)
        assert _verify(other_tenant)["valid"] is True, "per-company chains are independent"
    finally:
        with db.transaction():
            db.execute("SET LOCAL session_replication_role = replica")
            db.execute("UPDATE audit_logs SET outcome=%s WHERE id=%s", (original, row_id))
    assert _verify(tenant)["valid"] is True


def test_audit_export_is_company_scoped_and_itself_audited(tenant, other_tenant, audited, db):
    response = tenant.client.get("/audit-logs/export", headers=tenant.headers)
    assert response.status_code == 200, response.text
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert rows and any(audited in (r.get("entity_id") or "") for r in rows)
    other = other_tenant.client.get("/audit-logs/export", headers=other_tenant.headers)
    assert audited not in other.text
    exported = db.execute("SELECT count(*) FROM audit_logs WHERE company_id=%s AND action='audit.export'",
                          (tenant.company_id,)).fetchone()[0]
    assert exported >= 1


def test_failing_extraction_is_retried_then_dead_and_document_stays_reviewable(tenant, db):
    import pymupdf

    with pymupdf.open() as pdf:
        pdf.new_page()
        blank = pdf.tobytes()
    document = tenant.upload_ok(blank, filename="blank.pdf")
    job = db.execute("SELECT status, attempts, max_attempts, last_error FROM processing_jobs "
                     "WHERE company_id=%s AND document_id=%s", (tenant.company_id, document["document_id"])
                     ).fetchone()
    status, attempts, max_attempts, last_error = job
    assert status == "DEAD" and attempts == max_attempts >= 2, job
    for leak in ("Traceback", "\\", "/app/", "File \""):
        assert leak not in (last_error or ""), "job errors must not expose internals"
    assert document["status"] == "PENDING_REVIEW"
    assert tenant.save(document["document_id"], invoice_data()).status_code == 200


def test_successful_job_runs_once_and_is_not_reclaimed(tenant, db):
    document = tenant.upload_ok("invoice_with_items_01.pdf")
    assert tenant.drain_jobs() == 0, "a finished job must not be claimed again"
    status, attempts = db.execute(
        "SELECT status, attempts FROM processing_jobs WHERE company_id=%s AND document_id=%s",
        (tenant.company_id, document["document_id"])).fetchone()
    assert (status, attempts) == ("SUCCEEDED", 1)
    metrics = tenant.client.get("/operations/jobs/metrics", headers=tenant.headers)
    assert metrics.status_code == 200, metrics.text
