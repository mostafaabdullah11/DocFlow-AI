from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.services import workspace_service

from app.services.workspace_service import (
    MemoryWorkspace,
)


def test_duplicate_detection_with_equal_timestamps(
    monkeypatch,
):

    storage = MemoryWorkspace()

    company = uuid4()

    user = uuid4()

    fixed_time = datetime(
        2026,
        11,
        29,
        12,
        0,
        0,
        tzinfo=timezone.utc,
    )

    monkeypatch.setattr(
        workspace_service,
        "now",
        lambda: fixed_time,
    )

    # Force UUID ordering to differ from insertion ordering.

    document_ids = iter(
        [
            UUID("ffffffff-ffff-4fff-8fff-ffffffffffff"),
            UUID("00000000-0000-4000-8000-000000000001"),
        ]
    )

    monkeypatch.setattr(
        workspace_service,
        "uuid4",
        lambda: next(document_ids),
    )

    content = b"Identical invoice content"

    first = storage.add(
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

    assert first.created_at == second.created_at

    _, first_flags = storage.checks(
        company,
        first.document_id,
    )

    _, second_flags = storage.checks(
        company,
        second.document_id,
    )

    assert first_flags == []

    assert len(second_flags) == 1

    assert (
        second_flags[0].matched_document_id
        == first.document_id
    )

    assert (
        second_flags[0].document_id
        == second.document_id
    )

    assert (
        "SAME_FILE_HASH"
        in second_flags[0].basis
    )