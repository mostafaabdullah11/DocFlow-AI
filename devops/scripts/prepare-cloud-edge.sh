#!/usr/bin/env bash
# One-time setup on the Ubuntu VM. Run as the trusted deploy user with Docker access.
# Docker group membership grants effectively root-level control of the host.
set -euo pipefail
command -v docker >/dev/null || { echo 'Docker is required' >&2; exit 1; }
docker compose version >/dev/null

docker network inspect docflow-edge >/dev/null 2>&1 || docker network create docflow-edge
for volume in docflow-edge_caddy_data docflow-edge_caddy_config; do
  docker volume inspect "$volume" >/dev/null 2>&1 || docker volume create "$volume" >/dev/null
done
# Newly created edge volumes only; does not touch DB volumes.
docker run --rm --network none --user 0:0 \
  -v docflow-edge_caddy_data:/caddy-data \
  -v docflow-edge_caddy_config:/caddy-config \
  --entrypoint sh caddy:2 \
  -c 'chown -R 1000:1000 /caddy-data /caddy-config'
echo 'Shared edge network and Caddy storage ready.'
