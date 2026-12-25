"""Each application owns one listener task on its host event loop."""

from __future__ import annotations

import asyncio
import errno
import socket
import sys
from collections.abc import Callable, Mapping
from contextvars import Context
from typing import TYPE_CHECKING

from ..core.concurrency import run_blocking_work
from ..core.config import load_mcp_settings
from ..core.constants import DEFAULT_MCP_HOST
from ..core.errors.exceptions import StartupConfigurationError
from ..core.logging import write_fallback_message
from ..schemas.status import (
    ListenerConfigurationFieldName,
    McpListenerDetailsResponse,
    McpListenerStartupError,
    McpListenerStatus,
)

WINDOWS_LISTENER_BIND_FAILURE_CODES = (10048, 10013)

if TYPE_CHECKING:
    from .discovery import PublicOperationCatalog
    from .server import EmbeddedMcpServer


def load_server_module():
    """Import the embedded MCP server module lazily."""
    from . import server

    return server


def configure_listener_socket(mcp_listener_socket: socket.socket) -> None:
    """Apply platform-specific exclusive binding to an MCP listener socket.

    Args:
        mcp_listener_socket: Unbound TCP socket used for the MCP listener.
    """
    if sys.platform == "win32":
        mcp_listener_socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)


class McpListenerController:
    """Own one MCP listener task and its configuration snapshot."""

    def __init__(
        self,
        *,
        is_trusted_local: bool,
        configured_listener_port: int | None = None,
        reserved_listener_port: int | None = None,
        operation_catalog_factory: Callable[[], PublicOperationCatalog] | None = None,
    ) -> None:
        """Initialize listener state from the runtime configuration.

        Args:
            is_trusted_local: Whether the host deployment is trusted and local.
            configured_listener_port: Optional explicit listener port override.
            reserved_listener_port: Optional port already reserved by the host.
            operation_catalog_factory: Optional operation catalog factory for startup.
        """
        self.on_activity_callback: Callable[[], None] | None = None
        self._operation_catalog_factory = operation_catalog_factory
        self._is_trusted_local = is_trusted_local
        self._reserved_listener_port = reserved_listener_port
        self._invalid_config_fields: list[ListenerConfigurationFieldName] = []
        try:
            self._mcp_runtime_settings = (
                load_mcp_settings() if configured_listener_port is None else load_mcp_settings(configured_listener_port)
            )
        except StartupConfigurationError as startup_configuration_error:
            self._mcp_runtime_settings = None
            validation_error_fields = (startup_configuration_error.public_error_details or {}).get("fields")
            if isinstance(validation_error_fields, Mapping):
                allowed_config_fields: tuple[ListenerConfigurationFieldName, ...] = (
                    "port",
                    "graceful_shutdown_seconds",
                )
                self._invalid_config_fields = [
                    config_field_name for config_field_name in allowed_config_fields if config_field_name in validation_error_fields
                ]
        self._listener_runtime_task: asyncio.Task[None] | None = None
        self._embedded_mcp_server: EmbeddedMcpServer | None = None
        self._is_listener_closing = False
        self._current_listener_status = McpListenerStatus(listener_lifecycle_status="stopped")
        self._listener_ready_event = asyncio.Event()

    def read_listener_summary(self) -> McpListenerStatus:
        """Return the latest listener status snapshot."""
        return self._current_listener_status

    def read_listener_details(self) -> McpListenerDetailsResponse:
        """Return public listener details including recent client activity."""
        current_listener_status = self._current_listener_status
        embedded_mcp_server = self._embedded_mcp_server
        runtime_mcp_settings = self._mcp_runtime_settings
        listener_error_payload = None
        if current_listener_status.listener_reason_code == "invalid_config" and self._invalid_config_fields:
            listener_error_payload = McpListenerStartupError(
                listener_error_code="INVALID_CONFIG",
                invalid_configuration_fields=self._invalid_config_fields,
            )
        elif current_listener_status.listener_reason_code:
            listener_error_code = current_listener_status.listener_reason_code.upper()
            listener_error_payload = (
                McpListenerStartupError(
                    listener_error_code=listener_error_code,
                    mcp_listener_port=runtime_mcp_settings.mcp_listener_port,
                )
                if runtime_mcp_settings
                else McpListenerStartupError(listener_error_code=listener_error_code)
            )
        return McpListenerDetailsResponse(
            listener_lifecycle_status=current_listener_status.listener_lifecycle_status,
            listener_transport_protocol="streamable_http",
            listener_service_url=(
                runtime_mcp_settings.mcp_listener_url
                if runtime_mcp_settings and current_listener_status.listener_lifecycle_status == "running"
                else None
            ),
            recent_client_activities=(
                embedded_mcp_server.client_activity_registry.read_activity_snapshot()
                if current_listener_status.listener_lifecycle_status == "running" and embedded_mcp_server is not None
                else []
            ),
            listener_startup_error=listener_error_payload,
        )

    def start_listener_task(self) -> None:
        """Start one listener task when none is active."""
        if self._is_listener_closing or (self._listener_runtime_task and not self._listener_runtime_task.done()):
            return
        self._current_listener_status = McpListenerStatus(listener_lifecycle_status="starting")
        self._listener_ready_event = asyncio.Event()
        # The listener outlives the HTTP retry request and its trace context.
        self._listener_runtime_task = asyncio.create_task(
            self.run_listener_lifetime(),
            name="astrophoto.mcp",
            context=Context(),
        )

    async def retry_listener_startup(self) -> None:
        """Start the listener if needed and wait for this attempt to settle."""
        if self._is_listener_closing:
            return
        self.start_listener_task()
        await self._listener_ready_event.wait()

    def _mark_listener_running(self) -> None:
        """Publish the running status after successful startup."""
        if not self._is_listener_closing:
            self._current_listener_status = McpListenerStatus(listener_lifecycle_status="running")
            self._listener_ready_event.set()

    async def run_listener_lifetime(self) -> None:
        """Bind, serve and release one listener lifetime."""
        listener_failure_reason = "startup_failed"
        try:
            if not self._is_trusted_local:
                listener_failure_reason = "untrusted_deployment"
                return
            if self._mcp_runtime_settings is None:
                listener_failure_reason = "invalid_config"
                return
            if self._mcp_runtime_settings.mcp_listener_port == self._reserved_listener_port:
                listener_failure_reason = "port_in_use"
                return
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as bound_listener_socket:
                configure_listener_socket(bound_listener_socket)
                try:
                    bound_listener_socket.bind((DEFAULT_MCP_HOST, self._mcp_runtime_settings.mcp_listener_port))
                except OSError as socket_bind_error:
                    if socket_bind_error.errno == errno.EADDRINUSE or getattr(
                        socket_bind_error, "winerror", None
                    ) in WINDOWS_LISTENER_BIND_FAILURE_CODES:
                        listener_failure_reason = "port_in_use"
                        return
                    raise
                bound_listener_socket.setblocking(False)
                mcp_server_module = await asyncio.to_thread(load_server_module)
                declared_operation_catalog = (
                    await run_blocking_work(
                        self._operation_catalog_factory,
                        worker_event_source="mcp",
                    )
                    if self._operation_catalog_factory is not None
                    else None
                )
                if self._is_listener_closing:
                    return
                try:
                    embedded_mcp_server, sdk_lifespan_context = mcp_server_module.build_listener_runtime(
                        self._mcp_runtime_settings,
                        self._mark_listener_running,
                        declared_operation_catalog,
                    )
                except mcp_server_module.BundledGuideInvalidError:
                    listener_failure_reason = "guide_invalid"
                    return
                embedded_mcp_server.client_activity_registry.activity_notify_callback = self.on_activity_callback
                self._embedded_mcp_server = embedded_mcp_server
                async with sdk_lifespan_context:
                    if self._is_listener_closing:
                        return
                    try:
                        await embedded_mcp_server.serve(sockets=[bound_listener_socket])
                    except SystemExit as system_exit_error:
                        # Uvicorn uses sys.exit on startup failure. Never exit the host.
                        raise RuntimeError("Listener startup failed") from system_exit_error
        except Exception as listener_failure_error:
            write_fallback_message(f"stage=mcp_listener exception={type(listener_failure_error).__name__}")
        finally:
            self._embedded_mcp_server = None
            if not self._is_listener_closing:
                if self._current_listener_status.listener_lifecycle_status == "running":
                    listener_failure_reason = "listener_exited"
                self._current_listener_status = McpListenerStatus(
                    listener_lifecycle_status="failed",
                    listener_reason_code=listener_failure_reason,
                )
            self._listener_ready_event.set()

    def stop_listener_admission(self) -> None:
        """Stop admitting new listener work while closing active resources."""
        if self._is_listener_closing:
            return
        self._is_listener_closing = True
        is_listener_starting = self._current_listener_status.listener_lifecycle_status == "starting"
        self._current_listener_status = McpListenerStatus(listener_lifecycle_status="stopping")
        self._listener_ready_event.set()
        if self._embedded_mcp_server:
            self._embedded_mcp_server.stop_accepting_requests()
        if is_listener_starting and self._listener_runtime_task:
            self._listener_runtime_task.cancel()

    async def close_listener_controller(self) -> None:
        """Stop admission and await release of the owned listener task."""
        self.stop_listener_admission()
        if self._listener_runtime_task:
            await asyncio.shield(asyncio.gather(self._listener_runtime_task, return_exceptions=True))
        self._current_listener_status = McpListenerStatus(listener_lifecycle_status="stopped")
