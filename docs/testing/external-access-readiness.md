# External access readiness (QA-02-U, F-31, F-35, F-43)

The current, verified readiness of every outside system DocFlow AI can connect to,
and the exact steps needed to raise it. As of 2026-12-15, **no provider has been
contacted with real credentials.** Public material (paper, poster, slides, demo)
must use the wording in the last column.

| System | Access type | Current level | Evidence | Next step to raise | Owner | Wording allowed in public material |
|---|---|---|---|---|---|---|
| Gmail | Delegated OAuth, `gmail.readonly` | MOCK_VERIFIED | `provider-contract-report.md` §2 | Google Cloud test project, OAuth consent screen in *Testing* mode, one team-owned test mailbox; run the sync once and record the result | M3, M5 | "Gmail connector implemented and tested against a simulated mailbox" |
| Microsoft 365 / Outlook | Delegated OAuth, Graph `Mail.Read` | MOCK_VERIFIED | same | Microsoft Entra test tenant (developer program), app registration with `Mail.Read` only | M3, M5 | same, for Microsoft 365 |
| IMAP | TLS + app password, read-only | MOCK_VERIFIED | same | A team-owned mailbox with an app password; `EXAMINE` only | M3 | same, for IMAP |
| Egyptian eInvoicing (ETA) | Client credentials, search/read only | EXTERNAL_ACCESS_PENDING (mock verified) | `provider-contract-report.md` §3 | Preproduction registration of a taxpayer test identity; credentials in deployment secrets (`DOCFLOW_ETA_<COMPANY>_<CONNECTION>_CLIENT_ID`, `…_CLIENT_SECRET`, `…_TAX_ID`, `…_ENVIRONMENT`; see `docs/devops/secrets-inventory.md`) | M3, M5 | "Read-only connector designed for the ETA API; validated with a simulator; live access pending authorisation" |
| Banks / payment systems | — | Not implemented (out of scope) | — | — | — | Do not mention as a feature |

## Rules for raising a level

1. Only a person with an authorised account performs the first sandbox or live run.
   The run is never part of CI.
2. Credentials go into deployment secrets only, never into the repository, tickets or logs.
3. The run's date, account (a label, not an address), result and any error category go
   into this table and into `provider-contract-report.md`.
4. `external_connections.readiness` is set by the application after a successful run:
   `SANDBOX_VERIFIED` for preproduction, `LIVE_VERIFIED` for production. It is never
   edited by hand.
5. If the run cannot happen before the UGRF, the level stays as shown above.
