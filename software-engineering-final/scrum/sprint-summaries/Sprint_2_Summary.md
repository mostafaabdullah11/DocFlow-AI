# Sprint 2 Summary: Core Application Development

**Record type:** Reconstructed Project Progress Record

No official Sprint dates, meeting notes or attendance lists were found. The period below is the time covered by dated project evidence, not an official Sprint date. The plan intended four Sprints of one week each.

| Item | Content |
|---|---|
| Sprint number | 2 |
| Goal | Deliver the basic flow: register, upload, extract, search and view. |
| Start and end date | Not documented |
| Evidence period | 4 to 29 November 2026 |

## Planned tasks and owners

| Task | Description | Owner | Result |
|---|---|---|---|
| W2-01 | Login API and pages; login sequence diagram | M1 | Completed |
| W2-02 | Backend structure, upload, file storage, status | M2 | Completed |
| W2-03 | OCR and rule-based extraction, saved to the database | M3 | Completed |
| W2-04 | Frontend structure, upload page, document list with search | M4 | Completed |
| W2-05 | Document detail page with viewer | M5 | Partly completed |
| W2-06 | CI for backend and frontend, fixtures, search, browser smoke test | M6 | Partly completed |

M1 to M6 are the role codes used in the plan. In the execution plan they mean M1 Project Manager, M2 Tech Lead, M3 AI Lead, M4 Frontend Lead, M5 Domain Lead and M6 QA Lead. The later task documents use them as M1 Database, M2 AI/OCR, M3 Backend, M4 Frontend, M5 DevOps and M6 QA. Personal names are not documented.

## Completed work

- PostgreSQL storage for users and documents
- Upload checks for damaged and long files
- AI pipeline connected to the backend
- Upload page and document list with search
- First versions of validation, duplicates, matching, export and dashboard were already in the code on 29 November

## Incomplete work

- Document detail and review page (delivered in Sprint 3)
- Independent QA suites and browser tests
- Frontend lint and CI for the development branch

## Problems

| Issue | Problem | Status today |
|---|---|---|
| ISS-04 | Accounts were lost after a restart. | Resolved |
| ISS-01 | AI output could not be stored by the backend. | Resolved |
| ISS-02 | Damaged PDFs and PDFs with 11 pages were accepted. | Resolved |
| ISS-03 | Documents could be sent to a hosted AI service as soon as a key was present. | Resolved |

**Fixes.** Storage moved to PostgreSQL, one contract between AI and backend, stricter file checks, hosted AI off by default. Details are in [Issues_and_Resolutions.md](../../testing/Issues_and_Resolutions.md).

## Testing

- Database: 43 tests passed (29 November)
- Other suites were not recorded with a date in this period

## Outcome

The backend covered the main flow. The review page was still missing in the frontend.

## Tasks carried forward

- Document review page
- Independent tests and browser tests
- Frontend lint and CI triggers
- Complete export columns

## Evidence

- docs/backend/sprint1-auth-handoff.md
- Project snapshot of 29 November 2026
- docs/TASK_REVIEW_REPORT.md
