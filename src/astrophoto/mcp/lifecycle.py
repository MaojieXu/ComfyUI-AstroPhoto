"""Each application owns one listener task on its host event loop."""

import asyncio
import errno
import socket
from collections.abc import Callable, Mapping
from contextvars import Context
from typing import TYPE_CHECKING

from ..core.concurrency import run_blocking_work
from ..core.config import load_mcp_settings
from ..core.constants import DEFAULT_MCP_HOST
from ..core.errors.exceptions import StartupConfigurationError
from ..core.logging import write_fallback_message
from ..schemas.status import ListenerConfigField, ListenerError, McpDetails, McpStatus

if TYPE_CHECKING:
    from .discovery import Catalog
    from .server import EmbeddedServer


def _build_listener():
    from . import server

    return server


class Listener:
    def __init__(
        self,
        *,
        trusted_local: bool,
        port: int | None = None,
        reserved_port: int | None = None,
        catalog_factory: Callable[[], "Catalog"] | None = None,
    ) -> None:
        self.on_activity: Callable[[], None] | None = None
        self._catalog_factory = catalog_factory
        self._trusted = trusted_local
        self._reserved_port = reserved_port
        self._invalid_fields: list[ListenerConfigField] = []
        try:
            self._settings = load_mcp_settings() if port is None else load_mcp_settings(port)
        except StartupConfigurationError as exc:
            self._settings = None
            fields = (exc.details or {}).get("fields")
            if isinstance(fields, Mapping):
                allowed: tuple[ListenerConfigField, ...] = ("port", "graceful_shutdown_seconds")
                self._invalid_fields = [name for name in allowed if name in fields]
        self._task: asyncio.Task[None] | None = None
        self._server: EmbeddedServer | None = None
        self._closing = False
        self._state = McpStatus(status="stopped")
        self._ready = asyncio.Event()

    def summary(self) -> McpStatus:
        return self._state

    def details(self) -> McpDetails:
        state = self._state
        server = self._server
        config = self._settings
        error = None
        if state.reason_code == "invalid_config" and self._invalid_fields:
            error = ListenerError(code="INVALID_CONFIG", fields=self._invalid_fields)
        elif state.reason_code:
            code = state.reason_code.upper()
            error = ListenerError(code=code, port=config.port) if config else ListenerError(code=code)
        return McpDetails(
            status=state.status,
            transport="streamable_http",
            url=config.mcp_listener_url if config and state.status == "running" else None,
            recent_clients=server.activities.snapshot() if state.status == "running" and server is not None else [],
            error=error,
        )

    def start(self) -> None:
        if self._closing or (self._task and not self._task.done()):
            return
        self._state = McpStatus(status="starting")
        self._ready = asyncio.Event()
        # The listener outlives the HTTP retry request and its trace context.
        self._task = asyncio.create_task(self._serve(), name="astrophoto.mcp", context=Context())

    async def retry(self) -> None:
        if self._closing:
            return
        self.start()
        await self._ready.wait()

    def _running(self) -> None:
        if not self._closing:
            self._state = McpStatus(status="running")
            self._ready.set()

    async def _serve(self) -> None:
        reason = "startup_failed"
        try:
            if not self._trusted:
                reason = "untrusted_deployment"
                return
            if self._settings is None:
                reason = "invalid_config"
                return
            if self._settings.port == self._reserved_port:
                reason = "port_in_use"
                return
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                try:
                    sock.bind((DEFAULT_MCP_HOST, self._settings.port))
                except OSError as exc:
                    if exc.errno == errno.EADDRINUSE or getattr(exc, "winerror", None) in (10048, 10013):
                        reason = "port_in_use"
                        return
                    raise
                sock.setblocking(False)
                module = await asyncio.to_thread(_build_listener)
                catalog = (
                    await run_blocking_work(self._catalog_factory, worker_event_source="mcp") if self._catalog_factory is not None else None
                )
                if self._closing:
                    return
                try:
                    server, lifespan = module.build(self._settings, self._running, catalog)
                except module.GuideInvalid:
                    reason = "guide_invalid"
                    return
                server.activities.notify = self.on_activity
                self._server = server
                async with lifespan:
                    if self._closing:
                        return
                    try:
                        await server.serve(sockets=[sock])
                    except SystemExit as exc:
                        # Uvicorn uses sys.exit on startup failure. Never exit the host.
                        raise RuntimeError("Listener startup failed") from exc
        except Exception as exc:
            write_fallback_message(f"stage=mcp_listener exception={type(exc).__name__}")
        finally:
            self._server = None
            if not self._closing:
                if self._state.status == "running":
                    reason = "listener_exited"
                self._state = McpStatus(status="failed", reason_code=reason)
            self._ready.set()

    def stop_accepting(self) -> None:
        if self._closing:
            return
        self._closing = True
        starting = self._state.status == "starting"
        self._state = McpStatus(status="stopping")
        self._ready.set()
        if self._server:
            self._server.stop_accepting()
        if starting and self._task:
            self._task.cancel()

    async def close(self) -> None:
        self.stop_accepting()
        if self._task:
            await asyncio.shield(asyncio.gather(self._task, return_exceptions=True))
        self._state = McpStatus(status="stopped")
