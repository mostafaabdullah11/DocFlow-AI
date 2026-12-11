# FE-02-G — Explainable AI review

## Scope
The existing document review uses the BE-02-J extraction evidence, history and correction endpoints. It displays calibrated and raw confidence, reason codes, language and mock provenance. Evidence buttons select a source page and highlight its normalized bounding box. Invoice PO reference is editable using the existing workflow save. Historical runs do not highlight current form fields. Missing or invalid evidence is not replaced with fabricated geometry. Row highlighting requires an available unique source line mapping and is disabled after structural row edits.

## Local validation
From `frontend`, run `npm run build` and `npx vitest run`. Dedicated fixture tests cover English, Arabic and mixed metadata, keyboard selection, invalid geometry, API failure, history, corrections, and shared image/overlay percentage coordinates at different zoom levels. These tests use mocked responses and DOM geometry styles, not a real PDF rendering measurement.

## Visual and integration acceptance (pending until performed)
With authorized PostgreSQL storage and a processed document that has real evidence, open its review page. Select a field and row on different pages, zoom from 50% to 250%, and check that the box encloses the correct text at desktop and narrow viewport widths. Repeat with English, Arabic and mixed documents. Verify keyboard selection, previous run selection, missing evidence and saved PO corrections. Compare the boxes against the original page image, including rotated pages. Record actual screenshots and outcomes; do not mark live validation based on fixtures alone.

No model, migration, or infrastructure changes are required by this frontend implementation. Real evidence quality, RLS, end-to-end persistence, and coordinate alignment against real rendered pages remain integration checks.
