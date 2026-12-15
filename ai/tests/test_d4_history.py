"""D4 company histories (spec A): size, coverage, independence of splits and causality of contexts."""

import hashlib
import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

D4 = Path(__file__).resolve().parents[2] / "ai-eval" / "datasets" / "D4"
HISTORY = D4 / "d4_history.json"
pytestmark = pytest.mark.skipif(not HISTORY.is_file(), reason="D4 history not built")


def frozen_sha256(path):
    """Hash dataset bytes using the original CRLF representation."""
    data = path.read_bytes()
    canonical = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    return hashlib.sha256(canonical).hexdigest()



@pytest.fixture(scope="module")
def records():
    return json.loads(HISTORY.read_text(encoding="utf-8"))


def test_manifest_hashes_and_frozen_scenario_set_unchanged():
    manifest = json.loads((D4 / "manifest.json").read_text(encoding="utf-8"))
    assert frozen_sha256(D4 / manifest["file"]) == manifest["sha256"] == \
        "bf514826c1eecc05d2eb319f504f8f1d57fa0f1ea1142934d49ee860b86f9c1f"      # d4.json is untouched
    assert frozen_sha256(HISTORY) == manifest["history"]["sha256"]


def test_size_and_coverage_meet_the_specification(records):
    clean = [r for r in records if r["kind"] == "NONE"]
    assert len(clean) >= 1000
    assert sum(bool(r["expected"]) for r in records) >= 150
    assert set(Counter(c for r in records for c in r["expected"])) == {f"A{i}" for i in range(1, 9)}
    assert sum(r["near_miss"] for r in records) >= 50
    assert any(r["role"] == "boundary" for r in records)
    assert {r["company"] for r in records} == {"C1", "C2", "C3"}
    months = {r["document"]["date"][:7] for r in clean}
    assert len(months) == 18 and min(months) == "2025-06" and max(months) == "2026-11"


def test_splits_are_by_company_and_share_no_supplier(records):
    assert {r["company"] for r in records if r["split"] == "dev"} == {"C1"}
    assert {r["company"] for r in records if r["split"] == "test"} == {"C2", "C3"}
    suppliers = {c: {r["document"]["supplier_name"] for r in records if r["company"] == c} for c in ("C1", "C2", "C3")}
    assert not (suppliers["C1"] & suppliers["C2"]) and not (suppliers["C1"] & suppliers["C3"])
    assert not (suppliers["C2"] & suppliers["C3"])


def test_contexts_only_use_documents_uploaded_before(records):
    position = {r["id"]: i for i, r in enumerate(records)}
    for i, r in enumerate(records):
        today = date.fromisoformat(r["context"]["today"])
        assert today == date.fromisoformat(r["document"]["uploaded_at"])
        for other in r["context"]["recent_invoices"]:
            assert position[other["id"]] < i and records[position[other["id"]]]["company"] == r["company"]
            assert date.fromisoformat(records[position[other["id"]]]["document"]["uploaded_at"]) <= today


def test_injected_anomalies_never_enter_the_approved_history(records):
    # an injected A1 outlier never appears in any later supplier history of its company
    for r in records:
        if r["kind"] == "A1" and r["expected"]:
            later = [x for x in records[records.index(r) + 1:] if x["company"] == r["company"]
                     and x["document"]["supplier_name"] == r["document"]["supplier_name"]]
            total = round(float(r["document"]["total_amount"]), 2)
            assert all(total not in x["context"]["supplier_totals"] for x in later)
