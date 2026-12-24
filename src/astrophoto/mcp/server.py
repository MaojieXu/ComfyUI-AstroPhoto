"""Loaded at listener startup, never during host extension import."""

import socket
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path

import uvicorn
from fastmcp import FastMCP
from fastmcp.skills import Skill
from fastmcp.skills.provider import SkillCatalogProvider
from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send
from uvicorn.protocols.http.auto import AutoHTTPProtocol

from ..core.config import RuntimeMcpSettings
from ..core.constants import DEFAULT_MCP_HOST, DEFAULT_MCP_PATH
from ..core.filesystem.paths import resolve_checked_path
from .activity import ClientActivities
from .discovery import Catalog
from .entrypoints import register_entrypoints

UVICORN_ACCESS_LOG = False
GUIDE = Path(__file__).parent / "skills/astrophoto-management/SKILL.md"
ASSET_GUIDE = Path(__file__).parent / "skills/assets/SKILL.md"
NODE_TUNING_GUIDE = Path(__file__).parent / "skills/node-tuning/SKILL.md"


class GuideInvalid(Exception):
    """The bundled guide could not be loaded."""


class LocalOnly:
    def __init__(self, app: ASGIApp, settings: RuntimeMcpSettings) -> None:
        self.app = app
        self.authorities = [settings.mcp_listener_authority]
        if settings.port == 80:
            self.authorities.append(DEFAULT_MCP_HOST)
        self.origins = ["http://" + host for host in self.authorities]
        self.closing = False

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        headers = Headers(scope=scope)
        client = scope.get("client")
        hosts = headers.getlist("host")
        origins = headers.getlist("origin")
        if (
            not client
            or client[0] != DEFAULT_MCP_HOST
            or len(hosts) != 1
            or hosts[0] not in self.authorities
            or len(origins) > 1
            or (origins and origins[0] not in self.origins)
            or any(key == "forwarded" or key.startswith("x-forwarded-") for key in headers)
        ):
            await Response(status_code=403)(scope, receive, send)
            return
        if self.closing:
            await Response(status_code=503)(scope, receive, send)
            return
        await self.app(scope, receive, send)


class _EmbeddedConfig(uvicorn.Config):
    def configure_logging(self) -> None:
        # Uvicorn otherwise clears the process-wide uvicorn.access handlers even with log_config=None.
        pass


class _EmbeddedHTTP(AutoHTTPProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Both h11 and httptools derive this flag from the process logger.
        self.access_log = UVICORN_ACCESS_LOG


class EmbeddedServer(uvicorn.Server):
    """Run the local listener with the host's logging and lifespan ownership."""

    def __init__(self, app: ASGIApp, settings: RuntimeMcpSettings, ready: Callable[[], None]) -> None:
        """Prepare a single worker without proxy or WebSocket handling."""
        # The outer context owns the SDK lifespan, including failed socket startup.
        self.boundary = LocalOnly(app, settings)
        super().__init__(
            _EmbeddedConfig(
                self.boundary,
                http=_EmbeddedHTTP,
                host=DEFAULT_MCP_HOST,
                port=settings.port,
                lifespan="off",
                ws="none",
                proxy_headers=False,
                log_config=None,
                access_log=UVICORN_ACCESS_LOG,
                workers=1,
                timeout_graceful_shutdown=settings.graceful_shutdown_seconds,
            )
        )
        self.ready = ready
        self.activities = ClientActivities()

    def stop_accepting(self) -> None:
        self.boundary.closing = True
        self.activities.close()
        self.should_exit = True

    def capture_signals(self):
        return nullcontext()

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        if self.started and not self.should_exit:
            self.ready()

    async def serve(self, sockets: list[socket.socket] | None = None) -> None:
        try:
            await super().serve(sockets)
        finally:
            self.activities.close()
            # Close sockets even on an abnormal exit. Uvicorn already bounds the
            # drain; repeating wait_closed here can hang after a Windows peer reset.
            for listener in getattr(self, "servers", ()):
                listener.close()


def create_server(catalog: Catalog | None = None) -> FastMCP:
    try:
        text = resolve_checked_path(GUIDE).read_text(encoding="utf-8")
        asset_text = resolve_checked_path(ASSET_GUIDE).read_text(encoding="utf-8")
        tuning_text = resolve_checked_path(NODE_TUNING_GUIDE).read_text(encoding="utf-8")
        skill = Skill.from_files({"SKILL.md": text})
        asset_skill = Skill.from_files({"SKILL.md": asset_text})
        tuning_skill = Skill.from_files({"SKILL.md": tuning_text})
        body = text.partition("\n---\n")[2].strip()
        if skill.name != "astrophoto-management" or asset_skill.name != "astrophoto-assets" or not body:
            raise ValueError("Invalid management guide")
        if tuning_skill.name != "astrophoto-node-tuning" or not tuning_text.partition("\n---\n")[2].strip():
            raise ValueError("Invalid node tuning guide")
        guides = [skill, asset_skill, tuning_skill]
        provider = SkillCatalogProvider(guides)
    except (OSError, ValueError) as exc:
        raise GuideInvalid from exc
    server = FastMCP("AstroPhoto", auth=None, on_duplicate="error", mask_error_details=True)
    server.add_provider(provider)
    register_entrypoints(server, catalog if catalog is not None else Catalog({}, ()), body)
    return server


def build(settings: RuntimeMcpSettings, ready: Callable[[], None], catalog: Catalog | None = None):
    """Return the local listener and its separately managed SDK lifespan."""
    mcp = create_server(catalog)
    app = mcp.http_app(
        path=DEFAULT_MCP_PATH,
        transport="streamable-http",
        stateless_http=False,
        json_response=False,
        session_idle_timeout="auto",
        host_origin_protection=True,
        allowed_hosts=[settings.mcp_listener_authority],
        allowed_origins=[settings.mcp_listener_origin],
    )
    # FastMCP reads its global debug setting. Override locally before Starlette builds middleware.
    app.debug = False
    listener = EmbeddedServer(app, settings, ready)
    mcp.add_middleware(listener.activities)
    return listener, app.lifespan(app)
