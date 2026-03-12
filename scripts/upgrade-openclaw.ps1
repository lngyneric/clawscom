param(
    [Parameter(Mandatory = $true)][string]$TargetRef
)

$ErrorActionPreference = "Stop"
$composeFile = "docker-compose.yml"
$envFile = ".env"

if (-not (Test-Path $envFile)) {
    throw ".env not found"
}

$timestamp = Get-Date -Format "yyyyMMddHHmmss"
$backupFile = ".env.backup.$timestamp"
Copy-Item $envFile $backupFile -Force

$envLines = Get-Content $envFile
$updated = $false
$newLines = foreach ($line in $envLines) {
    if ($line -match "^OPENCLAW_REF=") {
        $updated = $true
        "OPENCLAW_REF=$TargetRef"
    } else {
        $line
    }
}

if (-not $updated) {
    $newLines += "OPENCLAW_REF=$TargetRef"
}

Set-Content -Path $envFile -Value $newLines -Encoding UTF8

docker compose --env-file $envFile build openclaw-gateway
docker compose --env-file $envFile up -d --no-deps openclaw-gateway
docker compose --env-file $envFile ps openclaw-gateway

$healthy = $false
for ($i = 0; $i -lt 12; $i++) {
    try {
        $health = Invoke-WebRequest -Uri "http://127.0.0.1:18789/healthz" -UseBasicParsing -TimeoutSec 5
        if ($health.StatusCode -eq 200) {
            $healthy = $true
            break
        }
    } catch {
    }
    Start-Sleep -Seconds 5
}

if (-not $healthy) {
    Copy-Item $backupFile $envFile -Force
    docker compose --env-file $envFile up -d --no-deps openclaw-gateway
    throw "gateway health check failed after retry and rollback completed"
}

Write-Output "upgrade success, backup saved at $backupFile"
