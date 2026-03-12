param(
    [Parameter(Mandatory = $false)][string[]]$Containers = @("openclaw-gateway", "tenant-t101-gateway")
)

$ErrorActionPreference = "Stop"

function Install-PluginOnContainer([string]$name) {
    $exists = docker ps -a --format "{{.Names}}" | Where-Object { $_ -eq $name }
    if (-not $exists) {
        return @{
            container = $name
            installed = $false
            reason = "container not found"
        }
    }
    $status = docker inspect $name --format "{{.State.Status}}"
    if ($status -ne "running") {
        return @{
            container = $name
            installed = $false
            reason = "container status: $status"
        }
    }
    $cmd = @'
set -e
cd /tmp
npm pack @wecom/wecom-openclaw-plugin >/dev/null
PKG=$(ls -1t wecom-wecom-openclaw-plugin-*.tgz | head -n1)
mkdir -p /root/.openclaw/extensions
rm -rf /root/.openclaw/extensions/.openclaw-install-stage-* /root/.openclaw/extensions/wecom-openclaw-plugin
mkdir -p /root/.openclaw/extensions/wecom-openclaw-plugin
tar -xzf "/tmp/$PKG" -C /root/.openclaw/extensions/wecom-openclaw-plugin --strip-components=1
cd /root/.openclaw/extensions/wecom-openclaw-plugin
pnpm install --prod
'@
    docker exec -u 0 $name sh -lc $cmd | Out-Null
    $line = docker exec $name sh -lc "pnpm openclaw plugins list | grep -i 'wecom-' || true"
    return @{
        container = $name
        installed = ($line -match "wecom-")
        pluginLine = $line
    }
}

$results = @()
foreach ($container in $Containers) {
    $results += Install-PluginOnContainer $container
}

$results | ConvertTo-Json -Depth 6
