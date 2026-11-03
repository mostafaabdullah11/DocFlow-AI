
param(
    [ValidateSet("up", "status")]
    [string]$Action = "status",

    [string]$DatabaseName = "docflow_migration_test",

    [string]$MigrationsDir = "database/migrations"
)

$ErrorActionPreference = "Stop"

if ($DatabaseName -ne "docflow_migration_test") {
    throw "Only the disposable test database is allowed."
}

if (-not (Test-Path $MigrationsDir)) {
    throw "Migration directory not found."
}

$files = @(Get-ChildItem $MigrationsDir -Filter "*.sql")

if ($files.Count -eq 0) {
    throw "No SQL migration files found."
}

$dbUser = (docker compose exec -T db printenv POSTGRES_USER).Trim()
$dbPassword = (docker compose exec -T db printenv POSTGRES_PASSWORD).Trim()

$userEncoded = [uri]::EscapeDataString($dbUser)
$passEncoded = [uri]::EscapeDataString($dbPassword)

$databaseUrl = "postgres://${userEncoded}:${passEncoded}@db:5432/${DatabaseName}?sslmode=disable"

$network = docker inspect docflow-ai-db-1 `
    --format '{{range $name, $config := .NetworkSettings.Networks}}{{$name}}{{end}}'

docker run --rm `
    --network $network `
    --env "DATABASE_URL=$databaseUrl" `
    -v "${PWD}/${MigrationsDir}:/db/migrations:ro" `
    ghcr.io/amacneil/dbmate:2.37.0 `
    --migrations-dir /db/migrations `
    --no-dump-schema `
    $Action

if ($LASTEXITCODE -ne 0) {
    throw "dbmate failed."
}
