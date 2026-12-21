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

from ..core.config.mcp import (
    MCP_DEBUG,
    MCP_HOST,
    MCP_JSON_RESPONSE,
    MCP_PATH,
    MCP_SESSION_IDLE_TIMEOUT,
    UVICORN_ACCESS_LOG,
    UVICORN_LIFESPAN,
    UVICORN_LOG_CONFIG,
    UVICORN_PROXY_HEADERS,
    UVICORN_WEBSOCKETS,
    UVICORN_WORKERS,
    McpSettings,
)
from ..core.paths import checked_path
from .activity import ClientActivities
from .discovery import Catalog
from .entrypoints import register_entrypoints

GUIDE = Path(__file__).parent / "skills/astrophoto-management/SKILL.md"
ASSET_GUIDE = Path(__file__).parent / "skills/assets/SKILL.md"
NODE_TUNING_GUIDE = Path(__file__).parent / "skills/node-tuning/SKILL.md"


class GuideInvalid(Exception):
    """The bundled guide could not be loaded."""


class LocalOnly:
    def __init__(self, app: ASGIApp, settings: McpSettings) -> None:
        self.app = app
        self.authorities = [settings.authority]
        if settings.port == 80:
            self.authorities.append(MCP_HOST)
        self.origins = ["http://" + host for host in self.authorities]
        self.closing = False

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        headers = Headers(scope=scope)
        client = scope.get("client")
        hosts = headers.getlist("host")
        origins = headers.getlist("origin")
        if (
            not client
            or client[0] != MCP_HOST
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
    def __init__(self, app: ASGIApp, settings: McpSettings, ready: Callable[[], None]) -> None:
        # The outer context owns the SDK lifespan, including failed socket startup.
        self.boundary = LocalOnly(app, settings)
        super().__init__(
            _EmbeddedConfig(
                self.boundary,
                http=_EmbeddedHTTP,
                host=MCP_HOST,
                port=settings.port,
                lifespan=UVICORN_LIFESPAN,
                ws=UVICORN_WEBSOCKETS,
                proxy_headers=UVICORN_PROXY_HEADERS,
                log_config=UVICORN_LOG_CONFIG,
                access_log=UVICORN_ACCESS_LOG,
                workers=UVICORN_WORKERS,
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
        text = checked_path(GUIDE).read_text(encoding="utf-8")
        asset_text = checked_path(ASSET_GUIDE).read_text(encoding="utf-8")
        tuning_text = checked_path(NODE_TUNING_GUIDE).read_text(encoding="utf-8")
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


def build(settings: McpSettings, ready: Callable[[], None], catalog: Catalog | None = None):
    mcp = create_server(catalog)
    app = mcp.http_app(
        path=MCP_PATH,
        transport="streamable-http",
        stateless_http=False,
        json_response=MCP_JSON_RESPONSE,
        session_idle_timeout=MCP_SESSION_IDLE_TIMEOUT,
        host_origin_protection=True,
        allowed_hosts=[settings.authority],
        allowed_origins=[settings.origin],
    )
    # FastMCP reads its global debug setting. Override locally before Starlette builds middleware.
    app.debug = MCP_DEBUG
    listener = EmbeddedServer(app, settings, ready)
    mcp.add_middleware(listener.activities)
    return listener, app.lifespan(app)
