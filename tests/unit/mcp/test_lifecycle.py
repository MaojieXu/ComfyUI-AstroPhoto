"""Platform-safe socket setup and bind failure mapping for the MCP listener."""

import asyncio
import errno
import socket
import sys
from unittest.mock import MagicMock, Mock

import pytest

from astrophoto.core.config import McpStartupConfiguration
from astrophoto.mcp import lifecycle
from astrophoto.mcp.lifecycle import McpListenerController


@pytest.mark.skipif(sys.platform != "win32", reason="Windows socket ownership")
def test_windows_listener_socket_reserves_its_address():
    """Prevent a second local listener from taking over the reserved port."""
    with socket.socket() as reserved_listener_socket, socket.socket() as competing_listener_socket:
        lifecycle.configure_listener_socket(reserved_listener_socket)
        reserved_listener_socket.bind(("127.0.0.1", 0))
        competing_listener_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        with pytest.raises(OSError):
            competing_listener_socket.bind(reserved_listener_socket.getsockname())


def test_posix_listener_bind_conflict_maps_to_port_in_use(monkeypatch):
    listener_socket_mock = MagicMock()
    listener_socket_mock.__enter__.return_value = listener_socket_mock
    listener_socket_mock.bind.side_effect = OSError(errno.EADDRINUSE, "private-value")

    async def verify_bind_error_mapping():
        """Check an address-in-use bind error becomes PORT_IN_USE."""
        monkeypatch.setattr(lifecycle.sys, "platform", "linux")
        monkeypatch.setattr(
            lifecycle.socket,
            "socket",
            Mock(return_value=listener_socket_mock),
        )
        mcp_listener_controller = McpListenerController(
            is_trusted_local=True,
            mcp_startup_configuration=McpStartupConfiguration.load_startup_configuration(18766),
        )
        try:
            await mcp_listener_controller.retry_listener_startup()
            assert mcp_listener_controller.read_listener_details().listener_startup_error.listener_error_code == "PORT_IN_USE"
            assert "private-value" not in str(mcp_listener_controller.read_listener_details())
        finally:
            await mcp_listener_controller.close_listener_controller()

    asyncio.run(verify_bind_error_mapping())
