# Sprint 4 Summary: Testing, Integration and Finalization

**Record type:** Reconstructed Project Progress Record

No official Sprint dates, meeting notes or attendance lists were found. The period below is the time covered by dated project evidence, not an official Sprint date. The plan intended four Sprints of one week each.

| Item | Content |
|---|---|
| Sprint number | 4 |
| Goal | Integrate, test, document and prepare the final delivery. |
| Start and end date | Not documented |
| Evidence period | 12 to 20 December 2026 |

## Planned tasks and owners

| Task | Description | Owner | Result |
|---|---|---|---|
| W4-01 | Requirements, user manual, Scrum records, final demo | M1 | Partly completed |
| W4-02 | Production release, smoke test, backups, installation guide | M2 | Partly completed |
| W4-03 | AI evaluation, robustness tests, AI documentation | M3 | Completed |
| W4-04 | Security tests; class diagram | M4 | Completed |
| W4-05 | End-to-end tests; final use case diagram | M5 | Partly completed |
| W4-06 | Test plan, test cases, traceability, test report | M6 | Completed |

M1 to M6 are the role codes used in the plan. In the execution plan they mean M1 Project Manager, M2 Tech Lead, M3 AI Lead, M4 Frontend Lead, M5 Domain Lead and M6 QA Lead. The later task documents use them as M1 Database, M2 AI/OCR, M3 Backend, M4 Frontend, M5 DevOps and M6 QA. Personal names are not documented.

## Completed work

- Full integration repaired on 12 December
- Local infrastructure accepted on 14 December, including encrypted backup and restore
- Complete QA cycle and traceability on 15 December
- Application started locally on 16 and 20 December
- Browser run, UML diagrams and this documentation on 20 December

## Incomplete work

- Public deployment
- Load, accessibility and user acceptance tests
- Team rehearsal and final sign-off

## Problems

| Issue | Problem | Status today |
|---|---|---|
| ISS-07 | Every login failed with 503 after the modules were combined. | Resolved |
| ISS-08 | Export returned a server error (500). | Resolved |
| ISS-09 | A wrong document state returned 403 instead of 409. | Resolved |
| ISS-10 | A question about one supplier returned another supplier. | Resolved |
| ISS-11 | Job queue health could not be read without bypassing data protection. | Resolved |
| ISS-13 | The e-mail scale test failed once in a slow full run on 20 December and passed alone. | Partially resolved |
| ISS-16 | Started without test settings, backend tests use the local database in .env. On 20 December this created 13 fictional companies in the local development database. | Partially resolved |

**Fixes.** Missing migrations were written, the export and the approval codes were corrected, and monitoring functions were added. Details are in [Issues_and_Resolutions.md](../../testing/Issues_and_Resolutions.md).

## Testing

- 20 December: 3,220 automated tests passed in the main runs, 10 skipped, 1 timing failure (ISS-13)
- 20 December: browser run 23 of 23 steps passed

## Outcome

The product works and is tested on a local computer. It is ready for a demonstration but not for production.

## Tasks carried forward

- Final reviews planned for 21, 24 and 27 December
- Items listed as awaiting independent verification

## Evidence

- docs/M1_M2_M3_M4_FINAL_INTEGRATION_FIX_REPORT.md (12 December)
- docs/ugrf/ops02-local-acceptance.md (14 December)
- docs/testing/test-report.md (15 December)
- Verification run of 20 December 2026
