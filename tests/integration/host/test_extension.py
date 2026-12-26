"""Exercise host extension installation, shutdown, and cleanup behavior."""

import asyncio
from threading import Event

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.dependencies import RequestStorageScope
from astrophoto.api.middleware.security import RequestAccessPolicy
from astrophoto.api.router import HTTP_API_BASE_PATH, JsonHttpRouteDefinition
from astrophoto.host.extension import install_host_extension


def build_check_route(route_action_callback):
    """Build one minimal runtime check route for host integration tests.

    Args:
        route_action_callback: Callback executed for the route request.

    Returns:
        Route declaration bound to the runtime scope.
    """
    return JsonHttpRouteDefinition(
        http_method_name="GET",
        route_path_template="/check",
        route_action_callback=route_action_callback,
        request_access_policy=RequestAccessPolicy.PUBLIC,
        response_output_model=None,
        storage_request_scope=RequestStorageScope.RUNTIME,
        success_status_code=204,
    )


def test_host_registration_is_exclusive_and_precedes_freeze(host_application_factory, tmp_path):
    host_web_application = web.Application()
    host_route_table = web.RouteTableDef()
    primary_application_instance = host_application_factory()
    secondary_application_instance = host_application_factory()
    installed_route_entries = [build_check_route(lambda *_: None)]
    install_host_extension(
        host_web_application,
        host_route_table,
        primary_application_instance,
        installed_route_entries,
    )
    install_host_extension(
        host_web_application,
        host_route_table,
        primary_application_instance,
        installed_route_entries,
    )
    assert len(host_route_table) == len(host_web_application.cleanup_ctx) == 1
    with pytest.raises(RuntimeError, match="owns"):
        install_host_extension(
            host_web_application,
            host_route_table,
            secondary_application_instance,
            installed_route_entries,
        )
    with pytest.raises(RuntimeError, match="owns"):
        install_host_extension(
            web.Application(),
            host_route_table,
            secondary_application_instance,
            installed_route_entries,
        )
    assert primary_application_instance.application_runtime_context.application_runtime_identifier != secondary_application_instance.application_runtime_context.application_runtime_identifier
    host_web_application.freeze()
    with pytest.raises(RuntimeError, match="closed"):
        install_host_extension(
            host_web_application,
            host_route_table,
            primary_application_instance,
            installed_route_entries,
        )
    assert not (tmp_path / "logs").exists()


@pytest.mark.usefixtures("runtime_without_database")
def test_shutdown_rejects_new_requests_and_drains_real_http(host_application_factory):
    request_entered_event = Event()
    request_release_event = Event()
    request_exited_event = Event()

    def process_check_request(*unused_request_arguments):
        """Block one real HTTP check request until the test releases it.

        Args:
            unused_request_arguments: Request arguments supplied by the host router.
        """
        request_entered_event.set()
        assert request_release_event.wait(5)
        request_exited_event.set()

    async def run_http_drain_scenario():
        """Exercise shutdown against an in-flight real HTTP request."""
        host_web_application = web.Application()
        host_route_table = web.RouteTableDef()
        host_application_instance = host_application_factory()
        install_host_extension(
            host_web_application,
            host_route_table,
            host_application_instance,
            [build_check_route(process_check_request)],
        )
        host_web_application.add_routes(host_route_table)
        async with TestClient(TestServer(host_web_application)) as http_test_client:
            active_http_request_task = asyncio.create_task(http_test_client.get(HTTP_API_BASE_PATH + "/check"))
            try:
                assert await asyncio.to_thread(request_entered_event.wait, 3)
                await host_web_application.shutdown()
                application_closing_task = asyncio.create_task(host_web_application.cleanup())
                assert (await http_test_client.get(HTTP_API_BASE_PATH + "/check")).status == 503
                assert not application_closing_task.done()
            finally:
                request_release_event.set()
            await asyncio.wait_for(application_closing_task, 3)
            assert request_exited_event.is_set()
            assert (await active_http_request_task).status == 204
        with pytest.raises(RuntimeError, match="restart"):
            await host_application_instance.start_application_lifecycle()

    asyncio.run(run_http_drain_scenario())


@pytest.mark.usefixtures("runtime_without_database")
def test_runner_cleanup_releases_session_file(host_application_factory, tmp_path):
    async def run_runner_cleanup_scenario():
        """Release the new log file through the actual aiohttp cleanup context."""
        host_web_application = web.Application()
        host_application_instance = host_application_factory()
        install_host_extension(host_web_application, web.RouteTableDef(), host_application_instance)
        aiohttp_test_runner = web.AppRunner(host_web_application)
        await aiohttp_test_runner.setup()
        try:
            session_log_file_path = host_application_instance._runtime_log_handler.session_log_path
            assert session_log_file_path.parent == tmp_path / "logs" and session_log_file_path.is_file()
        finally:
            await aiohttp_test_runner.cleanup()
        with host_application_instance.request_application_operation() as is_operation_admitted:
            assert not is_operation_admitted
        session_log_file_path.unlink()

    asyncio.run(run_runner_cleanup_scenario())


def test_unknown_root_keeps_runtime_available_without_logging(host_application_factory, tmp_path):
    async def run_unknown_root_scenario():
        """Exercise operation admission when the configured data root is invalid."""
        unowned_file_path = tmp_path / "external.fits"
        unowned_file_path.write_bytes(b"original")
        host_application_instance = host_application_factory()
        host_web_application = web.Application()
        install_host_extension(host_web_application, web.RouteTableDef(), host_application_instance)
        aiohttp_test_runner = web.AppRunner(host_web_application)
        await aiohttp_test_runner.setup()
        assert host_application_instance.library_storage_manager.library_lifecycle_status == "unavailable"
        with host_application_instance.request_application_operation() as is_operation_admitted:
            assert is_operation_admitted
        await aiohttp_test_runner.cleanup()
        assert unowned_file_path.read_bytes() == b"original"
        assert not (tmp_path / "database").exists()
        assert not (tmp_path / "logs").exists()

    asyncio.run(run_unknown_root_scenario())
