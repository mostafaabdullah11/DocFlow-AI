# One-command DB-02 local review. No Docker, no commit, no push.
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..\..')
if ((git branch --show-current).Trim() -ne 'feature/db-02-core-schema') {
    throw 'Wrong branch: expected feature/db-02-core-schema'
}
if (-not $env:DOCFLOW_TEST_DATABASE_URL) {
    $saved = 'C:\Users\amedm\Downloads\DocFlow_AI_DB01_Sprint1_Full_Delivery\docflow-ai-db-sprint1\.env'
    if (-not (Test-Path -LiteralPath $saved)) {
        throw 'Test DB connection is missing; configure DOCFLOW_TEST_DATABASE_URL first.'
    }
    $line = Get-Content -LiteralPath $saved |
        Where-Object { $_ -match '^\s*DOCFLOW_TEST_DATABASE_URL\s*=' } |
        Select-Object -Last 1
    if (-not $line) { throw 'DOCFLOW_TEST_DATABASE_URL missing from saved .env' }
    $env:DOCFLOW_TEST_DATABASE_URL = ($line -split '=', 2)[1].Trim().Trim('"', "'")
}
$uri = [Uri]$env:DOCFLOW_TEST_DATABASE_URL
if ($uri.Scheme -notin @('postgres','postgresql') -or
    $uri.Host -notin @('localhost','127.0.0.1') -or
    $uri.AbsolutePath -ne '/docflow_ai_test') {
    throw 'SAFETY STOP: Only local docflow_ai_test is allowed.'
}
Write-Host "`n=== ONE-RUN DB-02 ACCEPTANCE REVIEW ===" -ForegroundColor Cyan
python database/scripts/db02_acceptance_review.py
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Review found failures: inspect the report path above. Do NOT merge.' -ForegroundColor Yellow
    exit 1
}
Write-Host "`n=== GIT STATUS (nothing auto-committed) ===" -ForegroundColor Cyan
git status --short
Write-Host 'Review run completed. Check WARN items and PostgreSQL 16 CI before PR.' -ForegroundColor Green
