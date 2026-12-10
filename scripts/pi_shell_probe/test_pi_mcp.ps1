# Feeds the markdown requirement to the pi CLI and reports whether AstroPhoto MCP was reachable.
$ErrorActionPreference = 'Stop'
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

$requirementPath = Join-Path $PSScriptRoot 'requirement.md'
if (-not (Test-Path $requirementPath)) {
    Write-Error "Requirement file not found: $requirementPath"
    exit 1
}

$requirement = Get-Content -Path $requirementPath -Raw -Encoding UTF8

Write-Host '--- requirement ---'
Write-Host $requirement

Write-Host '--- pi --print ---'
$answer = pi --print "Read the markdown requirement in @$requirementPath and follow it exactly. Output only the single phrase it asks for."
if ($LASTEXITCODE -ne 0) {
    Write-Error "pi --print exited with code $LASTEXITCODE, requirement: $requirementPath"
    exit 1
}
Write-Host $answer

Write-Host '--- verdict ---'
if ($answer -match '看到') {
    Write-Host '看到'
}
elseif ($answer -match '未检测') {
    Write-Host '未检测'
}
else {
    Write-Error "Answer contained neither 看到 nor 未检测, requirement: $requirementPath, answer: $answer"
    exit 1
}
