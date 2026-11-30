import logging

from threading import BoundedSemaphore

from fastapi import HTTPException

from app.core.config import get_settings

from app.integrations.fake_ai_adapter import (
    FakeAIAdapter,
)

from app.integrations.real_ai_adapter import (
    AdapterOutput,
    RealAIAdapter,
)

from app.repositories.postgres_workspace_repository import (
    PostgresWorkspace,
)

from app.repositories.postgres_workflow_repository import (
    PostgresWorkflow,
)

from app.schemas.documents import DocumentType

from app.schemas.workflow import (
    EditableDocumentData,
)


logger = logging.getLogger(
    "docflow.processing"
)

processing_slots = BoundedSemaphore(2)


def fake_output(
    content,
    filename,
    kind,
):

    result = FakeAIAdapter().extract(
        content,
        filename,
        DocumentType(kind),
    )

    extracted = (
        result.invoice
        if kind == "INVOICE"
        else result.purchase_order
    )

    data = None

    if extracted is not None:

        data = EditableDocumentData(
            number=(
                getattr(
                    extracted,
                    "invoice_number",
                    None,
                )
                or getattr(
                    extracted,
                    "po_number",
                    None,
                )
            ),

            supplier_name=extracted.supplier_name,

            business_date=(
                getattr(
                    extracted,
                    "invoice_date",
                    None,
                )
                or getattr(
                    extracted,
                    "order_date",
                    None,
                )
            ),

            currency=extracted.currency,

            subtotal=getattr(
                extracted,
                "subtotal",
                None,
            ),

            tax_amount=getattr(
                extracted,
                "tax_amount",
                None,
            ),

            discount_amount=getattr(
                extracted,
                "discount_amount",
                None,
            ),

            total_amount=extracted.total_amount,

            items=[
                item.model_dump()
                for item in extracted.line_items
            ],
        )

    warnings = [
        warning.model_dump(mode="json")
        for warning in result.warnings
    ]

    return AdapterOutput(
        data=data,
        outcome=result.outcome.value,
        method="MOCK",
        confidences={
            item.field: item.score
            for item in result.confidences
        },
        warnings=warnings,
        raw={
            "method": "MOCK",
            "warnings": warnings,
            "is_mock": True,
            "ai_payload": result.model_dump(
                mode="json"
            ),
        },
    )


def failure_output(
    *,
    is_mock=False,
):

    warnings = [
        {
            "code": "UNREADABLE_DOCUMENT",
            "message": (
                "Extraction could not be completed. "
                "Retry or enter the data manually."
            ),
            "field": None,
        },
    ]

    method = (
        "MOCK"
        if is_mock
        else "PDF_TEXT"
    )

    return AdapterOutput(
        data=None,
        outcome="FAILED",
        method=method,
        confidences={},
        warnings=warnings,
        raw={
            "method": method,
            "warnings": warnings,
            "is_mock": is_mock,
        },
    )


def verify_processing_configuration():

    settings = get_settings()

    if (
        settings.is_production
        and settings.AI_PROCESSING_MODE == "fake"
    ):

        raise HTTPException(
            503,
            "Fake AI processing is disabled in production.",
        )


def run_processing(
    company,
    document_id,
    revision,
    *,
    session_factory=None,
):

    workflow = PostgresWorkflow(
        session_factory
    )

    workspace = PostgresWorkspace(
        session_factory
    )

    with processing_slots:

        try:

            status = workflow.status(
                company,
                document_id,
            )

            if (
                status["status"] != "PROCESSING"
                or status["updated_at"] != revision
            ):
                return

            document, content = workspace.original(
                company,
                document_id,
            )

            verify_processing_configuration()

            mode = get_settings().AI_PROCESSING_MODE

            if mode == "fake":

                output = fake_output(
                    content,
                    document.file_name,
                    document.document_type,
                )

            else:

                output = (
                    RealAIAdapter().extract_for_storage(
                        content,
                        document.file_name,
                        document.document_type,
                    )
                )

        except Exception as exc:

            logger.warning(
                "Extraction failed for document %s: %s",
                document_id,
                type(exc).__name__,
            )

            output = failure_output(
                is_mock=(
                    get_settings().AI_PROCESSING_MODE
                    == "fake"
                ),
            )

        try:

            workflow.finish_processing(
                company,
                document_id,
                revision,
                output,
            )

        except Exception as exc:

            logger.error(
                "Extraction persistence failed for %s: %s",
                document_id,
                type(exc).__name__,
            )

            try:

                workflow.finish_processing(
                    company,
                    document_id,
                    revision,
                    failure_output(
                        is_mock=(
                            get_settings().AI_PROCESSING_MODE
                            == "fake"
                        ),
                    ),
                )

            except Exception as failure:

                logger.error(
                    "Failed to persist processing error for %s: %s",
                    document_id,
                    type(failure).__name__,
                )


def process_new_upload(
    company,
    user,
    document_id,
    *,
    session_factory=None,
):

    workflow = PostgresWorkflow(
        session_factory
    )

    try:

        verify_processing_configuration()

        revision = workflow.begin_processing(
            company,
            user,
            document_id,
        )

    except HTTPException:

        return

    except Exception as exc:

        logger.error(
            "Could not schedule document %s: %s",
            document_id,
            type(exc).__name__,
        )

        return

    run_processing(
        company,
        document_id,
        revision,
        session_factory=session_factory,
    )