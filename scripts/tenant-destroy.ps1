param(
    [Parameter(Mandatory = $true)][string]$TenantCode,
    [Parameter(Mandatory = $false)][switch]$PurgeFiles
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$tenantRoot = Join-Path $root "workspaces/tenants/$TenantCode"
$tenantCompose = Join-Path $tenantRoot "tenant.compose.yaml"

if (Test-Path $tenantCompose) {
    Push-Location $root
    try {
        docker compose -f docker-compose.yml -f $tenantCompose down
    } finally {
        Pop-Location
    }
}

if ($PurgeFiles) {
    if (Test-Path $tenantRoot) {
        Remove-Item -Path $tenantRoot -Recurse -Force
    }
}

@{
    tenantCode = $TenantCode
    composeStopped = (Test-Path $tenantCompose)
    filesPurged = [bool]$PurgeFiles
} | ConvertTo-Json -Depth 4
