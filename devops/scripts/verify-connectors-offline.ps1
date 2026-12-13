$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
Push-Location $root
try {
    $env:PYTHONPATH = Join-Path $root 'backend'
    python -m pytest backend/tests/test_ops02_connector_offline.py backend/tests/test_mail_oauth.py backend/tests/test_email_sync_completion.py -q --tb=short
    if ($LASTEXITCODE -ne 0) { throw 'Connector offline checks failed' }
    Write-Host 'OPS-02 OFFLINE CONNECTOR CONTRACTS PASSED'
} finally { Pop-Location }
