param(
    [Parameter(Mandatory = $true)][string]$AdminKey,
    [Parameter(Mandatory = $false)][string]$BaseUrl = "http://127.0.0.1:18080"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

& (Join-Path $PSScriptRoot "tenant-init.ps1") `
    -TenantCode "tenant-a" `
    -WecomUserId "tenant-a-uid" `
    -UserKey "tenant-a-key" `
    -UserServicePort 28080 `
    -GatewayPort 28789 `
    -SystemUser "tenant_a_user" `
    -ModelProvider "openai" `
    -ModelApiBase "https://api.openai.com/v1" `
    -ModelName "gpt-4o-mini" `
    -ModelApiKey "tenant-a-model-key" `
    -WecomCorpId "corp-a" `
    -WecomAgentId "agent-a" `
    -WecomSecret "secret-a" `
    -BotId "tenant-a-bot-001" `
    -BotSecret "tenant-a-bot-secret" `
    -AllowedOrigin "http://127.0.0.1:28080" | Out-Null

& (Join-Path $PSScriptRoot "tenant-init.ps1") `
    -TenantCode "tenant-b" `
    -WecomUserId "tenant-b-uid" `
    -UserKey "tenant-b-key" `
    -UserServicePort 38080 `
    -GatewayPort 38789 `
    -SystemUser "tenant_b_user" `
    -ModelProvider "openai" `
    -ModelApiBase "https://api.openai.com/v1" `
    -ModelName "gpt-4o-mini" `
    -ModelApiKey "tenant-b-model-key" `
    -WecomCorpId "corp-b" `
    -WecomAgentId "agent-b" `
    -WecomSecret "secret-b" `
    -BotId "tenant-b-bot-001" `
    -BotSecret "tenant-b-bot-secret" `
    -AllowedOrigin "http://127.0.0.1:38080" | Out-Null

& (Join-Path $PSScriptRoot "tenant-bind.ps1") -TenantCode "tenant-a" -AdminKey $AdminKey -BaseUrl $BaseUrl | Out-Null
& (Join-Path $PSScriptRoot "tenant-bind.ps1") -TenantCode "tenant-b" -AdminKey $AdminKey -BaseUrl $BaseUrl | Out-Null

& (Join-Path $PSScriptRoot "tenant-health.ps1") -TenantCodeA "tenant-a" -TenantCodeB "tenant-b" -AdminKey $AdminKey -BaseUrl $BaseUrl
