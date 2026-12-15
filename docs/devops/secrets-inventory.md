# OPS-02-B: Server-side secret inventory (NO VALUES)

Keep these separately in `/opt/docflow/staging/.env` and
`/opt/docflow/production/.env`, mode `0600`, owned by the deploy user.

| Name | Purpose | Owner |
|---|---|---|
| `POSTGRES_PASSWORD` | Database bootstrap/admin credential | DevOps + DB owner |
| `POSTGRES_BACKEND_PASSWORD` | Restricted backend DB credential | DevOps + DB owner |
| `POSTGRES_WORKER_PASSWORD` | Restricted worker DB credential | DevOps + DB owner |
| `JWT_SECRET` | Token-signing key | Backend + DevOps |
| `MFA_ENCRYPTION_KEY` | Fernet key for MFA secrets | Backend + DevOps |
| GHCR read token, if packages private | VM image pulls (read-only) | DevOps |
| SSH deploy private key | VM access (stored outside repo) | DevOps |
| DNS provider token, only if used | Domain DNS management | DevOps |
| `INTERNAL_METRICS_TOKEN` | Bearer token for backend `/metrics` (monitoring overlay, `docs/devops/monitoring.md`) | DevOps |
| `ALERT_WEBHOOK_URL` | Team chat webhook for Alertmanager | DevOps |
| `GRAFANA_ADMIN_PASSWORD` | Grafana administrator | DevOps |
| `POSTGRES_MONITOR_PASSWORD` | `docflow_monitor_login` (aggregate monitoring functions only) | DevOps + DB owner |
| `DOCFLOW_CONNECTOR_ENCRYPTION_KEY` | Fernet key sealing mailbox OAuth tokens (`docs/devops/connectors.md`) | Backend + DevOps |
| `DOCFLOW_GMAIL_CLIENT_SECRET`, `DOCFLOW_MICROSOFT365_CLIENT_SECRET` | OAuth client secrets, once the apps are registered | Backend + DevOps |
| ETA API client secret, once issued | Read-only ETA access | Backend + DevOps |

Public/config values (`DOCFLOW_DOMAIN`, `ACME_EMAIL`, `DOCFLOW_EDGE_ALIAS`,
image SHA references) are not secret, but should still be reviewed.

Each environment has distinct passwords and keys. Never commit populated `.env`
files, send secret contents in chat, or publish a ZIP including the `.env` files.
