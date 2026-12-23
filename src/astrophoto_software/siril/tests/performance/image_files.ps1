# Observe transient FITS files during a real restart and a parameter round trip.
param([Parameter(Mandatory)][ValidatePattern('^[a-zA-Z0-9]+$')][string]$CaseName)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path "$PSScriptRoot\..\..\..\..\..").Path
$work = Join-Path $root ".artifact\benchmark\image-$CaseName"
if (!(Test-Path -LiteralPath "$work\graph.jsonl") -or (Test-Path -LiteralPath "$work\stop-reopen")) {
    throw "Expected an existing run with no previous stop marker"
}
$oldTmp = $env:TMP
$oldTemp = $env:TEMP
$temp = New-Item -ItemType Directory -Path "$work\file-probe"
$watch = [IO.FileSystemWatcher]::new($work, "*.fit*")
$watch.IncludeSubdirectories = $true
$watch.InternalBufferSize = 65536
$ids = @()
$proc = $null
Push-Location $root
try {
    foreach ($kind in @("Created","Renamed","Deleted","Error")) {
        $id = "image-$PID-$kind"
        $ids += $id
        Register-ObjectEvent -InputObject $watch -EventName $kind -SourceIdentifier $id
    }
    $watch.EnableRaisingEvents = $true
    $env:TMP = $env:TEMP = $temp.FullName
    $proc = Start-Process -FilePath "..\..\.venv\Scripts\python.exe" -ArgumentList "src/astrophoto_software/siril/tests/performance/image_host.py .artifact/benchmark/image-$CaseName --reopen" -WindowStyle Hidden -PassThru -RedirectStandardError "$work\probe-stderr.log" -RedirectStandardOutput "$work\probe-stdout.log"
    $env:TMP = $oldTmp
    $env:TEMP = $oldTemp
    $ready = $false
    for ($i=0; $i -lt 120; $i++) {
        if ($proc.HasExited) { throw "Isolated host startup failed" }
        if (Select-String -Path "$work\probe-stderr.log" -Pattern "Started server process" -Quiet) {
            $ready = $true
            break
        }
        Start-Sleep -Milliseconds 500
    }
    if (!$ready) { throw "Host did not report ready" }
    node "$PSScriptRoot\image_reopen.mjs" $work
    if ($LASTEXITCODE -ne 0) { throw "Browser verification failed" }
} finally {
    $env:TMP = $oldTmp
    $env:TEMP = $oldTemp
    if ($proc -and !$proc.HasExited) {
        New-Item -ItemType File -Path "$work\stop-reopen" | Out-Null
        $proc.WaitForExit(25000) | Out-Null
    }
    $watch.EnableRaisingEvents = $false
    $events = Get-Event | Where-Object SourceIdentifier -In $ids
    $events | Select-Object TimeGenerated,SourceIdentifier,@{n="Path";e={$_.SourceEventArgs.FullPath}} | Export-Csv -Path "$work\fits-events.csv"
    foreach ($id in $ids) { Unregister-Event -SourceIdentifier $id }
    $watch.Dispose()
    Pop-Location
}
if (!$proc.HasExited -or $proc.ExitCode -ne 0) { throw "Unclean host shutdown" }
$created = @($events | Where-Object SourceIdentifier -Match '(Created|Renamed|Error)$')
if ($created.Count -ne 1 -or $created[0].SourceEventArgs.Name -notlike "*\blank.fit") { throw "Unexpected file activity" }
