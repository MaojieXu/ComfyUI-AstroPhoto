"""Loopback HTTP helpers for isolated protocol tests."""

import asyncio
import socket
from contextlib import asynccontextmanager, nullcontext
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from pydantic import Field
from tests.support.application import LOCAL_AUTHENTICATION_HEADERS, run_test_application

from astrophoto.api.middleware.security import (
    INSTANCE_IDENTIFIER_HEADER,
    RUNTIME_IDENTIFIER_HEADER,
)
from astrophoto.api.registry import build_http_routes
from astrophoto.api.router import (
    HTTP_API_BASE_PATH,
    HttpRouteDefinition,
    register_http_routes,
)
from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.mcp.lifecycle import McpListenerController
from astrophoto.mcp.registry import build_operation_catalog
from astrophoto.runtime import ApplicationRuntimeContext
from astrophoto.schemas.schema_models import ProtocolOutputModel
from astrophoto.storage.library.runtime import LibraryServiceBinding

PRIVATE_RESPONSE_KEYS = frozenset({"name_key", "first_used_at_utc"})


class AggregateCountResponse(ProtocolOutputModel):
    """Minimal route response exposing one aggregate count."""

    aggregate_item_count: int = Field(alias="count")


def _has_private_response_key(response_json_value: object) -> bool:
    """Report whether decoded public JSON exposes an internal projection key.

    Args:
        response_json_value: Decoded JSON value returned to a protocol consumer.

    Returns:
        True when any nested object key belongs to the private projection fields.
    """
    if isinstance(response_json_value, dict):
        for response_mapping_key, nested_response_value in response_json_value.items():
            if response_mapping_key in PRIVATE_RESPONSE_KEYS or _has_private_response_key(nested_response_value):
                return True
        return False
    if isinstance(response_json_value, list):
        return any(_has_private_response_key(nested_sequence_entry) for nested_sequence_entry in response_json_value)
    return False


def build_application_headers(running_application_instance) -> dict[str, str]:
    """Build protocol headers after asserting active storage readiness.

    Args:
        running_application_instance: Running application exposing runtime and storage state.

    Returns:
        Local caller, runtime identity, and active library instance headers.
    """
    assert running_application_instance.library_storage_manager.library_lifecycle_status == "ready"
    library_instance_identifier = running_application_instance.library_storage_manager.library_instance_identifier
    assert library_instance_identifier is not None
    return {
        **LOCAL_AUTHENTICATION_HEADERS,
        RUNTIME_IDENTIFIER_HEADER: running_application_instance.application_runtime_context.application_runtime_identifier,
        INSTANCE_IDENTIFIER_HEADER: library_instance_identifier,
    }


@asynccontextmanager
async def open_isolated_application(
    application_data_root_path,
    *,
    should_enable_mcp_listener=False,
    workflow_browser_service=None,
):
    """Open one isolated AstroPhoto application for protocol tests.

    Args:
        application_data_root_path: Temporary data home owned by the test.
        should_enable_mcp_listener: Whether the application also starts an MCP listener.
        workflow_browser_service: Optional workflow browser bridge assigned before startup.

    Yields:
        Running application exposing runtime, storage and services.
    """
    runtime_application_settings = RuntimeAppSettings(library_root_path=application_data_root_path)
    runtime_application_settings.library_root_path.mkdir(parents=True, exist_ok=True)
    application_holder_map: dict[str, AstroPhotoApplication] = {}
    mcp_listener_instance = None
    if should_enable_mcp_listener:

        def build_bound_catalog():
            """Build the catalog bound to the running isolated application."""
            return build_operation_catalog(application_holder_map["application_instance"])

        mcp_listener_instance = McpListenerController(
            is_trusted_local=True,
            configured_listener_port=_find_available_loopback_port(),
            operation_catalog_factory=build_bound_catalog,
        )
    running_application_instance = AstroPhotoApplication(
        runtime_application_settings,
        is_trusted_local_host=True,
        mcp_listener_instance=mcp_listener_instance,
    )
    if workflow_browser_service is not None:
        running_application_instance.workflow_router_service = workflow_browser_service
    application_holder_map["application_instance"] = running_application_instance
    async with run_test_application(running_application_instance):
        if mcp_listener_instance is not None:
            async with asyncio.timeout(15):
                while (
                    mcp_listener_instance.read_listener_summary().listener_lifecycle_status
                    == "starting"
                ):
                    await asyncio.sleep(0.02)
            assert (
                mcp_listener_instance.read_listener_summary().listener_lifecycle_status
                == "running"
            ), mcp_listener_instance.read_listener_summary()
        yield running_application_instance


def _find_available_loopback_port() -> int:
    """Return one free local TCP port for an isolated MCP listener.

    Returns:
        Available loopback TCP port number.
    """
    with socket.socket() as loopback_socket_object:
        loopback_socket_object.bind(("127.0.0.1", 0))
        return int(loopback_socket_object.getsockname()[1])


def _create_route_test_context() -> ApplicationRuntimeContext:
    """Allow identity checks but provide no business services for route-only requests."""
    return ApplicationRuntimeContext(
        "runtime",
        True,
        storage_binding_request_callback=lambda: nullcontext(LibraryServiceBinding("instance", object())),
    )


def build_route_test_application() -> SimpleNamespace:
    """Supply the production route registry with a ready identity but no database."""
    return SimpleNamespace(
        is_production_services_enabled=True,
        environment_settings_service=None,
        workflow_router_service=None,
        mcp_listener_controller=None,
        is_stopping_requests=False,
        is_cache_available=False,
        library_storage_manager=SimpleNamespace(
            library_lifecycle_status="ready",
            library_instance_identifier="instance",
            read_library_storage_snapshot=lambda: ("ready", "instance", None),
        ),
        application_runtime_context=_create_route_test_context(),
    )


def create_route_test_client(
    *route_definition_items: HttpRouteDefinition,
    application_runtime_context: ApplicationRuntimeContext | None = None,
    maximum_request_body_bytes: int = 1024**2,
) -> TestClient:
    """Create an isolated loopback client for the supplied route definitions.

    Args:
        *route_definition_items: Route definitions registered on the isolated host.
        application_runtime_context: Runtime identity and storage facade used by route dispatch.
        maximum_request_body_bytes: Maximum request body size accepted by the test host.

    Returns:
        Aiohttp test client bound to the isolated route host.
    """
    application_runtime_context = application_runtime_context or _create_route_test_context()
    isolated_aiohttp_application = web.Application(
        client_max_size=maximum_request_body_bytes
    )
    route_table_def = web.RouteTableDef()
    register_http_routes(
        route_table_def,
        application_runtime_context,
        route_definition_items,
    )
    isolated_aiohttp_application.add_routes(route_table_def)
    return TestClient(TestServer(isolated_aiohttp_application))


@asynccontextmanager
async def open_settings_http_client(running_application_instance: AstroPhotoApplication):
    """Bind settings requests to a running host without selecting a library.

    Args:
        running_application_instance: Host with the test's saved settings and registered software.

    Yields:
        A loopback client and same-origin headers identifying only this runtime.
    """
    application_runtime_context = running_application_instance.application_runtime_context
    async with create_route_test_client(
        *build_http_routes(running_application_instance),
        application_runtime_context=application_runtime_context,
    ) as http_test_client:
        settings_request_headers = {
            **LOCAL_AUTHENTICATION_HEADERS,
            RUNTIME_IDENTIFIER_HEADER: application_runtime_context.application_runtime_identifier,
            "Sec-Fetch-Site": "same-origin",
        }
        yield http_test_client, settings_request_headers


@asynccontextmanager
async def open_validation_http_client():
    """Exercise production routing and request validation before service dispatch.

    Yields:
        Loopback HTTP client and identity headers for requests that must not reach business logic.
    """
    route_test_application = build_route_test_application()
    async with create_route_test_client(
        *build_http_routes(route_test_application),
        application_runtime_context=route_test_application.application_runtime_context,
    ) as http_test_client:
        yield http_test_client, {**build_application_headers(route_test_application), "Sec-Fetch-Site": "same-origin"}


@asynccontextmanager
async def open_http_test_application(
    library_root_path,
    route_group_names=None,
    *,
    is_storage_unavailable_expected=False,
):
    """Bind an isolated application to the official HTTP routes under test.

    Args:
        library_root_path: Temporary data home owned by this test application.
        route_group_names: Optional explicit route group names to register.
        is_storage_unavailable_expected: Whether the test intentionally exercises unavailable storage.

    Yields:
        The HTTP test client and validated protocol identity headers.
    """
    async with open_isolated_application(library_root_path) as running_application_instance:
        if is_storage_unavailable_expected:
            assert running_application_instance.library_storage_manager.library_lifecycle_status == "unavailable"
            protocol_request_headers = {
                **LOCAL_AUTHENTICATION_HEADERS,
                RUNTIME_IDENTIFIER_HEADER: running_application_instance.application_runtime_context.application_runtime_identifier,
                INSTANCE_IDENTIFIER_HEADER: "storage-unavailable",
            }
        else:
            protocol_request_headers = build_application_headers(running_application_instance)
        registered_route_definitions = build_http_routes(
            running_application_instance,
            selected_group_names=route_group_names,
        )
        async with create_route_test_client(
            *registered_route_definitions,
            application_runtime_context=running_application_instance.application_runtime_context,
        ) as http_test_client:
            yield http_test_client, protocol_request_headers


async def send_http_test_request(
    http_test_client,
    protocol_request_headers,
    http_request_method,
    http_request_path,
    expected_http_status_code=200,
    **request_call_options,
):
    """Submit one request through the test HTTP boundary and decode its payload.

    Args:
        http_test_client: Loopback client bound to the isolated route host.
        protocol_request_headers: Caller and target identity headers for the request.
        http_request_method: HTTP method such as GET, POST, PATCH, PUT, or DELETE.
        http_request_path: Versioned API path below the common route prefix.
        expected_http_status_code: Exact expected HTTP response status code.
        request_call_options: Additional options forwarded to the aiohttp request.

    Returns:
        Parsed success payload or the public error object for an error status.
    """
    async with http_test_client.request(
        http_request_method,
        HTTP_API_BASE_PATH + http_request_path,
        headers=protocol_request_headers,
        **request_call_options,
    ) as aiohttp_response_object:
        assert aiohttp_response_object.status == expected_http_status_code, (
            http_request_path,
            aiohttp_response_object.status,
            await aiohttp_response_object.text(),
        )
        assert aiohttp_response_object.headers["Cache-Control"] == "no-store"
        assert aiohttp_response_object.headers["X-Request-ID"]
        if expected_http_status_code == 204:
            assert await aiohttp_response_object.read() == b""
            return None
        decoded_response_payload = await aiohttp_response_object.json()
        assert decoded_response_payload.pop("request_id") == aiohttp_response_object.headers["X-Request-ID"]
        assert not _has_private_response_key(decoded_response_payload), decoded_response_payload
        return (
            decoded_response_payload["error"]
            if expected_http_status_code >= 400
            else decoded_response_payload
        )
