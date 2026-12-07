from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from openpyxl import load_workbook
from pypdf import PdfWriter

from app.schemas.auth import UserRole

from app.schemas.workspace import ExportRequest

from app.services.workspace_service import (
    MemoryWorkspace,
)

from app.services.file_service import (
    inspect_file,
    render_preview,
)

from app.services.export_service import (
    generate_export,
    safe_cell,
)


@pytest.fixture
def storage():

    return MemoryWorkspace()


@pytest.fixture
def sample_workspace(storage):

    company = uuid4()
    user = uuid4()

    storage.seed(
        company,
        user,
    )

    return storage, company, user


def create_pdf(pages=1):

    writer = PdfWriter()

    for _ in range(pages):

        writer.add_blank_page(
            width=612,
            height=792,
        )

    output = BytesIO()

    writer.write(output)

    return output.getvalue()


# ==========================================
# DOCUMENT STORAGE
# ==========================================

def test_upload_storage(storage):

    company = uuid4()
    user = uuid4()

    content = create_pdf()

    document = storage.add(
        company,
        user,
        "INVOICE",
        "invoice.pdf",
        "application/pdf",
        content,
    )

    assert document.status == "UPLOADED"

    assert document.company_id == company

    assert document.file_size == len(content)

    loaded, original = storage.original(
        company,
        document.document_id,
    )

    assert loaded.document_id == document.document_id

    assert original == content


def test_company_isolation(storage):

    company_a = uuid4()
    company_b = uuid4()

    document = storage.add(
        company_a,
        uuid4(),
        "INVOICE",
        "private.pdf",
        "application/pdf",
        create_pdf(),
    )

    assert storage.list(
        company_b
    ).total == 0

    with pytest.raises(HTTPException) as caught:

        storage.get(
            company_b,
            document.document_id,
        )

    assert caught.value.status_code == 404


def test_search_and_pagination(sample_workspace):

    storage, company, _ = sample_workspace

    result = storage.list(
        company,
        search="INV-200",
    )

    assert result.total == 2

    page = storage.list(
        company,
        page=1,
        page_size=1,
    )

    assert page.total == 3

    assert len(page.items) == 1


def test_status_filter(sample_workspace):

    storage, company, _ = sample_workspace

    result = storage.list(
        company,
        status="APPROVED",
    )

    assert result.total == 1

    assert result.items[0].status == "APPROVED"


# ==========================================
# FILE VALIDATION
# ==========================================

def test_valid_pdf():

    content = create_pdf(
        pages=2
    )

    pages = inspect_file(
        "invoice.pdf",
        "application/pdf",
        content,
        10,
    )

    assert pages == 2


def test_pdf_page_limit():

    content = create_pdf(
        pages=11
    )

    with pytest.raises(HTTPException) as caught:

        inspect_file(
            "invoice.pdf",
            "application/pdf",
            content,
            10,
        )

    assert caught.value.status_code == 422


def test_invalid_pdf():

    with pytest.raises(HTTPException) as caught:

        inspect_file(
            "invoice.pdf",
            "application/pdf",
            b"Not a real PDF.",
            10,
        )

    assert caught.value.status_code == 415


def test_unsupported_extension():

    with pytest.raises(HTTPException) as caught:

        inspect_file(
            "invoice.exe",
            "application/octet-stream",
            b"sample",
            10,
        )

    assert caught.value.status_code == 415


def test_pdf_preview():

    content = create_pdf()

    preview = render_preview(
        content,
        "application/pdf",
        1,
    )

    assert preview.startswith(
        b"\x89PNG\r\n\x1a\n"
    )


def test_invalid_preview_page():

    with pytest.raises(HTTPException) as caught:

        render_preview(
            create_pdf(),
            "application/pdf",
            2,
        )

    assert caught.value.status_code == 404


# ==========================================
# FINANCIAL VALIDATION
# ==========================================

def test_financial_total_validation(
    sample_workspace,
):

    storage, company, _ = sample_workspace

    document = next(
        item
        for item in storage.list(company).items
        if item.file_name == "duplicate-invoice.png"
    )

    issues, _ = storage.checks(
        company,
        document.document_id,
    )

    assert any(
        issue.rule_code == "R1"
        and issue.severity == "ERROR"
        for issue in issues
    )


def test_low_confidence_warning(
    sample_workspace,
):

    storage, company, _ = sample_workspace

    document = next(
        item
        for item in storage.list(company).items
        if item.file_name == "duplicate-invoice.png"
    )

    issues, _ = storage.checks(
        company,
        document.document_id,
    )

    assert any(
        issue.rule_code == "R6"
        and issue.severity == "WARNING"
        for issue in issues
    )


def test_acknowledge_issue(sample_workspace):

    storage, company, user = sample_workspace

    document = next(
        item
        for item in storage.list(company).items
        if item.file_name == "duplicate-invoice.png"
    )

    issues, _ = storage.checks(
        company,
        document.document_id,
    )

    issue = next(
        item
        for item in issues
        if item.rule_code == "R1"
    )

    result = storage.acknowledge(
        company,
        user,
        issue.id,
        "Reviewed the total discrepancy.",
    )

    assert result.acknowledged is True

    assert result.acknowledged_by == user

    assert result.acknowledged_at is not None


# ==========================================
# DUPLICATE DETECTION
# ==========================================

def test_duplicate_invoice_detection(
    sample_workspace,
):

    storage, company, _ = sample_workspace

    document = next(
        item
        for item in storage.list(company).items
        if item.file_name == "duplicate-invoice.png"
    )

    _, duplicates = storage.checks(
        company,
        document.document_id,
    )

    assert len(duplicates) == 1

    assert "SUPPLIER_AND_NUMBER" in duplicates[0].basis


def test_file_hash_detection(storage):

    company = uuid4()
    user = uuid4()

    content = create_pdf()

    storage.add(
        company,
        user,
        "INVOICE",
        "first.pdf",
        "application/pdf",
        content,
    )

    second = storage.add(
        company,
        user,
        "INVOICE",
        "second.pdf",
        "application/pdf",
        content,
    )

    _, flags = storage.checks(
        company,
        second.document_id,
    )

    assert len(flags) == 1

    assert "SAME_FILE_HASH" in flags[0].basis


def test_confirm_duplicate(sample_workspace):

    storage, company, user = sample_workspace

    document = next(
        item
        for item in storage.list(company).items
        if item.file_name == "duplicate-invoice.png"
    )

    _, flags = storage.checks(
        company,
        document.document_id,
    )

    result = storage.resolve(
        company,
        user,
        flags[0].id,
        "CONFIRMED",
        "Confirmed repeated invoice.",
    )

    assert result.resolution == "CONFIRMED"

    loaded = storage.get(
        company,
        document.document_id,
    )

    assert loaded.status == "DUPLICATE"


def test_dismiss_duplicate(sample_workspace):

    storage, company, user = sample_workspace

    document = next(
        item
        for item in storage.list(company).items
        if item.file_name == "duplicate-invoice.png"
    )

    _, flags = storage.checks(
        company,
        document.document_id,
    )

    result = storage.resolve(
        company,
        user,
        flags[0].id,
        "DISMISSED",
        "Verified separate transaction.",
    )

    assert result.resolution == "DISMISSED"

    assert storage.dashboard(
        company
    ).potential_duplicates == 0


# ==========================================
# DASHBOARD
# ==========================================

def test_dashboard_counts(sample_workspace):

    storage, company, _ = sample_workspace

    counts = storage.dashboard(company)

    assert counts.uploaded == 3

    assert counts.processed == 3

    assert counts.awaiting_review == 2

    assert counts.approved == 1

    assert counts.potential_duplicates == 1

    assert counts.with_warnings == 1


def test_empty_company_dashboard(storage):

    counts = storage.dashboard(
        uuid4()
    )

    assert counts.uploaded == 0

    assert counts.approved == 0

    assert counts.potential_duplicates == 0


def test_fixtures_are_not_duplicated(
    sample_workspace,
):

    storage, company, user = sample_workspace

    assert storage.seed(
        company,
        user,
    ) == 0

    assert storage.list(company).total == 3


# ==========================================
# EXPORT
# ==========================================

def test_csv_export_approved_only(
    sample_workspace,
):

    storage, company, _ = sample_workspace

    documents = storage.export_documents(
        company,
        ExportRequest(format="csv"),
    )

    content = generate_export(
        documents,
        "csv",
    ).decode("utf-8-sig")

    assert "INV-100" in content

    assert "INV-200" not in content

    assert "Demo Supplier A" in content


def test_excel_export(sample_workspace):

    storage, company, _ = sample_workspace

    documents = storage.export_documents(
        company,
        ExportRequest(format="xlsx"),
    )

    content = generate_export(
        documents,
        "xlsx",
    )

    workbook = load_workbook(
        BytesIO(content)
    )

    assert workbook.sheetnames == [
        "Documents",
        "Line Items",
    ]

    assert workbook["Documents"]["C2"].value == "INV-100"

    assert workbook["Documents"].max_row == 2


def test_export_company_isolation(
    sample_workspace,
):

    storage, _, _ = sample_workspace

    documents = storage.export_documents(
        uuid4(),
        ExportRequest(format="csv"),
    )

    assert documents == []


@pytest.mark.parametrize(
    "value",
    [
        "=1+1",
        "+123",
        "-123",
        "@example",
        "   =1+1",
    ],
)
def test_formula_injection_protection(value):

    assert safe_cell(value).startswith("'")


# ==========================================
# API INTEGRATION TESTS
# ==========================================

@pytest.fixture
def local_client(monkeypatch):

    from app.api import workspace as routes

    storage = MemoryWorkspace()

    actor = {
        "user": SimpleNamespace(
            id=uuid4(),
            company_id=uuid4(),
            role=UserRole.ADMIN,
        )
    }

    monkeypatch.setattr(
        routes,
        "workspace",
        storage,
    )

    monkeypatch.setattr(
        routes,
        "get_settings",
        lambda: SimpleNamespace(
            MAX_UPLOAD_SIZE=10 * 1024 * 1024,
            MAX_PDF_PAGES=10,
            is_development=True,
        ),
    )

    application = FastAPI()

    application.include_router(
        routes.router
    )

    application.dependency_overrides[
        routes.workspace_user
    ] = lambda: actor["user"]

    with TestClient(application) as client:

        yield client, actor


def test_upload_list_and_preview_api(
    local_client,
):

    client, _ = local_client

    response = client.post(
        "/documents",
        data={
            "document_type": "INVOICE",
        },
        files={
            "file": (
                "invoice.pdf",
                create_pdf(),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 201

    document = response.json()

    document_id = document["document_id"]

    listing = client.get(
        "/documents"
    )

    assert listing.status_code == 200

    assert listing.json()["total"] == 1

    preview = client.get(
        f"/documents/{document_id}/preview/1"
    )

    assert preview.status_code == 200

    assert preview.headers[
        "content-type"
    ].startswith("image/png")


def test_cross_company_api_rejected(
    local_client,
):

    client, actor = local_client

    uploaded = client.post(
        "/documents",
        data={
            "document_type": "INVOICE",
        },
        files={
            "file": (
                "private.pdf",
                create_pdf(),
                "application/pdf",
            )
        },
    )

    assert uploaded.status_code == 201

    document_id = uploaded.json()[
        "document_id"
    ]

    actor["user"] = SimpleNamespace(
        id=uuid4(),
        company_id=uuid4(),
        role=UserRole.EMPLOYEE,
    )

    response = client.get(
        f"/documents/{document_id}"
    )

    assert response.status_code == 404

    download = client.get(
        f"/documents/{document_id}/file"
    )

    assert download.status_code == 404


def test_fixture_dashboard_and_export_api(
    local_client,
):

    client, _ = local_client

    created = client.post(
        "/dev/fixtures"
    )

    assert created.status_code == 200

    assert created.json()["created"] == 3

    dashboard = client.get(
        "/dashboard"
    )

    assert dashboard.status_code == 200

    assert dashboard.json()["uploaded"] == 3

    exported = client.post(
        "/exports",
        json={
            "format": "csv",
        },
    )

    assert exported.status_code == 200

    assert "INV-100" in exported.text

    assert "INV-200" not in exported.text