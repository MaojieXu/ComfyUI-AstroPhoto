# Simulate process and HTTP transitions around the real launcher in a private checkout.
param([string]$Scenario, [int]$LivePort = 8765, [int]$RequestedPort)

$ErrorActionPreference = 'Stop'
$launcher = Join-Path $PWD 'scripts\start_astrophoto_dev_host.ps1'
$argumentsForLauncher = @{Python=$env:TEST_PYTHON; HostRoot=$PWD.Path; Cpu=$true}
if ($RequestedPort) { $argumentsForLauncher.McpPort = $RequestedPort }
if ($Scenario -eq 'wrong-address') { $LivePort = 9000 }
$originalPort = $env:ASTROPHOTO_MCP_PORT
$state = @{
    HostLive = $Scenario -notin 'cold','only-watch','unbound','mcp-only','wrong-child','launch-failed'
    WatchLive = $Scenario -notin 'cold','overlap'
    Waited = $false
    Nested = $false
}
$watchCreated = [datetime]::UtcNow.AddMinutes(-1)
if ($Scenario -in 'stale','exited','reopened','mcp-exited','watch-replaced') {
    [IO.File]::SetLastWriteTimeUtc((Join-Path $PWD 'js\assets\main.css'), $watchCreated.AddMinutes(-1))
}

function Get-NetTCPConnection {
    if ($state.HostLive) {
        [pscustomobject]@{ LocalAddress='127.0.0.1'; LocalPort=8188; OwningProcess=11 }
        if ($Scenario -in 'two-http','reuse') {
            [pscustomobject]@{ LocalAddress='::1'; LocalPort=8188; OwningProcess=11 }
        }
    }
    if (($state.HostLive -or $Scenario -eq 'mcp-only') -and $Scenario -notin 'two-http','failed') {
        [pscustomobject]@{ LocalAddress='127.0.0.1'; LocalPort=$LivePort; OwningProcess=11 + [int]($Scenario -eq 'split') }
    }
}

function Get-CimInstance {
    param($ClassName, $Filter)
    if ($Filter -eq "Name='node.exe'") {
        if (!$state.WatchLive) { return }
        $command = 'node "' + $PWD.Path + '\src\frontend\node_modules\.bin\..\vite\bin\vite.js" build --watch'
        if ($Scenario -eq 'other-output') { $command += ' --outDir alternative' }
        $watchId = if ($Scenario -eq 'watch-replaced' -and $state.Waited) { 24 } else { 22 }
        [pscustomobject]@{ ProcessId=$watchId; CommandLine=$command; CreationDate=$watchCreated }
        if ($Scenario -eq 'duplicates') {
            [pscustomobject]@{ ProcessId=23; CommandLine=$command; CreationDate=$watchCreated }
        }
        return
    }
    if ($Filter -eq "Name='python.exe'" -and $Scenario -ne 'unbound') { return }
    if ($Scenario -eq 'delegated' -and $Filter -eq 'ProcessId=11') {
        return [pscustomobject]@{ Name='python.exe'; ProcessId=11; ParentProcessId=10; ExecutablePath='base'; CommandLine='python main.py' }
    }
    $entry = if ($Scenario -eq 'wrong-host') { 'python other.py' } else { 'python main.py' }
    $ownerId = if ($Filter -eq 'ProcessId=10') { 10 } else { 11 }
    [pscustomobject]@{ ProcessId=$ownerId; ExecutablePath=$env:TEST_PYTHON; CommandLine=$entry }
}

function Start-Process {
    param($FilePath, $WorkingDirectory, $ArgumentList, $WindowStyle, [switch]$PassThru)
    if ($FilePath -eq 'pnpm.cmd') {
        if ($state.WatchLive -or $state.Nested -or $ArgumentList -ne 'watch') { throw 'Unexpected watch launch' }
        if ($Scenario -eq 'overlap') {
            $state.Nested = $true
            try {
                & $launcher @argumentsForLauncher
                throw 'Concurrent launch succeeded'
            } catch {
                if ($_.Exception.Message -notlike 'Another AstroPhoto launcher*') { throw }
                Write-Host 'concurrent launch refused'
            }
        }
        $state.WatchLive = $true
        return [pscustomobject]@{ Id=21; HasExited=$false }
    }
    if ($state.HostLive -or $FilePath -ne $env:TEST_PYTHON -or $WorkingDirectory -ne $PWD.Path -or
        $ArgumentList -notcontains 'main.py' -or $ArgumentList -notcontains '--cpu' -or
        $env:ASTROPHOTO_DATA_HOME -ne (Join-Path $PWD '.artifact\dev-home\.astrophoto')) {
        throw 'Unexpected host launch'
    }
    Write-Host "override=[$env:ASTROPHOTO_MCP_PORT]"
    if ($Scenario -eq 'launch-failed') { throw 'Host launch failed' }
    $state.HostLive = $true
    $childId = if ($Scenario -eq 'wrong-child') { 99 } else { 11 }
    [pscustomobject]@{ Id=$childId; HasExited=$false }
}

function Invoke-RestMethod {
    param($Uri, $Headers, $TimeoutSec, $MaximumRedirection)
    if ($Headers['X-AstroPhoto-Local'] -ne '1' -or $MaximumRedirection -ne 0) { throw 'Missing local request protection' }
    if ($Uri -eq 'http://127.0.0.1:8188/astrophoto/v1/status') {
        $instance = if ($Scenario -eq 'foreign') { 'other' } else { 'dev' }
        $runtime = if ($Scenario -eq 'reopened' -and $state.Waited) { 'new' } else { 'original' }
        $listener = @{status='running'}
        if ($Scenario -eq 'starting' -and !$state.Waited) { $listener = @{status='starting'} }
        if ($Scenario -eq 'failed') { $listener = @{status='failed'; reason_code='startup_failed'} }
        if ($Scenario -eq 'mcp-exited' -and $state.Waited) { $listener = @{status='failed'; reason_code='listener_exited'} }
        $health = if ($listener.status -eq 'failed') { 'degraded' } else { 'ready' }
        return @{status=$health; runtime_id=$runtime; storage=@{status='ready'; instance_id=$instance}; mcp=$listener}
    }
    if ($Uri -ne 'http://127.0.0.1:8188/astrophoto/v1/mcp' -or $Headers['X-AstroPhoto-Runtime-ID'] -ne 'original') {
        throw 'Unexpected listener request or missing runtime identity'
    }
    @{status='running'; url="http://127.0.0.1:$LivePort/mcp"}
}

function Start-Sleep {
    if ($state.Waited) { throw 'Startup did not settle' }
    Write-Host 'waited'
    $state.Waited = $true
    if ($Scenario -eq 'exited') { $state.HostLive = $false }
    [IO.File]::SetLastWriteTimeUtc((Join-Path $PWD 'js\assets\main.css'), [datetime]::UtcNow)
}

try {
    & $launcher @argumentsForLauncher
} finally {
    if ($env:ASTROPHOTO_DATA_HOME -ne 'original' -or $env:ASTROPHOTO_MCP_PORT -ne $originalPort) {
        throw 'Launcher changed the parent environment'
    }
}
