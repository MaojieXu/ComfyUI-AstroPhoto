[CmdletBinding()]
param(
    [string]$HostRoot = (Join-Path $PSScriptRoot '..\..\..'),
    [string]$Python,
    [ValidateRange(1,65535)][int]$Port = 8188,
    [ValidateRange(1,65535)][int]$McpPort,
    [switch]$Cpu
)

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$HostRoot = (Resolve-Path -LiteralPath $HostRoot).Path
if (!$Python) { $Python = Join-Path $HostRoot '.venv\Scripts\python.exe' }
$Python = (Resolve-Path -LiteralPath $Python).Path
if (!$PSBoundParameters.ContainsKey('McpPort')) {
    Push-Location -LiteralPath (Join-Path $project 'src')
    try {
        $resolvedPort = & $Python -c 'from astrophoto_new.core.config.mcp import ListenerPort; print(ListenerPort().port)'
        if ($LASTEXITCODE -ne 0) { throw 'Cannot resolve the MCP port' }
        $McpPort = [int]$resolvedPort
    } finally {
        Pop-Location
    }
}
if ($Port -eq $McpPort) { throw 'Select distinct HTTP and MCP ports.' }
$busy = Get-NetTCPConnection -State Listen | Where-Object LocalPort -In $Port,$McpPort
if ($busy) { throw "Port in use: $($busy.LocalPort), PID $($busy.OwningProcess)" }

$arguments = @('main.py', '--listen', '127.0.0.1', '--port', $Port, '--disable-auto-launch')
if ($Cpu) { $arguments += '--cpu' }
$previousHome = $env:ASTROPHOTO_DATA_HOME
$previousPort = $env:ASTROPHOTO_MCP_PORT
try {
    $env:ASTROPHOTO_DATA_HOME = Join-Path $project '.artifact\dev-home\.astrophoto'
    $env:ASTROPHOTO_MCP_PORT = "$McpPort"
    $process = Start-Process -FilePath $Python -WorkingDirectory $HostRoot -ArgumentList $arguments -WindowStyle Hidden -PassThru
    Write-Host "Started ComfyUI PID $($process.Id) (HTTP $Port, MCP $McpPort)"
} finally {
    $env:ASTROPHOTO_DATA_HOME = $previousHome
    $env:ASTROPHOTO_MCP_PORT = $previousPort
}
