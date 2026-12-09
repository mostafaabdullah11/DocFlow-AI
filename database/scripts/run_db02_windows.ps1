# SAFE one-command validation for the replacement database folder.
# Run from the repository root. Requires existing local PG16/18 and dbmate.
# Does not use Docker or change dev/production data. No commit or push.
$ErrorActionPreference = 'Stop'
if ((git branch --show-current).Trim() -ne 'feature/db-02-core-schema') {
    throw 'Wrong branch. Switch to feature/db-02-core-schema first.'
}
if (-not $env:DOCFLOW_TEST_DATABASE_URL) {
    # Use YOUR private .env from the earlier DB-01 delivery; avoid displaying it.
    $oldEnv = 'C:\Users\amedm\Downloads\DocFlow_AI_DB01_Sprint1_Full_Delivery\docflow-ai-db-sprint1\.env'
    if (-not (Test-Path -LiteralPath $oldEnv)) {
        throw 'DOCFLOW_TEST_DATABASE_URL missing. Configure the local test connection.'
    }
    $line = Get-Content -LiteralPath $oldEnv |
        Where-Object { $_ -match '^\s*DOCFLOW_TEST_DATABASE_URL\s*=' } |
        Select-Object -Last 1
    if (-not $line) { throw 'Old .env does not contain DOCFLOW_TEST_DATABASE_URL.' }
    $env:DOCFLOW_TEST_DATABASE_URL = ($line -split '=',2)[1].Trim().Trim('"',"'")
}
$uri = [Uri]$env:DOCFLOW_TEST_DATABASE_URL
if ($uri.Scheme -notin @('postgres','postgresql') -or
    $uri.Host -notin @('127.0.0.1','localhost') -or
    $uri.AbsolutePath -ne '/docflow_ai_test') {
    throw 'SAFETY STOP: Only local docflow_ai_test allowed.'
}
Write-Host "`n=== STATIC CHECKS ===" -ForegroundColor Cyan
python database/scripts/static_bundle_checks.py
if ($LASTEXITCODE -ne 0) { throw 'Static checks failed.' }
Write-Host "`n=== FULL ISOLATED PG REBUILD + TESTS ===" -ForegroundColor Cyan
python database/scripts/verify_db02_bundle.py
if ($LASTEXITCODE -ne 0) { throw 'Database integration failed. Do NOT commit or merge.' }
Write-Host "`n=== GIT STATUS ===" -ForegroundColor Cyan
git status --short
Write-Host "`nDB-02 BUNDLE VERIFIED LOCALLY. Review Git diffs before committing." -ForegroundColor Green
