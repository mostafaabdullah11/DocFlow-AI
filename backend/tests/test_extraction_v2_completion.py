from unittest.mock import MagicMock
from uuid import uuid4

from app.integrations.real_ai_adapter import map_ai_output
from app.repositories.extraction_v2_repository import insert_evidence, valid_database_bbox
from app.repositories.field_corrections_repository import correction_rows
from app.repositories.postgres_workflow_repository import build_extraction_history
from app.schemas.extraction_v2 import EvidenceBox
from app.schemas.workflow import EditableDocumentData
from app.schemas.workspace import StoredInvoice
from test_extraction_v2_mapping import make_payload


def test_po_reference_in_editable_and_stored_contract():
    output = map_ai_output(make_payload(), "INVOICE")
    assert output.data.po_reference == "PO-001"
    assert StoredInvoice(po_reference="PO-002").po_reference == "PO-002"
    assert "po_reference" not in EditableDocumentData().model_fields_set
    assert "po_reference" in EditableDocumentData(po_reference=None).model_fields_set


def test_po_reference_correction_preserves_ai_snapshot():
    output = map_ai_output(make_payload(), "INVOICE")
    raw = build_extraction_history({}, output)
    data = output.data.model_dump(mode="json")
    data["po_reference"] = "PO-002"
    assert correction_rows(raw, data, "INVOICE") == [{
        "field_name": "po_reference", "ai_value": "PO-001",
        "ai_confidence": 0.90, "human_value": "PO-002",
    }]
    raw["last_human_data"] = data.copy()
    assert correction_rows(raw, data, "INVOICE") == []
    data["po_reference"] = None
    assert correction_rows(raw, data, "INVOICE")[0]["human_value"] is None


def test_old_run_reference_is_recovered_from_metadata():
    output = map_ai_output(make_payload(), "INVOICE")
    raw = build_extraction_history({}, output)
    del raw["extraction_history"][0]["data"]["po_reference"]
    data = output.data.model_dump(mode="json")
    data["po_reference"] = "PO-003"
    assert correction_rows(raw, data, "INVOICE")[0]["ai_value"] == "PO-001"


def test_evidence_insert_keeps_geometry_and_tenant():
    session = MagicMock()
    company, document = uuid4(), uuid4()
    box = EvidenceBox(page=2, bbox=(0.1, 0.2, 0.8, 0.9), text="123")
    assert insert_evidence(session, company=company, document_id=document,
                           extraction_run=2, target="FIELD", field_name="total_amount",
                           evidence=box, confidence=0.9, raw_confidence=0.8,
                           reasons=["CALIBRATED"])
    params = session.execute.call_args.args[1]
    assert params["company"] == company and params["document"] == document
    assert params["extraction_run"] == 2 and params["page"] == 2
    assert tuple(params[k] for k in ("x0", "y0", "x1", "y1")) == box.bbox


def test_box_collapsed_at_database_precision_is_not_inserted():
    session = MagicMock()
    box = EvidenceBox(page=1, bbox=(0.100001, 0.2, 0.100002, 0.3), text="123")
    assert not valid_database_bbox(box)
    assert not insert_evidence(session, company=uuid4(), document_id=uuid4(),
                               extraction_run=1, target="FIELD", field_name="number", evidence=box)
    session.execute.assert_not_called()
