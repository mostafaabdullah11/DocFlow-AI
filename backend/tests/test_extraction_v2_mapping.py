
from copy import deepcopy

import pytest

from app.integrations.real_ai_adapter import map_ai_output


def make_payload(language="en"):
    return {
        "document_type": "INVOICE",
        "outcome": "SUCCESS",
        "header": {
            "number": "INV-001",
            "supplier_name": "Demo Supplier",
            "date": "2026-12-01",
            "currency": "EGP",
            "subtotal": "1000.00",
            "tax_amount": "140.00",
            "total_amount": "1140.00",
        },
        "items": [
            {
                "line_no": 1,
                "description": "Product A",
                "quantity": "2",
                "unit_price": "500.00",
                "line_total": "1000.00",
            }
        ],
        "field_confidence": {
            "header.total_amount": 0.85,
        },
        "warnings": [],
        "ocr_text": "Invoice sample",
        "extraction": {
            "contract_version": 2,
            "language": language,
            "execution": "RULES_ONLY",
            "document": {
                "text_source": "PDF_TEXT",
            },
            "fields": {
                "total_amount": {
                    "value": "1140.00",
                    "confidence": 0.97,
                    "raw_confidence": 0.85,
                    "method": "PDF_TEXT_RANKER",
                    "reasons": [
                        "RANKER_SELECTED",
                        "CALIBRATED",
                    ],
                    "evidence": [
                        {
                            "page": 1,
                            "bbox": [0.5, 0.6, 0.8, 0.7],
                            "text": "1140.00",
                        }
                    ],
                },
                "po_reference": {
                    "value": "PO-001",
                    "confidence": 0.90,
                    "raw_confidence": 0.80,
                    "method": "PDF_TEXT_RULE",
                    "reasons": [
                        "LABEL_MATCH_PO_REFERENCE",
                    ],
                    "evidence": [],
                },
            },
            "line_evidence": [
                {
                    "line_no": 1,
                    "reasons": ["TABLE_COLUMNS"],
                    "evidence": [
                        {
                            "page": 1,
                            "bbox": [0.1, 0.2, 0.9, 0.3],
                            "text": "Product A 2 500 1000",
                        }
                    ],
                }
            ],
        },
    }


@pytest.mark.parametrize(
    "language",
    ["en", "ar", "mixed"],
)
def test_v2_language_mapping(language):
    result = map_ai_output(
        make_payload(language),
        "INVOICE",
    )

    assert result.extraction_v2 is not None
    assert result.extraction_v2.language == language


def test_v2_po_reference_mapping():
    result = map_ai_output(
        make_payload(),
        "INVOICE",
    )

    assert result.extraction_v2.po_reference == "PO-001"


def test_v2_confidence_mapping():
    result = map_ai_output(
        make_payload(),
        "INVOICE",
    )

    detail = result.extraction_v2.fields["total_amount"]

    assert detail.confidence == 0.97
    assert detail.raw_confidence == 0.85
    assert result.confidences["total_amount"] == 0.97


def test_v2_reason_codes():
    result = map_ai_output(
        make_payload(),
        "INVOICE",
    )

    detail = result.extraction_v2.fields["total_amount"]

    assert "CALIBRATED" in detail.reasons
    assert "RANKER_SELECTED" in detail.reasons


def test_v2_field_evidence():
    result = map_ai_output(
        make_payload(),
        "INVOICE",
    )

    evidence = result.extraction_v2.fields[
        "total_amount"
    ].evidence[0]

    assert evidence.page == 1
    assert evidence.bbox == (0.5, 0.6, 0.8, 0.7)
    assert evidence.text == "1140.00"


def test_v2_line_evidence():
    result = map_ai_output(
        make_payload(),
        "INVOICE",
    )

    line = result.extraction_v2.line_evidence[0]

    assert line.line_no == 1
    assert len(line.evidence) == 1
    assert "TABLE_COLUMNS" in line.reasons


def test_v1_backward_compatibility():
    payload = make_payload()

    payload["extraction"] = {
        "execution": "RULES_ONLY",
        "document": {
            "text_source": "PDF_TEXT",
        },
    }

    result = map_ai_output(
        payload,
        "INVOICE",
    )

    assert result.extraction_v2 is None
    assert result.confidences["total_amount"] == 0.85
    assert result.data is not None


def test_mapping_does_not_mutate_ai_payload():
    payload = make_payload()
    original = deepcopy(payload)

    map_ai_output(payload, "INVOICE")

    assert payload == original


@pytest.mark.parametrize(
    ("source", "execution", "expected"),
    [
        ("PDF_TEXT", "RULES_ONLY", "PDF_TEXT"),
        ("OCR", "RULES_ONLY", "OCR"),
        ("MIXED", "RULES_ONLY", "OCR"),
        (
            "PDF_TEXT",
            "HYBRID_COMPLETED",
            "HYBRID",
        ),
    ],
)
def test_extraction_method_mapping(
    source,
    execution,
    expected,
):
    payload = make_payload()

    payload["extraction"]["document"][
        "text_source"
    ] = source

    payload["extraction"]["execution"] = execution

    result = map_ai_output(
        payload,
        "INVOICE",
    )

    assert result.method == expected
