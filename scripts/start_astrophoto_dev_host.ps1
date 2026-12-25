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
if (!$PSBoundParameters.ContainsKey('McpPort')) {
    Push-Location -LiteralPath (Join-Path $project 'src')
    try {
        # Keep Python string literals intact on both Windows PowerShell and pwsh.
        $resolvedPort = & $Python -c "import os, sys; from pathlib import Path; from astrophoto.core.config import load_runtime_settings, load_mcp_settings; print(load_mcp_settings(None if os.getenv('ASTROPHOTO_MCP_PORT') else load_runtime_settings(Path(sys.argv[1])).runtime_preference_document.runtime_mcp_preferences.mcp_listener_port).mcp_listener_port)" $dataRoot
        if ($LASTEXITCODE -ne 0) { throw 'Cannot resolve the MCP port' }
        $McpPort = [int]$resolvedPort
    } finally {
        Pop-Location
    }
}
if ($Port -eq $McpPort) { throw 'Select distinct HTTP and MCP ports.' }

function Get-DevListeners {
    Get-NetTCPConnection -State Listen | Where-Object LocalPort -In $Port,$McpPort
}

function Confirm-DevHost($listeners) {
    if ($listeners.Count -ne 2 -or $listeners[0].OwningProcess -ne $listeners[1].OwningProcess) {
        throw "Port conflict or incomplete startup on $Port/$McpPort (PID $($listeners.OwningProcess))."
    }
    $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$($listeners[0].OwningProcess)"
    # Windows venv launchers can delegate main.py to a child interpreter.
    if ($owner.ExecutablePath -ne $Python) {
        $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$($owner.ParentProcessId)"
    }
    if ($owner.ExecutablePath -ne $Python -or $owner.CommandLine -notmatch '\bmain\.py\b') {
        throw "Unexpected host on port $Port."
    }
    $identity = Get-Content -Raw -LiteralPath "$dataRoot\database\identity.json" | ConvertFrom-Json
    $status = Invoke-RestMethod "$url/astrophoto/v1/status" -Headers @{'X-AstroPhoto-Local'='1'} -TimeoutSec 3 -MaximumRedirection 0
    if (!$identity.instance_id -or $status.storage.instance_id -ne $identity.instance_id -or
        $status.status -ne 'ready' -or $status.mcp.status -ne 'running') {
        throw "Unexpected storage or unavailable AstroPhoto runtime on $url."
    }
}

function Get-DevWatch {
    $vite = Join-Path $frontend 'node_modules\vite\bin\vite.js'
    Get-CimInstance Win32_Process -Filter "Name='node.exe'" | Where-Object {
        $_.CommandLine -match '(?i)"?([a-z]:[\\/][^"]*?vite\.js)"?\s+build\s+--watch(\s|$)' -and
        [IO.Path]::GetFullPath($Matches[1]) -eq $vite
    }
}

$listeners = @(Get-DevListeners)
if ($listeners.Count) { Confirm-DevHost $listeners }
$watch = @(Get-DevWatch)
if ($watch.Count -gt 1) { throw "Multiple Vite watchers: $($watch.ProcessId)" }
$hostProcess = $watchProcess = $null
$buildStart = [DateTime]::MinValue
if (!$watch.Count) {
    $buildStart = [DateTime]::UtcNow
    $watchProcess = Start-Process -FilePath 'pnpm.cmd' -WorkingDirectory $frontend -ArgumentList 'watch' -WindowStyle Hidden -PassThru
}
if (!$listeners.Count) {
    $arguments = @('main.py', '--listen', '127.0.0.1', '--port', $Port, '--disable-auto-launch')
    if ($Cpu) { $arguments += '--cpu' }
    $previousHome = $env:ASTROPHOTO_DATA_HOME
    $previousPort = $env:ASTROPHOTO_MCP_PORT
    try {
        $env:ASTROPHOTO_DATA_HOME = $dataRoot
        if ($PSBoundParameters.ContainsKey('McpPort')) { $env:ASTROPHOTO_MCP_PORT = "$McpPort" }
        $hostProcess = Start-Process -FilePath $Python -WorkingDirectory $HostRoot -ArgumentList $arguments -WindowStyle Hidden -PassThru
    } finally {
        $env:ASTROPHOTO_DATA_HOME = $previousHome
        $env:ASTROPHOTO_MCP_PORT = $previousPort
    }
}

$outputs = "$project\js\main.js", "$project\js\assets\main.css"
while ($true) {
    if ($watchProcess.HasExited) { throw "pnpm watch exited with code $($watchProcess.ExitCode)." }
    if ($hostProcess.HasExited) { throw "ComfyUI exited with code $($hostProcess.ExitCode)." }
    if (!$listeners.Count) {
        $ports = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port
        if ($Port -in $ports -and $McpPort -in $ports) {
            $listeners = @(Get-DevListeners)
            Confirm-DevHost $listeners
        }
    }
    $files = @(Get-Item -LiteralPath $outputs -ErrorAction SilentlyContinue)
    $built = $files.Count -eq 2 -and !($files | Where-Object { !$_.Length -or $_.LastWriteTimeUtc -lt $buildStart })
    if ($built -and $listeners.Count) {
        if ($watchProcess -or $hostProcess) { $watch = @(Get-DevWatch) }
        if ($watch.Count -eq 1) { break }
    }
    if ($timer.Elapsed.TotalSeconds -ge 90) {
        throw "Startup timed out: host ready=$([bool]$listeners.Count), built=$built, Vite count=$($watch.Count)."
    }
    Start-Sleep -Milliseconds 250
}
$backendAction = if ($hostProcess) { 'started' } else { 'reused' }
$frontendAction = if ($watchProcess) { 'started' } else { 'reused' }
Write-Output ("{0}/ | ComfyUI {1} PID {2} (MCP {3}) | Vite {4} PID {5} | {6:N2}s" -f
    $url, $backendAction, $listeners[0].OwningProcess, $McpPort, $frontendAction, $watch[0].ProcessId, $timer.Elapsed.TotalSeconds)
