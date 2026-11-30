# ==========================================
# DOCFLOW AI - DATABASE MIGRATION SCRIPT
# PowerShell / Windows
# ==========================================

param(
    [ValidateSet("up", "status", "rollback")]
    [string]$Action = "status",

    [string]$ProjectName = "docflow-ai",

    [string]$DatabaseName = "",

    [switch]$AllowRollback
)

$ErrorActionPreference = "Stop"

$Root = (Resolve-Path "$PSScriptRoot/../..").Path

Push-Location $Root

try {

    # Check Docker availability

    docker info --format '{{.ServerVersion}}' | Out-Null

    if ($LASTEXITCODE -ne 0) {
        throw "Docker Engine is not running."
    }

    # Check migration files

    $MigrationsDir = Join-Path $Root "database/migrations"

    if (-not (Test-Path $MigrationsDir)) {
        throw "Migration directory not found."
    }

    $Files = @(Get-ChildItem $MigrationsDir -Filter "*.sql")

    if ($Files.Count -eq 0) {
        throw "No SQL migration files found."
    }

    # Find PostgreSQL container

    $ContainerId = docker compose -p $ProjectName ps -q db

    if ($LASTEXITCODE -ne 0 -or -not $ContainerId) {
        throw "PostgreSQL container is not running."
    }

    # Read database configuration

    $DbUser = (
        docker compose -p $ProjectName exec -T db printenv POSTGRES_USER
    ).Trim()

    $DbPassword = (
        docker compose -p $ProjectName exec -T db printenv POSTGRES_PASSWORD
    ).Trim()

    $DefaultDb = (
        docker compose -p $ProjectName exec -T db printenv POSTGRES_DB
    ).Trim()

    if (-not $DbUser -or -not $DbPassword -or -not $DefaultDb) {
        throw "PostgreSQL configuration is incomplete."
    }

    if (-not $DatabaseName) {
        $DatabaseName = $DefaultDb
    }

    # Database safety checks

    if ($DatabaseName -notmatch '^[a-zA-Z0-9_]+$') {
        throw "Invalid database name."
    }

    if ($DatabaseName -ne $DefaultDb -and
        $DatabaseName -notmatch '_test$') {
        throw "Additional databases must end with _test."
    }

    if ($Action -eq "rollback") {

        if (-not $AllowRollback) {
            throw "Rollback requires -AllowRollback."
        }

        if ($DatabaseName -notmatch '_test$' -or
            $DatabaseName -eq $DefaultDb) {
            throw "Rollback is restricted to separate test databases."
        }
    }

    # Discover database network

    $Network = (
        docker inspect $ContainerId `
            --format '{{range $name, $config := .NetworkSettings.Networks}}{{println $name}}{{end}}' |
        Where-Object { $_ -match '_database_network$' } |
        Select-Object -First 1
    )

    if (-not $Network) {
        throw "Database network not found."
    }

    # Encode database credentials

    $UserEncoded = [uri]::EscapeDataString($DbUser)
    $PasswordEncoded = [uri]::EscapeDataString($DbPassword)

    $DatabaseUrl = "postgres://${UserEncoded}:${PasswordEncoded}@db:5432/${DatabaseName}?sslmode=disable"

    # Display non-sensitive information

    Write-Host ""
    Write-Host "DocFlow AI - Database Migration"
    Write-Host "Project: $ProjectName"
    Write-Host "Database: $DatabaseName"
    Write-Host "Action: $Action"
    Write-Host "Migration files: $($Files.Count)"
    Write-Host ""

    # Map rollback to dbmate down

    $DbmateAction = $Action

    if ($Action -eq "rollback") {
        $DbmateAction = "down"
    }

    # Execute dbmate

    docker run --rm `
        --network $Network `
        --env "DATABASE_URL=$DatabaseUrl" `
        --mount "type=bind,source=$MigrationsDir,target=/db/migrations,readonly" `
        ghcr.io/amacneil/dbmate:2.37.0 `
        --wait `
        --migrations-dir /db/migrations `
        --no-dump-schema `
        $DbmateAction

    if ($LASTEXITCODE -ne 0) {
        throw "Database migration command failed."
    }

    Write-Host ""
    Write-Host "Migration command completed successfully." `
        -ForegroundColor Green

}
finally {
    Pop-Location
}