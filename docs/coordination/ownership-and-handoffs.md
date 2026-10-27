# Workstream ownership and handoffs

## M1 Database → M3 Backend
Deliver SQL migrations, schema notes, seed data, constraints, database tests, ERD, and a reproducible fresh-DB setup. Authentication can integrate as soon as companies/users are ready, without waiting for every table.

## M2 AI/OCR → M3 Backend
Deliver the stable extraction contract **before** the real pipeline, then the callable extraction function, dependencies, sample input/output, failure behavior, AI tests and evaluation. The AI module does **not** need PostgreSQL to run.

## M3 Backend → M4 Frontend
Deliver `docs/api.md` early, with JSON examples and mocked responses. Hand off APIs in packages: Auth → Upload/Document List/Details → Validation/Duplicates/Matching → Review/Approval → Export/Dashboard.

## M5 DevOps → Everyone
Provide repository access and Git rules, local PostgreSQL and Docker environment, CI jobs, and later the deployed application and rollback/backup documentation.

## M6 QA → Everyone
Provide test plan, cases, data, independent verification, bug issues, E2E, traceability, and final test report. Every feature owner writes their **own initial automated tests**.

## Definition of handoff done
- Code pushed in a PR targeting `development`.
- Interface / data schema documented.
- A simple reproducible running command and sample input/output supplied.
- The delivering member's automated tests pass.
- Receiving member confirms their integration can consume the deliverable.
- Known limitations and blockers are written, not just discussed in chat.
