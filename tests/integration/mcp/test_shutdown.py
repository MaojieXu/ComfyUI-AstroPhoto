"""Integration checks for MCP listener shutdown and worker cancellation."""

import asyncio
from contextlib import asynccontextmanager, nullcontext
from threading import Event
from unittest.mock import Mock

import httpx
import pytest
from filelock import FileLock, Timeout
from tests.support.listener import bind_exclusive_loopback_port, find_available_loopback_port
from tests.support.probe import IsolatedProbeService
from tests.support.probe_adapters import build_probe_operation_catalog

from astrophoto.app import AstroPhotoApplication
from astrophoto.core import concurrency
from astrophoto.core.config import RuntimeAppSettings, RuntimeMcpSettings
from astrophoto.mcp import server
from astrophoto.mcp.lifecycle import McpListenerController


@pytest.fixture
def mcp_listener_port():
    """Provide one available local port for a test listener."""
    return find_available_loopback_port()


@pytest.fixture
def listener_controller_fixture(monkeypatch, mcp_listener_port):
    """Configure and return one trusted-local listener controller.

    Args:
        monkeypatch: Pytest monkeypatch fixture for environment setup.
        mcp_listener_port: Port assigned to the listener under test.

    Returns:
        Configured MCP listener controller.
    """
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(mcp_listener_port))
    return McpListenerController(is_trusted_local=True)


def test_coalesced_retry_waiter_cancellation_and_shutdown(
    listener_controller_fixture,
    monkeypatch,
    mcp_listener_port,
):
    async def verify_coalesced_retry_shutdown():
        """Verify cancelled retry waiters do not cancel the shared listener task."""
        lifespan_entered_event = asyncio.Event()
        lifespan_released_event = asyncio.Event()
        listener_build_attempts = []

        @asynccontextmanager
        async def run_sdk_lifespan():
            """Hold one fake listener lifespan open until shutdown releases it."""
            listener_build_attempts.append("entered")
            try:
                lifespan_entered_event.set()
                await asyncio.Event().wait()
                yield
            finally:
                lifespan_released_event.set()

        def build_listener_runtime(
            runtime_mcp_settings,
            server_readiness_callback,
            declared_operation_catalog,
        ):
            """Build one fake embedded server with the controlled lifespan."""
            return (
                server.EmbeddedMcpServer(
                    None,
                    runtime_mcp_settings,
                    server_readiness_callback,
                ),
                run_sdk_lifespan(),
            )

        monkeypatch.setattr(server, "build_listener_runtime", build_listener_runtime)
        first_retry_task, second_retry_task = (asyncio.create_task(listener_controller_fixture.retry_listener_startup()) for _ in range(2))
        await asyncio.wait_for(lifespan_entered_event.wait(), 3)
        first_retry_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first_retry_task
        assert not second_retry_task.done()
        assert (
            listener_controller_fixture.read_listener_details().listener_service_url
            is None
        )
        await asyncio.gather(
            listener_controller_fixture.close_listener_controller(),
            listener_controller_fixture.close_listener_controller(),
            second_retry_task,
        )
        await listener_controller_fixture.retry_listener_startup()
        assert listener_build_attempts == ["entered"]
        assert lifespan_released_event.is_set()
        assert (
            listener_controller_fixture.read_listener_summary().listener_lifecycle_status
            == "stopped"
        )
        with bind_exclusive_loopback_port(mcp_listener_port):
            pass

    asyncio.run(verify_coalesced_retry_shutdown())


def test_startup_system_exit_does_not_escape(
    listener_controller_fixture,
    monkeypatch,
    mcp_listener_port,
):
    async def raise_startup_system_exit(
        embedded_server_instance,
        **listener_keyword_options,
    ):
        """Raise SystemExit to simulate a fatal Uvicorn startup failure.

        Args:
            embedded_server_instance: Server whose startup method is under test.
            listener_keyword_options: Optional listener sockets supplied by Uvicorn.
        """
        raise SystemExit(3)

    async def verify_startup_system_exit_handling():
        """Verify a startup SystemExit stays inside the listener failure path."""
        monkeypatch.setattr(
            server.EmbeddedMcpServer,
            "startup",
            raise_startup_system_exit,
        )
        await asyncio.wait_for(
            listener_controller_fixture.retry_listener_startup(),
            5,
        )
        assert (
            listener_controller_fixture.read_listener_details()
            .listener_startup_error.listener_error_code
            == "STARTUP_FAILED"
        )
        assert (
            listener_controller_fixture.read_listener_details().listener_service_url
            is None
        )
        with bind_exclusive_loopback_port(mcp_listener_port):
            pass
        await listener_controller_fixture.close_listener_controller()

    asyncio.run(verify_startup_system_exit_handling())


def test_abnormal_listener_exit_withdraws_address(
    listener_controller_fixture,
    monkeypatch,
    mcp_listener_port,
):
    async def verify_abnormal_listener_exit():
        """Verify an abnormal main-loop failure withdraws the bound address."""
        stop_listener_event = asyncio.Event()

        async def run_failing_main_loop(embedded_server_instance):
            """Wait for the test signal and then fail the Uvicorn main loop.

            Args:
                embedded_server_instance: Embedded Uvicorn server being served.
            """
            await stop_listener_event.wait()
            raise RuntimeError("private failure")

        monkeypatch.setattr(
            server.EmbeddedMcpServer,
            "main_loop",
            run_failing_main_loop,
        )
        await listener_controller_fixture.retry_listener_startup()
        assert listener_controller_fixture.read_listener_details().listener_service_url
        stop_listener_event.set()
        async with asyncio.timeout(5):
            while (
                listener_controller_fixture.read_listener_summary().listener_lifecycle_status
                != "failed"
            ):
                await asyncio.sleep(0.01)
        assert (
            listener_controller_fixture.read_listener_details().listener_service_url
            is None
        )
        assert (
            listener_controller_fixture.read_listener_details()
            .listener_startup_error.listener_error_code
            == "LISTENER_EXITED"
        )
        with bind_exclusive_loopback_port(mcp_listener_port):
            pass
        await listener_controller_fixture.close_listener_controller()

    asyncio.run(verify_abnormal_listener_exit())


def test_shutdown_does_not_repeat_uvicorn_drain_after_timeout(monkeypatch):
    async def verify_uvicorn_shutdown_drain_bound():
        """Verify abnormal exit closes sockets without repeating a stalled drain."""
        embedded_server_instance = server.EmbeddedMcpServer(
            None,
            RuntimeMcpSettings.model_validate({"ASTROPHOTO_MCP_PORT": 18766}),
            lambda: None,
        )
        tcp_listener_server = await asyncio.start_server(
            lambda connection_reader_object, connection_writer_object: connection_writer_object.close(),
            "127.0.0.1",
            0,
        )
        embedded_server_instance.servers = [tcp_listener_server]

        async def wait_for_stalled_close():
            """Block wait_closed until the enclosing test times it out."""
            await asyncio.Event().wait()

        async def run_timed_out_shutdown(
            embedded_server_instance,
            optional_listener_sockets=None,
        ):
            """Close the listener server and reproduce Uvicorn's bounded drain.

            Args:
                embedded_server_instance: Server whose serve method is under test.
                optional_listener_sockets: Optional pre-bound server sockets.
            """
            tcp_listener_server.close()
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(tcp_listener_server.wait_closed(), 0.01)

        monkeypatch.setattr(
            tcp_listener_server,
            "wait_closed",
            wait_for_stalled_close,
        )
        monkeypatch.setattr(
            server.uvicorn.Server,
            "serve",
            run_timed_out_shutdown,
        )
        await asyncio.wait_for(embedded_server_instance.serve(), 1)
        assert not tcp_listener_server.is_serving()

    asyncio.run(verify_uvicorn_shutdown_drain_bound())


def test_graceful_shutdown_drains_accepted_http(
    listener_controller_fixture,
    monkeypatch,
    mcp_listener_port,
):
    async def verify_graceful_http_drain():
        """Verify closing admission drains one accepted HTTP response."""
        request_started_event, request_release_event = (
            asyncio.Event(),
            asyncio.Event(),
        )

        async def process_accepted_http_request(
            asgi_connection_scope,
            asgi_receive_callback,
            asgi_send_callback,
        ):
            """Serve one controlled HTTP response after the test releases it.

            Args:
                asgi_connection_scope: Accepted ASGI connection scope.
                asgi_receive_callback: Callback for receiving request events.
                asgi_send_callback: Callback for sending response events.
            """
            request_started_event.set()
            await request_release_event.wait()
            await asgi_send_callback({"type": "http.response.start", "status": 200, "headers": []})
            await asgi_send_callback({"type": "http.response.body", "body": b"complete"})

        def build_listener_runtime(
            runtime_mcp_settings,
            server_readiness_callback,
            declared_operation_catalog,
        ):
            """Build a fake listener around the controlled ASGI application."""
            return (
                server.EmbeddedMcpServer(
                    process_accepted_http_request,
                    runtime_mcp_settings,
                    server_readiness_callback,
                ),
                nullcontext(),
            )

        monkeypatch.setattr(server, "build_listener_runtime", build_listener_runtime)
        await listener_controller_fixture.retry_listener_startup()
        async with httpx.AsyncClient(trust_env=False) as http_protocol_client:
            accepted_http_request_task = asyncio.create_task(
                http_protocol_client.post(
                    listener_controller_fixture.read_listener_details().listener_service_url
                )
            )
            try:
                await asyncio.wait_for(request_started_event.wait(), 3)
                listener_closing_task = asyncio.create_task(listener_controller_fixture.close_listener_controller())
                await asyncio.sleep(0.25)
                assert not listener_closing_task.done()
                assert (
                    listener_controller_fixture.read_listener_details().listener_service_url
                    is None
                )
            finally:
                request_release_event.set()
            assert (await accepted_http_request_task).text == "complete"
            await asyncio.wait_for(listener_closing_task, 3)
        with bind_exclusive_loopback_port(mcp_listener_port):
            pass

    asyncio.run(verify_graceful_http_drain())


def test_closing_boundary_refuses_new_http_even_before_socket_closes():
    async def verify_closing_listener_boundary():
        """Verify the local boundary refuses new requests during shutdown."""

        async def process_unexpected_mcp_request(
            asgi_connection_scope,
            asgi_receive_callback,
            asgi_send_callback,
        ):
            """Fail if a late request enters the MCP application."""
            pytest.fail("Late request entered MCP")

        embedded_server_instance = server.EmbeddedMcpServer(
            process_unexpected_mcp_request,
            RuntimeMcpSettings.model_validate({"ASTROPHOTO_MCP_PORT": 18766}),
            lambda: None,
        )
        embedded_server_instance.stop_accepting_requests()
        in_memory_asgi_transport = httpx.ASGITransport(app=embedded_server_instance.local_request_filter)
        async with httpx.AsyncClient(transport=in_memory_asgi_transport) as http_protocol_client:
            boundary_probe_response = await http_protocol_client.post("http://127.0.0.1:18766/mcp")
            assert boundary_probe_response.status_code == 503

    asyncio.run(verify_closing_listener_boundary())


def test_registered_tool_cancellation_waits_for_lease_and_late_failure(tmp_path, monkeypatch):
    probe_entered_event, probe_release_event, probe_finished_event = (
        Event(),
        Event(),
        Event(),
    )
    mcp_worker_logger = Mock()
    monkeypatch.setattr(
        concurrency,
        "get_module_logger",
        lambda _: mcp_worker_logger,
    )

    def wait_for_probe_release(probe_service_instance):
        """Block one Probe read until the test releases storage shutdown.

        Args:
            probe_service_instance: Probe service handling the read.
        """
        probe_entered_event.set()
        try:
            assert probe_release_event.wait(5)
            raise RuntimeError("late failure")
        finally:
            probe_finished_event.set()

    monkeypatch.setattr(
        IsolatedProbeService,
        "read_probe_record",
        wait_for_probe_release,
    )

    async def verify_registered_tool_cancellation():
        """Verify cancellation waits for an in-flight worker and its storage lease."""
        runtime_application_settings = RuntimeAppSettings(library_root_path=tmp_path)
        isolated_application_instance = AstroPhotoApplication(
            runtime_application_settings,
            is_trusted_local_host=True,
            library_services_factory=IsolatedProbeService,
        )
        await isolated_application_instance.start_application_lifecycle()
        library_instance_identifier = isolated_application_instance.library_storage_manager.library_instance_identifier
        registered_call_tool = await server.create_mcp_server(build_probe_operation_catalog(isolated_application_instance)).get_tool("call_tool")
        tool_execution_task = asyncio.create_task(registered_call_tool.run({"name": "probe_get"}))
        try:
            assert await asyncio.to_thread(probe_entered_event.wait, 3)
            tool_execution_task.cancel()
            close_application_task = asyncio.create_task(isolated_application_instance.close_application_lifecycle())
            async with asyncio.timeout(3):
                while isolated_application_instance.library_storage_manager.library_instance_identifier is not None:
                    await asyncio.sleep(0)
            assert not tool_execution_task.done()
            assert not close_application_task.done()
            assert not probe_finished_event.is_set()
            with pytest.raises(Timeout):
                FileLock(
                    isolated_application_instance.library_storage_manager.library_storage_layout.library_lock_path,
                    timeout=0,
                ).acquire()
        finally:
            probe_release_event.set()
        with pytest.raises(asyncio.CancelledError):
            await tool_execution_task
        await close_application_task
        assert probe_finished_event.is_set()
        mcp_worker_logger.error.assert_called_once()
        assert mcp_worker_logger.error.call_args.args == ("mcp.worker_failed",)
        assert str(mcp_worker_logger.error.call_args.kwargs["error"]) == "late failure"
        reopened_application_instance = AstroPhotoApplication(
            runtime_application_settings,
            is_trusted_local_host=True,
        )
        await reopened_application_instance.start_application_lifecycle()
        try:
            assert reopened_application_instance.library_storage_manager.library_instance_identifier == library_instance_identifier
        finally:
            await reopened_application_instance.close_application_lifecycle()

    asyncio.run(verify_registered_tool_cancellation())
