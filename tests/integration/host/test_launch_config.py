"""Exercise the development launcher without opening a port or starting ComfyUI."""

import os
import shutil
import subprocess
import sys

import pytest


def launch_powershell_command(pytest_configuration_fixture, powershell_command_text):
    """Launch one non-interactive PowerShell command for a configuration test.

    Args:
        pytest_configuration_fixture: Pytest configuration object supplying the root path.
        powershell_command_text: PowerShell command text executed in a child shell.

    Returns:
        Completed process result containing captured output and return code.
    """
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", powershell_command_text],
        cwd=pytest_configuration_fixture.rootpath,
        env={**os.environ, "TEST_PYTHON": sys.executable},
        capture_output=True,
        timeout=30,
    )


def test_mcp_port_priority(pytestconfig, tmp_path, monkeypatch):
    """Resolve the effective port without promoting the saved preference to an override."""
    dev_host_launcher_path = tmp_path / "scripts/start_astrophoto_dev_host.ps1"
    dev_host_launcher_path.parent.mkdir()
    shutil.copyfile(
        pytestconfig.rootpath / "scripts" / dev_host_launcher_path.name,
        dev_host_launcher_path,
    )
    (tmp_path / "src").mkdir()
    isolated_data_home = tmp_path / ".artifact/dev-home/.astrophoto"
    isolated_data_home.mkdir(parents=True)
    monkeypatch.setenv("PYTHONPATH", str(pytestconfig.rootpath / "src"))
    monkeypatch.setenv("TEST_LAUNCHER", str(dev_host_launcher_path))
    monkeypatch.setenv("TEST_PREFS", str(isolated_data_home / "preferences.toml"))
    subprocess_launch_result = launch_powershell_command(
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
    assert subprocess_launch_result.returncode == 0, subprocess_launch_result.stderr
    for expected_port_number, expected_override_text in (
        (8765, ""),
        (18764, ""),
        (18765, "18765"),
        (18766, "18766"),
    ):
        assert f"Port {expected_port_number} override=[{expected_override_text}]".encode() in subprocess_launch_result.stdout


@pytest.mark.parametrize("ownership_scenario_name", ["reuse", "partial", "split", "foreign"])
def test_launcher_ownership_reuse_and_conflict(pytestconfig, ownership_scenario_name):
    subprocess_launch_result = launch_powershell_command(
        pytestconfig,
        f"$scenario = '{ownership_scenario_name}'\n"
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
    if ownership_scenario_name == "reuse":
        assert subprocess_launch_result.returncode == 0, subprocess_launch_result.stderr
        assert b"ComfyUI reused PID 11" in subprocess_launch_result.stdout and b"Vite reused PID 22" in subprocess_launch_result.stdout
    else:
        assert subprocess_launch_result.returncode != 0
        expected_error_text = b"Unexpected storage" if ownership_scenario_name == "foreign" else b"Port conflict"
        assert expected_error_text in subprocess_launch_result.stderr
