"""QA-02-B (quality gate) and QA-02-D (matrix source) — the deployed (PostgreSQL) API matches its published contract.

``docs/openapi.json`` documents the memory/unit-test configuration and is
guarded by ``backend/tests/test_health.py``. The release configuration mounts
different routers, so its contract is published separately in
``docs/openapi.production.json`` and guarded here. Regenerate after an
intentional API change with::

    python backend/scripts/export_openapi.py --storage postgres --out docs/openapi.production.json
"""
from __future__ import annotations

import json
from pathlib import Path

CONTRACT = Path(__file__).resolve().parents[2] / "docs" / "openapi.production.json"


def _operations(spec):
    return {f"{method.upper()} {path}" for path, ops in spec["paths"].items() for method in ops}


def test_live_routes_match_published_production_contract(client):
    published = json.loads(CONTRACT.read_text(encoding="utf-8"))
    live = client.app.openapi()
    added = sorted(_operations(live) - _operations(published))
    removed = sorted(_operations(published) - _operations(live))
    assert (added, removed) == ([], []), f"undocumented: {added}; documented but gone: {removed}"


def test_live_schemas_match_published_production_contract(client):
    published = json.loads(CONTRACT.read_text(encoding="utf-8"))
    live = json.loads(json.dumps(client.app.openapi()))
    changed = sorted(name for name in set(live["components"]["schemas"]) | set(published["components"]["schemas"])
                     if live["components"]["schemas"].get(name) != published["components"]["schemas"].get(name))
    assert changed == [], f"request/response models changed without updating the contract: {changed}"
    assert live["paths"] == published["paths"]
