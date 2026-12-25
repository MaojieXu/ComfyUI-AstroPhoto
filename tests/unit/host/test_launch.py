"""Exercise host staging without opening sockets or starting ComfyUI."""

import sys
from pathlib import Path

from tests.support.host import verify_lifecycle as host_lifecycle_verifier


def test_isolated_data_uses_original_host_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(host_lifecycle_verifier, "END_TO_END_ARTIFACT_ROOT", tmp_path)
    monkeypatch.setattr(host_lifecycle_verifier, "validate_loopback_port_available", lambda: None)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setenv("VIRTUAL_ENV", str(tmp_path / "other"))

    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "invalid")
    monkeypatch.setenv("ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS", "invalid")

    def capture_subprocess_call(child_process_command, **process_keyword_options):
        """Capture one host subprocess launch without starting another process.

        Args:
            child_process_command: Command argument list requested by the launcher.
            process_keyword_options: Process options passed to subprocess.run.
        """
        working_directory_path = process_keyword_options["cwd"]
        process_environment_variables = process_keyword_options["env"]
        virtual_environment_path = host_lifecycle_verifier.REPOSITORY_ROOT_PATH.parents[1] / ".venv"
        assert child_process_command[0] == virtual_environment_path / "Scripts/python.exe"
        assert Path(process_environment_variables["VIRTUAL_ENV"]) == virtual_environment_path
        assert "-I" in child_process_command
        assert "ASTROPHOTO_MCP_PORT" not in process_environment_variables
        assert "ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS" not in process_environment_variables
        assert not (working_directory_path / "deps").exists()
        assert Path(process_environment_variables["ASTROPHOTO_DATA_HOME"]) == working_directory_path.parent / ".astrophoto"
        status_file_path = working_directory_path.parent / "status.json"
        status_file_path.write_text("{}", encoding="utf-8")

    monkeypatch.setattr(host_lifecycle_verifier.subprocess, "run", capture_subprocess_call)
    host_lifecycle_verifier.verify_host_lifecycle("status")
