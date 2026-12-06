$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$hostRoot = (Resolve-Path (Join-Path $projectRoot '..\..')).Path
$python = (Resolve-Path (Join-Path $hostRoot '.venv\Scripts\python.exe')).Path
$dataRoot = Join-Path $projectRoot '.artifact\.astrophoto'
$logRoot = Join-Path $projectRoot '.artifact\host-logs'
New-Item -ItemType Directory -Force -Path $dataRoot, $logRoot | Out-Null
$env:ASTROPHOTO_HOME = $dataRoot
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$launch = @{
    FilePath = $python
    WorkingDirectory = $hostRoot
    ArgumentList = @('main.py', '--cpu', '--listen', '127.0.0.1', '--port', '8188')
    WindowStyle = 'Hidden'
    PassThru = $true
    RedirectStandardOutput = Join-Path $logRoot "host-$stamp-out.log"
    RedirectStandardError = Join-Path $logRoot "host-$stamp-err.log"
}
Start-Process @launch
