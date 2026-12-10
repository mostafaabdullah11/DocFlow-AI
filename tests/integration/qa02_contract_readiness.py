"""Static, non-runtime readiness audit for QA-02-C; exits 1 for missing routes."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

# Representative required new routes; not a complete OpenAPI/RBAC audit.
GROUPS = {
    "Auth v2": ["POST /auth/login/mfa", "POST /auth/mfa/setup", "POST /auth/mfa/enable", "POST /auth/mfa/disable", "POST /auth/refresh", "POST /auth/logout-all", "GET /auth/sessions", "POST /auth/password"],
    "Management": ["GET /users/{id}", "PATCH /users/{id}", "POST /users/{id}/deactivate", "POST /company/transfer-ownership", "GET /company/settings", "PATCH /company/settings"],
    "Approval v2": ["GET /documents/{id}/approval", "POST /documents/{id}/reject", "POST /documents/{id}/reopen", "GET /approvals/queue"],
    "AI v2": ["GET /documents/{id}/evidence"],
    "Intelligence": ["GET /documents/{id}/anomalies", "POST /anomalies/{id}/resolve", "GET /documents/{id}/po-suggestions", "POST /po-suggestions/{id}/accept"],
    "Analytics": ["GET /analytics/overview", "GET /analytics/forecast", "GET /reports/{type}"],
    "Copilot": ["POST /copilot/query", "GET /copilot/suggestions"],
    "Notifications": ["GET /notifications", "GET /notifications/unread-count", "POST /notifications/read-all"],
    "Audit": ["GET /audit-logs", "GET /audit-logs/verify", "GET /audit-logs/export"],
}


def normalize(path):
    import re
    return re.sub(r"\{[^}]+\}", "{}", path)


def audit(spec):
    observed = {f"{method.upper()} {normalize(path)}" for path, methods in spec["paths"].items()
                for method in methods if method.lower() in {"get", "post", "put", "patch", "delete", "head", "options"}}
    return {group: [op for op in operations if op.split()[0]+" "+normalize(op.split()[1]) not in observed]
            for group, operations in GROUPS.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("openapi", type=Path)
    args = parser.parse_args()
    missing = audit(json.loads(args.openapi.read_text(encoding="utf-8")))
    for group, operations in GROUPS.items():
        absent = missing[group]
        print(f"{group}: {len(operations)-len(absent)}/{len(operations)} routes present")
        for op in absent:
            print(f"  MISSING {op}")
    print("Processing worker: requires runtime verification (not covered by route audit).")
    print("Route presence does NOT establish runtime correctness.")
    return int(any(missing.values()))


if __name__ == "__main__":
    raise SystemExit(main())
