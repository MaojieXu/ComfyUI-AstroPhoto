"""Integration checks for MCP server assembly, guides and SDK defaults."""

import asyncio
import logging

import fastmcp
import httpx
from fastmcp.server.mixins import transport
from tests.support.listener import bind_exclusive_loopback_port, find_available_loopback_port

from astrophoto.core.config import RuntimeMcpSettings
from astrophoto.mcp import server
from astrophoto.mcp.lifecycle import McpListenerController


def test_invalid_guide_releases_socket_and_reloads(tmp_path, monkeypatch):
    guide_source_bytes = server.MANAGEMENT_GUIDE_PATH.read_bytes()
    management_guide_path = tmp_path / "astrophoto-management" / "SKILL.md"
    management_guide_path.parent.mkdir()
    monkeypatch.setattr(
        server,
        "MANAGEMENT_GUIDE_PATH",
        management_guide_path,
    )
    mcp_listener_port = find_available_loopback_port()
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(mcp_listener_port))

    async def verify_guide_reload_behavior():
        """Verify invalid management guides release sockets and reload cleanly."""
        mcp_listener_controller = McpListenerController(is_trusted_local=True)
        try:
            for invalid_guide_bytes in (None, b"bad guide", b"\xff"):
                if invalid_guide_bytes:
                    management_guide_path.write_bytes(invalid_guide_bytes)
                await mcp_listener_controller.retry_listener_startup()
                assert (
                    mcp_listener_controller.read_listener_details()
                    .listener_startup_error.listener_error_code
                    == "GUIDE_INVALID"
                )
                with bind_exclusive_loopback_port(mcp_listener_port):
                    pass
            management_guide_path.write_bytes(guide_source_bytes)
            await mcp_listener_controller.retry_listener_startup()
            assert (
                mcp_listener_controller.read_listener_details()
                .listener_lifecycle_status
                == "running"
            )
        finally:
            await mcp_listener_controller.close_listener_controller()

    asyncio.run(verify_guide_reload_behavior())


def test_empty_asset_guide_reports_guide_invalid(tmp_path, monkeypatch):
    asset_guide_text = server.ASSET_GUIDE_PATH.read_text(encoding="utf-8")
    front_matter_text = asset_guide_text.partition("\n---\n")[0] + "\n---\n\n"
    asset_guide_directory = tmp_path / "assets"
    asset_guide_directory.mkdir()
    asset_guide_document_path = asset_guide_directory / "SKILL.md"
    asset_guide_document_path.write_text(front_matter_text, encoding="utf-8")
    monkeypatch.setattr(server, "ASSET_GUIDE_PATH", asset_guide_document_path)
    mcp_listener_port = find_available_loopback_port()
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(mcp_listener_port))

    async def verify_asset_guide_rejection():
        """Verify an empty asset guide body fails before binding."""
        mcp_listener_controller = McpListenerController(is_trusted_local=True)
        try:
            await mcp_listener_controller.retry_listener_startup()
            assert (
                mcp_listener_controller.read_listener_details()
                .listener_startup_error.listener_error_code
                == "GUIDE_INVALID"
            )
            with bind_exclusive_loopback_port(mcp_listener_port):
                pass
        finally:
            await mcp_listener_controller.close_listener_controller()

    asyncio.run(verify_asset_guide_rejection())


def test_default_http_authority_in_memory():
    async def verify_default_http_authority():
        """Verify default-port authority handling for in-memory MCP requests."""
        embedded_server_instance, sdk_lifespan_context = server.build_listener_runtime(
            RuntimeMcpSettings.model_validate({"ASTROPHOTO_MCP_PORT": 80, "graceful_shutdown_seconds": 9}),
            lambda: None,
        )
        assert embedded_server_instance.config.timeout_graceful_shutdown == 9
        async with (
            sdk_lifespan_context,
            httpx.AsyncClient(transport=httpx.ASGITransport(app=embedded_server_instance.local_request_filter)) as http_protocol_client,
        ):
            for request_host_header in ("127.0.0.1", "127.0.0.1:80"):
                for request_origin_header in (
                    "http://127.0.0.1",
                    "http://127.0.0.1:80",
                ):
                    authority_probe_response = await http_protocol_client.post(
                        "http://127.0.0.1/mcp",
                        headers={
                            "Host": request_host_header,
                            "Origin": request_origin_header,
                        },
                        json={},
                    )
                    assert authority_probe_response.status_code not in (403, 421)
            for request_host_header in (
                "127.0.0.1:81",
                "localhost",
                "127.0.0.1:080",
            ):
                authority_probe_response = await http_protocol_client.post(
                    "http://127.0.0.1/mcp",
                    headers={"Host": request_host_header},
                )
                assert authority_probe_response.status_code == 403

    asyncio.run(verify_default_http_authority())


def test_uvicorn_access_logger_survives_retry_and_close(monkeypatch):
    access_log_records = []
    access_log_handler = logging.Handler()
    access_log_handler.emit = access_log_records.append
    uvicorn_access_logger = logging.getLogger("uvicorn.access")
    monkeypatch.setattr(
        uvicorn_access_logger,
        "handlers",
        [access_log_handler],
    )
    monkeypatch.setattr(uvicorn_access_logger, "propagate", True)
    monkeypatch.setattr(uvicorn_access_logger, "level", logging.INFO)

    def check_logger_configuration_preserved():
        """Assert the process-wide Uvicorn access logger configuration is intact."""
        assert uvicorn_access_logger.handlers == [access_log_handler]
        assert uvicorn_access_logger.propagate

    async def verify_uvicorn_logger_lifecycle():
        """Verify embedded listener startup and shutdown preserve logger settings."""
        mcp_listener_port = find_available_loopback_port()
        monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(mcp_listener_port))
        mcp_listener_controller = McpListenerController(is_trusted_local=True)
        try:
            with bind_exclusive_loopback_port(mcp_listener_port):
                await mcp_listener_controller.retry_listener_startup()
                assert (
                    mcp_listener_controller.read_listener_summary()
                    .listener_lifecycle_status
                    == "failed"
                )
            await mcp_listener_controller.retry_listener_startup()
            check_logger_configuration_preserved()
            listener_endpoint_url = (
                mcp_listener_controller.read_listener_details().listener_service_url
            )
            async with httpx.AsyncClient(trust_env=False) as http_protocol_client:
                boundary_probe_response = await http_protocol_client.get(
                    listener_endpoint_url + "?marker=private-path",
                    headers={"Origin": "null"},
                )
                assert boundary_probe_response.status_code == 403
            assert access_log_records == []
        finally:
            await mcp_listener_controller.close_listener_controller()
        check_logger_configuration_preserved()

    asyncio.run(verify_uvicorn_logger_lifecycle())


def test_sdk_defaults_cannot_enable_debug_or_override_transport(monkeypatch):
    monkeypatch.setattr(fastmcp.settings, "debug", True)
    monkeypatch.setattr(fastmcp.settings, "json_response", True)
    monkeypatch.setattr(fastmcp.settings, "http_session_idle_timeout", None)
    sdk_creation_call_records = []
    original_transport_factory = transport.create_streamable_http_app

    def capture_transport_options(**transport_creation_options):
        """Record and forward one Streamable HTTP transport creation call.

        Args:
            transport_creation_options: Keyword options passed by FastMCP.

        Returns:
            ASGI application returned by the original transport factory.
        """
        sdk_creation_call_records.append(transport_creation_options)
        return original_transport_factory(**transport_creation_options)

    monkeypatch.setattr(
        transport,
        "create_streamable_http_app",
        capture_transport_options,
    )

    async def verify_sdk_default_isolation():
        """Verify local SDK overrides ignore process-wide FastMCP defaults."""
        embedded_server_instance, sdk_lifespan_context = server.build_listener_runtime(
            RuntimeMcpSettings.model_validate({"ASTROPHOTO_MCP_PORT": 18766}),
            lambda: None,
        )
        assert not embedded_server_instance.local_request_filter.downstream_asgi_app.debug
        assert sdk_creation_call_records[0]["json_response"] is False
        assert sdk_creation_call_records[0]["session_idle_timeout"] == "auto"
        assert fastmcp.settings.debug and fastmcp.settings.json_response

        async def dispatch_private_failure(asgi_request_record):
            """Raise a private exception from one synthetic ASGI route."""
            raise RuntimeError("private-detail")

        from starlette.routing import Route

        embedded_server_instance.local_request_filter.downstream_asgi_app.router.routes.insert(
            0,
            Route("/fault", dispatch_private_failure),
        )
        async with (
            sdk_lifespan_context,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(
                    app=embedded_server_instance.local_request_filter,
                    raise_app_exceptions=False,
                )
            ) as http_protocol_client,
        ):
            fault_response_payload = await http_protocol_client.get("http://127.0.0.1:18766/fault")
            assert fault_response_payload.status_code == 500
            assert "private-detail" not in fault_response_payload.text
            assert "Traceback" not in fault_response_payload.text

    asyncio.run(verify_sdk_default_isolation())
