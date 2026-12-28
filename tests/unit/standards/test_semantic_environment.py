"""Exercise Windows rename preflight failures without launching uv or touching the developer environment."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="The local guard requires Windows PowerShell.")
@pytest.mark.parametrize(
    "override_variable_name,expected_block_reason",
    [
        ("WSL_DISTRO_NAME", "native Windows PowerShell"),
        ("MSYSTEM", "native Windows PowerShell"),
        ("UV_PROJECT_ENVIRONMENT", "Environment override: UV_PROJECT_ENVIRONMENT"),
        ("VIRTUAL_ENV", "Foreign VIRTUAL_ENV"),
        ("CONDA_PREFIX", "Environment override: CONDA_PREFIX"),
        (None, "Missing project entry:"),
    ],
)
def test_unsafe_rename_environment_stops_without_rebuilding(tmp_path, override_variable_name, expected_block_reason):
    host_root_path = tmp_path / "ComfyUI"
    project_root_path = host_root_path / "custom_nodes" / "AstroPhoto"
    guard_relative_path = Path(".agents/skills/semantic-rename/scripts/check_semantic_rename.ps1")
    guard_script_path = project_root_path / guard_relative_path
    guard_script_path.parent.mkdir(parents=True)
    shutil.copyfile(Path(__file__).resolve().parents[3] / guard_relative_path, guard_script_path)
    (project_root_path / "scripts").mkdir()
    (host_root_path / "main.py").touch()
    for project_file_name in ("pyproject.toml", "uv.lock", "scripts/check_standards.py"):
        (project_root_path / project_file_name).touch()
    existing_marker_path = project_root_path / ".venv" / "Scripts" / "preserve.txt"
    existing_marker_path.parent.mkdir(parents=True)
    existing_marker_path.write_bytes(b"original")
    process_values_by_name = {
        process_variable_name: os.environ[process_variable_name] for process_variable_name in ("SystemRoot", "TEMP", "USERPROFILE")
    }
    if override_variable_name:
        process_values_by_name[override_variable_name] = "other-environment"
    else:
        process_values_by_name["VIRTUAL_ENV"] = str(host_root_path / ".venv")
    powershell_executable_path = Path(process_values_by_name["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"

    preflight_process_result = subprocess.run(
        [powershell_executable_path, "-NoProfile", "-NonInteractive", "-File", guard_script_path, "-Check", "Environment"],
        cwd=project_root_path,
        env=process_values_by_name,
        capture_output=True,
        timeout=20,
    )

    assert preflight_process_result.returncode == 2, preflight_process_result.stderr
    assert b"ENV_BLOCKED" in preflight_process_result.stderr
    assert expected_block_reason.encode() in preflight_process_result.stderr
    if not override_variable_name:
        assert rb"ComfyUI\.venv" in preflight_process_result.stderr
    assert existing_marker_path.read_bytes() == b"original"
    assert not (project_root_path / ".venv" / "Lib").exists()
    assert not (host_root_path / ".venv").exists()
