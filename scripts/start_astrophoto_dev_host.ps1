[CmdletBinding()]
param(
    [string]$HostRoot = (Join-Path $PSScriptRoot '..\..\..'),
    [string]$Python,
    [ValidateRange(1, 65535)][int]$Port = 8188,
    [switch]$Cpu
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$HostRoot = (Resolve-Path -LiteralPath $HostRoot).Path
if (!(Test-Path -LiteralPath (Join-Path $HostRoot 'main.py') -PathType Leaf)) {
    throw "ComfyUI main.py not found under $HostRoot. Specify -HostRoot."
}
if (!$Python) { $Python = Join-Path $HostRoot '.venv\Scripts\python.exe' }
$Python = (Resolve-Path -LiteralPath $Python).Path
$dataRoot = Join-Path $projectRoot '.artifact\dev-home\.astrophoto'

# Query all listeners so that a query failure is not confused with an empty port.
try {
    $listeners = @(Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object LocalPort -eq $port)
} catch {
    throw "Cannot check port $port; no server was started. $($_.Exception.Message)"
}
if ($listeners.Count -gt 0) {
    foreach ($listener in $listeners) {
        $owner = Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue
        $name = if ($owner) { $owner.ProcessName } else { 'unknown' }
        Write-Warning "Port $port is already listening on $($listener.LocalAddress), PID $($listener.OwningProcess) ($name). Verify the instance and data root before reuse."
    }
    return
}

New-Item -ItemType Directory -Force -Path $dataRoot | Out-Null
$arguments = @('main.py', '--listen', '127.0.0.1', '--port', $Port)
if ($Cpu) { $arguments += '--cpu' }

# Limit the override to the child. Other extensions keep their own user directories.
$previousDataHome = $env:ASTROPHOTO_DATA_HOME
try {
    $env:ASTROPHOTO_DATA_HOME = $dataRoot
    $process = Start-Process -FilePath $Python -WorkingDirectory $HostRoot -ArgumentList $arguments -WindowStyle Hidden -PassThru
} finally {
    $env:ASTROPHOTO_DATA_HOME = $previousDataHome
}

$deadline = [DateTime]::UtcNow.AddSeconds(120)
Write-Host "Starting ComfyUI (PID $($process.Id), data $dataRoot)"
while ([DateTime]::UtcNow -lt $deadline) {
    $process.Refresh()
    if ($process.HasExited) { throw "ComfyUI exited during startup (exit code $($process.ExitCode))." }
    try {
        $status = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/astrophoto/v1/status" -TimeoutSec 2 -ErrorAction Stop
    } catch {
        Start-Sleep -Seconds 2
        continue
    }
    if ($status.extension.id -ne 'ComfyUI_AstroPhoto' -or $status.data_home -ne $dataRoot) {
        throw "Unexpected extension or data root at port $Port. Received $($status.extension.id), $($status.data_home)."
    }
    Write-Host "AstroPhoto loaded at http://127.0.0.1:$Port/ (storage: $($status.storage.status))"
    return
}
throw "AstroPhoto did not respond on port $Port within 120 seconds. Check the extension installation and PID $($process.Id)."
