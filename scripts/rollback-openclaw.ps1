param(
    [Parameter(Mandatory = $true)][string]$BackupEnvFile
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $BackupEnvFile)) {
    throw "backup file not found: $BackupEnvFile"
}

Copy-Item $BackupEnvFile .env -Force
docker compose --env-file .env up -d --no-deps openclaw-gateway
docker compose --env-file .env ps openclaw-gateway
Write-Output "rollback success with $BackupEnvFile"
