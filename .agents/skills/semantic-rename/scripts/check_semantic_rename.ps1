# Windows-only entry for local semantic rename checks. No setup, repair or cleanup.
[CmdletBinding(PositionalBinding = $false)]
param(
    [Parameter(Mandatory)]
    [ValidateSet('Environment', 'Inventory', 'Standards', 'Ruff', 'Tests')]
    [string]$Check,
    [string[]]$Path
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Get-Item -LiteralPath $PSScriptRoot).Parent.Parent.Parent.Parent.FullName
$hostRoot = Split-Path -Parent (Split-Path -Parent $projectRoot)
$environmentRoot = Join-Path $hostRoot '.venv'
$pythonPath = Join-Path $environmentRoot 'Scripts\python.exe'
$uvPath = Join-Path $HOME '.local\bin\uv.exe'

function Assert-LocalEntry {
    param([string]$EntryPath, [bool]$Directory)
    if (!(Test-Path -LiteralPath $EntryPath)) { throw "Missing project entry: $EntryPath" }
    $entry = Get-Item -LiteralPath $EntryPath -Force
    if ($entry.PSIsContainer -ne $Directory -or ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Unexpected file type or link: $EntryPath"
    }
}

function Assert-ProjectEnvironment {
    if ([Environment]::OSVersion.Platform -ne 'Win32NT' -or $env:WSL_DISTRO_NAME -or $env:WSL_INTEROP -or $env:MSYSTEM) {
        throw 'Use native Windows PowerShell from the extension root.'
    }
    if ((Get-Location).ProviderPath -ne $projectRoot) { throw 'Wrong working directory. Use the extension root.' }
    foreach ($variableName in 'UV_PROJECT_ENVIRONMENT', 'UV_PROJECT', 'UV_WORKING_DIRECTORY', 'UV_PYTHON', 'PYTHONHOME', 'PYTHONPATH', 'CONDA_PREFIX') {
        if ([Environment]::GetEnvironmentVariable($variableName)) { throw "Environment override: $variableName" }
    }
    if ($env:VIRTUAL_ENV -and $env:VIRTUAL_ENV -ne $environmentRoot) { throw 'Foreign VIRTUAL_ENV.' }
    foreach ($fileName in 'pyproject.toml', 'uv.lock', 'scripts\check_standards.py') {
        Assert-LocalEntry (Join-Path $projectRoot $fileName) $false
    }
    Assert-LocalEntry (Join-Path $hostRoot 'main.py') $false
    Assert-LocalEntry $environmentRoot $true
    foreach ($directoryName in 'Scripts', 'Lib', 'Lib\site-packages') {
        Assert-LocalEntry (Join-Path $environmentRoot $directoryName) $true
    }
    foreach ($fileName in 'pyvenv.cfg', 'Scripts\python.exe', 'Scripts\ruff.exe',
        'Lib\site-packages\pytest\__init__.py', 'Lib\site-packages\hypothesis\__init__.py') {
        Assert-LocalEntry (Join-Path $environmentRoot $fileName) $false
    }
    $settings = Get-Content -LiteralPath (Join-Path $environmentRoot 'pyvenv.cfg') -Raw
    if ($settings -notmatch '(?m)^version_info\s*=\s*3\.12(?:\.\d+)?\s*$' -or $settings -notmatch '(?m)^home\s*=\s*[a-z]:\\') {
        throw 'Expected a Windows Python 3.12 virtual environment.'
    }
    Assert-LocalEntry $uvPath $false
}

function Resolve-CheckTarget {
    param([string]$RelativePath)
    $target = $RelativePath.Replace('\', '/').TrimEnd('/')
    if ($target -notmatch '^(?:__init__\.py|tests(?:/|$)|src/astrophoto(?:_software)?(?:/|$))' -or
        $target -match '(^|/)(?:\.{1,2}|\.venv)(/|$)|[:*?]|//') { throw "Invalid check path: $target" }
    if ($Check -eq 'Tests' -and $target -notmatch '^(?:tests|src/astrophoto_software/[^/]+/tests)(?:/|$)') {
        throw "Expected a test path: $target"
    }
    $location = $projectRoot
    foreach ($component in $target.Split('/')) {
        $location = Join-Path $location $component
        $entry = Get-Item -LiteralPath $location -Force
        if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Linked check path: $target" }
    }
    if (!$entry.PSIsContainer -and $entry.Extension -ne '.py') { throw "Expected Python source: $target" }
    return $target
}

try {
    Assert-ProjectEnvironment
    if ($Check -eq 'Environment') {
        if ($Path) { throw 'Environment does not accept targets.' }
        Write-Output "Windows PowerShell $($PSVersionTable.PSVersion) | $projectRoot | $uvPath | $pythonPath"
        & $uvPath pip check --offline --no-python-downloads --python $pythonPath
        if ($LASTEXITCODE -ne 0) { throw 'Package check failed.' }
        exit 0
    }
    if (!$Path) { throw 'Provide explicit -Path targets.' }
    $targets = @(foreach ($targetPath in $Path) { Resolve-CheckTarget $targetPath })
    # Run modules with the same interpreter as ComfyUI, without project discovery or sync.
    if ($Check -eq 'Tests') {
        $arguments = @('-m', 'pytest', '-q', '--tb=short', '--') + $targets
    } elseif ($Check -eq 'Ruff') {
        $arguments = @('-m', 'ruff', 'check', '--no-fix', '--') + $targets
    } else {
        $arguments = @('scripts/check_standards.py')
        foreach ($targetPath in $targets) { $arguments += @('--path', $targetPath) }
        if ($Check -eq 'Inventory') { $arguments += '--list-files' }
    }
    & $pythonPath @arguments
    $checkExitCode = $LASTEXITCODE
    Assert-ProjectEnvironment
    exit $checkExitCode
} catch {
    [Console]::Error.WriteLine("ENV_BLOCKED: $($_.Exception.Message) No repair attempted.")
    exit 2
}
