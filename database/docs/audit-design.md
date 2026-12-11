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

## Concurrent insertion / v2 fix (migration 137)

The `audit_logs.id` identity is normally assigned **before** the `BEFORE INSERT`
trigger. A tenant-level advisory lock alone does not guarantee that identity
allocation order matches transaction commit/chain order: concurrent writers
can acquire the lock in a different order. Migration `137_audit_concurrent_chain.sql`
replaces the trigger to allocate the definitive ID *after* acquiring the lock.
It uses a narrow `SECURITY DEFINER` trigger owned by `docflow_owner` so the
application role needs no direct sequence access. Gaps in identity values are
expected. Existing audit records are not rewritten.

The acceptance runner inserts 80 audit records from two concurrent sessions
under `docflow_app` and checks `verify_audit_chain`. Existing broken chains
(if any) require investigation; do not silently rebuild or erase audit evidence.
