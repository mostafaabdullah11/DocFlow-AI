"""Local single-client latency baseline (supplements, does not replace, the k6 runs).

Runs the real application in-process against a disposable ``*_test`` database,
creates one fictional company with ``--documents`` processed invoices and times
each read endpoint ``--samples`` times. It measures server-side cost on this
machine without network or concurrency, so its numbers are a lower bound and
are not evidence for the §6.12 targets, which are defined for 20 concurrent
users on the production VM (``mixed_read.js``).

    DOCFLOW_TEST_DATABASE_URL=postgresql://.../docflow_x_test \
        python tests/performance/local_baseline.py --out perf-local.json
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import statistics
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[2]


def _configure() -> None:
    url = os.environ.get("DOCFLOW_TEST_DATABASE_URL", "")
    if not unquote(urlparse(url).path.rsplit("/", 1)[-1]).endswith("_test"):
        raise SystemExit("Safety: DOCFLOW_TEST_DATABASE_URL must name a *_test database")
    from cryptography.fernet import Fernet

    os.environ.update({
        "APP_ENV": "testing", "AUTH_STORAGE": "postgres",
        "DATABASE_URL": url.replace("postgresql://", "postgresql+psycopg://", 1),
        "JWT_SECRET": secrets.token_urlsafe(48), "AI_PROCESSING_MODE": "real",
        "DOCFLOW_ENABLE_LLM": "0", "GEMINI_API_KEY": "",
        "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode("ascii"),
    })
    for path in (ROOT / "tests", ROOT / "backend"):
        sys.path.insert(0, str(path))


def _percentile(values, q):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--documents", type=int, default=10)
    parser.add_argument("--samples", type=int, default=50)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    _configure()

    from fastapi.testclient import TestClient
    from app.main import app
    from qa_support import Tenant, invoice_data

    results = {}
    with TestClient(app) as client:
        tenant = Tenant(client, "PerfBaseline")
        timings_upload = []
        doc_ids = []
        for i in range(args.documents):
            name = ["invoice_with_items_01.pdf", "invoice_png_clear_11.png"][i % 2]
            started = time.perf_counter()
            doc = tenant.upload_ok(name)          # upload + in-process extraction
            timings_upload.append(time.perf_counter() - started)
            doc_ids.append(doc["document_id"])
            if i % 2 == 0:
                tenant.save_ok(doc["document_id"], invoice_data())
        results["upload_and_process_s"] = {
            "mix": "alternating searchable PDF and PNG photo",
            "p50": statistics.median(timings_upload), "max": max(timings_upload), "n": len(timings_upload)}

        h = tenant.headers
        probes = {
            "GET /documents": lambda i: client.get("/documents", headers=h, params={"page": 1, "size": 20}),
            "GET /documents/{id}": lambda i: client.get(f"/documents/{doc_ids[i % len(doc_ids)]}", headers=h),
            "GET /documents/{id}/evidence": lambda i: client.get(
                f"/documents/{doc_ids[i % len(doc_ids)]}/evidence", headers=h),
            "GET /dashboard/v2": lambda i: client.get("/dashboard/v2", headers=h),
            "GET /analytics/overview": lambda i: client.get("/analytics/overview", headers=h),
            "POST /copilot/query": lambda i: client.post("/copilot/query", headers=h, json={
                "question": ["How much did we spend last month?", "Who are my top suppliers?"][i % 2]}),
        }
        for name, call in probes.items():
            call(0)                                # warm-up
            samples, errors = [], 0
            # The copilot allows 30 questions per user per minute (HTTP 429
            # beyond); stay below it so only answered questions are timed.
            count = min(args.samples, 25) if name == "POST /copilot/query" else args.samples
            for i in range(count):
                started = time.perf_counter()
                response = call(i)
                samples.append((time.perf_counter() - started) * 1000)
                errors += response.status_code >= 400
            results[name] = {"p50_ms": round(statistics.median(samples), 1),
                             "p95_ms": round(_percentile(samples, 0.95), 1),
                             "max_ms": round(max(samples), 1), "n": len(samples), "errors": errors}
            print(f"{name:32} p50 {results[name]['p50_ms']:8} ms  p95 {results[name]['p95_ms']:8} ms"
                  f"  errors {errors}", flush=True)

    args.out.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
