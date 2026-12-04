from datetime import date
from io import BytesIO

import pytest

from fastapi import HTTPException
from pypdf import PdfWriter

from app.repositories.postgres_workflow_repository import (
    PostgresWorkflow,
)

from app.schemas.workflow import (
    EditableDocumentData,
    MatchRequest,
    SaveDocumentRequest,
)

from app.services.processing_service import (
    failure_output,
    fake_output,
)

from test_postgres_workspace import pg_environment  # noqa: F401  (pytest fixture)


def pdf_bytes(width=612):

    writer = PdfWriter()

    writer.add_blank_page(
        width=width,
        height=792,
    )

    output = BytesIO()

    writer.write(output)

    return output.getvalue()


def setup_document(
    environment,
    kind="INVOICE",
    width=612,
):

    workspace = environment["repository"]

    company = environment["company_a"].id
    user = environment["admin_a"].id

    document = workspace.add(
        company,
        user,
        kind,
        f"{kind.lower()}.pdf",
        "application/pdf",
        pdf_bytes(width),
        page_count=1,
    )

    return document


def editable_data(
    number="INV-WORKFLOW-100",
    price="50",
    total="100",
):

    return EditableDocumentData(
        number=number,
        supplier_name="Workflow Supplier",
        business_date=date(2026, 11, 30),
        currency="EGP",
        subtotal=total,
        tax_amount="0",
        discount_amount="0",
        total_amount=total,

        items=[
            {
                "description": "Office supplies",
                "quantity": "2",
                "unit_price": price,
                "line_total": total,
            }
        ],
    )


def save_document(
    environment,
    document,
    data,
):

    workflow = PostgresWorkflow(
        environment["factory"]
    )

    return workflow.save(
        environment["company_a"].id,
        environment["admin_a"].id,
        document.document_id,

        SaveDocumentRequest(
            revision=document.updated_at,
            data=data,
            note="Verified against original document.",
        ),
    )


def test_extraction_persistence(pg_environment):

    environment = pg_environment

    workflow = PostgresWorkflow(
        environment["factory"]
    )

    company = environment["company_a"].id
    user = environment["admin_a"].id

    document = setup_document(environment)

    revision = workflow.begin_processing(
        company,
        user,
        document.document_id,
    )

    assert workflow.status(
        company,
        document.document_id,
    )["status"] == "PROCESSING"

    output = fake_output(
        b"development fixture",
        "invoice.pdf",
        "INVOICE",
    )

    assert workflow.finish_processing(
        company,
        document.document_id,
        revision,
        output,
    )

    stored = environment["repository"].get(
        company,
        document.document_id,
    )

    assert stored.status == "PENDING_REVIEW"

    assert stored.extraction is not None

    assert stored.extraction.invoice is not None

    assert (
        stored.extraction.invoice.invoice_number
        == "INV-MOCK-001"
    )

    assert workflow.status(
        company,
        document.document_id,
    )["is_mock"] is True


def test_manual_entry_after_failed_extraction(
    pg_environment,
):

    environment = pg_environment

    workflow = PostgresWorkflow(
        environment["factory"]
    )

    company = environment["company_a"].id
    user = environment["admin_a"].id

    document = setup_document(environment)

    revision = workflow.begin_processing(
        company,
        user,
        document.document_id,
    )

    workflow.finish_processing(
        company,
        document.document_id,
        revision,
        failure_output(),
    )

    failed = environment["repository"].get(
        company,
        document.document_id,
    )

    assert failed.status == "PENDING_REVIEW"

    assert failed.extraction.outcome == "FAILED"

    saved = save_document(
        environment,
        failed,
        editable_data(),
    )

    reviewed = workflow.review(
        company,
        user,
        saved.document_id,
        saved.updated_at,
    )

    assert reviewed.status == "REVIEWED"

    approved = workflow.approve(
        company,
        user,
        reviewed.document_id,
        reviewed.updated_at,
    )

    assert approved.status == "APPROVED"

    status = workflow.status(
        company,
        approved.document_id,
    )

    assert status["approved_by"] == user

    assert status["approved_at"] is not None


def test_approved_documents_cannot_be_edited(
    pg_environment,
):

    environment = pg_environment

    workflow = PostgresWorkflow(
        environment["factory"]
    )

    company = environment["company_a"].id
    user = environment["admin_a"].id

    document = setup_document(environment)

    saved = save_document(
        environment,
        document,
        editable_data(),
    )

    reviewed = workflow.review(
        company,
        user,
        saved.document_id,
        saved.updated_at,
    )

    approved = workflow.approve(
        company,
        user,
        reviewed.document_id,
        reviewed.updated_at,
    )

    with pytest.raises(HTTPException) as caught:

        save_document(
            environment,
            approved,
            editable_data(),
        )

    assert caught.value.status_code == 409

    with pytest.raises(HTTPException) as caught:

        workflow.begin_processing(
            company,
            user,
            approved.document_id,
            retry=True,
        )

    assert caught.value.status_code == 409


def test_stale_revision_is_rejected(
    pg_environment,
):

    environment = pg_environment

    document = setup_document(environment)

    save_document(
        environment,
        document,
        editable_data(),
    )

    with pytest.raises(HTTPException) as caught:

        save_document(
            environment,
            document,
            editable_data(),
        )

    assert caught.value.status_code == 409


def test_duplicate_blocks_approval(
    pg_environment,
):

    environment = pg_environment

    workspace = environment["repository"]

    workflow = PostgresWorkflow(
        environment["factory"]
    )

    company = environment["company_a"].id
    user = environment["admin_a"].id

    setup_document(
        environment,
        width=612,
    )

    duplicate = setup_document(
        environment,
        width=612,
    )

    saved = save_document(
        environment,
        duplicate,
        editable_data(),
    )

    reviewed = workflow.review(
        company,
        user,
        saved.document_id,
        saved.updated_at,
    )

    with pytest.raises(HTTPException) as caught:

        workflow.approve(
            company,
            user,
            reviewed.document_id,
            reviewed.updated_at,
        )

    assert caught.value.status_code == 409

    _, flags = workspace.checks(
        company,
        duplicate.document_id,
    )

    assert flags

    workspace.resolve(
        company,
        user,
        flags[0].id,
        "DISMISSED",
        "Verified that both uploads are legitimate.",
    )

    latest = workspace.get(
        company,
        duplicate.document_id,
    )

    approved = workflow.approve(
        company,
        user,
        latest.document_id,
        latest.updated_at,
    )

    assert approved.status == "APPROVED"


def test_matching_persistence_and_staleness(
    pg_environment,
):

    environment = pg_environment

    workflow = PostgresWorkflow(
        environment["factory"]
    )

    company = environment["company_a"].id
    user = environment["admin_a"].id

    invoice = setup_document(
        environment,
        "INVOICE",
        width=612,
    )

    po = setup_document(
        environment,
        "PO",
        width=620,
    )

    invoice = save_document(
        environment,
        invoice,
        editable_data(),
    )

    po = save_document(
        environment,
        po,
        editable_data(
            number="PO-WORKFLOW-100",
        ),
    )

    candidates = workflow.candidates(
        company,
        invoice.document_id,
    )

    assert any(
        candidate["document_id"] == po.document_id
        for candidate in candidates
    )

    result = workflow.match(
        company,
        user,

        MatchRequest(
            revision=invoice.updated_at,
            invoice_document_id=invoice.document_id,
            po_document_id=po.document_id,
        ),
    )

    assert result["result"] == "MATCHED"

    matches = workflow.matches(
        company,
        invoice.document_id,
    )

    assert len(matches) == 1

    assert matches[0]["stale"] is False

    save_document(
        environment,
        po,

        editable_data(
            number="PO-WORKFLOW-100",
            price="55",
            total="110",
        ),
    )

    matches = workflow.matches(
        company,
        invoice.document_id,
    )

    assert matches[0]["stale"] is True


def test_other_company_cannot_access_workflow(
    pg_environment,
):

    environment = pg_environment

    workflow = PostgresWorkflow(
        environment["factory"]
    )

    document = setup_document(environment)

    other_company = environment["company_b"].id

    other_user = environment["admin_b"].id

    with pytest.raises(HTTPException) as caught:

        workflow.status(
            other_company,
            document.document_id,
        )

    assert caught.value.status_code == 404

    with pytest.raises(HTTPException) as caught:

        workflow.begin_processing(
            other_company,
            other_user,
            document.document_id,
        )

    assert caught.value.status_code == 404


def test_optional_tax_discount_review_and_approval(
    pg_environment,
):

    env = pg_environment

    workflow = PostgresWorkflow(
        env["factory"]
    )

    company = env["company_a"].id

    user = env["admin_a"].id

    data = editable_data().model_copy(
        update={
            "tax_amount": None,
            "discount_amount": None,
        },
    )

    saved = save_document(
        env,
        setup_document(env),
        data,
    )

    reviewed = workflow.review(
        company,
        user,
        saved.document_id,
        saved.updated_at,
    )

    approved = workflow.approve(
        company,
        user,
        reviewed.document_id,
        reviewed.updated_at,
    )

    assert approved.status == "APPROVED"


def test_changed_business_identity_reopens_dismissed_duplicate(
    pg_environment,
):

    env = pg_environment

    workspace = env["repository"]

    company = env["company_a"].id

    user = env["admin_a"].id

    first = save_document(
        env,
        setup_document(
            env,
            width=612,
        ),
        editable_data(
            number="INV-OLD",
        ),
    )

    second = save_document(
        env,
        setup_document(
            env,
            width=620,
        ),
        editable_data(
            number="INV-OLD",
        ),
    )

    _, flags = workspace.checks(
        company,
        second.document_id,
    )

    assert len(flags) == 1

    workspace.resolve(
        company,
        user,
        flags[0].id,
        "DISMISSED",
        "Reviewed original invoice identity.",
    )

    first = workspace.get(
        company,
        first.document_id,
    )

    second = workspace.get(
        company,
        second.document_id,
    )

    save_document(
        env,
        first,
        editable_data(
            number="INV-NEW",
        ),
    )

    save_document(
        env,
        second,
        editable_data(
            number="INV-NEW",
        ),
    )

    _, flags = workspace.checks(
        company,
        second.document_id,
    )

    assert len(flags) == 1

    assert flags[0].resolution == "UNRESOLVED"

    assert flags[0].note is None