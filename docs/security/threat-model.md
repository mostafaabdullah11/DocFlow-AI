# DocFlow AI v2 — threat model (QA-02-E)

Draft for M3/M5 review. Design from master §§6, 14; no claim that controls are deployed. Scope: browser, Caddy, FastAPI, worker, PostgreSQL, OCR, backup and monitoring. Assets: invoice/PO files, extracted data, credentials, sessions, audit chain, backups and service availability. Attackers: unauthenticated outsider, malicious tenant user, compromised operator or dependency. Fictional data only in QA.

```mermaid
flowchart LR
 subgraph U[Untrusted client]
 B[Browser]
 end
 subgraph H[Host / edge boundary]
 C[Caddy HTTPS]
 subgraph A[Application network]
 F[FastAPI]
 W[Worker / offline OCR]
 end
 subgraph D[Database network]
 P[(PostgreSQL / RLS)]
 end
 M[Metrics / alerts]
 end
 subgraph R[Restricted recovery boundary]
 BK[Encrypted off-site backups]
 end
 B -->|HTTPS / cookies / JWT| C --> F
 F -->|tenant transaction| P
 W -->|claim + tenant transaction| P
 F -->|health / metrics| M
 W --> M
 P --> BK
```

Trust boundaries: Internet→edge (TLS and rate limits); edge→application (trusted proxy config); application→DB (non-owner application role, RLS); untrusted file→OCR worker (resource and format limits); operators/CI→host (SSH, secrets, least privilege); host→backup storage (encryption and separate credentials). Optional Gemini is disabled for QA/research; enabling it creates a separate external data boundary and requires explicit permission.

| Component | STRIDE threat | Required mitigation | Owner/task | Verification evidence |
|---|---|---|---|---|
| Login/session | S: password guessing, stolen session | Argon2, MFA, rate limit, lockout, refresh rotation, revocation | BE-02-B/C, OPS-02-F | qa02_auth_v2; qa02_security_v2 replay/lockout/expiry |
| API | E: role escalation | server-side permissions, deny audit | BE-02-A/D | RBAC matrix; role-denial and audit tests |
| API | I/E: IDOR | scoped queries and RLS | BE-02-A, DB-02-H | document/user/notification IDOR, unfiltered SQL |
| Browser | T/I: XSS, CSRF | output encoding, CSP, double-submit token | FE-02-B/C, BE-02-C, OPS-02-F | auth CSRF; browser XSS test pending |
| Input/API | T/I: SQL injection or spreadsheet formulas | parameters; allowlisted reports; safe CSV/XLSX cells | BE-02-M/N/O | legacy input tests; copilot probes; export tests pending |
| File/OCR | D/T: corrupt or oversized files | MIME/signature, size/page limits, bounded OCR | BE-02-H/K, OPS-02-F | QA-01 upload attacks; burst test; Arabic names pending |
| Worker | D/T: lost or double processed jobs | durable claims, retries, idempotence | DB-02-E/H, BE-02-K | qa02_processing_v2; restart drill |
| DB | I/E: cross-tenant data | FORCE RLS; least privilege; narrow definer functions | DB-02-H | RLS test; manual grant review |
| Audit | R/T: denial of actions, modified records | append-only chain, integrity check | DB-02-C, BE-02-D | qa02_audit_v2 concurrency and tamper tests |
| Edge/host | I/D: weak TLS, resource exhaustion | HTTPS, headers, rate/size limits, monitoring | OPS-02-A/D/F/I | ZAP and load reports; host review |
| Backup | I/T/D: leaked or unusable backups | encrypted off-site copy; recovery drill | OPS-02-E | RPO/RTO evidence pending |
| CI/deps | T/E: malicious package or leaked credentials | scans, review, protected branches, scoped secrets | OPS-02-F/H | scan artifacts, branch protection review |
| Copilot | I/T: cross-tenant queries or untrusted question | whitelist, parameterisation, scope, read-only | BE-02-N, AI-02-J | qa02_copilot_v2; cross-tenant canary pending |

Residual risks: single VM availability, privileged operator compromise, OCR resource abuse, synthetic-data limits. Hash chain is tamper-evident, not immutable against a fully privileged attacker able to rewrite every record and hash; backup/checkpoint trust matters. All statuses remain unverified until staging evidence. M3/M5 review and two-hour manual session required before sign-off.
