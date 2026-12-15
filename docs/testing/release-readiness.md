# DocFlow AI — Release Readiness v2 (QA-02-L)

Date: 2026-12-15. Candidate: branch `dev` (`c9a154f`) plus the uncommitted QA-02 changes.
Evidence: `test-report.md` v2, `traceability.md` v2, `final-acceptance.md`.

## Evidence summary

| Area | Result |
|---|---|
| Automated suites | Pass: DB 165, AI 1,193 (+10 justified skips), backend 1,251, QA 166, frontend 446 |
| AI research | every measured gate met except RQ1 Arabic; RQ8 answer check, RQ9 and RQ13 open; reproduction identical |
| Ledger correctness | 0 invariant failures (property + deterministic suites) |
| Providers | mail and ETA mock-verified; live access pending |
| Security and defects | 0 open Critical/High; 4 open Medium (DEF2-01, -03, -07, -09) and 5 open Low; ZAP/audits NOT RUN |
| Coverage | backend 73 % (target 85 %); frontend not measured |
| Performance | local baseline well inside targets; production load NOT RUN |
| Deployment / monitoring / backups | configured; VM evidence NOT RUN |
| E2E | 5 scenarios (2026-12-04); E2E-06 … E2E-22 not automated |
| UAT / usability / rehearsals | NOT RUN |

## Recommendation

* **`v1.0.0` production release: NO-GO.** Required before GO:
  1. staging and production VM with HTTPS, CD from a tag, smoke test and one rollback (M5);
  2. ZAP baseline + API scan, dependency/image audits and secret scan in CI with 0 High (M5/M6);
  3. k6 mixed/burst/soak on staging against §6.12 (M5/M6);
  4. UAT with ≥ 6 participants meeting the exit criteria (M6, all);
  5. Arabic OCR pack in all images and RQ1-AR re-run (M5/M2) — or a documented, approved exception;
  6. backend coverage raised to 85 % or an approved exception (M3);
  7. E2E-06 … E2E-22 automated and 3 consecutive green runs (M6/M4).
* **UGRF demonstration: CONDITIONAL GO** on the offline kit, provided that
  (a) three rehearsals are completed (`docs/ugrf/demo-script.md` §5),
  (b) every connector is presented as simulated (`external-access-readiness.md`), and
  (c) the paper states RQ9/RQ13 as planned unless UAT has run.

This is QA's recommendation; the release decision belongs to the whole team.

---

# v1 — Release Readiness Assessment (2026-12-04) — history

Date: 2026-12-04. Candidate: branch `dev` (`a478bd3`) plus the uncommitted
changes from the task review.

## Evidence summary

| Area | Result |
|---|---|
| Functional (unit/component suites) | Pass — DB 43, AI 926 (+4 justified skips), backend 381, frontend 73 |
| Integration | Pass — 49/49 |
| Security | Pass — 20/20 |
| End-to-end | Pass — 5/5 scenarios, three consecutive runs |
| Open defects | No Critical/High open; 2 open observations (OBS-01 unverified Docker networking, OBS-02 unused router) |
| Infrastructure | Smoke and backup/restore pass locally; Docker Compose and `devops/tests` **not run** |
| CI | Workflows updated but **not executed** on GitHub (changes uncommitted) |
| Deployment smoke | **Blocked** — no production deployment |
| UAT | **Not run** |

## Assessment

* **Local demonstration / course evaluation of features: READY.** Every agreed
  functional workflow is implemented and verified by passing automated tests,
  including real PostgreSQL, real OCR and real browser runs.
* **Production release (v1.0): NOT READY.** Required evidence is missing:
  1. commit/push the changes and obtain green runs of all five GitHub workflows;
  2. run the Docker Compose stack and `devops/tests`, and resolve OBS-01;
  3. select hosting, deploy with HTTPS and pass `smoke-test.sh` on the public URL;
  4. run and record the UAT session;
  5. supply the SRS and complete FR-level traceability;
  6. create the release tag after the above are complete.

This is QA's recommendation only; the final release decision belongs to the team.
