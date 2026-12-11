# QA-02-I — Independent AI evaluation verification

## 2026-12-11 checkpoint

No new independent `make eval-final` execution, H-18 reproduction comparison or human prediction review is established. The prior Windows run reported 9 manifests and 148 referenced files with zero raw mismatches; the Linux finding below remains distinct. Neither establishes the trusted IM2 freeze. Next: run the read-only verifier in the composite integration checkout; obtain immutable H-18 results and trusted freeze references before any independent reproduction. Do not regenerate frozen inputs or mark RQ gates passed.

Status: PARTIAL / NO independent acceptance decision. Source: uploaded dev snapshot plus QA patches. The existing M2 reports are not independent evidence.

## Measured integrity finding — QA-AI-MANIFEST-EOL-01

On Linux, 9 dataset manifests reference 148 files; 78 raw SHA-256 mismatches. All 78 are JSON and match the expected digest after LF-to-CRLF conversion; 70 raw hashes match. This is consistent with platform-specific newline generation/Git checkout normalization, not evidence of modified semantic contents. Keep strict byte check failing. M2/M5 should agree a reproducible serialization and freeze process; do not rewrite an already signed manifest. On Windows the result may differ. No trusted IM2 manifest-hash reference was supplied; historical freeze not verified.

D3 and independently authored D8 are absent in the snapshot. M2's protocol expands the intent catalogue to 20, while the assignment requires 13; agree a signed scope before evaluation. Writers must remain independent of model training/test data; do not repurpose earlier QA component questions as an independent held-out set.

## Reproduction instructions (separate clean checkout)

1. Obtain approved commit, trusted IM2 manifest SHA-256 mapping and immutable H-18 result files from M2; do not regenerate held-out inputs.
2. `python tests/qa_tools/verify_research.py --frozen PATH_TO_IM2_JSON` must pass raw-byte checks.
3. Review `make eval-final`: current recipe calls dataset-building/training commands. Run only on a disposable checkout, preserve input hashes before and after, and stop if frozen inputs change. Pin dependencies, OCR languages/version, random seeds and offline mode. Save logs. Do not claim it ran in this batch.
4. Compare deterministic outputs with `python tests/qa_tools/verify_research.py --reference H18_DIRECTORY --frozen PATH_TO_IM2_JSON`. Exact comparison flags timing differences as well; investigate separately, never silently ignore changed metrics.
5. Generate 30 fixed-seed random non-null held-out field predictions: `python tests/qa_tools/verify_research.py --sample review.csv`. Open each original document, manually transcribe value, inspect evidence overlay/box coordinates, record correctness and disagreement. The script samples predictions only; no human review has yet occurred.
6. Run independently authored D8 after freeze; report language-stratified intent, slots, grounded answer correctness/citations, and no tenant leakage via integrated API. The internal evaluation is not the independent gate.

Evidence, commands and observed errors must be preserved. No RQ1–RQ8 reproduction or acceptance claimed.
