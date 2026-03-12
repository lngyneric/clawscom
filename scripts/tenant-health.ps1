param(
    [Parameter(Mandatory = $true)][string]$TenantCodeA,
    [Parameter(Mandatory = $true)][string]$TenantCodeB,
    [Parameter(Mandatory = $true)][string]$AdminKey,
    [Parameter(Mandatory = $false)][string]$BaseUrl = "http://127.0.0.1:18080"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

function Read-TenantValue([string]$tenantCode, [string]$keyName) {
    $envPath = Join-Path $root "workspaces/tenants/$tenantCode/tenant.env"
    if (-not (Test-Path $envPath)) { throw "tenant env missing: $envPath" }
    $line = (Get-Content $envPath | Where-Object { $_ -match "^$keyName=" } | Select-Object -First 1)
    if (-not $line) { throw "$keyName missing in $envPath" }
    return $line.Split("=",2)[1]
}

$botA = Read-TenantValue $TenantCodeA "TENANT_BOT_ID"
$botB = Read-TenantValue $TenantCodeB "TENANT_BOT_ID"
$uidA = Read-TenantValue $TenantCodeA "TENANT_WECOM_USER_ID"
$uidB = Read-TenantValue $TenantCodeB "TENANT_WECOM_USER_ID"

$overview = Invoke-RestMethod -Method Get -Uri "$BaseUrl/api/admin/overview" -Headers @{ "X-Admin-Key" = $AdminKey }

$boundA = $overview.modeBBindings | Where-Object { $_.wecomUserId -eq $uidA -and $_.botId -eq $botA }
$boundB = $overview.modeBBindings | Where-Object { $_.wecomUserId -eq $uidB -and $_.botId -eq $botB }
$cross = $overview.modeBBindings | Where-Object { ($_.wecomUserId -eq $uidA -and $_.botId -eq $botB) -or ($_.wecomUserId -eq $uidB -and $_.botId -eq $botA) }

$tenantComposeA = Join-Path $root "workspaces/tenants/$TenantCodeA/tenant.compose.yaml"
$tenantComposeB = Join-Path $root "workspaces/tenants/$TenantCodeB/tenant.compose.yaml"

function Parse-ComposeServices([string[]]$lines, [string]$tenantCode) {
    $items = @()
    foreach ($line in $lines) {
        if (-not $line) { continue }
        if ($line -like "tenant-$tenantCode-*") {
            $items += @{ service = $line; running = $true }
        }
    }
    return $items
}

Push-Location $root
try {
    $psALines = docker compose -f docker-compose.yml -f $tenantComposeA ps --services --status running
    $psBLines = docker compose -f docker-compose.yml -f $tenantComposeB ps --services --status running
} finally {
    Pop-Location
}

$psA = Parse-ComposeServices $psALines $TenantCodeA
$psB = Parse-ComposeServices $psBLines $TenantCodeB

$result = @{
    tenantA = @{
        tenantCode = $TenantCodeA
        wecomUserId = $uidA
        botId = $botA
        bound = [bool]$boundA
        containers = @($psA)
    }
    tenantB = @{
        tenantCode = $TenantCodeB
        wecomUserId = $uidB
        botId = $botB
        bound = [bool]$boundB
        containers = @($psB)
    }
    isolation = @{
        crossBindingFound = [bool]$cross
        modeBBindingCount = ($overview.modeBBindings | Measure-Object).Count
    }
}

$result | ConvertTo-Json -Depth 8
