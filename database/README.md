# DocFlow AI - Database (M1)

This directory contains the PostgreSQL database implementation for DocFlow AI.

## Components

- migrations/: 16 dbmate SQL migrations
- seeds/scenarios.sql: Demo and verification data
- tests/: Automated PostgreSQL tests using pytest
- scripts/: Inspection and rebuild verification scripts
- ../docs/database/: ERD, data dictionary, conventions, verification report

## Requirements

- PostgreSQL 16 (CI target; PostgreSQL 18 also tested locally)
- Python 3.11+
- dbmate
- psycopg and pytest

## Python setup

Run these commands from the repository root:

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements-dev.txt

Install dbmate if needed:

    winget install --id amacneil.dbmate -e

## Environment variables

Copy .env.example to .env and configure local credentials.

The shared DATABASE_URL uses SQLAlchemy format for the backend.

Database engineering uses:

- DOCFLOW_DBMATE_DATABASE_URL
- DOCFLOW_TEST_DATABASE_URL
- DOCFLOW_REBUILD_DATABASE_URL

Load the required values into the terminal environment.
PowerShell does not load .env automatically.

Never commit real passwords, .env, or .venv.

## Apply migrations

    dbmate --url $env:DOCFLOW_DBMATE_DATABASE_URL --migrations-dir database/migrations --no-dump-schema up

## Migration status

    dbmate --url $env:DOCFLOW_DBMATE_DATABASE_URL --migrations-dir database/migrations status

## Prepare test database

Create an isolated PostgreSQL database ending in _test.

    dbmate --url $env:DOCFLOW_TEST_DATABASE_URL --migrations-dir database/migrations --no-dump-schema up

## Run tests

    python -m pytest -q database/tests

Verified locally on 2026-11-29: 43 passing database tests (8.30 seconds).

## Seed data

Run database/seeds/scenarios.sql against the development database using pgAdmin.

Do not run demonstration seeds against production.

## Rebuild verification

WARNING: This script DROPS the configured rebuild database.

Use only a disposable database whose name ends with _rebuild_test.

    python database/scripts/verify_rebuild.py --allow-drop

## Team integration

- M1 owns database schema, migrations, tests and documentation.
- M3 owns FastAPI integration and authentication.
- M5 owns Docker, CI/CD and deployment.
- M6 reviews automated tests and QA behavior.

Communicate schema and environment variable changes before merging.

All changes must be submitted through feature branches and reviewed
Pull Requests targeting development.
