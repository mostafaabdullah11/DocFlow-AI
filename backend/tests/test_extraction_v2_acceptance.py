from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException, Response

from app.api import workflow
from app.core.exceptions import PermissionDeniedError
from app.integrations.real_ai_adapter import map_ai_output
from app.repositories.postgres_workflow_repository import build_extraction_history
from app.schemas.auth import UserRole
from app.services.processing_service import fake_output, failure_output
from test_extraction_v2_mapping import make_payload


def test_invalid_box_does_not_discard_extraction():
    payload = make_payload()
    boxes = payload["extraction"]["fields"]["total_amount"]["evidence"]
    boxes.append({"page": 1, "bbox": [0.5, 0.5, 0.5, 0.8], "text": "bad"})
    output = map_ai_output(payload, "INVOICE")
    assert output.outcome == "SUCCESS"
    assert output.data is not None
    assert len(output.extraction_v2.fields["total_amount"].evidence) == 1
    assert any(w["message"] == "INVALID_EVIDENCE_BOX_SKIPPED" for w in output.warnings)
    assert len(boxes) == 2


@pytest.mark.parametrize("kind", ["INVOICE", "PO"])
def test_fake_output_has_v2(kind):
    output = fake_output(b"sample", "sample.pdf", kind)
    assert output.raw["is_mock"] is True
    assert output.extraction_v2.contract_version == 2
    assert output.extraction_v2.fields["total_amount"].evidence == []


def test_history_preserves_success_after_failure():
    first = build_extraction_history({}, map_ai_output(make_payload(), "INVOICE"))
    second = build_extraction_history(first, failure_output())
    assert first["attempt"] == 1
    assert second["attempt"] == 2
    assert len(first["extraction_history"]) == 1
    assert [r["outcome"] for r in second["extraction_history"]] == ["SUCCESS", "FAILED"]


@pytest.mark.parametrize("endpoint", [workflow.extraction_evidence, workflow.extraction_history, workflow.extraction_corrections])
def test_permission_denied_before_database_access(endpoint):
    user = SimpleNamespace(role="UNKNOWN", company_id=uuid4())
    repo = MagicMock()
    with pytest.raises(PermissionDeniedError):
        endpoint(uuid4(), user, repo, Response())
    repo.sessions.assert_not_called()


@pytest.mark.parametrize("endpoint", [workflow.extraction_evidence, workflow.extraction_history, workflow.extraction_corrections])
def test_missing_tenant_document_returns_404(endpoint):
    user = SimpleNamespace(role=UserRole.EMPLOYEE, company_id=uuid4())
    document = uuid4()
    repo = MagicMock()
    session = repo.sessions.return_value.return_value.__enter__.return_value
    session.execute.return_value.mappings.return_value.one_or_none.return_value = None
    with pytest.raises(HTTPException) as exc:
        endpoint(document, user, repo, Response())
    assert exc.value.status_code == 404
    calls = session.execute.call_args_list
    assert calls[0].args[1] == {"company": str(user.company_id)}
    assert calls[1].args[1] == {"company": user.company_id, "document": document}
    assert len(calls) == 2
