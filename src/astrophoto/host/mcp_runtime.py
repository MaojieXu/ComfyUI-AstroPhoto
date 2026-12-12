"""Lifecycle of the local MCP listener owned by one ComfyUI runtime."""

import asyncio
import logging
import os
import socket
import sys
from collections.abc import Callable
from pathlib import Path
from ipaddress import ip_address
from contextlib import nullcontext

from aiohttp import web
from pydantic import ValidationError

from ..api.contract import RouteSpec
from ..api.dispatch import note_native_failure
from ..api.security import direct_local_request
from ..equipment.http_errors import validation_error as equipment_validation_error
from ..equipment.schemas import NameLookup

logger = logging.getLogger(__name__)


def make_event_sink(log):
    """Adapt typed MCP events to the host's one diagnostic writer."""
    def sink(record):
        if not isinstance(record, dict):
            return
        name = record.get("event_name")
        phase = record.get("phase")
        if not isinstance(name, str) or not isinstance(phase, str):
            return
        attrs = record.get("attrs") if isinstance(record.get("attrs"), dict) else {}
        ids = record.get("ids") if isinstance(record.get("ids"), dict) else {}
        return log.record(
            name, phase, source=record.get("source"), outcome=record.get("outcome"),
            stage=record.get("stage"), reason_code=record.get("reason_code"),
            error_code=record.get("error_code"), failure_role=record.get("failure_role"),
            duration_ms=record.get("duration_ms"),
            attrs=attrs, initiator="system" if name == "mcp.server" else "agent",
            user_visible=name != "mcp.server", **ids)
    return sink
def _mcp_port() -> int:
    value = os.environ.get("ASTROPHOTO_MCP_PORT")
    if not value:
        return 8765
    if not value.isdigit():
        raise ValueError(f"ASTROPHOTO_MCP_PORT must be a port number, got {value!r}")
    return int(value)


# Default port; ASTROPHOTO_MCP_PORT lets parallel hosts serve different data roots on one machine.
MCP_PORT = _mcp_port()
MCP_URL = f"http://127.0.0.1:{MCP_PORT}/mcp"


def _powershell_repair_command(executable, requirements):
    def quote(value):
        value = str(value)
        if not value or any(char in value for char in "\0\r\n"):
            raise ValueError("Invalid path for PowerShell command")
        return "'" + value.replace("'", "''") + "'"

    return f"& {quote(executable)} -m pip install -r {quote(requirements)}"


class LocalOnly:
    """Reject DNS rebinding, browser origins and forwarded requests at the listener."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = scope.get("headers", [])
            hosts = [v for k, v in headers if k.lower() == b"host"]
            forbidden = any(k.lower() in {b"origin", b"forwarded"} or k.lower().startswith(b"x-forwarded-")
                            or k.lower() == b"sec-fetch-site" for k, _ in headers)
            peer = scope.get("client")
            try:
                valid_peer = peer is not None and ip_address(peer[0]).is_loopback
            except ValueError:
                valid_peer = False
            if hosts != [f"127.0.0.1:{MCP_PORT}".encode()] or forbidden or not valid_peer:
                await send({"type": "http.response.start", "status": 403, "headers": []})
                await send({"type": "http.response.body", "body": b"Forbidden"})
                return
        await self.app(scope, receive, send)


def equipment_lookup(runtime):
    """Read one device by name from this host's live storage, as the MCP equipment_get source."""

    def resolve(instance_id: str, name: str) -> dict | None:
        # Hold the lease inside the worker so cancelling the await cannot release it early.
        with runtime.lifecycle.storage_request() as storage:
            if storage is None or instance_id != storage.workspaces.instance_id:
                return None
            try:
                validated_name = NameLookup(name=name).name
            except ValidationError as exc:
                raise equipment_validation_error(exc, "body") from None
            return storage.equipment.resolve_name(validated_name)

    async def lookup(instance_id: str, name: str) -> dict | None:
        return await asyncio.to_thread(resolve, instance_id, name)

    return lookup


class McpRuntime:
    def __init__(self, host_url, host_instance_id, *, allowed=True, event_sink=None, route_prefix=None,
                 on_started: Callable[[], bool] | None = None, equipment_lookup=None):
        self.host_url = host_url
        self.host_instance_id = host_instance_id
        self.equipment_lookup = equipment_lookup
        self.allowed = allowed
        self.event_sink = event_sink
        self._on_started = on_started
        self.route_prefix = route_prefix
        self.phase = "stopped"
        self.error = None
        self.connections = None
        self._task = None
        self._server = None
        self._lock = asyncio.Lock()

    def _listener_event(self, phase, step, *, outcome=None, error=None, reason=None):
        if self.event_sink is None:
            return None
        try:
            return self.event_sink({
                "source": "mcp.server", "event_name": "mcp.server", "phase": phase, "outcome": outcome,
                "error_code": error, "stage": step if error else None, "reason_code": reason,
                "failure_role": "primary" if error else None, "attrs": {"step": step},
            })
        except Exception:
            logger.exception("Could not enqueue the MCP listener state")
            return None

    def _fail_listener(self, code, message, stage, reason):
        self.phase = "failed"
        self.error = {"code": code, "message": message, "stage": stage, "reason_code": reason}
        return self._listener_event("finished", stage, outcome="failed", error=code, reason=reason)

    def _application_event(self, event):
        # The listener owns its lifecycle even if the application never starts.
        if self.event_sink is not None and event.get("event_name") != "mcp.server":
            return self.event_sink(event)
        return None

    def snapshot(self):
        return {"status": self.phase, "url": MCP_URL, "error": self.error,
                "connections": self.connections.snapshot() if self.connections else [],
                "canvas_changes": self.connections.canvas_changes() if self.connections else []}

    async def start(self):
        async with self._lock:
            if self._task and not self._task.done():
                return self.snapshot()
            if not self.allowed:
                self._fail_listener("HOST_NOT_LOCAL", "Use a local, single-user ComfyUI host without TLS or CORS.",
                                    "configure_listener", "mcp_host_policy_rejected")
                return self.snapshot()
            if not self.host_url:
                self._fail_listener("HOST_URL_UNAVAILABLE", "The ComfyUI listen address or port is unavailable.",
                                    "resolve_host_address", "mcp_host_address_missing")
                return self.snapshot()
            self.phase, self.error = "starting", None
            sock = None
            stage = "load_listener_dependencies"
            try:
                import uvicorn
                from astrophoto.mcp.server import create_http_app
                from astrophoto.mcp.runtime.connections import ConnectionRegistry

                stage = "create_application"
                self.connections = ConnectionRegistry()
                app = create_http_app(self.host_url, self.host_instance_id, self.connections,
                                      route_prefix=self.route_prefix, event_sink=self._application_event,
                                      equipment_lookup=self.equipment_lookup)
                stage = "bind_listener"
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                sock.bind(("127.0.0.1", MCP_PORT))
                sock.listen(socket.SOMAXCONN)
                sock.setblocking(False)
                config = uvicorn.Config(LocalOnly(app), log_config=None, lifespan="on", access_log=False,
                                        timeout_graceful_shutdown=5)
                server = uvicorn.Server(config)
                server.capture_signals = nullcontext
                self._server = server
                self._task = asyncio.create_task(self._serve(server, sock))
            except Exception as exc:
                if sock is not None:
                    sock.close()
                code = "PORT_IN_USE" if isinstance(exc, OSError) and exc.errno in {98, 48, 10048} else "START_FAILED"
                if isinstance(exc, (ImportError, ModuleNotFoundError)):
                    code = "DEPENDENCY_MISSING"
                    if isinstance(exc, ModuleNotFoundError) and (exc.name or "").startswith("astrophoto.mcp"):
                        code = "CODE_MISSING"
                reason = {"PORT_IN_USE": "mcp_port_in_use", "DEPENDENCY_MISSING": "mcp_dependency_missing",
                          "CODE_MISSING": "mcp_code_missing"}.get(code, "mcp_start_failed")
                recorded = self._fail_listener(code, str(exc), stage, reason)
                requirements = Path(__file__).resolve().parents[3] / "requirements.txt"
                if code == "DEPENDENCY_MISSING" and os.name == "nt" and requirements.is_file() and sys.executable:
                    try:
                        self.error["repair_command"] = _powershell_repair_command(sys.executable, requirements)
                    except ValueError:
                        logger.warning("Cannot construct the MCP dependency repair command")
                if not recorded:
                    logger.exception("Could not start AstroPhoto MCP listener")
            return self.snapshot()

    async def _serve(self, server, sock):
        async def serve():
            try:
                await server.serve(sockets=[sock])
            except SystemExit as exc:
                # Uvicorn uses process exit for startup failure when run as a CLI.
                raise RuntimeError("The MCP application could not start") from exc

        task = asyncio.create_task(serve())
        try:
            while not server.started and not task.done():
                await asyncio.sleep(0.01)
            if server.started and self.phase == "starting":
                self.phase = "running"
                if self._on_started is not None:
                    self._on_started()
            await task
            if self.phase != "stopping":
                if server.started:
                    self._fail_listener("SERVER_STOPPED", "MCP listener stopped unexpectedly.",
                                        "serve_listener", "mcp_listener_stopped")
                else:
                    self._fail_listener("START_FAILED", "MCP application stopped before accepting connections.",
                                        "start_listener", "mcp_start_failed")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if not self._fail_listener("START_FAILED", str(exc), "serve_listener", "mcp_start_failed"):
                logger.exception("AstroPhoto MCP listener failed")
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            sock.close()
            if self.phase == "stopping":
                self.phase = "stopped"

    async def close(self):
        async with self._lock:
            task = self._task
            if task and not task.done():
                self.phase = "stopping"
                self._server.should_exit = True
                await task
            self._task = self._server = None


def routes(runtime):
    async def status(request):
        if not direct_local_request(request, runtime):
            note_native_failure(request, "UNAUTHORIZED_STORAGE_OPERATION", "authorize", "authorize")
            return web.json_response({"error": "UNAUTHORIZED"}, status=403)
        return web.json_response(runtime.mcp.snapshot(), headers={"Cache-Control": "no-store"})

    async def retry(request):
        if (not direct_local_request(request, runtime) or request.headers.get("X-AstroPhoto-Agent") == "1"
                or request.headers.get("Sec-Fetch-Site") != "same-origin"):
            note_native_failure(request, "UNAUTHORIZED_STORAGE_OPERATION", "authorize", "authorize")
            return web.json_response({"error": "UNAUTHORIZED"}, status=403)
        return web.json_response(await runtime.mcp.start(), headers={"Cache-Control": "no-store"})

    return [
        RouteSpec("GET", "/mcp", status, 200, group="mcp", auth="public", native=True,
                  requires_storage=False, quiet=True),
        RouteSpec("POST", "/mcp/retry", retry, 200, group="mcp", auth="public", native=True,
                  requires_storage=False),
    ]

