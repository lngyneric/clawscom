param(
    [Parameter(Mandatory = $true)][string]$TenantCode,
    [Parameter(Mandatory = $true)][string]$AdminKey,
    [Parameter(Mandatory = $false)][string]$BaseUrl = "http://127.0.0.1:18080"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$tenantYaml = Join-Path $root "workspaces/tenants/$TenantCode/tenant.yaml"
$tenantEnv = Join-Path $root "workspaces/tenants/$TenantCode/tenant.env"

if (-not (Test-Path $tenantYaml) -or -not (Test-Path $tenantEnv)) {
    throw "tenant files not found for $TenantCode"
}

$yaml = Get-Content -Path $tenantYaml -Raw
$wecomUserId = ([regex]::Match($yaml, "wecomUserId:\s*`"?(?<v>[^`"\r\n]+)`?")).Groups["v"].Value

$envLines = Get-Content -Path $tenantEnv
$botId = $envLines | Where-Object { $_ -match "^TENANT_BOT_ID=" } | ForEach-Object { $_.Split("=",2)[1] } | Select-Object -First 1
$botSecret = $envLines | Where-Object { $_ -match "^TENANT_BOT_SECRET=" } | ForEach-Object { $_.Split("=",2)[1] } | Select-Object -First 1

if (-not $wecomUserId -or -not $botId -or -not $botSecret) {
    throw "tenant values missing in tenant.yaml or tenant.env"
}

$startPayload = @{ localWecomUserId = $wecomUserId } | ConvertTo-Json
$start = Invoke-RestMethod -Method Post -Uri "$BaseUrl/api/admin/wecom-verify/start" -Headers @{ "X-Admin-Key" = $AdminKey } -ContentType "application/json" -Body $startPayload

$bindPayload = @{
    targetWecomUserId = $wecomUserId
    botId = $botId
    botSecret = $botSecret
    verifySessionId = $start.sessionId
} | ConvertTo-Json

$bind = Invoke-RestMethod -Method Post -Uri "$BaseUrl/api/admin/auto-bind" -Headers @{ "X-Admin-Key" = $AdminKey } -ContentType "application/json" -Body $bindPayload

@{
    tenantCode = $TenantCode
    verify = $start
    bind = $bind
} | ConvertTo-Json -Depth 8
