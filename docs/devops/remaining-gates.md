# OPS-02 outstanding acceptance gates

Source of truth: `DocFlow_AI_UGRF_M5_DevOps_INTEGRATED_FINAL_TASKS` Section 13. Existing local results are not proof of final release acceptance.

| Task | Evidence already reported | Still required before full sign-off |
|---|---|---|
| A | Seven-service hardened stack, local HTTPS, worker and OCR checks | Reconfirm at integrated release, no new baseline edits planned |
| B | Cloud configuration committed | AMD64 staging and production VM, trusted certificates, external health |
| C | Local foundation CI passed | GHCR deploy workflow, approval, pre-migrate backup, production smoke, rollback drill |
| D | Local blackbox monitoring starter provided. **2026-12-15:** production overlay `devops/monitoring/compose.monitoring.production.yaml` (Prometheus, Alertmanager, Grafana, node/cAdvisor/postgres/blackbox exporters), 6 dashboards, 11 alert rules, DB queue/auth aggregates (migration 141), backup-freshness metric; YAML/JSON parsed and compose structure checked in Python (`docs/devops/monitoring.md`) | Host/container/DB/app metrics, dashboards, alert delivery and proof on real VM |
| E | age encryption verified and 47-migration/3-company restore drill passed | End-to-end encrypted restore using actual wrapper, roles, scheduled off-site backups, retention and RPO/RTO |
| F | Non-root, readonly, private DB network tests passed. **2026-12-15:** threat model + ASVS checklist (`docs/security/`), hardening guide (`docs/devops/security-hardening.md`), offline gitleaks scan of the source tree: 0 real secrets (3 test-fixture false positives) | VM hardening, supply-chain scans, auth rate limiting, threat model |
| G | 24/24 infrastructure plus 8/8 config/fixture tests passed | PR full-stack CI and OBS-01 decision evidenced |
| H | CI green; owner reports branch protections | CODEOWNERS, two approvals main, required checks/nightly review evidence |
| I | Bounded readiness benchmark provided. **2026-12-15:** k6 scripts (`tests/performance/`) and an in-process local baseline (`docs/testing/performance-report.md`) | Representative load tests, p95 targets, profiling, documented tuning |
| J | Pre-demo check + offline checklist provided | Fully offline twice-tested demonstration and demo seed/reset |
| K | This checklist and offline doc added | Pinned Mermaid rendering, architecture diagrams, full operational runbooks |
| L | Fixture scenarios present | Provider app registrations, real identity flows, scoped secrets and audit |
| M | Worker proven for document jobs | Connector-specific polling, backoff, queue isolation and metrics |
| N | Synthetic fixture structure checked | Mock adapters integrated into test CI, security and live-vs-fixture provenance |
| O | Offline checklist provided | Fully rehearsed no-network connector demo and provider operation guide |

**Never treat a green static test as proof that a provider API, public certificate, server alarm, or production rollback succeeded.**
