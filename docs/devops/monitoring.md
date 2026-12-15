# Monitoring and alerting (OPS-02-D, F-24)

| | |
|---|---|
| Status | Configuration complete and validated locally (YAML/JSON parse, compose structure, database function tests). **Not yet started on a server**: the proof run on the production VM (dashboards with live data, one alert delivered to the team channel) is pending host access. |
| Files | `devops/monitoring/compose.monitoring.production.yaml` and the files next to it; `devops/monitoring/grafana/`; `database/migrations/141_monitoring_queue_stats.sql` |
| Local starter | `devops/monitoring/compose.monitoring.yaml` (blackbox probe of a developer backend) is unchanged |

## 1. Components

| Service | Image | Collects |
|---|---|---|
| Prometheus | `prom/prometheus:v3.1.0` | Scrapes everything below every 30 s, 15-day retention, evaluates `alerts.production.yml` |
| Alertmanager | `prom/alertmanager:v0.28.0` | Sends alerts to a Slack-compatible webhook (Slack, or Discord `…/slack`) |
| Grafana | `grafana/grafana-oss:11.4.0` | Datasource and six dashboards provisioned read-only from git |
| node-exporter | `prom/node-exporter:v1.8.2` | Host CPU, memory, disk, network; textfile collector for the backup metric |
| cAdvisor | `gcr.io/cadvisor/cadvisor:v0.49.1` | Per-container CPU, memory, restarts |
| postgres-exporter | `postgres-exporter:v0.16.0` | Connections, size, cache hit; DocFlow queue and authentication aggregates |
| blackbox-exporter | `blackbox-exporter:v0.25.0` | HTTPS probes of production and staging, certificate expiry |
| Backend `/metrics` | DocFlow | `docflow_operations_total`, `docflow_operation_seconds_total`, `docflow_operation_seconds_max` by `operation` (`http.2xx`…`http.5xx`) |

Network design: everything sits on the private `monitoring_network` (`internal: true`).
The backend joins it so Prometheus can scrape `/metrics`. Prometheus, Alertmanager,
Grafana and the blackbox exporter also join `monitoring_egress`, which provides
outbound webhook delivery and HTTPS probes. Docker also needs a non-internal network
to publish their loopback ports. No monitoring port is public: all of them bind to `127.0.0.1`.

## 2. One-time setup on the server

1. **Database login for the exporter** (once, as the database owner):

   ```sql
   CREATE ROLE docflow_monitor_login LOGIN PASSWORD '<from the secret store>'
     IN ROLE docflow_monitor, pg_monitor;
   ```

   `docflow_monitor` (migration 141) may only execute `monitoring_queue_stats()` and
   `monitoring_auth_stats()`. These return counts only, with no company, document,
   e-mail address or IP address. The tables themselves stay closed by FORCE ROW LEVEL
   SECURITY. This is proven by `database/tests/test_monitoring_queue_stats.py`.
2. **Secrets** in the server `.env` (mode 0600) or secret store — never in git:
   `INTERNAL_METRICS_TOKEN` (≥ 32 random characters), `ALERT_WEBHOOK_URL`,
   `GRAFANA_ADMIN_PASSWORD`, `POSTGRES_MONITOR_USER=docflow_monitor_login`,
   `POSTGRES_MONITOR_PASSWORD`, `BACKUP_METRICS_DIR` (e.g. `/var/lib/docflow/metrics`, mode 0755).
3. **Probe targets**: copy `devops/monitoring/probe-targets.example.yml` to
   `devops/monitoring/probe-targets.yml` and put in the real hostnames. The file is
   host-specific and is not committed. If it is missing, Docker creates a directory
   in its place and Prometheus will not start.
4. **Backup metric**: run the scheduled backup with `BACKUP_METRICS_DIR` set.
   `devops/scripts/run-encrypted-backup-scheduled.sh` then writes
   `docflow_backup_last_success_timestamp_seconds`, but only after the checksum of
   the new encrypted archive has been verified.
5. Start:

   ```bash
   docker compose -f compose.prod.yaml -f devops/monitoring/compose.monitoring.production.yaml \
     --profile monitoring up -d
   ```

   The overlay also sets `INTERNAL_METRICS_TOKEN` on the backend. Without the token,
   `/metrics` answers 404, which is the current production behaviour.

## 3. Access to Grafana

Default: SSH tunnel, `ssh -L 3000:127.0.0.1:3000 <host>`, then <http://127.0.0.1:3000>.
Grafana's own login is required; sign-up and anonymous access are disabled.

Optional, behind Caddy with an extra authentication layer (add to `Caddyfile.production`
after a reviewed change; generate the hash with `caddy hash-password`):

```caddy
grafana.{$DOCFLOW_DOMAIN} {
    basic_auth {
        {$GRAFANA_EDGE_USER} {$GRAFANA_EDGE_HASH}
    }
    reverse_proxy host.docker.internal:3000
}
```

## 4. Dashboards (`devops/monitoring/grafana/dashboards/`)

| Dashboard | Panels |
|---|---|
| Server | CPU %, memory %, disk % per mount, network in/out |
| Containers | CPU and memory per `docflow-prod-*` container, restarts in 15 min |
| Application | Request rate by outcome, 5xx ratio, mean and max latency, failed sign-ins (5 min) and locked accounts |
| Processing | Jobs by status, oldest queued job age, failed/dead jobs, worker CPU |
| Database | Connections, database size, cache hit ratio, exporter up |
| Availability | Probe success and duration per URL, certificate days left, hours since last verified backup |

## 5. Alert rules (`alerts.production.yml`)

| Required condition | Rule | Expression (summary) |
|---|---|---|
| Site down > 2 min | `SiteDown` | `probe_success == 0` for 2m |
| 5xx rate > 5 % for 5 min | `High5xxRate` | 5xx / all HTTP > 0.05 for 5m |
| p95 > 1 s for 10 min | `SlowApi` | mean latency > 1 s for 10m — **proxy**, see §6 |
| CPU > 85 % for 10 min | `HighCpu` | node CPU busy > 85 for 10m |
| Memory > 90 % | `HighMemory` | MemAvailable/MemTotal > 90 % for 5m |
| Disk > 80 % | `DiskFilling` | per filesystem > 80 % for 10m |
| Queue oldest job > 10 min | `ProcessingQueueStuck` | `docflow_queue_oldest_age_seconds{status="QUEUED"} > 600` |
| Backup older than 26 h | `BackupTooOld` (+ `BackupMetricMissing`) | `time() - docflow_backup_last_success_timestamp_seconds > 26h` |
| Certificate expiry < 14 days | `CertificateExpiresSoon` | `probe_ssl_earliest_cert_expiry - time() < 14d` |
| Container restart loop | `ContainerRestartLoop` | > 3 restarts in 15m |

## 6. Known limitations

* **Latency percentiles.** The backend exports counters and a maximum, not a
  histogram, so route-level p95 cannot be computed. `SlowApi` uses mean latency as a
  proxy. Follow-up for BE-02-O: add a latency histogram, then replace the rule with
  `histogram_quantile(0.95, …) > 1`. Load-test p95 values come from k6
  (`docs/testing/performance-report.md`).
* **Worker metrics.** The worker runs in its own process and does not serve
  `/metrics`. Queue health comes from the database aggregates instead, and per-job
  duration and OCR time come from the worker's structured logs.
* **Slow queries.** These need `pg_stat_statements` (`shared_preload_libraries`) on
  the database container. That is a reviewed change to `compose.prod.yaml` and has
  not been made.
* **Not executed on a host.** Docker was not available on the development machine,
  so `docker compose config` and a live run are still to be done on the VM. Record
  the proof (screenshots of each dashboard and one delivered test alert, e.g. by
  stopping the frontend for 3 minutes) in `docs/devops/remaining-gates.md`.
