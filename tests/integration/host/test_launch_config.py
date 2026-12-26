"""Exercise the real development launcher against isolated process and HTTP fixtures."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from astrophoto.core.config.manager import resolve_startup_mcp_port


@pytest.fixture
def isolated_dev_launcher(tmp_path, pytestconfig):
    """Copy the launcher to a private worktree and provide its expected disk identities.

    Args:
        tmp_path: Isolated project root for this launch.
        pytestconfig: Repository location for the real script and configuration reader.
    """
    launcher_script_path = tmp_path / "scripts/start_astrophoto_dev_host.ps1"
    launcher_script_path.parent.mkdir()
    shutil.copyfile(pytestconfig.rootpath / "scripts" / launcher_script_path.name, launcher_script_path)
    (tmp_path / "src/frontend").mkdir(parents=True)
    database_identity_path = tmp_path / ".artifact/dev-home/.astrophoto/database/identity.json"
    database_identity_path.parent.mkdir(parents=True)
    database_identity_path.write_text('{"instance_id":"dev"}', encoding="utf-8")
    (tmp_path / "js/assets").mkdir(parents=True)
    (tmp_path / "js/main.js").write_text("export {}", encoding="utf-8")
    (tmp_path / "js/assets/main.css").write_text("body{}", encoding="utf-8")

    def run_launch_scenario(launch_scenario_name, *dev_launcher_switches):
        """Run one isolated PowerShell scenario without binding ports or starting ComfyUI.

        Args:
            launch_scenario_name: Process and response sequence provided by the fixture.
            dev_launcher_switches: Optional arguments controlling the test listener port.
        """
        return subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-File",
                str(Path(__file__).with_name("launcher_scenarios.ps1")),
                launch_scenario_name,
                *dev_launcher_switches,
            ],
            cwd=tmp_path,
            env={
                **os.environ,
                "TEST_PYTHON": sys.executable,
                "PYTHONPATH": str(pytestconfig.rootpath / "src"),
                "ASTROPHOTO_DATA_HOME": "original",
            },
            capture_output=True,
            timeout=30,
        )

    return run_launch_scenario


def test_startup_port_defaults_without_preferences(tmp_path):
    assert resolve_startup_mcp_port(tmp_path) == 8765


def test_mcp_port_priority(tmp_path, monkeypatch):
    (tmp_path / "preferences.toml").write_text("[mcp]\nport = 18764\n", encoding="utf-8")
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "18765")

    assert resolve_startup_mcp_port(tmp_path) == 18765


def test_cold_launch_uses_saved_port_without_process_override(isolated_dev_launcher, tmp_path):
    configuration_root_path = tmp_path / ".artifact/dev-home/.astrophoto"
    (configuration_root_path / "preferences.toml").write_text("[mcp]\nport = 18764\n", encoding="utf-8")
    assert resolve_startup_mcp_port(configuration_root_path) == 18764

    launch_process_result = isolated_dev_launcher("cold", "-LivePort", "18764")
    assert launch_process_result.returncode == 0, launch_process_result.stderr
    assert b"override=[]" in launch_process_result.stdout
    assert b"ComfyUI started PID 11 (MCP 18764) | Vite started PID 22" in launch_process_result.stdout


@pytest.mark.parametrize("port_source_name", ["environment", "preferences"])
def test_invalid_startup_port_blocks_launch_without_disclosing_input(isolated_dev_launcher, tmp_path, monkeypatch, port_source_name):
    """Check the preflight error from the actual Python child, including stderr."""
    preference_document_path = tmp_path / ".artifact/dev-home/.astrophoto/preferences.toml"
    invalid_port_text = "private-invalid-port"
    if port_source_name == "environment":
        monkeypatch.setenv("ASTROPHOTO_MCP_PORT", invalid_port_text)
    else:
        preference_document_path.write_text(f"[mcp]\nport = '{invalid_port_text}'\n", encoding="utf-8")
    launch_process_result = isolated_dev_launcher("cold")
    assert launch_process_result.returncode != 0
    assert b"Cannot resolve the MCP port" in launch_process_result.stderr
    assert b"override=[" not in launch_process_result.stdout
    assert invalid_port_text.encode() not in launch_process_result.stderr + launch_process_result.stdout


@pytest.mark.parametrize(
    ("ownership_scenario_name", "expected_error_text"),
    [
        ("split", b"Port conflict"),
        ("foreign", b"Unexpected storage"),
        ("wrong-host", b"Unexpected host"),
        ("unbound", b"already starting"),
        ("wrong-child", b"Unexpected host"),
        ("launch-failed", b"Host launch failed"),
        ("mcp-only", b"Port conflict"),
        ("two-http", b"Port conflict"),
        ("wrong-address", b"Unexpected MCP port"),
        ("failed", b"startup_failed"),
        ("exited", b"ComfyUI stopped"),
        ("reopened", b"runtime changed"),
        ("mcp-exited", b"listener_exited"),
        ("watch-replaced", b"Vite watcher changed"),
        ("duplicates", b"Multiple Vite"),
        ("other-output", b"Unexpected Vite"),
    ],
)
def test_launcher_ownership_reuse_and_conflict(isolated_dev_launcher, ownership_scenario_name, expected_error_text):
    """Reject conflicts, failed startup and stale evidence before returning an address."""
    launch_process_result = isolated_dev_launcher(ownership_scenario_name, "-RequestedPort", "8765")
    assert launch_process_result.returncode != 0
    assert expected_error_text in launch_process_result.stderr, launch_process_result.stderr
    assert b"http://127.0.0.1:8188/ |" not in launch_process_result.stdout


def test_explicit_port_overrides_environment_when_watcher_is_live(isolated_dev_launcher, tmp_path, monkeypatch):
    preference_document_path = tmp_path / ".artifact/dev-home/.astrophoto/preferences.toml"
    preference_document_path.write_text("[mcp]\nport = 18764\n", encoding="utf-8")
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "18765")

    launch_process_result = isolated_dev_launcher("only-watch", "-RequestedPort", "18766", "-LivePort", "18766")
    assert launch_process_result.returncode == 0, launch_process_result.stderr
    assert b"override=[18766]" in launch_process_result.stdout
    assert b"http://127.0.0.1:8188/ | ComfyUI started PID 11 (MCP 18766) | Vite reused PID 22" in launch_process_result.stdout


@pytest.mark.parametrize("launch_scenario_name", ["reuse", "delegated", "stale", "starting", "overlap"])
def test_launcher_reuses_live_components(isolated_dev_launcher, tmp_path, launch_scenario_name):
    """Accept only the live port and a build produced by the current watcher."""
    preference_document_path = tmp_path / ".artifact/dev-home/.astrophoto/preferences.toml"
    preference_document_path.write_text("[mcp]\nport = 9000\n", encoding="utf-8")
    launch_process_result = isolated_dev_launcher(launch_scenario_name)
    assert launch_process_result.returncode == 0, launch_process_result.stderr
    frontend_action_text = "started" if launch_scenario_name == "overlap" else "reused"
    expected_launch_status = f"http://127.0.0.1:8188/ | ComfyUI reused PID 11 (MCP 8765) | Vite {frontend_action_text} PID 22"
    assert expected_launch_status.encode() in launch_process_result.stdout
    if launch_scenario_name in ("stale", "starting"):
        assert b"waited" in launch_process_result.stdout
    if launch_scenario_name == "overlap":
        assert b"concurrent launch refused" in launch_process_result.stdout
