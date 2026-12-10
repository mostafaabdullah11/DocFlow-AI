# QA-02 G/H/I — preparation and independent verification

Status: partial, not a release gate. Dedicated local/staging fictional QA data only. No browser, real participant or clean-checkout full AI evaluation has been executed in this batch.

## G — Browser automation

The existing five QA-01 tests remain unchanged. The cross-browser configuration runs the full currently implemented suite on Chromium and E2E-01 on Firefox/WebKit; retries are zero. Existing v1 approval flows may need migration to v2 separation of duties. Eight light-mode accessibility scans are implemented for existing pages. Final new-page selectors, seeded scenarios and dark-mode control must be coordinated with M4 after H-16. No placeholder test counts as passing. Do not run the mutating baseline suite on production.

From `tests/e2e` after starting the integrated stack as described in `tests/README.md`:

```bash
npm ci
npm install --no-save --package-lock=false @axe-core/playwright@4.10.2
npx playwright install chromium firefox webkit
npx playwright test --config=qa02-cross-browser.config.ts --list
QA02_AXE=1 npx playwright test --config=qa02-cross-browser.config.ts --project=chromium qa02-accessibility.spec.ts
npx playwright test --config=qa02-cross-browser.config.ts
```

The new dependency is deliberately not added to the committed lockfile yet; M4/M5 must review and pin it before CI. Record HTML/JUnit, axe attachments and exact commit. CI runs, final cross-browser smoke and three consecutive zero-retry full runs remain outstanding.

### v2 scenario acceptance catalogue — planned, not automated yet

| ID | UI action and observable outcome |
|---|---|
| E2E-06 | Register owner; enroll TOTP; log out; login with TOTP and a recovery code; reused code denied. |
| E2E-07 | Login two contexts; revoke session; other context returns to login; logout-all. |
| E2E-08 | Admin creates manager and employee; employee changes temporary password; approval/analytics hidden and direct access denied. |
| E2E-09 | Manager below limit; high amount two distinct approvers; uploader cannot approve; UI shows reason. |
| E2E-10 | Reject with reason; uploader notified; edit, review again and approve. |
| E2E-11 | Upload scanned Arabic invoice; verify ground truth total and RTL supplier; click evidence and verify highlight. |
| E2E-12 | Upload original and rescan; SAME_CONTENT flag; comparison; resolve with note. |
| E2E-13 | Seed high risk from history; manager denied; admin resolves with note and approves. |
| E2E-14 | Accept correct PO suggestion; line alignment and differences visible. |
| E2E-15 | Notification count; mark read; click link to matching document. |
| E2E-16 | Ask EN and AR copilot questions; verify numbers against seeded truth; citation opens filtered docs; employee financial intent denied. |
| E2E-17 | Dashboard, analytics, forecast, supplier; parse exported CSV and XLSX against fixture. |
| E2E-18 | Audit events visible; verify chain; export CSV. |
| E2E-19 | Archive, restore, comment, timeline, bulk reprocess and status recovery. |
| E2E-20 | Switch theme; reload and re-login; theme persists; scan both themes. |
| E2E-21 | Two companies; verify list/detail pages and copilot cannot access other tenant. |
| E2E-22 | Silent refresh during review; expire session; login returns to review. |

Firefox/WebKit final smoke: 01, 06, 09, 11, 16. Production read-mostly smoke needs a separate approved suite. No new E2E-06–22 automation completion claimed.

## H — UAT

Use `uat-plan-v2.md`, `uat-forms/README.md`, blank CSVs and `python tests/qa_tools/score_uat.py <filled-directory>` from repo root. Recruit seven if roles are exclusive (one Owner, one Admin, two Managers, three Employees). Never commit personal identifiers or raw participant notes without authorization. Real results and supervisor review are pending.

## I — AI verification

Use `python tests/qa_tools/verify_research.py` from root. See `ai-verification.md` for actual integrity results and full reproduction protocol. Do not regenerate datasets or change manifests to make integrity checks pass. Independent D3 and D8 must be provided and frozen; this snapshot is not IM2 sign-off.
