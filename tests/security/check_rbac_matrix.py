"""Fail on missing/extra OpenAPI operations or malformed role coverage (draft schema check only)."""
import argparse
import json
from pathlib import Path

ROLES = {"OWNER", "ADMIN", "MANAGER", "EMPLOYEE"}
METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}


def check(api, matrix):
    expected = {(m.upper(), p) for p, methods in api["paths"].items()
                for m in methods if m in METHODS}
    seen = set()
    errors = []
    for row in matrix["operations"]:
        key = (row["method"], row["path"])
        if key in seen:
            errors.append(f"duplicate: {key}")
        seen.add(key)
        for scope in ("own", "other"):
            if set(row[scope]) != ROLES or not all(row[scope].values()):
                errors.append(f"incomplete {scope} roles: {key}")
    errors += [f"missing: {k}" for k in sorted(expected - seen)]
    errors += [f"stale: {k}" for k in sorted(seen - expected)]
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("openapi", type=Path)
    parser.add_argument("--matrix", type=Path, default=Path(__file__).with_name("rbac_matrix_draft.json"))
    args = parser.parse_args()
    api, matrix = (json.loads(p.read_text(encoding="utf-8")) for p in (args.openapi, args.matrix))
    errors = check(api, matrix)
    if errors:
        print("\n".join(errors))
        return 1
    print(f"Matrix structure covers {len(matrix['operations'])} operations; NOT a runtime security pass.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
