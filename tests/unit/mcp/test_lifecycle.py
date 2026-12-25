"""Platform-safe socket setup and bind failure mapping for the MCP listener."""

import asyncio
import errno
from unittest.mock import MagicMock, Mock

from astrophoto.mcp import lifecycle
from astrophoto.mcp.lifecycle import McpListenerController


def test_windows_listener_socket_sets_exclusive_address_use(monkeypatch):
    listener_socket_mock = Mock()
    monkeypatch.setattr(lifecycle.sys, "platform", "win32")
    monkeypatch.setattr(lifecycle.socket, "SO_EXCLUSIVEADDRUSE", 0x300, raising=False)
    lifecycle.configure_listener_socket(listener_socket_mock)
    listener_socket_mock.setsockopt.assert_called_once_with(lifecycle.socket.SOL_SOCKET, 0x300, 1)


def test_posix_listener_socket_skips_exclusive_address_option(monkeypatch):
    listener_socket_mock = Mock()
    monkeypatch.setattr(lifecycle.sys, "platform", "linux")
    monkeypatch.delattr(lifecycle.socket, "SO_EXCLUSIVEADDRUSE", raising=False)
    lifecycle.configure_listener_socket(listener_socket_mock)
    listener_socket_mock.setsockopt.assert_not_called()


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
            configured_listener_port=18766,
        )
        try:
            await mcp_listener_controller.retry_listener_startup()
            assert mcp_listener_controller.read_listener_details().listener_startup_error.listener_error_code == "PORT_IN_USE"
            assert "private-value" not in str(mcp_listener_controller.read_listener_details())
        finally:
            await mcp_listener_controller.close_listener_controller()

    asyncio.run(verify_bind_error_mapping())
