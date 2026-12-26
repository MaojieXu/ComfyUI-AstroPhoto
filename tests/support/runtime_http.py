"""Real HTTP, Streamable HTTP MCP and PostgreSQL; only the host event sink is a test double."""

import asyncio
import sys
from contextlib import asynccontextmanager
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from fastmcp import Client
from tests.support.http import build_application_headers
from tests.support.listener import find_available_loopback_port
from tests.support.probe import IsolatedProbeService

from astrophoto.host.extension import load_host_extension


@asynccontextmanager
async def open_isolated_runtime(
    library_root_path,
    monkeypatch_fixture_object,
    host_event_sender,
    *,
    should_enable_probe_extension=False,
):
    """Open real HTTP, Streamable HTTP MCP and isolated PostgreSQL for host tests.

    Args:
        library_root_path: Temporary data home owned by the isolated host test.
        monkeypatch_fixture_object: Monkeypatch fixture installing host module doubles.
        host_event_sender: Callback receiving host events emitted by the extension.
        should_enable_probe_extension: Whether to load the probe service, HTTP routes and MCP catalog.

    Yields:
        The HTTP test client, MCP protocol client, and validated protocol headers.
    """
    isolated_host_application = web.Application()
    route_table_def = web.RouteTableDef()
    host_server_namespace = SimpleNamespace(
        app=isolated_host_application,
        routes=route_table_def,
        send_sync=host_event_sender,
    )
    host_settings_snapshot = SimpleNamespace(listen="127.0.0.1", port=0, multi_user=False, enable_cors_header=None)
    monkeypatch_fixture_object.setitem(
        sys.modules,
        "server",
        SimpleNamespace(PromptServer=SimpleNamespace(instance=host_server_namespace)),
    )
    monkeypatch_fixture_object.setitem(sys.modules, "comfy.cli_args", SimpleNamespace(args=host_settings_snapshot))
    monkeypatch_fixture_object.setitem(
        sys.modules,
        "folder_paths",
        SimpleNamespace(get_system_user_directory=lambda system_directory_name: library_root_path / system_directory_name),
    )
    monkeypatch_fixture_object.setenv("ASTROPHOTO_DATA_HOME", str(library_root_path))
    mcp_listener_port = find_available_loopback_port()
    monkeypatch_fixture_object.setenv("ASTROPHOTO_MCP_PORT", str(mcp_listener_port))
    if should_enable_probe_extension:
        from tests.support.probe_adapters import build_probe_http_routes, build_probe_operation_catalog

        running_application_instance = load_host_extension(
            library_services_factory=IsolatedProbeService,
            configured_route_entries=build_probe_http_routes(),
            extension_catalog_factory=build_probe_operation_catalog,
        )
    else:
        running_application_instance = load_host_extension()
    isolated_host_application.add_routes(route_table_def)
    async with TestClient(TestServer(isolated_host_application)) as http_test_client:
        async with asyncio.timeout(10):
            while (
                running_application_instance.mcp_listener_controller.read_listener_summary().listener_lifecycle_status
                == "starting"
            ):
                await asyncio.sleep(0.01)
        listener_details_snapshot = running_application_instance.mcp_listener_controller.read_listener_details()
        listener_endpoint_url = listener_details_snapshot.listener_service_url
        assert listener_endpoint_url == f"http://127.0.0.1:{mcp_listener_port}/mcp"
        protocol_request_headers = build_application_headers(running_application_instance)
        async with Client(listener_endpoint_url) as mcp_protocol_client:
            yield http_test_client, mcp_protocol_client, protocol_request_headers
