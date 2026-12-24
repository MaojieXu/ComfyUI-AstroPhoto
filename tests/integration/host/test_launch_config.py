"""Exercise the development launcher without opening a port or starting ComfyUI."""

import os
import shutil
import subprocess
import sys

import pytest


def launch(pytestconfig, command):
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
        cwd=pytestconfig.rootpath,
        env={**os.environ, "TEST_PYTHON": sys.executable},
        capture_output=True,
        timeout=30,
    )


def test_mcp_port_priority(pytestconfig, tmp_path, monkeypatch):
    """Resolve the effective port without promoting the saved preference to an override."""
    launcher = tmp_path / "scripts/start_astrophoto_dev_host.ps1"
    launcher.parent.mkdir()
    shutil.copyfile(pytestconfig.rootpath / "scripts" / launcher.name, launcher)
    (tmp_path / "src").mkdir()
    home = tmp_path / ".artifact/dev-home/.astrophoto"
    home.mkdir(parents=True)
    monkeypatch.setenv("PYTHONPATH", str(pytestconfig.rootpath / "src"))
    monkeypatch.setenv("TEST_LAUNCHER", str(launcher))
    monkeypatch.setenv("TEST_PREFS", str(home / "preferences.toml"))
    result = launch(
        pytestconfig,
        r"""
        $ErrorActionPreference = 'Stop'
        function Get-NetTCPConnection {}
        function Get-CimInstance {}
        function Start-Process {
            if ($args -contains 'pnpm.cmd') { return }
            Write-Host "Port $McpPort override=[$env:ASTROPHOTO_MCP_PORT]"
            throw 'Mock host launch'
        }
        function Invoke-TestLaunch {
            try { & $env:TEST_LAUNCHER -Python $env:TEST_PYTHON -HostRoot $PWD.Path @args }
            catch { if ($_.Exception.Message -ne 'Mock host launch') { throw } }
        }
        $env:ASTROPHOTO_DATA_HOME = 'original'
        $env:ASTROPHOTO_MCP_PORT = $null
        Invoke-TestLaunch
        Set-Content -LiteralPath $env:TEST_PREFS -Encoding ascii -Value '[mcp]', 'port = 18764'
        Invoke-TestLaunch
        $env:ASTROPHOTO_MCP_PORT = '18765'
        Invoke-TestLaunch
        Invoke-TestLaunch -McpPort 18766
        if ($env:ASTROPHOTO_MCP_PORT -ne '18765' -or $env:ASTROPHOTO_DATA_HOME -ne 'original') { throw 'Environment changed' }
        """,
    )
    assert result.returncode == 0, result.stderr
    for port, override in ((8765, ""), (18764, ""), (18765, "18765"), (18766, "18766")):
        assert f"Port {port} override=[{override}]".encode() in result.stdout


@pytest.mark.parametrize("scenario", ["reuse", "partial", "split", "foreign"])
def test_launcher_ownership(pytestconfig, scenario):
    result = launch(
        pytestconfig,
        f"$scenario = '{scenario}'\n"
        + r"""
        $ErrorActionPreference = 'Stop'
        function Start-Process { throw 'Unexpected launch' }
        function Get-NetTCPConnection {
            [pscustomobject]@{ LocalPort = 8188; OwningProcess = 11 }
            if ($scenario -ne 'partial') {
                [pscustomobject]@{ LocalPort = 8765; OwningProcess = 11 + [int]($scenario -eq 'split') }
            }
        }
        function Get-CimInstance {
            param($Filter)
            if ($Filter -eq 'ProcessId=11') {
                return [pscustomobject]@{ ExecutablePath = $env:TEST_PYTHON; CommandLine = 'python main.py' }
            }
            [pscustomobject]@{ ProcessId = 22; CommandLine = 'node "' + $PWD.Path + '\src\frontend\node_modules\.bin\..\vite\bin\vite.js" build --watch' }
        }
        function Get-Content { '{"instance_id":"dev"}' }
        function Invoke-RestMethod {
            $id = if ($scenario -eq 'foreign') { 'other' } else { 'dev' }
            @{ status='ready'; storage=@{instance_id=$id}; mcp=@{status='running'} }
        }
        function Get-Item { @(@{Length=1; LastWriteTimeUtc=[datetime]::UtcNow}) * 2 }
        & ./scripts/start_astrophoto_dev_host.ps1 -Python $env:TEST_PYTHON -HostRoot $PWD.Path -McpPort 8765
        """,
    )
    if scenario == "reuse":
        assert result.returncode == 0, result.stderr
        assert b"ComfyUI reused PID 11" in result.stdout and b"Vite reused PID 22" in result.stdout
    else:
        assert result.returncode != 0
        assert (b"Unexpected storage" if scenario == "foreign" else b"Port conflict") in result.stderr
