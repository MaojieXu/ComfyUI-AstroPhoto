$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$hostRoot = (Resolve-Path (Join-Path $projectRoot '..\..')).Path
$python = (Resolve-Path (Join-Path $hostRoot '.venv\Scripts\python.exe')).Path
$hostHome = Join-Path $projectRoot '.artifact\dev-home'
$port = 8188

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

New-Item -ItemType Directory -Force -Path $hostHome | Out-Null
# The data root is fixed under the current user profile; redirect the host into an isolated one.
$env:USERPROFILE = $hostHome
$launch = @{
    FilePath = $python
    WorkingDirectory = $hostRoot
    ArgumentList = @('main.py', '--cpu', '--listen', '127.0.0.1', '--port', $port)
    WindowStyle = 'Hidden'
    PassThru = $true
}
$process = Start-Process @launch
$deadline = [DateTime]::UtcNow.AddSeconds(120)
Write-Host "Starting ComfyUI (PID $($process.Id))"
while ([DateTime]::UtcNow -lt $deadline) {
    $process.Refresh()
    if ($process.HasExited) {
        throw "ComfyUI exited during startup (exit code $($process.ExitCode)). Run the foreground command in docs/development.md to see startup output."
    }
    try {
        $response = Invoke-RestMethod -Uri "http://127.0.0.1:$port/system_stats" -TimeoutSec 2 -ErrorAction Stop
        if ($null -ne $response.system.comfyui_version) {
            Write-Host "ComfyUI is responding at http://127.0.0.1:$port/"
            return
        }
    } catch {
        # Connection failures are expected while the server is starting.
    }
    Start-Sleep -Seconds 2
}
throw "ComfyUI did not become ready within 120 seconds (PID $($process.Id)). The process is still running."
