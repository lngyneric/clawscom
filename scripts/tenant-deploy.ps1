param(
    [Parameter(Mandatory = $true)][string]$TenantCode
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$baseCompose = Join-Path $root "docker-compose.yml"
$tenantCompose = Join-Path $root "workspaces/tenants/$TenantCode/tenant.compose.yaml"

if (-not (Test-Path $tenantCompose)) {
    throw "tenant compose not found: $tenantCompose"
}

Push-Location $root
try {
    docker compose -f $baseCompose up -d postgres
    docker compose -f $baseCompose -f $tenantCompose up -d
    docker compose -f $baseCompose -f $tenantCompose ps
} finally {
    Pop-Location
}
