"""Exercise host staging without opening sockets or starting ComfyUI."""

import sys
from pathlib import Path

from tests_new.support.host import verify_lifecycle as launcher


def test_isolated_data_uses_original_host_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher, "E2E", tmp_path)
    monkeypatch.setattr(launcher, "check_port", lambda: None)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setenv("VIRTUAL_ENV", str(tmp_path / "other"))

    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "invalid")
    monkeypatch.setenv("ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS", "invalid")

    def capture(command, *, cwd, env, **kwargs):
        venv = launcher.PROJECT.parents[1] / ".venv"
        assert command[0] == venv / "Scripts/python.exe"
        assert Path(env["VIRTUAL_ENV"]) == venv
        assert "-I" in command
        assert "ASTROPHOTO_MCP_PORT" not in env
        assert "ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS" not in env
        assert not (cwd / "deps").exists()
        assert Path(env["ASTROPHOTO_DATA_HOME"]) == cwd.parent / ".astrophoto"
        (cwd.parent / "status.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(launcher.subprocess, "run", capture)
    launcher.verify("status")
