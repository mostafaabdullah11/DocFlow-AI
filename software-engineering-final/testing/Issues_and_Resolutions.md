# DocFlow AI: Issues and Resolutions

Date: 20 December 2026. The log contains 26 issues: 11 resolved, 5 partially resolved, 6 unresolved, 4 awaiting independent verification.

The Sprint column uses the evidence periods of the Sprint records. Issues without a fix stay open on purpose, so that nobody assumes they are solved.

## Resolved

### ISS-01 AI output could not be stored by the backend.

| Item | Content |
|---|---|
| Sprint | 1 |
| Module | Backend, AI |
| Root cause | The two modules used different JSON field names and shapes. |
| Fix | A common contract and one adapter between pipeline and backend. |
| Verification | Integration and backend hand-off tests pass. |
| Status | Resolved |
| Remaining risk | Low. A contract change must update both sides. |

### ISS-02 Damaged PDFs and PDFs with 11 pages were accepted.

| Item | Content |
|---|---|
| Sprint | 1 |
| Module | File upload |
| Root cause | The first version checked only file type and size. |
| Fix | Files are opened and checked for signature, damage and page count. |
| Verification | TC-SEC-06, TC-SEC-08. |
| Status | Resolved |
| Remaining risk | Low. |

### ISS-03 Documents could be sent to a hosted AI service as soon as a key was present.

| Item | Content |
|---|---|
| Sprint | 1 |
| Module | AI, privacy |
| Root cause | The hosted model was switched on by the key alone. |
| Fix | A separate switch, off by default, must be set on purpose. |
| Verification | AI privacy and offline tests. |
| Status | Resolved |
| Remaining risk | The switch must stay off unless the company agrees. |

### ISS-04 Accounts were lost after a restart.

| Item | Content |
|---|---|
| Sprint | 2 |
| Module | Backend |
| Root cause | The first login version kept data in memory. |
| Fix | PostgreSQL storage for users, sessions and documents. |
| Verification | Backend and integration suites. |
| Status | Resolved |
| Remaining risk | Low. |

### ISS-05 Subtotal, tax and discount were missing from exports.

| Item | Content |
|---|---|
| Sprint | 3 |
| Module | Export |
| Root cause | The export columns were incomplete. |
| Fix | Columns added to CSV and XLSX. |
| Verification | TC-EXP-01, TC-EXP-02. |
| Status | Resolved |
| Remaining risk | None known. |

### ISS-06 No independent tests, no frontend lint, and CI did not run for the development branch.

| Item | Content |
|---|---|
| Sprint | 3 |
| Module | QA, CI |
| Root cause | Quality tasks started late. |
| Fix | Test suites, lint rules and CI triggers were added. |
| Verification | Task review of 4 December; all suites run again on 20 December. |
| Status | Resolved |
| Remaining risk | Low. |

### ISS-07 Every login failed with 503 after the modules were combined.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Database, login |
| Root cause | The backend expected migrations 139 and 140, which did not exist. |
| Fix | Both migrations were written and the data models aligned. |
| Verification | Integration suite went from 66 errors to all passed on 12 December. |
| Status | Resolved |
| Remaining risk | Low. A schema check runs at start-up. |

### ISS-08 Export returned a server error (500).

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Export |
| Root cause | The isolation level was set after the first query of the transaction. |
| Fix | It is now set as the first statement. |
| Verification | Export tests; browser step B-18. |
| Status | Resolved |
| Remaining risk | None known. |

### ISS-09 A wrong document state returned 403 instead of 409.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Approval |
| Root cause | All approval refusals used the same code. |
| Fix | State problems return 409 and permission problems 403. |
| Verification | Approval tests; B-12 and B-17. |
| Status | Resolved |
| Remaining risk | None known. |

### ISS-10 A question about one supplier returned another supplier.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Assistant |
| Root cause | Generic words such as “supplies” gave a full match. |
| Fix | Ties are decided by how much of the full name matches. |
| Verification | Assistant tests. |
| Status | Resolved |
| Remaining risk | Other unclear questions can still be misread, see ISS-19. |

### ISS-11 Job queue health could not be read without bypassing data protection.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Monitoring |
| Root cause | No safe database function existed. |
| Fix | Migration 141 added limited monitoring functions. |
| Verification | Three database tests. |
| Status | Resolved |
| Remaining risk | None known. |

## Partially resolved

### ISS-12 Arabic scans are read poorly.

| Item | Content |
|---|---|
| Sprint | 3, 4 |
| Module | AI/OCR |
| Root cause | The standard OCR installation has no Arabic language model, and the small model is weak. |
| Fix | Better Arabic preprocessing and number handling. Uncertain values now get low confidence. |
| Verification | Development set improved from 40.5 % to 70.2 %. Held-out set 79.7 % with the Arabic model, target 85 %. |
| Status | Partially resolved |
| Remaining risk | High for Arabic scans. Every value needs human review. |

### ISS-13 The e-mail scale test failed once in a slow full run on 20 December and passed alone.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | QA tests |
| Root cause | The test fixes the time of its late message at the start, but the product looks back only 5 minutes. |
| Fix | Cause found. Test code left unchanged. |
| Verification | Passed alone in 29 s; failed in a run of 334 s. |
| Status | Partially resolved |
| Remaining risk | Low for the product. The test can fail on slow computers. |

### ISS-14 Backend coverage is 73 %, below the team's later target of 85 %.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Backend tests |
| Root cause | Some service paths have no direct test. |
| Fix | The original plan target of 70 % is met. |
| Verification | Coverage run of 15 December. |
| Status | Partially resolved |
| Remaining risk | Less tested paths may hide defects. |

### ISS-15 Some frontend tests fail when the computer is busy.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Frontend tests |
| Root cause | Short waiting times in the tests. |
| Fix | The suite is run with two workers. |
| Verification | 446 of 446 passed with two workers. |
| Status | Partially resolved |
| Remaining risk | Low. Can cause false alarms. |

### ISS-16 Started without test settings, backend tests use the local database in .env. On 20 December this created 13 fictional companies in the local development database.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Backend tests |
| Root cause | Unit tests read the storage setting from the local environment. |
| Fix | The suite was run again with memory storage and a separate database. The test rows were left in place. |
| Verification | Existing companies and documents were checked and are unchanged. |
| Status | Partially resolved |
| Remaining risk | Low. Local development data only. The tests should set their own storage mode. |

## Unresolved

### ISS-17 Some endpoints report an invalid body (422) before a missing permission (403).

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Backend API |
| Root cause | Input is checked before the role. |
| Fix | None yet. |
| Verification | Seen in security tests. |
| Status | Unresolved |
| Remaining risk | Low. Field names become visible to users without the role. |

### ISS-18 New passwords are not compared with lists of leaked passwords.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Login |
| Root cause | Not implemented. |
| Fix | None yet. |
| Verification | Security checklist of 15 December. |
| Status | Unresolved |
| Remaining risk | Medium. Two-factor login reduces the risk. |

### ISS-19 The assistant sometimes answers questions outside its scope.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Assistant |
| Root cause | The intent score is too generous. |
| Fix | None yet. |
| Verification | Evaluation of 15 December. |
| Status | Unresolved |
| Remaining risk | Low. It is read-only. |

### ISS-20 No time distribution per route, and container images are not fixed to an exact version.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Monitoring, DevOps |
| Root cause | Not implemented. |
| Fix | None yet. |
| Verification | Inspection of 15 December. |
| Status | Unresolved |
| Remaining risk | Medium for a production system. |

### ISS-21 The page tells employees that only a company administrator can approve, but managers can too.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Review page |
| Root cause | The text was not updated when the manager role was added. |
| Fix | None yet. |
| Verification | Seen in the browser run on 20 December. |
| Status | Unresolved |
| Remaining risk | Low. Wording only. |

### ISS-22 The five older browser test files do not include the two-factor login step.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | QA tests |
| Root cause | They were written on 4 December, before two-factor login became standard. |
| Fix | A new browser run covered the same flows on 20 December. |
| Verification | B-01 to B-23. |
| Status | Unresolved |
| Remaining risk | The old files must be updated before they can run again. |

## Awaiting independent verification

### ISS-23 The current schema has not been tested again on PostgreSQL 16, the planned version.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Database |
| Root cause | Only version 18 is installed locally. |
| Fix | None possible here. |
| Verification | The first schema passed on version 16 on 3 November. |
| Status | Awaiting independent verification |
| Remaining risk | Low to medium. |

### ISS-24 There is no public HTTPS deployment.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | DevOps |
| Root cause | No server or domain is available. |
| Fix | Deployment files and instructions are ready. |
| Verification | Local Compose acceptance of 14 December. |
| Status | Awaiting independent verification |
| Remaining risk | High for a live evaluation. |

### ISS-25 E-mail and electronic invoice connectors were tested only with simulated services.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | Connectors |
| Root cause | No live accounts are available. |
| Fix | None possible here. |
| Verification | Connector contract tests. |
| Status | Awaiting independent verification |
| Remaining risk | Medium. Live services may behave differently. |

### ISS-26 Load test, security scan, accessibility scan and user acceptance test have not been run.

| Item | Content |
|---|---|
| Sprint | 4 |
| Module | QA |
| Root cause | Tools, a staging server and participants are missing. |
| Fix | Plans and scripts exist. |
| Verification | Not run. |
| Status | Awaiting independent verification |
| Remaining risk | Medium. Real-use problems may be unknown. |

## Document quality and OCR limits

- All quality figures come from synthetic documents. Real documents may be harder to read.
- English documents and Arabic PDFs with a text layer are read well. Arabic scans and photos are weak.
- The Arabic model must be installed separately. Without it, held-out Arabic accuracy is 60.9 %. With it, 79.7 %. The team target is 85 %.
- Handwriting was not evaluated.
- Documents are limited to 10 pages and 10 MB.
- For these reasons every document is checked by a person before approval.
