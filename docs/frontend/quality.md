# Frontend quality record (FE-02-B, FE-02 testing)

Measured on 2026-12-15 from the working tree, on a Windows 11 development machine
with Node from `frontend/node_modules`. "NOT RUN" means the check needs a browser
session on staging, or a person, and has not been done; no result is assumed.

## 1. Automated checks

| Check | Target | Result |
|---|---|---|
| Unit tests (`npx vitest run`) | all pass | **441 / 441 passed**, 33 files, 34 s (mains power). After the reason-code addition: **446 / 446 passed**, 34 files (`--maxWorkers=2`, see §4 and the note below) |
| Lint (`npx eslint .`) | 0 errors, 0 warnings | **0 errors, 0 warnings** (exit 0, no findings printed) |
| Type check (`tsc --noEmit -p tsconfig.json`) | 0 errors | **0 errors** |
| Production build (`vite build`, `VITE_API_BASE_URL=/api`, `VITE_DOCUMENTS_MODE=live`) | succeeds | **Succeeds** (output written outside the repository) |
| Initial JavaScript (entry + `jsx-runtime`, gzip as reported by Vite) | ≤ 350 KB | **213.5 KB** (`index-*.js` 176.8 KB + `jsx-runtime-*.js` 36.7 KB) |
| Route-level code splitting | heavy pages lazy | **17** `lazy()` imports; 22 JS chunks, 307 KB gzip in total |
| Tokens never in web storage | none | **Pass**: the only `localStorage` use is the theme preference (`src/context/ThemeContext.tsx`) |
| Statement coverage ≥ 75 % | enforced in CI | **Not measured**: `@vitest/coverage-v8` is not installed. Add it as a dev dependency in CI (FE-02 test requirement 1) |
| `vitest-axe` checks on key pages (both themes) | 0 violations | **Not present** in the suite; open item for M4 |

**Note: the suite is sensitive to machine load.** Later the same day the laptop was
running on battery, with its CPU throttled, and runs took 96–146 s instead of 34 s.
With default parallelism, between 1 and 28 tests failed per run, a different set
each time and none in the changed files. The failures were the 5 s test timeout or
Testing Library's 1 s `findBy*` wait. With two workers the full suite passed
(446/446, 102 s). Recommendation for M4: CI runners are slower than a developer
machine, so raise `asyncUtilTimeout` (Testing Library `configure`) or use explicit
`findBy` timeouts in the slow page tests (`AuthPages`, `DocumentsPage`,
`DocumentReviewPage`, `EmailInboxPage`, `LiveWorkspacePages`).

## 2. Manual checks

| Check | Target | Status |
|---|---|---|
| Lighthouse (staging): login, dashboard, documents, review | Performance ≥ 80, Accessibility ≥ 90 | **NOT RUN** — needs the staging deployment |
| Keyboard-only walkthrough of every main flow | every action reachable, visible focus | **NOT RUN** — needs a tester |
| Screen-reader spot check (NVDA): login, documents, review | labels and live regions announced | **NOT RUN** — needs a tester |
| Responsive check from 360 px | tables collapse to cards, review stacks | **NOT RUN** |
| Contrast ≥ 4.5:1 in light and dark themes | WCAG 2.1 AA | **NOT RUN** (use the Lighthouse/axe report) |

Record each manual result here with the date, the tester's initials, the browser and
the URL.

## 3. How to reproduce

```bash
cd frontend
npx vitest run
npx eslint .
npx tsc --noEmit -p tsconfig.json
VITE_API_BASE_URL=/api VITE_DOCUMENTS_MODE=live npx vite build --outDir /tmp/docflow-dist --emptyOutDir
```

## 4. Change made during the QA-02 completion work

Extraction reason codes (contract v2, `docs/ai/reason-codes.md`) were shown as raw
identifiers for 43 of the 44 codes. `src/utils/reasonCodes.ts` now gives every
code a user-facing sentence and an info/warning tone, and handles qualified codes
such as `RANKER_OVERRIDE:total_amount`. The review panel
(`ExtractionEvidencePanel.tsx`) uses it, with the panel's older labels kept as a fallback.
`src/utils/reasonCodes.test.ts` (5 tests) fails if `ai/schemas.py` gains a code
without text. That check is skipped inside the frontend-only Docker test image,
where the backend file is absent.
