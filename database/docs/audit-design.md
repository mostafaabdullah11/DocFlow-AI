# Tamper-evident audit store

Migration `105_audit_logs.sql` adds `audit_logs` with BIGINT identity,
per-company advisory-lock-serialized hash chain, `prev_hash`, `row_hash` SHA256
(via pgcrypto), and audit verifier `verify_audit_chain(company_id)`.

Each new event gets the prior event hash for the same tenant (or the 32-byte
zero genesis hash) and SHA256(prev_hash || canonical text of immutable fields).
The canonical text is a JSONB array of explicit values, epoch timestamps and
JSONB-normalized details: no password or raw tokens should be placed in details.
UPDATE/DELETE always raise; `docflow_app` is granted INSERT/SELECT only, with
company RLS. Platform-level events have company_id NULL; application RLS
intentionally does not reveal them to ordinary tenant logins.

The verifier yields `(valid, first_broken_id, checked)` and can detect modifications
made by a superuser who temporarily disables audit triggers. It is not a
cryptographic guarantee against a fully compromised database administrator
who can rewrite the *entire* chain: M5 should periodically anchor hashes in an
independent immutable store. Minimum retention **one year**; no automatic purge
is performed. Configure legal retention with M5 and secure backups.

**Handoff note:** live database regression on PostgreSQL 16, 1000-row hash-chain,
concurrent appends, owner-tamper simulations and external anchoring are required
before accepting F-14.
