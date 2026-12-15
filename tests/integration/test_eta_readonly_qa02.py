"""QA-02-O: read-only Egyptian eInvoicing (ETA) verification against a strict stub.

No network is used. The stub transport exposes only ``get``; any other
attribute (post/put/delete/patch/submit/cancel/reject/request) fails the test,
so a write-capable call path cannot pass silently. Live preproduction access is
EXTERNAL_ACCESS_PENDING and is not exercised here.
"""

from __future__ import annotations

import ast
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.integrations.eta_connector import EtaConnector, EtaError, normalize  # noqa: E402
from app.integrations.connector_runtime import (  # noqa: E402
    EtaReadTransport,
    TenantEtaConnector,
    build_eta_connector,
)

WRITE_NAMES = ("post", "put", "patch", "delete", "request", "submit", "cancel", "reject", "stream")
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


class StrictReadStub:
    """Implements only the read protocol; every other operation is a test failure."""

    def __init__(self, pages):
        self.pages = list(pages)
        self.calls: list[tuple[str, dict | None]] = []

    def get(self, url, *, params=None):
        self.calls.append((url, dict(params) if params else None))
        if not self.pages:
            raise AssertionError("stub exhausted: unexpected extra GET")
        return self.pages.pop(0)

    def __getattr__(self, name):
        raise AssertionError(f"write/unknown provider operation attempted: {name}")


def row(uid, *, kind="i", status="Valid", total="100.00", issuer="100000001", receiver="200000002"):
    return {"uuid": uid, "typeName": kind, "status": status, "total": total,
            "issuerId": issuer, "receiverId": receiver, "internalId": "INV-" + uid}


def page(rows, cursor="EndofResultSet"):
    return {"result": rows, "metadata": {"continuationToken": cursor}}


def test_search_and_read_use_only_get_on_documented_read_paths():
    stub = StrictReadStub([page([row("A1")], "c1"), page([row("B2")]), {"uuid": "A1"}, {"uuid": "A1"}])
    connector = EtaConnector(stub, sandbox=True)

    records, more = connector.search(NOW - timedelta(days=2), NOW, "Received")
    connector.get_document("A1")
    connector.get_document("A1", details=False)

    assert not more and {r.official_uuid for r in records} == {"A1", "B2"}
    urls = [u for u, _ in stub.calls]
    assert all(u.startswith("https://api.preprod.invoicing.eta.gov.eg/api/v1.0/documents/") for u in urls)
    assert [u.rsplit("/", 1)[-1] for u in urls] == ["search", "search", "details", "raw"]
    assert stub.calls[1][1]["continuationToken"] == "c1"


def test_connector_and_transport_expose_no_write_operation():
    for cls in (EtaConnector, TenantEtaConnector, EtaReadTransport):
        public = {n.lower() for n in dir(cls) if not n.startswith("_")}
        assert not public & set(WRITE_NAMES), (cls.__name__, public & set(WRITE_NAMES))


@pytest.mark.parametrize("url", [
    "https://api.preprod.invoicing.eta.gov.eg/api/v1.0/documentsubmissions",
    "https://api.preprod.invoicing.eta.gov.eg/api/v1.0/documents/state/ABC/state",
    "https://api.preprod.invoicing.eta.gov.eg/api/v1.0/documents/ABC/cancel",
    "https://api.preprod.invoicing.eta.gov.eg/api/v1.0/documents/../documentsubmissions",
    "http://api.preprod.invoicing.eta.gov.eg/api/v1.0/documents/search",
    "https://api.invoicing.eta.gov.eg/api/v1.0/documents/search",          # production host from a sandbox transport
    "https://evil.example/api/v1.0/documents/search",
    "https://user:pw@api.preprod.invoicing.eta.gov.eg/api/v1.0/documents/search",
])
def test_real_transport_refuses_non_read_urls_before_any_network(url):
    transport = EtaReadTransport("client-id", "not-a-real-secret", sandbox=True)
    assert transport.allowed(url) is False
    with pytest.raises(EtaError, match="FORBIDDEN_PROVIDER_OPERATION"):
        transport.get(url)


def test_real_transport_allows_only_search_details_and_raw():
    t = EtaReadTransport("client-id", "not-a-real-secret", sandbox=True)
    base = "https://api.preprod.invoicing.eta.gov.eg/api/v1.0/documents/"
    assert t.allowed(base + "search")
    assert t.allowed(base + "ABC-123/details")
    assert t.allowed(base + "ABC-123/raw")


@pytest.mark.parametrize("start,end,direction,max_pages", [
    (NOW.replace(tzinfo=None) - timedelta(days=1), NOW, "Sent", 5),   # naive start
    (NOW, NOW, "Sent", 5),                                             # empty window
    (NOW, NOW - timedelta(days=1), "Sent", 5),                         # reversed
    (NOW - timedelta(days=30, seconds=1), NOW, "Sent", 5),             # > 30 days
    (NOW - timedelta(days=1), NOW, "Both", 5),                         # bad direction
    (NOW - timedelta(days=1), NOW, "Sent", 0),
    (NOW - timedelta(days=1), NOW, "Sent", 6),
])
def test_date_window_and_paging_limits_refused_without_a_call(start, end, direction, max_pages):
    stub = StrictReadStub([])
    with pytest.raises(EtaError, match="INVALID_WINDOW"):
        EtaConnector(stub, sandbox=True).search(start, end, direction, max_pages)
    assert stub.calls == []


def test_exactly_thirty_days_is_accepted():
    stub = StrictReadStub([page([])])
    records, more = EtaConnector(stub, sandbox=True).search(NOW - timedelta(days=30), NOW, "Sent")
    assert records == [] and more is False


def test_duplicate_official_uuid_across_pages_is_one_record_with_latest_status():
    stub = StrictReadStub([
        page([row("DUP", status="Submitted")], "p2"),
        page([row("DUP", status="Valid"), row("OTHER")]),
    ])
    records, _ = EtaConnector(stub, sandbox=True).search(NOW - timedelta(days=1), NOW, "Received")
    by_id = {r.official_uuid: r for r in records}
    assert len(records) == 2
    assert by_id["DUP"].external_status == "VALID"


def test_more_pages_than_allowed_reports_truncation_instead_of_looping():
    stub = StrictReadStub([page([row(f"U{i}")], f"c{i}") for i in range(2)])
    records, more = EtaConnector(stub, sandbox=True).search(NOW - timedelta(days=1), NOW, "Sent", max_pages=2)
    assert more is True and len(records) == 2 and len(stub.calls) == 2


def test_oversized_or_malformed_pages_are_provider_errors():
    too_big = page([row(f"X{i}") for i in range(51)])
    for bad in (too_big, {"result": "nope", "metadata": {"continuationToken": "EndofResultSet"}}, {"unexpected": 1}):
        with pytest.raises(EtaError, match="INVALID_PROVIDER_DATA"):
            EtaConnector(StrictReadStub([bad]), sandbox=True).search(NOW - timedelta(days=1), NOW, "Sent")


@pytest.mark.parametrize("kind,status,expected_type,expected_status", [
    ("i", "Cancelled", "INVOICE", "CANCELLED"),
    ("i", "Rejected", "INVOICE", "REJECTED"),
    ("i", "Invalid", "INVOICE", "INVALID"),
    ("c", "Valid", "CREDIT_NOTE", "VALID"),
    ("ec", "Cancelled", "CREDIT_NOTE", "CANCELLED"),
])
def test_cancellation_rejection_and_credit_note_events_are_recorded_as_data(kind, status, expected_type, expected_status):
    record = normalize(row("S1", kind=kind, status=status, total="50000.00"))
    assert record.record_type == expected_type
    assert record.external_status == expected_status
    assert record.reported_total == Decimal("50000.00")


@pytest.mark.parametrize("field,value", [("status", "Paid"), ("status", ""), ("total", "-1"),
                                         ("total", "1e15"), ("uuid", "../x"), ("issuerId", "x" * 300)])
def test_unknown_status_or_unsafe_values_are_rejected(field, value):
    bad = row("OK1")
    bad[field] = value
    with pytest.raises(EtaError, match="INVALID_PROVIDER_DATA"):
        normalize(bad)


def test_records_for_a_different_taxpayer_company_are_refused():
    stub = StrictReadStub([page([row("T1", receiver="999999999")])])
    connector = TenantEtaConnector(stub, sandbox=True, tax_id="200000002")
    with pytest.raises(EtaError, match="ETA_TAX_IDENTITY_MISMATCH"):
        connector.search(NOW - timedelta(days=1), NOW, "Received")

    ok = TenantEtaConnector(StrictReadStub([page([row("T2")])]), sandbox=True, tax_id="200000002")
    records, _ = ok.search(NOW - timedelta(days=1), NOW, "Received")
    assert [r.official_uuid for r in records] == ["T2"]


def test_missing_or_mismatched_credentials_are_external_access_pending():
    company, connection = "00000000-0000-0000-0000-00000000000a", "00000000-0000-0000-0000-00000000000b"
    for ref in (None, "", "deployment:eta:00000000-0000-0000-0000-00000000000c:" + connection):
        with pytest.raises(EtaError, match="EXTERNAL_ACCESS_PENDING"):
            build_eta_connector({"company_id": company, "id": connection, "credential_envelope_ref": ref})


def _function_source(path: Path, name: str) -> str:
    source = path.read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(source, node)
    raise AssertionError(f"{name} not found in {path}")


def test_external_valid_status_never_creates_payment_approval_or_ledger_posting():
    """The sync handler may only write external records, their status events and audit."""
    body = _function_source(BACKEND / "app" / "api" / "live_completion.py", "eta_sync").lower()
    inserted = {seg.split("(")[0].split()[0] for seg in body.split("insert into ")[1:]}
    assert inserted == {"external_invoice_records", "external_invoice_status_events"}
    for forbidden in ("payment", "approval", "reconciliation_events", "allocation", "documents set status",
                      "approve(", "confirm_payment"):
        assert forbidden not in body, forbidden
