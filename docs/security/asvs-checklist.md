# QA-02-E — ASVS 4.0.3 Level 1 relevant controls (draft)

Reference: [OWASP ASVS 4.0.3 official requirement data](https://github.com/OWASP/ASVS/blob/v4.0.3/4.0/docs_en/OWASP%20Application%20Security%20Verification%20Standard%204.0.3-en.json). This is a project-specific chapter/control-family subset, not an ASVS certification or exhaustive item-level assessment. M3/M5 must confirm individual L1 IDs and applicability before the release gate. Project-specific controls exceeding L1 (e.g. RLS and refresh rotation) are retained.

| ASVS family | DocFlow check | Evidence planned | Status |
|---|---|---|---|
| V2 Authentication | password validation/storage, lockout, MFA | qa02_auth_v2; security lockout/replay; secret storage inspection | NOT RUN v2 |
| V3 Session management | secure cookies, CSRF, rotation, timeout, logout | qa02_auth_v2; qa02_security_v2 | NOT RUN v2 |
| V4 Access control | server permission, least privilege, IDOR | matrix gate; role-denial, RLS and IDOR tests | NOT RUN v2 |
| V5 Validation/encoding | safe queries and output, spreadsheet export | QA-01 probes; copilot probes; E2E XSS and formula tests outstanding | PARTIAL design |
| V7 Errors/logging | no secrets or internals; audited denials | qa02_security_v2; qa02_audit_v2; log review | NOT RUN v2 |
| V8 Data protection | restricted tenant data, secrets not in logs/cache | RLS, audit, TLS/cache review | NOT RUN v2 |
| V9 Communications | trusted HTTPS and certificate | staging TLS and ZAP | NOT RUN |
| V12 Files/resources | size/type/page limits, filename handling | QA-01 upload suite; Arabic filename and burst evidence pending | NOT RUN v2 |
| V13 API | validate content type, request limits, authorization | security suite; authenticated ZAP API scan | NOT RUN v2 |
| V14 Configuration | headers, secrets, safe deployment and dependencies | ZAP, Trivy, gitleaks, pip/npm audit, M5 config review | NOT RUN |

## Manual review session (120 minutes; M3/M5/M6)
0–15 environment and authorization; 15–40 auth/MFA/session; 40–65 role and tenant isolation; 65–85 files/input/export; 85–105 TLS/headers/logs/backup; 105–120 triage and assign findings. Use disposable staging test tenants only. Record UTC date, commit, environment, tester, steps, expected/actual, redacted evidence, severity and owner. No live data or credentials in reports. Exit: zero open High/Critical, every applicable item linked to evidence; no fabricated pass.
