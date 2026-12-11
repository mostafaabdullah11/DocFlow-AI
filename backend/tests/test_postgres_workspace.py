import json
import os

from io import BytesIO
from uuid import uuid4

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from openpyxl import load_workbook

from pypdf import PdfWriter

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.repositories.postgres_auth_repository import (
    PostgresAuthRepository,
)

from app.repositories.postgres_workspace_repository import (
    PostgresWorkspace,
    lock_company,
    refresh_document_checks,
)

from app.schemas.workspace import ExportRequest

from app.services.export_service import generate_export


def create_pdf(width=612):

    writer = PdfWriter()

    writer.add_blank_page(
        width=width,
        height=792,
    )

    output = BytesIO()

    writer.write(output)

    return output.getvalue()


@pytest.fixture
def pg_environment():

    raw_url = os.environ.get(
        "DOCFLOW_TEST_DATABASE_URL"
    )

    if not raw_url:

        pytest.skip(
            "DOCFLOW_TEST_DATABASE_URL is not configured."
        )

    if raw_url.startswith("postgres://"):

        raw_url = raw_url.replace(
            "postgres://",
            "postgresql://",
            1,
        )

    url = make_url(raw_url)

    if (
        not url.database
        or not url.database.endswith("_test")
    ):

        pytest.fail(
            "A dedicated PostgreSQL database ending "
            "with _test is required."
        )

    if url.drivername not in (
        "postgresql",
        "postgresql+psycopg",
    ):

        pytest.fail(
            "PostgreSQL is required."
        )

    url = url.set(
        drivername="postgresql+psycopg"
    )

    engine = create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "connect_timeout": 5,
        },
    )

    factory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    auth_repository = PostgresAuthRepository(
        factory
    )

    repository = PostgresWorkspace(
        factory
    )

    created_companies = []


    try:

        with factory() as session:

            session.execute(
                text(
                    """
                    SELECT page_count
                    FROM documents
                    LIMIT 0
                    """
                )
            )

            session.execute(
                text(
                    """
                    SELECT workspace_managed
                    FROM validation_issues
                    LIMIT 0
                    """
                )
            )

            session.execute(
                text(
                    """
                    SELECT resolution_note,
                           workspace_managed
                    FROM duplicate_flags
                    LIMIT 0
                    """
                )
            )

        company_a, admin_a = (
            auth_repository.create_company_and_admin(
                "Workspace Test A",
                "Test Admin A",
                f"a-{uuid4().hex}@example.org",
                "integration-test-password-hash",
            )
        )

        created_companies.append(
            company_a.id
        )

        company_b, admin_b = (
            auth_repository.create_company_and_admin(
                "Workspace Test B",
                "Test Admin B",
                f"b-{uuid4().hex}@example.org",
                "integration-test-password-hash",
            )
        )

        created_companies.append(
            company_b.id
        )

        yield {
            "factory": factory,
            "repository": repository,
            "auth_repository": auth_repository,
            "company_a": company_a,
            "admin_a": admin_a,
            "company_b": company_b,
            "admin_b": admin_b,
        }

    finally:

        # Clean up only companies created by this fixture.
        # Never truncate or delete unrelated records.

        tables = [
            "notifications",
            "user_notification_preferences",
            "processing_jobs",
            "extraction_evidence",
            "field_corrections",
            "extraction_field_results",
            "extraction_runs",
            "duplicate_flags",
            "validation_issues",
            "po_matches",
            "invoice_items",
            "po_items",
            "invoices",
            "purchase_orders",
            "documents",
            "users",
        ]

        try:

            for company_id in created_companies:

                with factory.begin() as session:

                    # Preserve immutable audit history in the
                    # disposable, dedicated test database.
                    has_audit_history = session.execute(
                        text("""
                            SELECT EXISTS (
                                SELECT 1
                                FROM audit_logs
                                WHERE company_id = :company
                            )
                        """),
                        {"company": company_id},
                    ).scalar_one()

                    if has_audit_history:
                        continue

                    for table in tables:

                        if session.execute(
                            text("SELECT to_regclass(:table) IS NULL"),
                            {"table": table},
                        ).scalar_one():
                            continue

                        session.execute(
                            text(
                                f"""
                                DELETE FROM {table}
                                WHERE company_id = :company
                                """
                            ),
                            {
                                "company": company_id,
                            },
                        )

                    session.execute(
                        text(
                            """
                            DELETE FROM companies
                            WHERE id = :company
                            """
                        ),
                        {
                            "company": company_id,
                        },
                    )

        finally:

            engine.dispose()


def upload(
    environment,
    filename="invoice.pdf",
    content=None,
):

    repository = environment["repository"]

    return repository.add(
        environment["company_a"].id,
        environment["admin_a"].id,
        "INVOICE",
        filename,
        "application/pdf",
        content if content is not None else create_pdf(),
        page_count=1,
    )


def insert_invoice_data(
    environment,
    document,
    number,
    *,
    total="110",
    confidence=0.99,
):

    factory = environment["factory"]

    company = environment["company_a"].id

    invoice_id = uuid4()

    with factory.begin() as session:

        lock_company(
            session,
            company,
        )

        session.execute(
            text(
                """
                INSERT INTO invoices (
                    id,
                    company_id,
                    document_id,
                    invoice_number,
                    supplier_name,
                    invoice_date,
                    currency,
                    subtotal,
                    tax_amount,
                    discount_amount,
                    total_amount,
                    field_confidence
                )
                VALUES (
                    :id,
                    :company,
                    :document,
                    :number,
                    'Integration Supplier',
                    DATE '2026-11-30',
                    'EGP',
                    100,
                    10,
                    0,
                    :total,
                    CAST(:confidence AS JSONB)
                )
                """
            ),
            {
                "id": invoice_id,
                "company": company,
                "document": document.document_id,
                "number": number,
                "total": total,
                "confidence": json.dumps(
                    {
                        "total_amount": confidence,
                    }
                ),
            },
        )

        session.execute(
            text(
                """
                INSERT INTO invoice_items (
                    company_id,
                    invoice_id,
                    line_no,
                    description,
                    quantity,
                    unit_price,
                    line_total
                )
                VALUES (
                    :company,
                    :invoice,
                    1,
                    'Test item',
                    2,
                    50,
                    100
                )
                """
            ),
            {
                "company": company,
                "invoice": invoice_id,
            },
        )

        session.execute(
            text(
                """
                UPDATE documents
                SET status = 'PENDING_REVIEW',
                    extraction_outcome = 'SUCCESS',
                    updated_at = now()
                WHERE company_id = :company
                  AND id = :document
                """
            ),
            {
                "company": company,
                "document": document.document_id,
            },
        )

        return refresh_document_checks(
            session,
            company,
            document.document_id,
        )


def test_postgres_authentication_persistence(
    pg_environment,
):

    auth_repository = (
        pg_environment["auth_repository"]
    )

    admin = pg_environment["admin_a"]

    loaded = auth_repository.find_user_by_id_scoped(
        admin.company_id,
        admin.id,
    )

    assert auth_repository.find_user_by_id_scoped(
        pg_environment["company_b"].id,
        admin.id,
    ) is None

    assert loaded is not None

    assert loaded.company_id == admin.company_id

    assert loaded.email == admin.email


def test_original_file_persistence(
    pg_environment,
):

    content = create_pdf()

    document = upload(
        pg_environment,
        content=content,
    )

    second_repository = PostgresWorkspace(
        pg_environment["factory"]
    )

    loaded, original = second_repository.original(
        pg_environment["company_a"].id,
        document.document_id,
    )

    assert loaded.document_id == document.document_id

    assert loaded.file_size == len(content)

    assert loaded.page_count == 1

    assert original == content


def test_company_isolation(
    pg_environment,
):

    repository = pg_environment["repository"]

    document = upload(
        pg_environment
    )

    company_b = pg_environment["company_b"].id

    assert repository.list(
        company_b
    ).total == 0

    with pytest.raises(HTTPException) as caught:

        repository.get(
            company_b,
            document.document_id,
        )

    assert caught.value.status_code == 404

    with pytest.raises(HTTPException) as caught:

        repository.original(
            company_b,
            document.document_id,
        )

    assert caught.value.status_code == 404


def test_file_hash_duplicate_persistence(
    pg_environment,
):

    repository = pg_environment["repository"]

    company = pg_environment["company_a"].id

    user = pg_environment["admin_a"].id

    content = create_pdf()

    first = upload(
        pg_environment,
        "first.pdf",
        content,
    )

    second = upload(
        pg_environment,
        "second.pdf",
        content,
    )

    _, flags = repository.checks(
        company,
        second.document_id,
    )

    assert len(flags) == 1

    assert flags[0].matched_document_id == first.document_id

    assert "SAME_FILE_HASH" in flags[0].basis

    result = repository.resolve(
        company,
        user,
        flags[0].id,
        "CONFIRMED",
        "Confirmed duplicate invoice.",
    )

    assert result.resolution == "CONFIRMED"

    assert result.resolved_by == user

    assert result.resolved_at is not None

    assert result.note == "Confirmed duplicate invoice."

    loaded = repository.get(
        company,
        second.document_id,
    )

    assert loaded.status == "DUPLICATE"

    assert repository.dashboard(
        company
    ).potential_duplicates == 1


def test_validation_persistence_and_acknowledgement(
    pg_environment,
):

    repository = pg_environment["repository"]

    company = pg_environment["company_a"].id

    user = pg_environment["admin_a"].id

    document = upload(
        pg_environment
    )

    issues, _ = insert_invoice_data(
        pg_environment,
        document,
        "INV-INVALID",
        total="125",
        confidence=0.65,
    )

    assert any(
        issue.rule_code == "R1"
        for issue in issues
    )

    assert any(
        issue.rule_code == "R6"
        for issue in issues
    )

    total_issue = next(
        issue
        for issue in issues
        if issue.rule_code == "R1"
    )

    result = repository.acknowledge(
        company,
        user,
        total_issue.id,
        "Financial discrepancy reviewed.",
    )

    assert result.acknowledged is True

    second_repository = PostgresWorkspace(
        pg_environment["factory"]
    )

    refreshed, _ = second_repository.refresh_checks(
        company,
        document.document_id,
    )

    same_issue = next(
        issue
        for issue in refreshed
        if issue.id == total_issue.id
    )

    assert same_issue.acknowledged is True

    assert same_issue.note == (
        "Financial discrepancy reviewed."
    )

    assert second_repository.dashboard(
        company
    ).with_warnings == 1


def test_invoice_number_duplicate(
    pg_environment,
):

    repository = pg_environment["repository"]

    company = pg_environment["company_a"].id

    first = upload(
        pg_environment,
        "original.pdf",
        create_pdf(612),
    )

    second = upload(
        pg_environment,
        "different-file.pdf",
        create_pdf(620),
    )

    insert_invoice_data(
        pg_environment,
        first,
        "INV-2026-100",
    )

    insert_invoice_data(
        pg_environment,
        second,
        "INV2026100",
    )

    _, flags = repository.checks(
        company,
        second.document_id,
    )

    assert len(flags) == 1

    assert "SUPPLIER_AND_NUMBER" in flags[0].basis


def test_search_supplier_and_invoice_number(
    pg_environment,
):

    repository = pg_environment["repository"]

    company = pg_environment["company_a"].id

    document = upload(
        pg_environment
    )

    insert_invoice_data(
        pg_environment,
        document,
        "INV-SEARCH-100",
    )

    by_number = repository.list(
        company,
        search="SEARCH-100",
    )

    by_supplier = repository.list(
        company,
        search="Integration Supplier",
    )

    assert by_number.total == 1

    assert by_supplier.total == 1

    assert by_number.items[0].document_id == (
        document.document_id
    )


def test_dashboard_and_approved_only_exports(
    pg_environment,
):

    repository = pg_environment["repository"]

    factory = pg_environment["factory"]

    company = pg_environment["company_a"].id

    user = pg_environment["admin_a"].id

    approved = upload(
        pg_environment,
        "approved.pdf",
        create_pdf(612),
    )

    pending = upload(
        pg_environment,
        "pending.pdf",
        create_pdf(620),
    )

    insert_invoice_data(
        pg_environment,
        approved,
        "INV-APPROVED-100",
    )

    insert_invoice_data(
        pg_environment,
        pending,
        "INV-PENDING-200",
    )

    # Test-only setup:
    # create an approved record without implementing
    # the other developer's approval API.

    with factory.begin() as session:

        session.execute(
            text(
                """
                UPDATE documents
                SET status = 'APPROVED',
                    reviewed_by = :user,
                    reviewed_at = now(),
                    approved_by = :user,
                    approved_at = now(),
                    updated_at = now()
                WHERE company_id = :company
                  AND id = :document
                """
            ),
            {
                "company": company,
                "document": approved.document_id,
                "user": user,
            },
        )

    counts = repository.dashboard(
        company
    )

    assert counts.uploaded == 2

    assert counts.processed == 2

    assert counts.approved == 1

    assert counts.awaiting_review == 1

    documents = repository.export_documents(
        company,
        ExportRequest(
            format="csv"
        ),
    )

    assert len(documents) == 1

    assert documents[0].document_id == (
        approved.document_id
    )

    csv_content = generate_export(
        documents,
        "csv",
    ).decode("utf-8-sig")

    assert "INV-APPROVED-100" in csv_content

    assert "INV-PENDING-200" not in csv_content

    excel_content = generate_export(
        documents,
        "xlsx",
    )

    workbook = load_workbook(
        BytesIO(excel_content)
    )

    assert workbook.sheetnames == [
        "Documents",
        "Line Items",
    ]

    assert workbook["Documents"].max_row == 2

    workbook.close()


def test_workspace_api_with_real_postgres(
    pg_environment,
    monkeypatch,
):

    from app.api import workspace as routes

    monkeypatch.setattr(
        routes,
        "workspace",
        pg_environment["repository"],
    )

    application = FastAPI()

    application.include_router(
        routes.router
    )

    actor = {
        "user": pg_environment["admin_a"]
    }

    application.dependency_overrides[
        routes.workspace_user
    ] = lambda: actor["user"]

    with TestClient(application) as client:

        content = create_pdf()

        uploaded = client.post(
            "/documents",
            data={
                "document_type": "INVOICE",
            },
            files={
                "file": (
                    "real-postgres.pdf",
                    content,
                    "application/pdf",
                ),
            },
        )

        assert uploaded.status_code == 201

        document_id = uploaded.json()[
            "document_id"
        ]

        listing = client.get(
            "/documents"
        )

        assert listing.status_code == 200

        assert listing.json()["total"] == 1

        download = client.get(
            f"/documents/{document_id}/file"
        )

        assert download.status_code == 200

        assert download.content == content

        preview = client.get(
            f"/documents/{document_id}/preview/1"
        )

        assert preview.status_code == 200

        assert preview.headers[
            "content-type"
        ].startswith("image/png")

        actor["user"] = (
            pg_environment["admin_b"]
        )

        forbidden = client.get(
            f"/documents/{document_id}/file"
        )

        assert forbidden.status_code == 404