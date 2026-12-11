
"""Release checks; PostgreSQL cases require a migrated isolated *_test DB."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from sqlalchemy import inspect, text
from sqlalchemy.orm import configure_mappers

from app.db.models import Base

from app.repositories.postgres_workflow_repository import (
    PostgresWorkflow,
)

from app.services import processing_service, processing_worker

from test_postgres_workspace import pg_environment  # noqa: F401  (pytest fixture)

from test_postgres_workflow import (
    setup_document,
    editable_data,
    save_document,
)


def test_orm_mappings_configure():

    configure_mappers()

    assert set(Base.metadata.tables) == {
        "companies",
        "users",
        "documents",
        "invoices",
        "invoice_items",
        "purchase_orders",
        "po_items",
        "po_matches",
        "validation_issues",
        "duplicate_flags",
    }

    assert all(
        "id" in table.primary_key.columns
        for table in Base.metadata.tables.values()
    )


def test_mappings_match_migrated_columns(pg_environment):

    with pg_environment["factory"]() as session:

        db = inspect(session.get_bind())

        for name, table in Base.metadata.tables.items():

            assert set(table.columns.keys()) == {
                column["name"]
                for column in db.get_columns(name)
            }

            assert set(
                db.get_pk_constraint(name)["constrained_columns"]
            ) == {"id"}


def test_upload_real_ai_and_ocr_text_api(
    pg_environment,
    monkeypatch,
):

    from app.api import workspace as routes
    from app.api import workflow as workflow_routes

    env = pg_environment

    monkeypatch.setattr(
        routes,
        "workspace",
        env["repository"],
    )

    monkeypatch.setattr(
        routes,
        "get_settings",
        lambda: SimpleNamespace(
            AUTH_STORAGE="postgres",
            MAX_UPLOAD_SIZE=10 * 1024 * 1024,
            MAX_PDF_PAGES=10,
        ),
    )

    monkeypatch.setattr(
        processing_service,
        "get_settings",
        lambda: SimpleNamespace(
            AI_PROCESSING_MODE="real",
            is_production=False,
        ),
    )

    monkeypatch.setattr(
        processing_worker,
        "get_settings",
        processing_service.get_settings,
    )

    app = FastAPI()

    app.include_router(routes.router)

    actor = {
        "user": env["admin_a"],
    }

    app.dependency_overrides[
        routes.workspace_user
    ] = lambda: actor["user"]

    app.dependency_overrides[
        workflow_routes.workflow_user
    ] = lambda: actor["user"]

    app.dependency_overrides[
        workflow_routes.get_workflow
    ] = lambda: PostgresWorkflow(env["factory"])

    sample = (
        Path(__file__).resolve().parents[2]
        / "ai-eval/documents/invoice_scanned_02.pdf"
    )

    with TestClient(app) as client:

        response = client.post(
            "/documents",
            data={
                "document_type": "INVOICE",
            },
            files={
                "file": (
                    sample.name,
                    sample.read_bytes(),
                    "application/pdf",
                ),
            },
        )

        assert response.status_code == 201, response.text

        doc_id = response.json()["document_id"]

        # Upload must create a durable processing job.
        queued_response = client.get(
            f"/documents/{doc_id}"
        )

        assert (
            queued_response.status_code == 200
        ), queued_response.text

        assert (
            queued_response.json()["status"]
            == "PROCESSING"
        )

        # Run the actual processing worker against
        # the isolated PostgreSQL test database.
        worker = processing_worker.ProcessingWorker(
            env["factory"],
            worker_id="release-integration-test",
        )

        assert worker.run_once(
            env["company_a"].id
        ) is True

        # Verify the persisted extraction result.
        stored_response = client.get(
            f"/documents/{doc_id}"
        )

        assert (
            stored_response.status_code == 200
        ), stored_response.text

        stored = stored_response.json()

        assert stored["status"] == "PENDING_REVIEW"

        assert stored["extraction"]["outcome"] == "SUCCESS"

        assert stored["extraction"]["method"] == "OCR"

        assert (
            stored["extraction"]["invoice"]["invoice_number"]
            == "INV-SCAN-002"
        )

        assert stored["extraction"]["invoice"]["line_items"]

        ocr = client.get(
            f"/documents/{doc_id}/ocr-text"
        )

        assert ocr.status_code == 200

        assert "no-store" in ocr.headers["cache-control"]

        assert ocr.json()["text"].strip()

        # Cross-company access must remain forbidden.
        actor["user"] = env["admin_b"]

        assert client.get(
            f"/documents/{doc_id}/ocr-text"
        ).status_code == 404

        with env["factory"]() as session:

            assert session.execute(
                text("""
                    SELECT ocr_text
                    FROM documents
                    WHERE id = :id
                """),
                {
                    "id": UUID(doc_id),
                },
            ).scalar_one() == ocr.json()["text"]


def test_processing_claim_and_stalled_retry(
    pg_environment,
):

    env = pg_environment

    company = env["company_a"].id
    user = env["admin_a"].id

    doc = setup_document(env)

    workflow = PostgresWorkflow(
        env["factory"]
    )

    def claim():

        try:

            return workflow.begin_processing(
                company,
                user,
                doc.document_id,
            )

        except HTTPException as error:

            assert error.status_code == 409

            return None

    with ThreadPoolExecutor(max_workers=2) as pool:

        results = list(
            pool.map(
                lambda _: claim(),
                range(2),
            )
        )

    assert sum(
        result is not None
        for result in results
    ) == 1

    old = next(
        result
        for result in results
        if result is not None
    )

    with pytest.raises(HTTPException) as error:

        workflow.begin_processing(
            company,
            user,
            doc.document_id,
            retry=True,
        )

    assert error.value.status_code == 409

    with env["factory"]().begin() as session:

        session.execute(
            text("""
                UPDATE documents
                SET updated_at =
                    clock_timestamp() - interval '21 minutes'
                WHERE id = :id
                  AND company_id = :company
            """),
            {
                "id": doc.document_id,
                "company": company,
            },
        )

    revision = workflow.begin_processing(
        company,
        user,
        doc.document_id,
        retry=True,
    )

    assert revision != old

    output = processing_service.fake_output(
        b"fixture",
        "invoice.pdf",
        "INVOICE",
    )

    assert workflow.finish_processing(
        company,
        doc.document_id,
        old,
        output,
    ) is False

    assert workflow.finish_processing(
        company,
        doc.document_id,
        revision,
        output,
    ) is True

    assert workflow.status(
        company,
        doc.document_id,
    )["status"] == "PENDING_REVIEW"


def test_save_transaction_rolls_back(
    pg_environment,
    monkeypatch,
):

    from app.repositories import (
        postgres_workflow_repository as module,
    )

    env = pg_environment

    company = env["company_a"].id

    doc = save_document(
        env,
        setup_document(env),
        editable_data(number="INV-BEFORE"),
    )

    def fail(*_args, **_kwargs):

        raise RuntimeError(
            "simulated validation persistence failure"
        )

    monkeypatch.setattr(
        module,
        "refresh_document_checks",
        fail,
    )

    with pytest.raises(
        RuntimeError,
        match="simulated",
    ):

        save_document(
            env,
            doc,
            editable_data(
                number="INV-AFTER",
                price="55",
                total="110",
            ),
        )

    stored = env["repository"].get(
        company,
        doc.document_id,
    )

    assert stored.updated_at == doc.updated_at

    assert (
        stored.extraction.invoice.invoice_number
        == "INV-BEFORE"
    )

    assert (
        stored.extraction.invoice.total_amount
        == doc.extraction.invoice.total_amount
    )

    assert (
        stored.extraction.invoice.line_items
        == doc.extraction.invoice.line_items
    )


def test_real_ai_run_and_human_corrections_are_persisted(
    pg_environment,
):
    """Migration 138: every processed result is kept as an immutable extraction
    run, and a manual save records AI value vs human value per changed field."""

    from app.integrations.real_ai_adapter import RealAIAdapter
    from app.schemas.workflow import SaveDocumentRequest

    env = pg_environment

    with env["factory"]() as session:

        if not session.execute(
            text(
                "SELECT to_regprocedure("
                "'ai_store_extraction(uuid,jsonb,uuid)'"
                ") IS NOT NULL"
            )
        ).scalar_one():

            pytest.skip("Schema before migration 138.")

    company = env["company_a"].id
    user = env["admin_a"].id

    workflow = PostgresWorkflow(env["factory"])

    document = setup_document(env)

    sample = (
        Path(__file__).resolve().parents[2]
        / "ai-eval/datasets/D1/documents/d1_01_invoice_t0.pdf"
    )

    output = RealAIAdapter().extract_for_storage(
        sample.read_bytes(),
        sample.name,
        "INVOICE",
    )

    for attempt in (1, 2):

        revision = workflow.begin_processing(
            company,
            user,
            document.document_id,
            retry=attempt > 1,
        )

        assert workflow.finish_processing(
            company,
            document.document_id,
            revision,
            output,
        )

    payload = output.raw["ai_payload"]
    fields = payload["extraction"]["fields"]

    with env["factory"]() as session:

        runs = session.execute(
            text("""
                SELECT run_no, payload
                FROM extraction_runs
                WHERE document_id = :id
                ORDER BY run_no
            """),
            {"id": document.document_id},
        ).all()

        # Reprocessing adds a run while preserving
        # the previous immutable extraction result.
        assert [run.run_no for run in runs] == [1, 2]

        assert all(
            run.payload == payload
            for run in runs
        )

        stored = dict(
            session.execute(
                text("""
                    SELECT field_name, value
                    FROM v_document_ai_fields
                    WHERE document_id = :id
                """),
                {"id": document.document_id},
            ).all()
        )

        assert stored == {
            name: field["value"]
            for name, field in fields.items()
        }

    current = env["repository"].get(
        company,
        document.document_id,
    )

    data = current.extraction.invoice

    from app.schemas.workflow import EditableDocumentData

    edited = EditableDocumentData(
        number=data.invoice_number,
        supplier_name=data.supplier_name,
        business_date=data.invoice_date,
        currency=data.currency,
        subtotal=data.subtotal,
        tax_amount=data.tax_amount,
        discount_amount=data.discount_amount,
        total_amount="1.00",
        items=[
            line.model_dump()
            for line in data.line_items
        ],
    )

    workflow.save(
        company,
        user,
        document.document_id,
        SaveDocumentRequest(
            revision=current.updated_at,
            data=edited,
            note="Total corrected from the paper original.",
        ),
    )

    with env["factory"]() as session:

        corrections = session.execute(
            text("""
                SELECT field, old_value, new_value, corrected_by
                FROM v_ai_correction_feed
                WHERE document_id = :id
            """),
            {"id": document.document_id},
        ).all()

    # Only the changed field must be recorded.
    assert [tuple(row) for row in corrections] == [
        (
            "total_amount",
            fields["total_amount"]["value"],
            "1.00",
            user,
        ),
    ]
