"""Dedicated real-host fixtures. Never use the development data home."""

import os
import shutil
import socket
from pathlib import Path

REPOSITORY_ROOT_PATH = Path(__file__).resolve().parents[3]
COMFYUI_HOST_ROOT_PATH = REPOSITORY_ROOT_PATH.parents[1]
LOOPBACK_HOST_ADDRESS = "127.0.0.1"
HTTP_LISTENER_PORT = 18188
MCP_LISTENER_PORT = 8766
HTTP_LISTENER_ADDRESS = (LOOPBACK_HOST_ADDRESS, HTTP_LISTENER_PORT)
MCP_LISTENER_URL = f"http://{LOOPBACK_HOST_ADDRESS}:{MCP_LISTENER_PORT}/mcp"
END_TO_END_ARTIFACT_ROOT = REPOSITORY_ROOT_PATH / ".artifact/tests/e2e"
PROBE_HOST_SCENARIOS = ("probe", "joint")
WINDOW_HOST_SCENARIOS = ("status", "window", *PROBE_HOST_SCENARIOS)
PAIRED_HOST_PORT_MAPPING = {"pair-a": (HTTP_LISTENER_PORT, MCP_LISTENER_PORT), "pair-b": (18189, 18766), "pair-reopen": (18189, 18766)}
EQUIPMENT_HOST_SCENARIOS = ("equipment", "equipment-reopen")
MEDIA_IMPORT_HOST_SCENARIOS = ("media-imports",)
MANAGED_HOST_PORT_MAPPING = {**PAIRED_HOST_PORT_MAPPING, **dict.fromkeys((*EQUIPMENT_HOST_SCENARIOS, *MEDIA_IMPORT_HOST_SCENARIOS), (HTTP_LISTENER_PORT, MCP_LISTENER_PORT))}


def validate_loopback_port_available(port_listener_address=HTTP_LISTENER_ADDRESS):
    """Verify one loopback listener address is currently available.

    Args:
        port_listener_address: Loopback host and port tuple to bind exclusively.
    """
    with socket.socket() as loopback_socket_object:
        loopback_socket_object.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        loopback_socket_object.bind(port_listener_address)


def prepare_isolated_host_fixture(run_root_path, host_test_mode):
    """Prepare isolated host files and environment for one test mode.

    Args:
        run_root_path: Dedicated artifact run directory owned by one host process.
        host_test_mode: Named isolated host scenario selecting listener and test extension settings.

    Returns:
        Host base path and child process environment mapping.
    """
    host_base_path = run_root_path / "host"
    extension_entry_path = host_base_path / "custom_nodes/isolated"
    extension_entry_path.mkdir(parents=True)
    if host_test_mode == "joint":
        from tests.support.host.joint import stage_frontend_assets

        stage_frontend_assets(END_TO_END_ARTIFACT_ROOT / "frontend-mcp", run_root_path)
    shutil.copyfile(Path(__file__).parent / "extension/__init__.py", extension_entry_path / "__init__.py")
    isolated_data_root_path = run_root_path / ".astrophoto"
    host_virtual_environment_path = COMFYUI_HOST_ROOT_PATH / ".venv"
    host_environment_map = dict(
        os.environ,
        VIRTUAL_ENV=str(host_virtual_environment_path),
        ASTROPHOTO_DATA_HOME=str(isolated_data_root_path),
        ASTROPHOTO_TEST_A04="0" if host_test_mode else "1",
    )
    host_environment_map.pop("ASTROPHOTO_MCP_PORT", None)
    host_environment_map.pop("ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS", None)
    host_environment_map["ASTROPHOTO_TEST_LISTENER"] = "0"
    host_environment_map["ASTROPHOTO_TEST_WEB"] = "1" if host_test_mode == "joint" else "0"
    host_environment_map["ASTROPHOTO_TEST_PROBE"] = "1" if host_test_mode in PROBE_HOST_SCENARIOS or host_test_mode in PAIRED_HOST_PORT_MAPPING else "0"
    if host_test_mode in MANAGED_HOST_PORT_MAPPING:
        host_environment_map.update(
            ASTROPHOTO_TEST_LISTENER="1",
            ASTROPHOTO_MCP_PORT=str(MANAGED_HOST_PORT_MAPPING[host_test_mode][1]),
        )
    elif host_test_mode in ("listener", *PROBE_HOST_SCENARIOS):
        host_environment_map.update(
            ASTROPHOTO_TEST_LISTENER="1",
            ASTROPHOTO_MCP_PORT=str(MCP_LISTENER_PORT),
        )
    return host_base_path, host_environment_map


def build_lifecycle_child_command(child_host_mode):
    """Build the isolated host lifecycle child process command.

    Args:
        child_host_mode: Named isolated host scenario passed to the lifecycle verifier.

    Returns:
        Argument vector invoking the host environment Python and lifecycle verifier.
    """
    return [
        COMFYUI_HOST_ROOT_PATH / ".venv/Scripts/python.exe",
        "-I",
        "-B",
        "-u",
        Path(__file__).with_name("verify_lifecycle.py").resolve(),
        "--child",
        child_host_mode,
    ]
