param(
    [Parameter(Mandatory = $false)][string]$NgrokAuthtoken,
    [Parameter(Mandatory = $false)][int]$Port = 18080,
    [Parameter(Mandatory = $false)][int]$WaitSeconds = 25
)

$ErrorActionPreference = "Stop"

$token = $NgrokAuthtoken
if ([string]::IsNullOrWhiteSpace($token)) {
    $token = $env:NGROK_AUTHTOKEN
}
if ([string]::IsNullOrWhiteSpace($token)) {
    throw "NGROK_AUTHTOKEN is required"
}

if (-not (Test-Path ".env")) {
    throw ".env not found"
}

ngrok config add-authtoken $token | Out-Null

Get-CimInstance Win32_Process | Where-Object {
    $_.Name -match "^ngrok(\.exe)?$" -and $_.CommandLine -match "http\s+$Port(\s|$)"
} | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force
}

$proc = Start-Process -FilePath "ngrok" -ArgumentList @("http", "$Port", "--log", "stdout") -PassThru -WindowStyle Hidden

$publicUrl = ""
for ($i = 0; $i -lt ($WaitSeconds * 2); $i++) {
    Start-Sleep -Milliseconds 500
    if ($proc.HasExited) {
        throw "ngrok exited unexpectedly"
    }
    try {
        $resp = Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:4040/api/tunnels" -TimeoutSec 2
        $data = $resp.Content | ConvertFrom-Json
        $httpsTunnel = $data.tunnels | Where-Object { $_.public_url -like "https://*" } | Select-Object -First 1
        if ($httpsTunnel) {
            $publicUrl = $httpsTunnel.public_url.TrimEnd("/")
            break
        }
    } catch {
    }
}

if ([string]::IsNullOrWhiteSpace($publicUrl)) {
    throw "failed to obtain ngrok https tunnel url"
}

$redirectUri = "$publicUrl/auth/callback"
$envLines = Get-Content ".env"
$updatedAppBase = $false
$updatedRedirect = $false
$newLines = foreach ($line in $envLines) {
    if ($line -match "^APP_BASE_URL=") {
        $updatedAppBase = $true
        "APP_BASE_URL=$publicUrl"
    } elseif ($line -match "^WECOM_REDIRECT_URI=") {
        $updatedRedirect = $true
        "WECOM_REDIRECT_URI=$redirectUri"
    } else {
        $line
    }
}
if (-not $updatedAppBase) {
    $newLines += "APP_BASE_URL=$publicUrl"
}
if (-not $updatedRedirect) {
    $newLines += "WECOM_REDIRECT_URI=$redirectUri"
}
Set-Content -Path ".env" -Value $newLines -Encoding UTF8

Write-Output "NGROK_PUBLIC_URL=$publicUrl"
Write-Output "WECOM_REDIRECT_URI=$redirectUri"
