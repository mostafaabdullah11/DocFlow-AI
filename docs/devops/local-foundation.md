# OPS-02 Local DevOps Foundation — Review & acceptance

## Scope and non-goals

This add-on does not modify the existing production Compose, app code, DB, or current tests. It **adds** contract checks and GitHub CI, synthetic provider fixtures and an optional encrypted `age` backup helper. This is not a cloud deployment and does not mark all tasks completed.

## Run checks locally

```bash
python -m pip install 'PyYAML==6.0.3'
python -m unittest discover -s devops/tests -p test_local_security.py -v
bash -n devops/scripts/backup-encrypted.sh
```

On Windows PowerShell, Python tests run locally. For shell syntax use WSL or Git Bash. Existing Docker integration tests require a running disposable Compose project; CI provides one. Before running expensive builds in GitHub Actions, review the memory and runtime limits.

## F — Security hardening

The static tests verify ports, isolation, non-root and read-only services; **host** checks (SSH key login, root login disabled, firewall restricted, fail2ban, unattended upgrades) still require a provisioned VM. Caddy headers and login edge rate limits require live acceptance tests and coordination with Backend. Supply chain scanning (Trivy, pip-audit, npm audit and gitleaks) remains to implement or enable under an agreed severity and false-positive policy. `Dependabot` update proposals are created after GitHub enables them. Static configuration checks are not a penetration test.

## G — Infrastructure testing and OBS-01

New workflow runs the pre-existing full `devops/tests/test_infrastructure.py` suite in a **disposable** Compose namespace. Existing `compose.yaml` binds PostgreSQL to `127.0.0.1` despite an internal database network: this host loopback mapping does not make it internet-facing, but its behavior differs from production. For CI, the database is isolated by its Compose project and loopback port. We have **not** removed the existing mapping because that could disrupt local developer tools. Production has no DB host port. Decide whether dev loopback access should remain as a documented exception with M1.

## H — GitHub governance

Configuration alone cannot enforce branch rules. A repository administrator must configure `dev` and `main` protected branches or rulesets: required PRs, one reviewer for dev, two for main, no force push, required checks (database, backend, frontend, AI, Local Foundation CI, other approved jobs). Existing workflows may not have passed yet. **Do not** mark H completed until branch protections, assigned CODEOWNERS usernames, and successful GitHub Actions logs are evidenced.

## N — Mock fixture status

`devops/fixtures/providers/*.json` contains synthetic, no-credential scenario data for Gmail, Graph, IMAP, ETA with pagination, 429, revoked authorization, timeout, invalid cursor, malformed input, and status changes. The offline contract tests only validate fixture structure; they **do not** yet exercise actual connector adapters or replay outcomes. Link these fixtures to connector code after M3/M4 provider interfaces are integrated. Mock provider success should be labeled `MOCK_VERIFIED`, never `LIVE_VERIFIED`.

## C — Local CI/CD portion

The new workflow runs on `dev`/`main` pull requests and may be triggered manually. Production deployment, GHCR publishing with exact SHA, GitHub Environment approvals, backup-before-migrate and tested rollback are not complete. Do not deploy feature code as production.

## E — Backups

`backup-encrypted.sh` creates a locally encrypted custom-format PostgreSQL dump using a supplied age *public* recipient. It does not upload backups to an off-site store, enforce retention, schedule backups, or restore them. Those steps require configuration and verified recovery drills. Never store the age private key in the repository or alongside the backups. Existing `backup.sh` and `restore.sh` remain intact.

Example on Linux after installing age and PostgreSQL client utilities:

```bash
AGE_RECIPIENT='age1...public-key...' BACKUP_DATABASE_URL='postgres://backup-user:...@host:5432/docflow' bash devops/scripts/backup-encrypted.sh
```

Use environment/secrets manager rather than entering passwords in shell history. Do not execute until you have decided which test/production database to back up.

## Sign-off gates

- [ ] Contract tests pass on user's exact current branch after copying the files.
- [ ] Full Compose integration runs green on GitHub Actions.
- [ ] Host security controls verified on an actual VM (Task F).
- [ ] Rulesets and CODEOWNERS reviewed by project maintainer (Task H).
- [ ] Provider mocks used in adapter-level tests (Task N).
- [ ] Backup is encrypted, sent off-site, and restored into an isolated database (Task E).
- [ ] CI/CD deploy and rollback drill run on staging (Task C).
