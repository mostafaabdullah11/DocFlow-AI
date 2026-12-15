"""Export the OpenAPI contract of one deployment configuration.

    python backend/scripts/export_openapi.py --storage postgres --out docs/openapi.production.json
    python backend/scripts/export_openapi.py --storage memory   --out docs/openapi.json

``postgres`` is the configuration that is deployed (release routers);
``memory`` is the local developer/unit-test configuration that the existing
``docs/openapi.json`` documents. The application lifespan is not started, so no
database connection is opened and no secret is read or written.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--storage", choices=("postgres", "memory"), required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    os.environ.update({
        "APP_ENV": "testing",
        "AUTH_STORAGE": args.storage,
        "JWT_SECRET": secrets.token_urlsafe(48),
        "DOCFLOW_ENABLE_LLM": "0",
    })
    if args.storage == "postgres":
        # Never contacted: building the schema does not open a connection.
        os.environ["DATABASE_URL"] = "postgresql+psycopg://contract-export@127.0.0.1:1/contract_export"
    sys.path.insert(0, str(BACKEND))

    from app.main import app

    spec = app.openapi()
    args.out.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{args.out}: {len(spec['paths'])} paths, "
          f"{sum(len(v) for v in spec['paths'].values())} operations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
