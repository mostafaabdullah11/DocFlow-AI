from __future__ import annotations

import json
import re
import sys

from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import ValidationError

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
from app.schemas.extraction_v2 import EvidenceBox, ExtractionV2Metadata
from app.schemas.workflow import EditableDocumentData

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ALLOWED_SUFFIXES = {".pdf", ".jpg", ".jpeg", ".png"}


@dataclass
class AdapterOutput:
    data: EditableDocumentData | None
    outcome: str
    method: str
    confidences: dict[str, float]
    warnings: list[dict]
    raw: dict
    ocr_text: str | None = None
    extraction_v2: ExtractionV2Metadata | None = None


def warning_from_ai(value: str) -> dict:
    value = str(value)[:500]

    if value.startswith("MISSING"):
        code = WarningCode.MISSING_FIELD
    elif value.startswith("UNREADABLE"):
        code = WarningCode.UNREADABLE_DOCUMENT
    elif value.startswith("OCR"):
        code = WarningCode.OCR_QUALITY
    elif "CONFIDENCE" in value or "UNCERTAIN" in value:
        code = WarningCode.LOW_CONFIDENCE
    else:
        code = WarningCode.VALIDATION_WARNING

    return {
        "code": code.value,
        "message": value or "AI extraction warning.",
        "field": None,
    }


def normalize_confidence_key(key: str, kind: str) -> str:
    key = key.removeprefix("header.")

    item = re.fullmatch(
        r"(?:items|line_items)\.(\d+)\.(.+)",
        key,
    )

    if item:
        return f"items[{item.group(1)}].{item.group(2)}"

    if key == "number":
        return "invoice_number" if kind == "INVOICE" else "po_number"

    if key == "date":
        return "invoice_date" if kind == "INVOICE" else "order_date"

    return key


def map_extraction_v2(payload: dict) -> ExtractionV2Metadata | None:
    metadata = payload.get("extraction") or {}
    if metadata.get("contract_version") != 2:
        return None
    metadata = deepcopy(metadata)
    groups = list((metadata.get("fields") or {}).values())
    groups.extend(metadata.get("line_evidence") or [])
    for group in groups:
        valid = []
        for box in group.get("evidence") or []:
            try:
                valid.append(EvidenceBox.model_validate(box).model_dump(mode="json"))
            except ValidationError:
                continue
        group["evidence"] = valid
    return ExtractionV2Metadata.model_validate(metadata)


def map_ai_output(
    payload: dict,
    kind: str,
    *,
    source_hint: str | None = None,
) -> AdapterOutput:

    if payload["document_type"] != kind:
        raise ValueError("AI returned an incorrect document type.")

    outcome = str(payload["outcome"])

    if outcome not in {"SUCCESS", "PARTIAL", "FAILED"}:
        raise ValueError("Invalid extraction outcome.")

    header = payload.get("header") or {}
    raw_items = payload.get("items") or []

    metadata = payload.get("extraction") or {}
    document_info = metadata.get("document") or {}
    extraction_v2 = map_extraction_v2(payload)

    source = document_info.get("text_source") or source_hint

    if metadata.get("execution") == "HYBRID_COMPLETED":
        method = "HYBRID"
    elif source in {"OCR", "MIXED"}:
        method = "OCR"
    else:
        method = "PDF_TEXT"

    confidences = {
        normalize_confidence_key(key, kind): float(score)
        for key, score in (
            payload.get("field_confidence") or {}
        ).items()
        if 0 <= float(score) <= 1
    }

    if extraction_v2 is not None:
        for field, detail in extraction_v2.fields.items():
            if detail.confidence is not None:
                confidences[normalize_confidence_key(field, kind)] = detail.confidence

    warnings = [
        warning_from_ai(value)
        for value in payload.get("warnings") or []
    ]

    for reason in metadata.get("review_reasons") or []:
        message = str(reason)[:500]

        if not any(
            warning["message"] == message
            for warning in warnings
        ):
            warnings.append(warning_from_ai(message))

    if extraction_v2 is not None:
        original_groups = list((metadata.get("fields") or {}).values())
        original_groups.extend(metadata.get("line_evidence") or [])
        original_count = sum(len(group.get("evidence") or []) for group in original_groups)
        valid_count = sum(len(detail.evidence) for detail in extraction_v2.fields.values())
        valid_count += sum(len(line.evidence) for line in extraction_v2.line_evidence)
        if original_count != valid_count:
            warnings.append(warning_from_ai("INVALID_EVIDENCE_BOX_SKIPPED"))

    data = None

    if outcome != "FAILED":
        data = EditableDocumentData.model_validate({
            "number": header.get("number"),
            "po_reference": (
                extraction_v2.po_reference
                if kind == "INVOICE" and extraction_v2 is not None
                else None
            ),
            "supplier_name": header.get("supplier_name"),
            "business_date": header.get("date"),
            "currency": header.get("currency"),
            "subtotal": header.get("subtotal"),
            "tax_amount": header.get("tax_amount"),
            "discount_amount": header.get("discount_amount"),
            "total_amount": header.get("total_amount"),
            "items": [
                {
                    "description": item.get("description"),
                    "quantity": item.get("quantity"),
                    "unit_price": item.get("unit_price"),
                    "line_total": item.get("line_total"),
                }
                for item in sorted(
                    raw_items,
                    key=lambda item: item["line_no"],
                )
            ],
        })

    return AdapterOutput(
        data=data,
        outcome=outcome,
        method=method,
        confidences=confidences,
        warnings=warnings,
        raw={
            "method": method,
            "warnings": warnings,
            "ai_payload": {
                key: value
                for key, value in payload.items()
                if key != "ocr_text"
            },
            "is_mock": False,
        },
        ocr_text=payload.get("ocr_text"),
        extraction_v2=extraction_v2,
    )


class RealAIAdapter:

    def extract_for_storage(
        self,
        file_content: bytes,
        file_name: str,
        document_type: DocumentType | str,
    ) -> AdapterOutput:

        kind = DocumentType(document_type).value

        if not file_content:
            raise ValueError("Document is empty.")

        suffix = Path(file_name).suffix.lower()

        if suffix not in ALLOWED_SUFFIXES:
            raise ValueError("Unsupported document extension.")

        if str(PROJECT_ROOT) not in sys.path:
            sys.path.insert(0, str(PROJECT_ROOT))

        from ai.pipeline import process_document

        with TemporaryDirectory(
            prefix="docflow-extraction-"
        ) as temporary_directory:

            file_path = (
                Path(temporary_directory)
                / f"document{suffix}"
            )

            file_path.write_bytes(file_content)

            result = process_document(
                file_path=file_path,
                document_type=kind,
                mode="RULES_ONLY",
            )

            payload = json.loads(
                result.model_dump_json()
            )

            metadata = payload.get("extraction") or {}
            source_hint = None

            if not (metadata.get("document") or {}).get("text_source"):

                if suffix != ".pdf":
                    source_hint = "OCR"

                else:
                    from ai.pdf_reader import read_pdf

                    source_hint = (
                        "OCR"
                        if any(
                            page.needs_ocr
                            for page in read_pdf(file_path).pages
                        )
                        else "PDF_TEXT"
                    )

        return map_ai_output(
            payload,
            kind,
            source_hint=source_hint,
        )

    def extract(
        self,
        file_content: bytes,
        file_name: str,
        document_type: DocumentType,
    ) -> ExtractionResult:

        result = self.extract_for_storage(
            file_content,
            file_name,
            document_type,
        )

        data = result.data
        invoice = None
        purchase_order = None

        if data is not None:

            items = [
                LineItem(
                    description=item.description or "Unknown",
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    line_total=item.line_total,
                )
                for item in data.items
            ]

            if document_type == DocumentType.INVOICE:

                invoice = InvoiceData(
                    invoice_number=data.number,
                    supplier_name=data.supplier_name,
                    invoice_date=data.business_date,
                    currency=data.currency,
                    subtotal=data.subtotal,
                    tax_amount=data.tax_amount,
                    discount_amount=data.discount_amount,
                    total_amount=data.total_amount,
                    line_items=items,
                )

            else:

                purchase_order = PurchaseOrderData(
                    po_number=data.number,
                    supplier_name=data.supplier_name,
                    order_date=data.business_date,
                    currency=data.currency,
                    total_amount=data.total_amount,
                    line_items=items,
                )

        return ExtractionResult(
            document_type=document_type,
            outcome=ExtractionOutcome(result.outcome),
            method=ExtractionMethod(result.method),
            invoice=invoice,
            purchase_order=purchase_order,
            confidences=[
                FieldConfidence(
                    field=field,
                    score=score,
                )
                for field, score in result.confidences.items()
            ],
            warnings=[
                ExtractionWarning.model_validate(warning)
                for warning in result.warnings
            ],
        )