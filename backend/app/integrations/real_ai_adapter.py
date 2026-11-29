
"""Adapter connecting the DocFlow backend to the real AI/OCR pipeline."""

from __future__ import annotations

import tempfile
from decimal import Decimal
from pathlib import Path

from ai.pipeline import process_document

from app.schemas.documents import (
    DocumentType,
    ExtractionMethod,
    ExtractionOutcome,
    ExtractionResult,
    ExtractionWarning,
    FieldConfidence,
    InvoiceData,
    LineItem,
    PurchaseOrderData,
    WarningCode,
)


class RealAIAdapter:
    """Convert file bytes into the shared backend extraction contract."""

    ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
    MAX_FILE_SIZE = 10 * 1024 * 1024

    def extract(
        self,
        file_content: bytes,
        file_name: str,
        document_type: DocumentType,
    ) -> ExtractionResult:
        if not isinstance(file_content, bytes) or not file_content:
            raise ValueError("Document content must be non-empty bytes.")

        if len(file_content) > self.MAX_FILE_SIZE:
            raise ValueError("Document exceeds the 10 MB limit.")

        if not isinstance(file_name, str) or not file_name.strip():
            raise ValueError("File name cannot be empty.")

        suffix = Path(file_name.replace("\\", "/")).suffix.lower()

        if suffix not in self.ALLOWED_EXTENSIONS:
            raise ValueError("Unsupported document file extension.")

        document_type = DocumentType(document_type)

        # The AI pipeline accepts a file path instead of bytes.
        # The temporary file is always removed after processing.
        temp_path = None

        try:
            with tempfile.NamedTemporaryFile(
                suffix=suffix,
                prefix="docflow_ai_",
                delete=False,
            ) as temp_file:
                temp_file.write(file_content)
                temp_path = Path(temp_file.name)

            try:
                ai_result = process_document(
                    file_path=temp_path,
                    document_type=document_type.value,
                )

                return self._map_result(ai_result, document_type)

            except (ValueError, RuntimeError, TimeoutError) as exc:
                if isinstance(exc, TimeoutError):
                    warning_code = WarningCode.VALIDATION_WARNING
                    message = "AI extraction timed out."
                    error_type = "TIMEOUT"

                elif isinstance(exc, ValueError):
                    warning_code = WarningCode.UNREADABLE_DOCUMENT
                    message = "Document could not be processed."
                    error_type = "UNREADABLE_DOCUMENT"

                else:
                    warning_code = WarningCode.VALIDATION_WARNING
                    message = "AI extraction failed unexpectedly."
                    error_type = "PIPELINE_ERROR"

                return ExtractionResult(
                    document_type=document_type,
                    outcome=ExtractionOutcome.FAILED,

                    # Provisional value until the pipeline exposes
                    # whether OCR was actually used.
                    method=ExtractionMethod.HYBRID,

                    warnings=[
                        ExtractionWarning(
                            code=warning_code,
                            message=message,
                        )
                    ],
                    review_required=True,
                    review_reasons=[message],
                    extraction_metadata={
                        "error_type": error_type,
                        "exception_class": type(exc).__name__,

                        # Extraction method is not verified.
                        "text_source_verified": False,
                        "method_mapping_pending": True,
                    },
                )

        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    @staticmethod
    def _decimal(value):
        return Decimal(str(value)) if value is not None else None

    @classmethod
    def _map_items(cls, items):
        result = []
        skipped_items = []

        for index, item in enumerate(items):
            # Backend requires a non-empty description.
            # Preserve incomplete rows for manual review.
            if not item.description or not item.description.strip():
                skipped_items.append(
                    {
                        "index": index,
                        "line_no": item.line_no,
                        "reason": "Missing item description",
                        "original_data": item.model_dump(mode="json"),
                    }
                )
                continue

            result.append(
                LineItem(
                    description=item.description,
                    quantity=cls._decimal(item.quantity),
                    unit_price=cls._decimal(item.unit_price),
                    line_total=cls._decimal(item.line_total),
                )
            )

        return result, skipped_items

    @staticmethod
    def _map_warning(warning: str) -> ExtractionWarning:
        prefix = warning.split(":", 1)[0]

        mapping = {
            "MISSING": WarningCode.MISSING_FIELD,
            "LOW_CONFIDENCE": WarningCode.LOW_CONFIDENCE,
            "OCR_UNCERTAIN": WarningCode.OCR_QUALITY,
            "UNREADABLE_DOCUMENT": WarningCode.UNREADABLE_DOCUMENT,
        }

        code = mapping.get(
            prefix,
            WarningCode.VALIDATION_WARNING,
        )

        return ExtractionWarning(
            code=code,
            message=warning[:500],
        )

    @classmethod
    def _map_result(cls, ai_result, document_type):
        header = ai_result.header

        # Preserve incomplete rows instead of silently discarding them.
        items, skipped_items = cls._map_items(ai_result.items)

        invoice = None
        purchase_order = None

        if ai_result.outcome.value != "FAILED":
            if document_type == DocumentType.INVOICE:
                invoice = InvoiceData(
                    invoice_number=header.number,
                    supplier_name=header.supplier_name,
                    invoice_date=header.date,
                    currency=header.currency,
                    line_items=items,
                    subtotal=cls._decimal(header.subtotal),
                    tax_amount=cls._decimal(header.tax_amount),
                    discount_amount=cls._decimal(header.discount_amount),
                    total_amount=cls._decimal(header.total_amount),
                )

            else:
                purchase_order = PurchaseOrderData(
                    po_number=header.number,
                    supplier_name=header.supplier_name,
                    order_date=header.date,
                    currency=header.currency,
                    line_items=items,
                    total_amount=cls._decimal(header.total_amount),
                )

        metadata = ai_result.extraction

        extraction_metadata = (
            metadata.model_dump(mode="json")
            if metadata is not None
            else {}
        )

        warnings = [
            cls._map_warning(warning)
            for warning in ai_result.warnings
        ]

        review_reasons = (
            list(metadata.review_reasons)
            if metadata is not None
            else []
        )

        review_required = (
            metadata.review_required
            if metadata is not None
            else False
        )

        outcome = ExtractionOutcome(ai_result.outcome.value)

        # Handle incomplete line items.
        if skipped_items:
            extraction_metadata["skipped_line_items"] = skipped_items

            for skipped in skipped_items:
                line_no = skipped["line_no"]

                warnings.append(
                    ExtractionWarning(
                        code=WarningCode.MISSING_FIELD,
                        message=(
                            f"Line item {line_no} has no description "
                            "and requires manual review."
                        ),
                        field=f"items.{skipped['index']}.description",
                    )
                )

                review_reasons.append(
                    f"Missing description in line item {line_no}"
                )

            review_required = True

            # A successful extraction with omitted rows is incomplete.
            if outcome == ExtractionOutcome.SUCCESS:
                outcome = ExtractionOutcome.PARTIAL

        # Preserve review information.
        extraction_metadata["review_required"] = review_required
        extraction_metadata["review_reasons"] = review_reasons

        # The AI pipeline currently does not expose used_ocr.
        # The extraction method cannot be verified from its result.
        # Do not re-run OCR or modify the AI Engineer's pipeline.
        extraction_metadata["text_source_verified"] = False
        extraction_metadata["method_mapping_pending"] = True

        return ExtractionResult(
            document_type=document_type,
            outcome=outcome,

            # TODO: Resolve actual text source (PDF_TEXT / OCR).
            # HYBRID is provisional and must not be interpreted
            # as proof that both text extraction methods were used.
            method=ExtractionMethod.HYBRID,

            invoice=invoice,
            purchase_order=purchase_order,

            confidences=[
                FieldConfidence(
                    field=field,
                    score=score,
                )
                for field, score in ai_result.field_confidence.items()
            ],

            warnings=warnings,
            ocr_text=ai_result.ocr_text,
            review_required=review_required,
            review_reasons=review_reasons,
            extraction_metadata=extraction_metadata,
        )
