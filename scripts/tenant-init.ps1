param(
    [Parameter(Mandatory = $true)][string]$TenantCode,
    [Parameter(Mandatory = $true)][string]$WecomUserId,
    [Parameter(Mandatory = $true)][string]$UserKey,
    [Parameter(Mandatory = $true)][int]$UserServicePort,
    [Parameter(Mandatory = $true)][int]$GatewayPort,
    [Parameter(Mandatory = $true)][string]$SystemUser,
    [Parameter(Mandatory = $true)][string]$ModelProvider,
    [Parameter(Mandatory = $true)][string]$ModelApiBase,
    [Parameter(Mandatory = $true)][string]$ModelName,
    [Parameter(Mandatory = $true)][string]$ModelApiKey,
    [Parameter(Mandatory = $true)][string]$WecomCorpId,
    [Parameter(Mandatory = $true)][string]$WecomAgentId,
    [Parameter(Mandatory = $true)][string]$WecomSecret,
    [Parameter(Mandatory = $true)][string]$BotId,
    [Parameter(Mandatory = $true)][string]$BotSecret,
    [Parameter(Mandatory = $false)][string]$AllowedOrigin = "http://127.0.0.1"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$tenantRoot = Join-Path $root "workspaces/tenants/$TenantCode"
$templateRoot = Join-Path $root "templates/tenant"
$composeTemplate = Join-Path $templateRoot "tenant.compose.template.yaml"
$yamlTemplate = Join-Path $templateRoot "tenant.template.yaml"
$envTemplate = Join-Path $templateRoot "tenant.env.template"

if (-not (Test-Path $composeTemplate) -or -not (Test-Path $yamlTemplate) -or -not (Test-Path $envTemplate)) {
    throw "tenant templates not found"
}

New-Item -ItemType Directory -Path $tenantRoot -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $tenantRoot "profile") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $tenantRoot "logs") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $tenantRoot "runtime") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $tenantRoot "openclaw") -Force | Out-Null

$map = @{
    "{TENANT_CODE}" = $TenantCode
    "{WECOM_USER_ID}" = $WecomUserId
    "{USER_KEY}" = $UserKey
    "{USER_SERVICE_PORT}" = "$UserServicePort"
    "{GATEWAY_PORT}" = "$GatewayPort"
    "{SYSTEM_USER}" = $SystemUser
    "{MODEL_PROVIDER}" = $ModelProvider
    "{MODEL_API_BASE}" = $ModelApiBase
    "{MODEL_NAME}" = $ModelName
    "{MODEL_API_KEY_ENV}" = "TENANT_MODEL_API_KEY"
    "{MODEL_API_KEY}" = $ModelApiKey
    "{WECOM_CORP_ID}" = $WecomCorpId
    "{WECOM_AGENT_ID}" = $WecomAgentId
    "{WECOM_SECRET}" = $WecomSecret
    "{BOT_ID}" = $BotId
    "{BOT_SECRET_ENV}" = "TENANT_BOT_SECRET"
    "{BOT_SECRET}" = $BotSecret
    "{ALLOWED_ORIGIN}" = $AllowedOrigin
}

function Render-Template([string]$path, [hashtable]$vars) {
    $content = Get-Content -Path $path -Raw
    foreach ($k in $vars.Keys) {
        $content = $content.Replace($k, $vars[$k])
    }
    return $content
}

$tenantYaml = Render-Template $yamlTemplate $map
$tenantEnv = Render-Template $envTemplate $map
$tenantCompose = Render-Template $composeTemplate $map

Set-Content -Path (Join-Path $tenantRoot "tenant.yaml") -Value $tenantYaml -Encoding UTF8
Set-Content -Path (Join-Path $tenantRoot "tenant.env") -Value $tenantEnv -Encoding UTF8
Set-Content -Path (Join-Path $tenantRoot "tenant.compose.yaml") -Value $tenantCompose -Encoding UTF8

$bindingObj = @{
    tenantCode = $TenantCode
    wecomUserId = $WecomUserId
    botId = $BotId
    bindMode = "mode-b-single-bot"
    createdAt = (Get-Date).ToString("o")
}
Set-Content -Path (Join-Path $tenantRoot "profile/binding.json") -Value ($bindingObj | ConvertTo-Json -Depth 5) -Encoding UTF8

$summary = @{
    tenantCode = $TenantCode
    tenantRoot = $tenantRoot
    userServicePort = $UserServicePort
    gatewayPort = $GatewayPort
    wecomUserId = $WecomUserId
    botId = $BotId
    files = @(
        (Join-Path $tenantRoot "tenant.yaml"),
        (Join-Path $tenantRoot "tenant.env"),
        (Join-Path $tenantRoot "tenant.compose.yaml"),
        (Join-Path $tenantRoot "profile/binding.json")
    )
}
$summary | ConvertTo-Json -Depth 6
