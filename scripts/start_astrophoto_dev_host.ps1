[CmdletBinding()]
param(
    [string]$HostRoot = (Join-Path $PSScriptRoot '..\..\..'),
    [string]$Python,
    [ValidateRange(1,65535)][int]$Port = 8188,
    [ValidateRange(1,65535)][int]$McpPort,
    [switch]$Cpu
)

$ErrorActionPreference = 'Stop'
$timer = [Diagnostics.Stopwatch]::StartNew()
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$dataRoot = Join-Path $project '.artifact\dev-home\.astrophoto'
$frontend = Join-Path $project 'src\frontend'
$url = "http://127.0.0.1:$Port"
$HostRoot = (Resolve-Path -LiteralPath $HostRoot).Path
if (!$Python) { $Python = Join-Path $HostRoot '.venv\Scripts\python.exe' }
$Python = (Resolve-Path -LiteralPath $Python).Path
$explicitMcpPort = $PSBoundParameters.ContainsKey('McpPort')
$mainEntry = '(?:^|\s)"?(?:' + [regex]::Escape((Join-Path $HostRoot 'main.py')) + '|main\.py)"?(?:\s|$)'
$outputs = "$project\js\main.js", "$project\js\assets\main.css"

function Resolve-DevMcpPort {
    Push-Location -LiteralPath (Join-Path $project 'src')
    try {
        $resolvedPort = & $Python -c "import sys; from pathlib import Path; from astrophoto.core.config.manager import resolve_startup_mcp_port; print(resolve_startup_mcp_port(Path(sys.argv[1])))" $dataRoot
        if ($LASTEXITCODE -ne 0) { throw 'Cannot resolve the MCP port' }
        return [int]$resolvedPort
    } finally {
        Pop-Location
    }
}

function Get-DevStatus {
    Invoke-RestMethod "$url/astrophoto/v1/status" -Headers @{'X-AstroPhoto-Local'='1'} -TimeoutSec 3 -MaximumRedirection 0
}

function Get-DevHostState($listeners, $previous, $status) {
    $http = @($listeners | Where-Object LocalPort -eq $Port)
    if (!$http.Count) {
        if ($previous) { throw "ComfyUI stopped on port $Port." }
        return
    }
    $httpOwner = $http[0].OwningProcess
    if ('127.0.0.1' -notin $http.LocalAddress -or ($http | Where-Object OwningProcess -ne $httpOwner)) {
        throw "Port conflict on HTTP $Port."
    }
    $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$httpOwner"
    # Windows venv launchers can delegate main.py to a child interpreter.
    if ($owner.ExecutablePath -ne $Python -and $owner.Name -eq 'python.exe' -and $owner.CommandLine -match $mainEntry) {
        $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$($owner.ParentProcessId)"
    }
    if ($owner.ExecutablePath -ne $Python -or $owner.CommandLine -notmatch $mainEntry -or
        ($hostProcess -and $owner.ProcessId -ne $hostProcess.Id)) {
        throw "Unexpected host on port $Port."
    }

    if (!$status) { $status = Get-DevStatus }
    if (!$status.runtime_id -or ($previous -and ($previous.ProcessId -ne $httpOwner -or $previous.RuntimeId -ne $status.runtime_id))) {
        throw "ComfyUI runtime changed on port $Port."
    }
    if ($status.storage.status -ne 'ready') {
        throw "Storage unavailable: $($status.storage.status) $($status.storage.reason_code)"
    }
    $identity = Get-Content -Raw -LiteralPath "$dataRoot\database\identity.json" | ConvertFrom-Json
    if (!$identity.instance_id -or $status.storage.instance_id -ne $identity.instance_id) {
        throw "Unexpected storage on $url."
    }
    $state = [pscustomobject]@{ ProcessId = $httpOwner; RuntimeId = $status.runtime_id; McpPort = 0 }
    if ($status.mcp.status -eq 'starting') { return $state }
    if ($status.mcp.status -ne 'running' -or $status.status -ne 'ready') {
        throw "Runtime $($status.status), MCP $($status.mcp.status): $($status.mcp.reason_code)"
    }

    $headers = @{'X-AstroPhoto-Local'='1'; 'X-AstroPhoto-Runtime-ID'=$status.runtime_id}
    $details = Invoke-RestMethod "$url/astrophoto/v1/mcp" -Headers $headers -TimeoutSec 3 -MaximumRedirection 0
    if ($details.status -ne 'running' -or $details.url -notmatch '^http://127\.0\.0\.1:(\d+)/mcp$') {
        throw 'Unexpected MCP listener address or status.'
    }
    $state.McpPort = [int]$Matches[1]
    if ($state.McpPort -eq $Port -or ($McpPort -and $McpPort -ne $state.McpPort)) {
        throw "Unexpected MCP port $($state.McpPort), requested $McpPort."
    }
    $mcp = @($listeners | Where-Object LocalPort -eq $state.McpPort)
    if (!$mcp.Count -and !$previous) {
        # The listener can finish binding between the socket snapshot and the HTTP response.
        $mcp = @(Get-NetTCPConnection -State Listen | Where-Object LocalPort -eq $state.McpPort)
    }
    if ('127.0.0.1' -notin $mcp.LocalAddress -or ($mcp | Where-Object OwningProcess -ne $httpOwner)) {
        throw "Port conflict on MCP $($state.McpPort)."
    }
    return $state
}

function Get-DevWatch {
    $vite = Join-Path $frontend 'node_modules\vite\bin\vite.js'
    $watchers = @(Get-CimInstance Win32_Process -Filter "Name='node.exe'" | Where-Object {
        $_.CommandLine -match '"?([a-z]:[\\/][^"]*?vite\.js)"?\s+build\s+--watch(?:\s+(.*))?$' -and
        [IO.Path]::GetFullPath($Matches[1]) -eq $vite
    })
    if ($watchers.Count -gt 1) { throw "Multiple Vite watchers: $($watchers.ProcessId)" }
    if ($watchers.Count -and $watchers[0].CommandLine -notmatch '--watch\s*$') {
        throw "Unexpected Vite watch arguments (PID $($watchers[0].ProcessId))."
    }
    return $watchers
}

function Test-DevBuild($watcher) {
    if (!$watcher.CreationDate) { return $false }
    $created = $watcher.CreationDate.ToUniversalTime()
    $files = @(Get-Item -LiteralPath $outputs -ErrorAction SilentlyContinue)
    return $files.Count -eq 2 -and !($files | Where-Object { !$_.Length -or $_.LastWriteTimeUtc -lt $created })
}

function Start-DevBackend {
    $arguments = @('main.py', '--listen', '127.0.0.1', '--port', $Port, '--disable-auto-launch')
    if ($Cpu) { $arguments += '--cpu' }
    $previousTrace = $env:ASTROPHOTO_RESOURCE_TRACE
    $previousHome = $env:ASTROPHOTO_DATA_HOME
    $previousPort = $env:ASTROPHOTO_MCP_PORT
    try {
        $env:ASTROPHOTO_RESOURCE_TRACE = '1'
        $env:ASTROPHOTO_DATA_HOME = $dataRoot
        if ($explicitMcpPort) { $env:ASTROPHOTO_MCP_PORT = "$McpPort" }
        Start-Process -FilePath $Python -WorkingDirectory $HostRoot -ArgumentList $arguments -WindowStyle Hidden -PassThru
    } finally {
        $env:ASTROPHOTO_RESOURCE_TRACE = $previousTrace
        $env:ASTROPHOTO_DATA_HOME = $previousHome
        $env:ASTROPHOTO_MCP_PORT = $previousPort
    }
}

# Hold ownership until both children are discoverable, including the pnpm-to-Vite handoff.
$lockName = 'Local\AstroPhoto.Dev.' + $project.Replace('\', '/').ToUpperInvariant()
$ownsStartup = $false
$startupLock = [Threading.Mutex]::new($true, $lockName, [ref]$ownsStartup)
try {
    if (!$ownsStartup) { throw 'Another AstroPhoto launcher is starting this worktree.' }
    $hostProcess = $watchProcess = $null
    $listeners = @(Get-NetTCPConnection -State Listen)
    $backend = Get-DevHostState $listeners $null
    if (!$backend) {
        if (!$explicitMcpPort) { $McpPort = Resolve-DevMcpPort }
        if ($Port -eq $McpPort) { throw 'Select distinct HTTP and MCP ports.' }
        if ($McpPort -in $listeners.LocalPort) { throw "Port conflict on MCP $McpPort." }
        # A preceding launcher may have timed out before main.py bound its socket.
        $starting = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {
            $_.ExecutablePath -eq $Python -and $_.CommandLine -match $mainEntry
        }
        if ($starting) { throw "ComfyUI already starting or on another port (PID $($starting.ProcessId))." }
    }

    $watch = Get-DevWatch
    if (!$watch) {
        $watchProcess = Start-Process -FilePath 'pnpm.cmd' -WorkingDirectory $frontend -ArgumentList 'watch' -WindowStyle Hidden -PassThru
    }
    if (!$backend) { $hostProcess = Start-DevBackend }

    $recheckHost = $backend.McpPort -and $watchProcess
    $waited = $false
    while ($true) {
        if ($watchProcess.HasExited) { throw "pnpm watch exited with code $($watchProcess.ExitCode)." }
        if ($hostProcess.HasExited) { throw "ComfyUI exited with code $($hostProcess.ExitCode)." }
        if (!$backend) {
            # Avoid enumerating all socket owners while main.py is still importing nodes.
            if (!$waited -or $Port -in [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port) {
                $backend = Get-DevHostState @(Get-NetTCPConnection -State Listen) $null
            }
        } elseif (!$backend.McpPort) {
            $progress = Get-DevStatus
            if ($progress.mcp.status -ne 'starting' -or $progress.runtime_id -ne $backend.RuntimeId) {
                $backend = Get-DevHostState @(Get-NetTCPConnection -State Listen) $backend $progress
            }
        }
        if ($backend.McpPort) {
            $verifyWatch = $waited -and $watch
            if (!$watch) { $watch = Get-DevWatch }
            if (Test-DevBuild $watch) {
                if ($verifyWatch) {
                    $currentWatch = Get-DevWatch
                    if ($currentWatch.ProcessId -ne $watch.ProcessId -or $currentWatch.CreationDate -ne $watch.CreationDate) {
                        throw 'Vite watcher changed during startup.'
                    }
                }
                if ($recheckHost) {
                    $backend = Get-DevHostState @(Get-NetTCPConnection -State Listen) $backend
                    if (!$backend.McpPort) { throw 'MCP stopped while waiting for Vite.' }
                }
                break
            }
            $recheckHost = $true
        }
        if ($timer.Elapsed.TotalSeconds -ge 90) {
            if (!$backend) { throw "Startup timed out waiting for HTTP on port $Port." }
            if (!$backend.McpPort) { throw "MCP is still starting on ComfyUI PID $($backend.ProcessId)." }
            $watch = Get-DevWatch
            throw "No current JS/CSS build from Vite PID $($watch.ProcessId). Check the first build."
        }
        $waited = $true
        Start-Sleep -Milliseconds 500
    }
    $backendAction = if ($hostProcess) { 'started' } else { 'reused' }
    $frontendAction = if ($watchProcess) { 'started' } else { 'reused' }
    Write-Output ("{0}/ | ComfyUI {1} PID {2} (MCP {3}) | Vite {4} PID {5} | {6:N2}s" -f
        $url, $backendAction, $backend.ProcessId, $backend.McpPort, $frontendAction, $watch.ProcessId, $timer.Elapsed.TotalSeconds)
} finally {
    if ($ownsStartup) { $startupLock.ReleaseMutex() }
    $startupLock.Dispose()
}
