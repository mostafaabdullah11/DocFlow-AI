# DocFlow AI — Architecture and UML Diagrams

Diagram sources are Mermaid files in [`src/`](src/). The PNG files in this
folder are exported from those sources and must be regenerated after a change
(see "Regenerating" below). Every diagram describes the code as implemented on
the `dev` branch; items that are not implemented are labelled **BLOCKED** or
**NOT VERIFIED** inside the diagram.

| Diagram | Owner (task) | Source | Image |
|---|---|---|---|
| Login sequence | Backend (BE-01 §V) | [src/login-sequence.mmd](src/login-sequence.mmd) | [login-sequence.png](login-sequence.png) |
| Document upload and processing sequence | Backend (BE-01 §V) | [src/upload-processing-sequence.mmd](src/upload-processing-sequence.mmd) | [upload-processing-sequence.png](upload-processing-sequence.png) |
| Invoice–PO matching sequence | Backend (BE-01 §V) | [src/matching-sequence.mmd](src/matching-sequence.mmd) | [matching-sequence.png](matching-sequence.png) |
| Validation activity | Backend (BE-01 §V) | [src/validation-activity.mmd](src/validation-activity.mmd) | [validation-activity.png](validation-activity.png) |
| Document state | Backend (BE-01 §V) | [src/document-state.mmd](src/document-state.mmd) | [document-state.png](document-state.png) |
| Backend class | Backend (BE-01 §V) | [src/backend-class.mmd](src/backend-class.mmd) | [backend-class.png](backend-class.png) |
| Component architecture | Backend + DevOps | [src/component-architecture.mmd](src/component-architecture.mmd) | [component-architecture.png](component-architecture.png) |
| Docker / container architecture | DevOps (OPS-01 §Z) | [src/docker-architecture.mmd](src/docker-architecture.mmd) | [docker-architecture.png](docker-architecture.png) |
| Deployment | DevOps (OPS-01 §Z) | [src/deployment.mmd](src/deployment.mmd) | [deployment.png](deployment.png) |
| CI/CD pipeline | DevOps (OPS-01 §Z) | [src/ci-cd-pipeline.mmd](src/ci-cd-pipeline.mmd) | [ci-cd-pipeline.png](ci-cd-pipeline.png) |
| AI extraction pipeline v2 | AI (AI-02-B/C/D/E) | [src/ai-pipeline-v2.mmd](src/ai-pipeline-v2.mmd) | [ai-pipeline-v2.png](ai-pipeline-v2.png) |
| Copilot question sequence | AI (AI-02-J/R) + Backend | [src/copilot-sequence.mmd](src/copilot-sequence.mmd) | [copilot-sequence.png](copilot-sequence.png) |

The database ERD is maintained by the Database Engineer in
[`docs/database/erd.png`](../database/erd.png) and the AI pipeline diagrams in
[`docs/ai/diagrams/`](../ai/diagrams/).

## Regenerating the PNG files

GitHub renders `.mmd` sources directly when they are embedded in Markdown.
To export PNGs locally, use any Mermaid renderer, for example the Mermaid CLI:

```bash
npx -p @mermaid-js/mermaid-cli mmdc -i docs/diagrams/src/login-sequence.mmd -o docs/diagrams/login-sequence.png
```

The images in this folder were rendered with Mermaid 11 in headless Chromium.
`ai-pipeline-v2.png` and `copilot-sequence.png` were rendered with Mermaid 11.17.2 (local copy,
`securityLevel: strict`, default theme) in headless Microsoft Edge at device scale factor 2, with no
network access: the page inlines `mermaid.min.js`; Edge first dumps the DOM to measure the diagram,
then takes a screenshot at that size. Both were checked against the code (FILL_THRESHOLD 0.50,
DOCFLOW_OCR_WORKERS, isotonic calibration per family, `to_contract_v2`, ingestion source types,
copilot `action_request` refusal).
