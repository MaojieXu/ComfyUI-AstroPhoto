"""Temporary production application, HTTP and MCP setup for opt-in benchmarks."""

from __future__ import annotations

import asyncio
import os
import socket
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Any

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.middleware.security import (
    INSTANCE_IDENTIFIER_HEADER,
    RUNTIME_IDENTIFIER_HEADER,
)
from astrophoto.api.registry import build_http_routes
from astrophoto.api.router import register_http_routes
from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.mcp.lifecycle import McpListenerController
from astrophoto.mcp.registry import build_operation_catalog
from astrophoto.services.workflow import WorkflowClientRouterService
from astrophoto.storage.library.runtime import LibraryServiceBinding


def find_available_loopback_port() -> int:
    """Reserve and immediately release one available loopback TCP port."""
    with socket.socket() as loopback_socket_object:
        loopback_socket_object.bind(("127.0.0.1", 0))
        return int(loopback_socket_object.getsockname()[1])


def _create_listener_with_port(
    listener_port_number: int,
    application_holder_by_name: dict[str, AstroPhotoApplication[Any]],
) -> McpListenerController:
    """Create one MCP listener configured with a temporary environment port.

    Args:
        listener_port_number: Loopback port assigned to the MCP listener.
        application_holder_by_name: Mutable holder resolving the application instance.
    """
    listener_environment_keys = (
        "ASTROPHOTO_MCP_PORT",
        "ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS",
    )
    environment_values_by_key_name = {
        environment_key_name: os.environ.get(environment_key_name)
        for environment_key_name in listener_environment_keys
    }
    os.environ["ASTROPHOTO_MCP_PORT"] = str(listener_port_number)
    os.environ.pop("ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS", None)
    try:
        return McpListenerController(
            is_trusted_local=True,
            operation_catalog_factory=lambda: build_operation_catalog(
                application_holder_by_name["app"]
            ),
        )
    finally:
        for (
            environment_key_name,
            environment_value_text,
        ) in environment_values_by_key_name.items():
            if environment_value_text is None:
                os.environ.pop(environment_key_name, None)
            else:
                os.environ[environment_key_name] = environment_value_text


@asynccontextmanager
async def open_test_application(
    root: Path, *, listener: bool = False, settings: RuntimeAppSettings | None = None, workflow: WorkflowClientRouterService | None = None
):
    """Open one isolated application for benchmark execution.

    Args:
        root: Temporary data home hosting the isolated application.
        listener: Whether to start an MCP listener for the benchmark.
        settings: Optional preconfigured application runtime settings.
        workflow: Optional workflow router service installed before startup.
    """
    root = root.expanduser().resolve()
    settings = settings or RuntimeAppSettings(data_home=root)
    settings.data_home.mkdir(parents=True, exist_ok=True)
    application_holder_by_name: dict[str, AstroPhotoApplication[Any]] = {}
    listener_controller_instance = (
        _create_listener_with_port(find_available_loopback_port(), application_holder_by_name)
        if listener
        else None
    )
    isolated_application_instance = AstroPhotoApplication(
        settings,
        is_trusted_local_host=True,
        mcp_listener_instance=listener_controller_instance,
    )
    if workflow is not None:
        isolated_application_instance.workflow_router_service = workflow
    application_holder_by_name["app"] = isolated_application_instance
    await isolated_application_instance.start_application_lifecycle()
    try:
        if listener_controller_instance is not None:
            async with asyncio.timeout(15):
                while (
                    listener_controller_instance.read_listener_summary().status
                    == "starting"
                ):
                    await asyncio.sleep(0.02)
            if listener_controller_instance.read_listener_summary().status != "running":
                raise RuntimeError(
                    f"MCP listener did not start: {listener_controller_instance.read_listener_summary()}"
                )
        yield isolated_application_instance
    finally:
        await isolated_application_instance.close_application_lifecycle()


def auth_headers(app: AstroPhotoApplication[Any]) -> dict[str, str]:
    """Build authenticated protocol headers for one isolated application.

    Args:
        app: Running isolated application contributing runtime and storage identity.
    """
    return {
        "X-AstroPhoto-Local": "1",
        RUNTIME_IDENTIFIER_HEADER: app.application_runtime_context.application_runtime_identifier,
        INSTANCE_IDENTIFIER_HEADER: app.library_storage_manager.library_instance_identifier
        or "unavailable",
    }


@asynccontextmanager
async def http_client(app: AstroPhotoApplication[Any], groups: tuple[str, ...] | None = None):
    """Open one loopback HTTP client bound to selected application route groups.

    Args:
        app: Running isolated application providing the runtime and storage facade.
        groups: Optional explicit route group names to register.
    """
    isolated_aiohttp_application = web.Application()
    route_table_definitions = web.RouteTableDef()
    register_http_routes(
        route_table_definitions,
        app.application_runtime_context,
        build_http_routes(app, selected_group_names=groups),
    )
    isolated_aiohttp_application.add_routes(route_table_definitions)
    async with TestClient(TestServer(isolated_aiohttp_application)) as loopback_http_client:
        yield loopback_http_client, auth_headers(app)


class InlineRunner:
    """Synchronous operation trigger used by isolated service benchmarks."""

    def __init__(self, database, settings) -> None:
        """Create the synchronous benchmark media-operation runner.

        Args:
            database: Benchmark database manager owning the isolated library.
            settings: Runtime media settings used for accepted benchmark jobs.
        """
        self.media_runtime_settings = settings
        self.database = database
        self.jobs = {}

    @contextmanager
    def acquire_library_binding(self):
        """Borrow the benchmark library for this synchronous job."""
        yield LibraryServiceBinding(self.database.library_instance_id, object())

    def submit_media_operation(self, media_operation_id, media_work_callback) -> None:
        """Defer one accepted job until the benchmark starts its measured step.

        Args:
            media_operation_id: Key used to start the accepted job.
            media_work_callback: Production worker that receives operation control.
        """
        self.jobs[media_operation_id] = media_work_callback

    def request_operation_cancel(self, _media_operation_id) -> bool:
        """Acknowledge the cancellation without starting an actual thread.

        Args:
            _media_operation_id: Accepted job addressed by the caller.
        """
        return True
