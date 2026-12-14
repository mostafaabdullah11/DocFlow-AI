# OPS-02-B Hosting decision (pending provider/credit verification)

**Architecture:** one Ubuntu 24.04 LTS Linux VM with a single shared Caddy gateway,
separate Docker Compose projects (`docflow-staging`, `docflow-production`), distinct
PostgreSQL volumes, distinct credentials and distinct public HTTPS hostnames.

**Recommended size:** 4 vCPU / 8 GB RAM / 40+ GB disk for one active environment;
if both OCR workloads run concurrently, provision additional RAM/CPU (16 GB RAM is
more realistic). Staging may be stopped outside testing periods. Project spec
minimum is 2 vCPU / 4 GB but is likely tight for this image/worker workload.

**Provider and cost:** NOT SELECTED. Choose university VM, verified student-credit
provider, or available free-tier VM; check actual current eligibility, billing,
quotas and public IPv4/DNS support before creating the instance. Do not claim
zero cost until the account/credits and expected resource charges are confirmed.

**Fallback:** university/team machine with a secure managed tunnel; document
reliability and HTTPS differences if selected.

**DNS:** production `docflow.<your-domain>` and staging
`staging.docflow.<your-domain>` both must point to the VM. Monitoring hostname
is deferred to Task D. Keep ports 80/443 reachable for Caddy certificate setup.

**Security:** deploy user with restricted access, SSH keys, firewall, patches;
server-only `0600` credentials. More comprehensive host hardening is Task F.
