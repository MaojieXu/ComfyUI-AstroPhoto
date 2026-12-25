"""Integration checks for MCP listener binding, boundaries and startup failures."""

import asyncio
import json

import httpx
import pytest
from fastmcp import Client
from tests.support.http import create_route_test_client
from tests.support.listener import bind_exclusive_loopback_port, find_available_loopback_port

from astrophoto.api.middleware.security import RUNTIME_IDENTIFIER_HEADER
from astrophoto.api.registry import build_http_routes
from astrophoto.api.router import HTTP_API_BASE_PATH
from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.exceptions import StartupConfigurationError
from astrophoto.mcp.discovery import PublicOperationCatalog
from astrophoto.mcp.lifecycle import McpListenerController


def build_listener_controller(environment_patch_controller, mcp_listener_port):
    """Build one trusted-local listener controller for an isolated port.

    Args:
        environment_patch_controller: Pytest monkeypatch controller for environment setup.
        mcp_listener_port: Port assigned to the listener.

    Returns:
        Configured MCP listener controller.
    """
    environment_patch_controller.setenv(
        "ASTROPHOTO_MCP_PORT",
        str(mcp_listener_port),
    )
    return McpListenerController(is_trusted_local=True)


def test_two_listeners_protocol_and_boundaries(monkeypatch):
    async def verify_listener_protocol_boundaries():
        """Verify two listeners and host/origin request boundaries."""
        with bind_exclusive_loopback_port(0) as first_reserved_port:
            second_listener_port = find_available_loopback_port()
        first_listener_controller = build_listener_controller(
            monkeypatch,
            first_reserved_port,
        )
        second_listener_controller = build_listener_controller(
            monkeypatch,
            second_listener_port,
        )
        try:
            await asyncio.gather(
                first_listener_controller.retry_listener_startup(),
                second_listener_controller.retry_listener_startup(),
            )
            assert (
                first_listener_controller.read_listener_details().listener_service_url
                == f"http://127.0.0.1:{first_reserved_port}/mcp"
            )
            assert (
                second_listener_controller.read_listener_details().listener_service_url
                == f"http://127.0.0.1:{second_listener_port}/mcp"
            )
            async with Client(
                first_listener_controller.read_listener_details().listener_service_url
            ) as mcp_protocol_client:
                assert {listed_public_tool.name for listed_public_tool in await mcp_protocol_client.list_tools()} == {
                    "usage_guide",
                    "list_tool_categories",
                    "list_category_tools",
                    "call_tool",
                }
            async with Client(
                first_listener_controller.read_listener_details().listener_service_url,
                mode="legacy",
            ) as legacy_protocol_client:
                assert legacy_protocol_client.initialize_result
                assert await legacy_protocol_client.ping()
            async with httpx.AsyncClient(trust_env=False) as http_protocol_client:
                for request_header_mapping in (
                    {"Host": f"localhost:{first_reserved_port}"},
                    {"Host": f"127.0.0.1:{second_listener_port}"},
                    {"Origin": "null"},
                    {"Origin": f"http://127.0.0.1:{second_listener_port}"},
                    {"Forwarded": "for=127.0.0.1"},
                    {"X-Forwarded-Host": "localhost"},
                    [
                        (
                            "Origin",
                            f"http://127.0.0.1:{first_reserved_port}",
                        )
                    ]
                    * 2,
                ):
                    boundary_probe_response = await http_protocol_client.post(
                        first_listener_controller.read_listener_details().listener_service_url,
                        headers=request_header_mapping,
                        json={},
                    )
                    assert boundary_probe_response.status_code == 403
                boundary_probe_response = await http_protocol_client.post(
                    first_listener_controller.read_listener_details().listener_service_url,
                    headers={"Origin": (f"http://127.0.0.1:{first_reserved_port}")},
                    json={},
                )
                assert boundary_probe_response.status_code != 403
            await first_listener_controller.close_listener_controller()
            assert (
                first_listener_controller.read_listener_details().listener_service_url
                is None
            )
            async with Client(
                second_listener_controller.read_listener_details().listener_service_url
            ) as second_protocol_client:
                assert (
                    await second_protocol_client.call_tool(
                        "list_tool_categories",
                        {},
                    )
                ).structured_content == {"categories": []}
        finally:
            await asyncio.gather(
                first_listener_controller.close_listener_controller(),
                second_listener_controller.close_listener_controller(),
            )
        with bind_exclusive_loopback_port(first_reserved_port), bind_exclusive_loopback_port(second_listener_port):
            pass

    asyncio.run(verify_listener_protocol_boundaries())


def test_http_collision_retry_same_port_and_database_cleanup(tmp_path, monkeypatch):
    async def verify_http_collision_retry():
        """Verify HTTP port collisions retry on the same port and release storage."""
        with bind_exclusive_loopback_port(0) as first_reserved_port:
            second_listener_port = find_available_loopback_port()
        mcp_listener_controller = build_listener_controller(
            monkeypatch,
            first_reserved_port,
        )
        monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(second_listener_port))
        isolated_application_context = AstroPhotoApplication(
            RuntimeAppSettings(library_root_path=tmp_path),
            is_trusted_local_host=True,
            mcp_listener_instance=mcp_listener_controller,
        )
        runtime_request_headers = {
            "X-AstroPhoto-Local": "1",
            RUNTIME_IDENTIFIER_HEADER: isolated_application_context.application_runtime_context.application_runtime_identifier,
            "Sec-Fetch-Site": "same-origin",
        }
        async with create_route_test_client(
            *build_http_routes(isolated_application_context),
            application_runtime_context=isolated_application_context.application_runtime_context,
        ) as http_protocol_client:
            http_trace_identifier = "a" * 32

            async def retry_mcp_listener():
                """POST one MCP retry request with a stable trace parent."""
                retry_response_payload = await http_protocol_client.post(
                    HTTP_API_BASE_PATH + "/mcp/retry",
                    json={},
                    headers={
                        **runtime_request_headers,
                        "traceparent": (f"00-{http_trace_identifier}-1234567890abcdef-01"),
                    },
                )
                assert retry_response_payload.status == 200
                return await retry_response_payload.json()

            try:
                with bind_exclusive_loopback_port(first_reserved_port):
                    await isolated_application_context.start_application_lifecycle()
                    failed_status_snapshot = await retry_mcp_listener()
                    assert failed_status_snapshot["storage"]["status"] == "ready"
                    assert failed_status_snapshot["mcp"] == {
                        "status": "failed",
                        "reason_code": "port_in_use",
                    }
                    listener_detail_payload = await (
                        await http_protocol_client.get(
                            HTTP_API_BASE_PATH + "/mcp",
                            headers=runtime_request_headers,
                        )
                    ).json()
                    assert listener_detail_payload["error"] == {
                        "code": "PORT_IN_USE",
                        "port": first_reserved_port,
                    }
                    assert listener_detail_payload["url"] is None
                for listener_status_result in await asyncio.gather(*(retry_mcp_listener() for _ in range(8))):
                    assert listener_status_result["mcp"] == {"status": "running"}
                assert (
                    await (
                        await http_protocol_client.get(
                            HTTP_API_BASE_PATH + "/mcp",
                            headers=runtime_request_headers,
                        )
                    ).json()
                )["url"] == f"http://127.0.0.1:{first_reserved_port}/mcp"
                async with Client(
                    mcp_listener_controller.read_listener_details().listener_service_url
                ) as sdk_protocol_client:
                    assert (
                        await sdk_protocol_client.call_tool(
                            "list_tool_categories",
                            {},
                        )
                    ).structured_content == {"categories": []}
                    denied_tool_result = await sdk_protocol_client.call_tool(
                        "unknown",
                        {},
                        raise_on_error=False,
                    )
                    assert denied_tool_result.is_error
                    tool_failure_request_identifier = json.loads(denied_tool_result.content[0].text)["request_id"]
            finally:
                await isolated_application_context.close_application_lifecycle()
        logged_event_records = [
            json.loads(log_line_bytes) for log_line_bytes in next((tmp_path / "logs").glob("*.jsonl")).read_bytes().splitlines()
        ]
        assert any(
            logged_event_record["attributes"].get("trace_id") == http_trace_identifier
            for logged_event_record in logged_event_records
            if logged_event_record["event_name"] == "http.request"
        )
        [tool_failure_attributes] = [
            logged_event_record["attributes"]
            for logged_event_record in logged_event_records
            if logged_event_record["event_name"] == "mcp.tool_failed"
        ]
        assert tool_failure_attributes["request_id"] == tool_failure_request_identifier
        assert tool_failure_attributes.get("trace_id") != http_trace_identifier
        assert isolated_application_context.library_storage_manager.library_lifecycle_status == "closed"
        with bind_exclusive_loopback_port(first_reserved_port):
            pass

    asyncio.run(verify_http_collision_retry())


@pytest.mark.parametrize(
    (
        "listener_port_text",
        "graceful_shutdown_seconds_text",
        "expected_field_names",
    ),
    [
        ("private-port", "5", ["port"]),
        ("18765", "private-timeout", ["graceful_shutdown_seconds"]),
        ("private-port", "private-timeout", ["port", "graceful_shutdown_seconds"]),
    ],
)
def test_invalid_listener_config_exposes_only_field_names_over_http(
    tmp_path,
    monkeypatch,
    listener_port_text,
    graceful_shutdown_seconds_text,
    expected_field_names,
):
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", listener_port_text)
    monkeypatch.setenv(
        "ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS",
        graceful_shutdown_seconds_text,
    )

    async def verify_invalid_config_fields():
        """Verify invalid listener configuration exposes only field names."""
        mcp_listener_controller = McpListenerController(is_trusted_local=True)
        isolated_application_context = AstroPhotoApplication(
            RuntimeAppSettings(library_root_path=tmp_path),
            is_trusted_local_host=True,
            mcp_listener_instance=mcp_listener_controller,
        )
        runtime_request_headers = {
            "X-AstroPhoto-Local": "1",
            RUNTIME_IDENTIFIER_HEADER: isolated_application_context.application_runtime_context.application_runtime_identifier,
        }
        async with create_route_test_client(
            *build_http_routes(isolated_application_context),
            application_runtime_context=isolated_application_context.application_runtime_context,
        ) as http_protocol_client:
            try:
                await isolated_application_context.start_application_lifecycle()
                await mcp_listener_controller.retry_listener_startup()
                status_response_payload = await http_protocol_client.get(
                    HTTP_API_BASE_PATH + "/status",
                    headers=runtime_request_headers,
                )
                assert status_response_payload.status == 200
                runtime_status_snapshot = await status_response_payload.json()
                assert runtime_status_snapshot["status"] == "degraded"
                assert runtime_status_snapshot["storage"]["status"] == "ready"
                assert runtime_status_snapshot["mcp"] == {
                    "status": "failed",
                    "reason_code": "invalid_config",
                }
                detail_response_payload = await http_protocol_client.get(
                    HTTP_API_BASE_PATH + "/mcp",
                    headers=runtime_request_headers,
                )
                assert detail_response_payload.status == 200
                listener_detail_payload = await detail_response_payload.json()
                assert listener_detail_payload["error"] == {
                    "code": "INVALID_CONFIG",
                    "fields": expected_field_names,
                }
                assert listener_detail_payload["url"] is None
                assert "private-" not in json.dumps([runtime_status_snapshot, listener_detail_payload])
            finally:
                await isolated_application_context.close_application_lifecycle()

    asyncio.run(verify_invalid_config_fields())


@pytest.mark.parametrize(
    "declared_configuration_fields",
    [None, {"unknown": "private-value"}],
)
def test_no_public_config_fields_omits_list(
    monkeypatch,
    declared_configuration_fields,
):
    def load_invalid_configuration():
        """Raise a startup configuration failure with the parametrized fields."""
        raise StartupConfigurationError(public_error_details={"fields": declared_configuration_fields})

    monkeypatch.setattr(
        "astrophoto.mcp.lifecycle.load_mcp_settings",
        load_invalid_configuration,
    )

    async def verify_configuration_error_projection():
        """Verify an empty public configuration field list is omitted."""
        mcp_listener_controller = McpListenerController(is_trusted_local=True)
        await mcp_listener_controller.retry_listener_startup()
        assert mcp_listener_controller.read_listener_details().model_dump(
            mode="json",
            by_alias=True,
            exclude_unset=True,
        )["error"] == {"code": "INVALID_CONFIG"}
        await mcp_listener_controller.close_listener_controller()

    asyncio.run(verify_configuration_error_projection())


@pytest.mark.parametrize("configured_port_text", ["18765", "bad"])
def test_untrusted_deployment_never_listens_or_reports_config_fields(
    monkeypatch,
    configured_port_text,
):
    async def verify_untrusted_deployment_projection():
        """Verify an untrusted deployment never listens or reports config fields."""
        monkeypatch.setenv("ASTROPHOTO_MCP_PORT", configured_port_text)
        mcp_listener_controller = McpListenerController(is_trusted_local=False)
        await mcp_listener_controller.retry_listener_startup()
        assert (
            mcp_listener_controller.read_listener_details().listener_service_url
            is None
        )
        assert (
            mcp_listener_controller.read_listener_details()
            .listener_startup_error.listener_error_code
            == "UNTRUSTED_DEPLOYMENT"
        )
        assert (
            mcp_listener_controller.read_listener_details()
            .listener_startup_error.invalid_configuration_fields
            is None
        )
        await mcp_listener_controller.close_listener_controller()

    asyncio.run(verify_untrusted_deployment_projection())


def test_catalog_failure_is_local_to_mcp_and_retry_reassembles(tmp_path, monkeypatch):
    mcp_listener_port = find_available_loopback_port()
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(mcp_listener_port))
    is_catalog_broken = True

    def build_failing_catalog():
        """Return an empty catalog or raise the configured startup failure."""
        if is_catalog_broken:
            raise ValueError("invalid domain")
        return PublicOperationCatalog({}, ())

    async def verify_catalog_startup_failure():
        """Verify catalog assembly failure stays local and recovers on retry."""
        nonlocal is_catalog_broken
        mcp_listener_controller = McpListenerController(
            is_trusted_local=True,
            operation_catalog_factory=build_failing_catalog,
        )
        isolated_application_context = AstroPhotoApplication(
            RuntimeAppSettings(library_root_path=tmp_path),
            is_trusted_local_host=True,
            mcp_listener_instance=mcp_listener_controller,
        )
        async with create_route_test_client(
            *build_http_routes(isolated_application_context),
            application_runtime_context=isolated_application_context.application_runtime_context,
        ) as http_protocol_client:
            try:
                await isolated_application_context.start_application_lifecycle()
                async with asyncio.timeout(5):
                    while (
                        mcp_listener_controller.read_listener_summary().listener_lifecycle_status
                        == "starting"
                    ):
                        await asyncio.sleep(0.01)
                status_response_payload = await http_protocol_client.get(
                    HTTP_API_BASE_PATH + "/status",
                    headers={"X-AstroPhoto-Local": "1"},
                )
                runtime_status_snapshot = await status_response_payload.json()
                assert status_response_payload.status == 200
                assert runtime_status_snapshot["storage"]["status"] == "ready"
                assert runtime_status_snapshot["mcp"] == {
                    "status": "failed",
                    "reason_code": "startup_failed",
                }
                assert (
                    mcp_listener_controller.read_listener_details().listener_service_url
                    is None
                )
                with bind_exclusive_loopback_port(mcp_listener_port):
                    pass
                is_catalog_broken = False
                await mcp_listener_controller.retry_listener_startup()
                assert (
                    mcp_listener_controller.read_listener_summary().listener_lifecycle_status
                    == "running"
                )
            finally:
                await isolated_application_context.close_application_lifecycle()

    asyncio.run(verify_catalog_startup_failure())
