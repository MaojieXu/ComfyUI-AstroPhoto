"""Loaded at listener startup, never during host extension import."""

import socket
from collections.abc import Callable, Mapping
from contextlib import AbstractAsyncContextManager, nullcontext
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
from .activity import ClientActivityRegistry
from .discovery import PublicOperationCatalog
from .entrypoints import register_public_entrypoints

IS_UVICORN_ACCESS_LOG_ENABLED = False
MANAGEMENT_GUIDE_PATH = Path(__file__).parent / "skills/astrophoto-management/SKILL.md"
ASSET_GUIDE_PATH = Path(__file__).parent / "skills/assets/SKILL.md"
NODE_TUNING_GUIDE_PATH = Path(__file__).parent / "skills/node-tuning/SKILL.md"
WORKFLOW_BUILDING_GUIDE_PATH = Path(__file__).parent / "skills/workflow-building/SKILL.md"


class BundledGuideInvalidError(Exception):
    """The bundled guide could not be loaded."""


def validate_guide_body(guide_document_text: str, expected_skill_name: str, parsed_skill_document: Skill) -> str:
    """Validate one bundled guide and return its non-empty Markdown body.

    Args:
        guide_document_text: Raw bundled Markdown document.
        expected_skill_name: Required skill name declared by the guide front matter.
        parsed_skill_document: Parsed FastMCP skill document.

    Returns:
        Non-empty document body after front matter.

    Raises:
        ValueError: If the skill identity differs or the body is empty.
    """
    guide_body_text = guide_document_text.partition("\n---\n")[2].strip()
    if parsed_skill_document.name != expected_skill_name or not guide_body_text:
        raise ValueError(f"Invalid bundled guide: {expected_skill_name}")
    return guide_body_text


class LocalOnlyRequestFilter:
    """Reject requests that do not originate from the local listener authority."""

    def __init__(self, downstream_asgi_app: ASGIApp, runtime_mcp_settings: RuntimeMcpSettings) -> None:
        """Prepare host and origin validation for the local MCP listener.

        Args:
            downstream_asgi_app: Guarded ASGI application invoked after validation.
            runtime_mcp_settings: Effective MCP listener settings.
        """
        self.downstream_asgi_app = downstream_asgi_app
        self.allowed_listener_authorities = [runtime_mcp_settings.mcp_listener_authority]
        if runtime_mcp_settings.mcp_listener_port == 80:
            self.allowed_listener_authorities.append(DEFAULT_MCP_HOST)
        self.allowed_request_origins = ["http://" + listener_host_name for listener_host_name in self.allowed_listener_authorities]
        self.is_listener_closing = False

    async def __call__(
        self,
        connection_scope_record: Scope,
        asgi_receive_callback: Receive,
        asgi_send_callback: Send,
    ) -> None:
        """Validate request authority and delegate to the downstream ASGI application.

        Args:
            connection_scope_record: Incoming ASGI connection scope.
            asgi_receive_callback: Callback used to read incoming request events.
            asgi_send_callback: Callback used to send response events.
        """
        incoming_request_headers = Headers(scope=connection_scope_record)
        socket_client_address = connection_scope_record.get("client")
        host_header_values = incoming_request_headers.getlist("host")
        origin_header_values = incoming_request_headers.getlist("origin")
        if (
            not socket_client_address
            or socket_client_address[0] != DEFAULT_MCP_HOST
            or len(host_header_values) != 1
            or host_header_values[0] not in self.allowed_listener_authorities
            or len(origin_header_values) > 1
            or (origin_header_values and origin_header_values[0] not in self.allowed_request_origins)
            or any(
                request_header_name == "forwarded" or request_header_name.startswith("x-forwarded-")
                for request_header_name in incoming_request_headers
            )
        ):
            await Response(status_code=403)(
                connection_scope_record,
                asgi_receive_callback,
                asgi_send_callback,
            )
            return
        if self.is_listener_closing:
            await Response(status_code=503)(
                connection_scope_record,
                asgi_receive_callback,
                asgi_send_callback,
            )
            return
        await self.downstream_asgi_app(
            connection_scope_record,
            asgi_receive_callback,
            asgi_send_callback,
        )


class _EmbeddedUvicornConfig(uvicorn.Config):
    """Use Uvicorn without altering process-wide logging handlers."""

    def configure_logging(self) -> None:
        """Keep process-wide Uvicorn access logging configuration unchanged."""
        # Uvicorn otherwise clears the process-wide uvicorn.access handlers even with log_config=None.
        pass


class _EmbeddedHttpProtocol(AutoHTTPProtocol):
    """Keep HTTP protocol access logging disabled for the embedded server."""

    def __init__(self, *protocol_initialization_arguments, **protocol_initialization_keywords) -> None:
        """Initialize the protocol while preserving the local access-log policy.

        Args:
            protocol_initialization_arguments: Positional arguments forwarded to Uvicorn.
            protocol_initialization_keywords: Keyword arguments forwarded to Uvicorn.
        """
        super().__init__(*protocol_initialization_arguments, **protocol_initialization_keywords)
        # Both h11 and httptools derive this flag from the process logger.
        # Uvicorn owns this public instance attribute; keep its upstream spelling.
        self.__dict__["access_log"] = IS_UVICORN_ACCESS_LOG_ENABLED


class EmbeddedMcpServer(uvicorn.Server):
    """Run the local MCP listener with host-owned logging and lifespan."""

    def __init__(
        self,
        guarded_asgi_application: ASGIApp,
        runtime_mcp_settings: RuntimeMcpSettings,
        server_readiness_callback: Callable[[], None],
    ) -> None:
        """Prepare one Uvicorn server without proxy or WebSocket handling.

        Args:
            guarded_asgi_application: Filtered ASGI application to serve.
            runtime_mcp_settings: Listener host, port and shutdown settings.
            server_readiness_callback: Callback invoked once the server is ready.
        """
        # The outer context owns the SDK lifespan, including failed socket startup.
        self.local_request_filter = LocalOnlyRequestFilter(
            guarded_asgi_application,
            runtime_mcp_settings,
        )
        super().__init__(
            _EmbeddedUvicornConfig(
                self.local_request_filter,
                http=_EmbeddedHttpProtocol,
                host=DEFAULT_MCP_HOST,
                port=runtime_mcp_settings.mcp_listener_port,
                lifespan="off",
                ws="none",
                proxy_headers=False,
                log_config=None,
                access_log=IS_UVICORN_ACCESS_LOG_ENABLED,
                workers=1,
                timeout_graceful_shutdown=runtime_mcp_settings.graceful_shutdown_seconds,
            )
        )
        self.server_readiness_callback = server_readiness_callback
        self.client_activity_registry = ClientActivityRegistry()

    def stop_accepting_requests(self) -> None:
        """Prevent new requests from entering the local MCP listener."""
        self.local_request_filter.is_listener_closing = True
        self.client_activity_registry.close_activity_tracker()
        # Uvicorn owns this public instance attribute; keep its upstream spelling.
        self.__dict__["should_exit"] = True

    def capture_signals(self) -> nullcontext[None]:
        """Keep signal handling under the owning application."""
        return nullcontext()

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        """Start the server and notify readiness once it is running.

        Args:
            sockets: Optional pre-bound listener sockets supplied by the controller.
        """
        await super().startup(sockets)
        if self.started and not self.should_exit:
            self.server_readiness_callback()

    async def serve(self, sockets: list[socket.socket] | None = None) -> None:
        """Serve until shutdown and close listener sockets on every exit.

        Args:
            sockets: Optional pre-bound listener sockets supplied by the controller.
        """
        try:
            await super().serve(sockets)
        finally:
            self.client_activity_registry.close_activity_tracker()
            # Close sockets even on an abnormal exit. Uvicorn already bounds the
            # drain; repeating wait_closed here can hang after a Windows peer reset.
            for uvicorn_listener_server in getattr(self, "servers", ()):
                uvicorn_listener_server.close()


def create_mcp_server(
    declared_operation_catalog: PublicOperationCatalog | None = None,
) -> FastMCP:
    """Create a FastMCP server with bundled guides and public entrypoints.

    Args:
        declared_operation_catalog: Optional preassembled operation catalog.

    Returns:
        Configured FastMCP server exposing the four public tools.
    """
    try:
        guide_paths_by_name = {
            "astrophoto-management": MANAGEMENT_GUIDE_PATH,
            "astrophoto-assets": ASSET_GUIDE_PATH,
            "astrophoto-node-tuning": NODE_TUNING_GUIDE_PATH,
            "astrophoto-workflow-building": WORKFLOW_BUILDING_GUIDE_PATH,
        }
        guide_texts_by_name = {
            expected_skill_name: resolve_checked_path(bundled_guide_path).read_text(encoding="utf-8")
            for expected_skill_name, bundled_guide_path in guide_paths_by_name.items()
        }
        parsed_skills_by_name = {
            expected_skill_name: Skill.from_files({"SKILL.md": guide_document_text})
            for expected_skill_name, guide_document_text in guide_texts_by_name.items()
        }
        guide_bodies_by_name = {
            expected_skill_name: validate_guide_body(guide_texts_by_name[expected_skill_name], expected_skill_name, parsed_skill_document)
            for expected_skill_name, parsed_skill_document in parsed_skills_by_name.items()
        }
        skill_catalog_provider = SkillCatalogProvider(list(parsed_skills_by_name.values()))
    except (OSError, ValueError) as guide_loading_error:
        raise BundledGuideInvalidError from guide_loading_error
    mcp_server_instance = FastMCP(
        "AstroPhoto",
        auth=None,
        on_duplicate="error",
        mask_error_details=True,
    )
    mcp_server_instance.add_provider(skill_catalog_provider)
    active_operation_catalog = declared_operation_catalog if declared_operation_catalog is not None else PublicOperationCatalog({}, ())
    register_public_entrypoints(
        mcp_server_instance,
        active_operation_catalog,
        guide_bodies_by_name["astrophoto-management"],
    )
    return mcp_server_instance


def build_listener_runtime(
    runtime_mcp_settings: RuntimeMcpSettings,
    server_readiness_callback: Callable[[], None],
    declared_operation_catalog: PublicOperationCatalog | None = None,
) -> tuple[EmbeddedMcpServer, AbstractAsyncContextManager[Mapping[str, object] | None]]:
    """Return the local listener and its separately managed SDK lifespan.

    Args:
        runtime_mcp_settings: Listener host, port and shutdown settings.
        server_readiness_callback: Callback invoked once the listener is ready.
        declared_operation_catalog: Optional preassembled operation catalog.

    Returns:
        Embedded Uvicorn server and its FastMCP lifespan context.
    """
    mcp_server_instance = create_mcp_server(declared_operation_catalog)
    streamable_http_app = mcp_server_instance.http_app(
        path=DEFAULT_MCP_PATH,
        transport="streamable-http",
        stateless_http=False,
        json_response=False,
        session_idle_timeout="auto",
        host_origin_protection=True,
        allowed_hosts=[runtime_mcp_settings.mcp_listener_authority],
        allowed_origins=[runtime_mcp_settings.mcp_listener_origin],
    )
    # FastMCP reads its global debug setting. Override locally before Starlette builds middleware.
    streamable_http_app.debug = False
    embedded_server_listener = EmbeddedMcpServer(
        streamable_http_app,
        runtime_mcp_settings,
        server_readiness_callback,
    )
    mcp_server_instance.add_middleware(embedded_server_listener.client_activity_registry)
    return embedded_server_listener, streamable_http_app.lifespan(streamable_http_app)
