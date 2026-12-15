# Non-destructive local UGRF pre-demo check, from repository root.
param([string]$HostName = 'docflow.example.com')
$ErrorActionPreference = 'Stop'
if (-not (Test-Path 'compose.prod.yaml') -or -not (Test-Path 'compose.local.yaml')) {
    throw 'Run from the DocFlow-AI repository root'
}
if (-not (Test-Path '.env.production.local')) { throw 'Local production environment is not configured' }
$env:DOCFLOW_DOMAIN = $HostName
$compose = @('--env-file','.env','--env-file','.env.production.local','-f','compose.prod.yaml','-f','compose.local.yaml')
docker compose @compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Compose validation failed' }
foreach ($name in @('db','backend','worker','frontend','caddy')) {
    $id = docker compose @compose ps -q $name
    if ($LASTEXITCODE -ne 0 -or -not $id) { throw "Missing service: $name" }
    $state = docker inspect $id --format '{{.State.Running}}'
    if ($state -ne 'true') { throw "Stopped service: $name" }
    Write-Host "RUNNING $name"
}
# Local Caddy uses an untrusted developer certificate; -k applies only to this local probe.
curl.exe -k --fail --silent --show-error --resolve "${HostName}:443:127.0.0.1" "https://${HostName}/api/ready"
if ($LASTEXITCODE -ne 0) { throw 'Local HTTPS readiness failed' }
Write-Host "`nLOCAL PRE-DEMO CHECK PASSED (not proof of offline functionality)"
