$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$hostRoot = (Resolve-Path (Join-Path $projectRoot '..\..')).Path
$python = (Resolve-Path (Join-Path $hostRoot '.venv\Scripts\python.exe')).Path
$dataRoot = Join-Path $projectRoot '.artifact\.astrophoto'
New-Item -ItemType Directory -Force -Path $dataRoot | Out-Null
$env:ASTROPHOTO_HOME = $dataRoot
$launch = @{
    FilePath = $python
    WorkingDirectory = $hostRoot
    ArgumentList = @('main.py', '--cpu', '--listen', '127.0.0.1', '--port', '8188')
    WindowStyle = 'Hidden'
    PassThru = $true
}
Start-Process @launch
