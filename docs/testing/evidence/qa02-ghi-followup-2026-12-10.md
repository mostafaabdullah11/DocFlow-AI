# GHI follow-up — local user screenshots, 2026-12-10

- `python tests/qa_tools/verify_research.py`: 9 manifests, 148 referenced files, 0 mismatches on Windows. IM2 freeze NOT RUN (trusted reference required); D3 and D8 independent missing or unmanifested; H-18 reproduction NOT RUN. Prior Linux CRLF diagnostic remains a portability finding, not evidence of tampering.
- `npx playwright test --config=qa02-cross-browser.config.ts --list` from `tests/e2e`: 15 tests in 6 files; Chromium plus Firefox/WebKit baseline smoke visible. Discovery only. No browser execution, no axe result and no stability claim.
- Exact tested commit and raw machine-readable logs were not captured. Obtain them on the next run. Manual prediction sample and Python compile completion not independently confirmed.
