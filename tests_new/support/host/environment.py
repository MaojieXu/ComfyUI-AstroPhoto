"""Dedicated real-host fixtures. Never use the development data home."""

import os
import shutil
import socket
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
HOST = PROJECT.parents[1]
LOOPBACK = "127.0.0.1"
HTTP_PORT = 18188
MCP_PORT = 8766
ADDRESS = (LOOPBACK, HTTP_PORT)
MCP_URL = f"http://{LOOPBACK}:{MCP_PORT}/mcp"
E2E = PROJECT / ".artifact/tests/e2e"
PROBE_MODES = ("probe", "joint")
WINDOW_MODES = ("status", "window", *PROBE_MODES)
PAIR_PORTS = {"pair-a": (HTTP_PORT, MCP_PORT), "pair-b": (18189, 18766), "pair-reopen": (18189, 18766)}
EQUIPMENT_MODES = ("equipment", "equipment-reopen")
MEDIA_IMPORT_MODES = ("media-imports",)
MANAGED_PORTS = {**PAIR_PORTS, **dict.fromkeys((*EQUIPMENT_MODES, *MEDIA_IMPORT_MODES), (HTTP_PORT, MCP_PORT))}


def check_port(address=ADDRESS):
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind(address)


def prepare(run, mode):
    base = run / "host"
    entry = base / "custom_nodes/isolated"
    entry.mkdir(parents=True)
    if mode == "joint":
        from tests_new.support.host.joint import stage_assets

        stage_assets(E2E / "frontend-mcp", run)
    shutil.copyfile(Path(__file__).parent / "extension/__init__.py", entry / "__init__.py")
    root = run / ".astrophoto"
    venv = HOST / ".venv"
    env = dict(os.environ, VIRTUAL_ENV=str(venv), ASTROPHOTO_DATA_HOME=str(root), ASTROPHOTO_TEST_A04="0" if mode else "1")
    env.pop("ASTROPHOTO_MCP_PORT", None)
    env.pop("ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS", None)
    env["ASTROPHOTO_TEST_LISTENER"] = "0"
    env["ASTROPHOTO_TEST_WEB"] = "1" if mode == "joint" else "0"
    env["ASTROPHOTO_TEST_PROBE"] = "1" if mode in PROBE_MODES or mode in PAIR_PORTS else "0"
    if mode in MANAGED_PORTS:
        env.update(ASTROPHOTO_TEST_LISTENER="1", ASTROPHOTO_MCP_PORT=str(MANAGED_PORTS[mode][1]))
    elif mode in ("listener", *PROBE_MODES):
        env.update(ASTROPHOTO_TEST_LISTENER="1", ASTROPHOTO_MCP_PORT=str(MCP_PORT))
    return base, env


def child_command(mode):
    return [HOST / ".venv/Scripts/python.exe", "-I", "-B", "-u", Path(__file__).with_name("verify_lifecycle.py").resolve(), "--child", mode]
