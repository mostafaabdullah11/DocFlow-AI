# DocFlow AI — offline-demo checklist (OPS-02-J/O)

**This checklist is a preparation aid, not evidence that the offline demo is complete.**

1. Use only fictional test data and non-production credentials. Never run `make demo-reset` against the real production database.
2. Before disconnecting the network, ensure local images (`docflow-backend:dev`, `docflow-frontend:dev`, postgres:16, caddy:2, dbmate:2.37.0) are already pulled/built and volumes persist.
3. With the local stack already running, run `powershell -File devops/scripts/predemo-check.ps1` from the project root.
4. Disconnect networking and **verify** sign-in, dashboard, synthetic document upload, OCR, review, and Worker processing. Capture timestamps and screenshots. If any path requires external identity/provider services, replace it with an explicitly labelled synthetic fixture—do not simulate a live provider response.
5. Reconnect only after test completion; capture screenshots and a signed pass/fail sheet. A second person must repeat the test.

Local TLS (`tls internal`) requires the local Caddy CA trust on the demo laptop. Do not assume `curl -k` proves a trusted certificate.
