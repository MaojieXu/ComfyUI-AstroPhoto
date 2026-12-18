"""Exercise the development launcher without opening a port or starting ComfyUI."""

import os
import subprocess
import sys


def test_mcp_port_priority(pytestconfig):
    command = (
        "function Get-NetTCPConnection {};"
        "function Start-Process { [pscustomobject]@{ Id = $env:ASTROPHOTO_MCP_PORT } };"
        "$ErrorActionPreference = 'Stop';"
        "$options = @{ Python = $env:TEST_PYTHON; HostRoot = $PWD.Path };"
        "$env:ASTROPHOTO_MCP_PORT = $null;"
        "& ./scripts/start_astrophoto_dev_host.ps1 @options;"
        "$env:ASTROPHOTO_MCP_PORT = '18765';"
        "& ./scripts/start_astrophoto_dev_host.ps1 @options;"
        "& ./scripts/start_astrophoto_dev_host.ps1 @options -McpPort 18766;"
        "if ($env:ASTROPHOTO_MCP_PORT -ne '18765') { throw 'Parent environment changed' }"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
        cwd=pytestconfig.rootpath,
        env={**os.environ, "TEST_PYTHON": sys.executable},
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    for port in (8765, 18765, 18766):
        assert f"PID {port} (HTTP 8188, MCP {port})".encode() in result.stdout
