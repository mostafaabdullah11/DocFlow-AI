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

from app.services import processing_service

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

        stored = client.get(
            f"/documents/{doc_id}"
        ).json()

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

    with env["factory"].begin() as session:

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