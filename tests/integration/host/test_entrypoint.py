"""Exercise the thin entry with host API doubles and a real aiohttp application."""

import asyncio
import sys
from dataclasses import replace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from aiohttp import ClientSession, web
from aiohttp.test_utils import TestClient, TestServer
from filelock import FileLock
from tests.support.listener import find_available_loopback_port
from tests.support.nodes.examples import SDK_EXAMPLE_BUNDLE, SDK_SOURCE_DEFINITION

from astrophoto.host.extension import load_host_extension
from astrophoto.nodes import ExternalProgramDefinition
from astrophoto_software import registry as software_bundle_registry


@pytest.fixture
def fake_host_environment(monkeypatch, tmp_path):
    """Install minimal ComfyUI host modules and return the fake prompt server.

    Args:
        monkeypatch: Pytest fixture used to install temporary host modules.
        tmp_path: Isolated configuration and library root for this host.
    """
    host_web_application = web.Application()
    fake_prompt_server = SimpleNamespace(
        app=host_web_application,
        routes=web.RouteTableDef(),
        send_sync=lambda event_name_text, event_payload_value: None,
    )
    fake_cli_arguments = SimpleNamespace(
        listen="127.0.0.1",
        port=8188,
        multi_user=False,
        enable_cors_header=None,
    )
    monkeypatch.setitem(
        sys.modules,
        "comfy_api.latest",
        SimpleNamespace(ComfyExtension=object, io=SimpleNamespace(ComfyNode=object)),
    )
    monkeypatch.setitem(sys.modules, "comfy.cli_args", SimpleNamespace(args=fake_cli_arguments))
    monkeypatch.setitem(
        sys.modules,
        "server",
        SimpleNamespace(PromptServer=SimpleNamespace(instance=fake_prompt_server)),
    )
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(sys, "path", sys.path.copy())
    return fake_prompt_server, fake_cli_arguments


def load_extension_module(module_file_path):
    """Load one extension entry module from a filesystem path.

    Args:
        module_file_path: Path to the Python entry module to load.

    Returns:
        Executed Python module object.
    """
    module_import_spec = spec_from_file_location("test_v3_extension", module_file_path)
    assert module_import_spec and module_import_spec.loader
    loaded_extension_module = module_from_spec(module_import_spec)
    module_import_spec.loader.exec_module(loaded_extension_module)
    return loaded_extension_module


def test_isolated_extension_requires_dedicated_home(
    tmp_path,
    monkeypatch,
    fake_host_environment,
):
    host_web_application = fake_host_environment[0].app
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)
    extension_entry_module = load_extension_module(Path(__file__).parents[2] / "support/host/extension/__init__.py")

    async def run_entrypoint_scenario():
        """Accept only the designated test checkout's own data root."""
        loaded_extension_instance = await extension_entry_module.comfy_entrypoint()
        with pytest.raises(RuntimeError, match="isolated"):
            await loaded_extension_instance.on_load()
        assert not host_web_application.cleanup_ctx
        monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path))
        with pytest.raises(RuntimeError, match="isolated"):
            await loaded_extension_instance.on_load()
        monkeypatch.setattr(extension_entry_module, "ISOLATED_HOST_TEST_ROOT_PATH", tmp_path)
        isolated_data_root = tmp_path / "run" / ".astrophoto"
        monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(isolated_data_root))
        await loaded_extension_instance.on_load()
        assert await loaded_extension_instance.get_node_list() == []
        assert len(host_web_application.cleanup_ctx) == 1

    asyncio.run(run_entrypoint_scenario())


@pytest.fixture
def project_entry_module(fake_host_environment):
    """Import the production entry with the test host already installed.

    Args:
        fake_host_environment: ComfyUI modules and a private aiohttp host.
    """
    return load_extension_module(Path(__file__).parents[3] / "__init__.py")


def test_project_entry_reuses_host_catalog_and_listener(monkeypatch, fake_host_environment, project_entry_module):
    fake_prompt_server, _ = fake_host_environment
    detect_external_program = Mock(return_value=None)
    installed_software_bundle = replace(
        SDK_EXAMPLE_BUNDLE,
        external_program_definition=ExternalProgramDefinition(
            download_location_url="https://example.invalid/",
            program_detection_callback=detect_external_program,
            program_validation_callback=lambda candidate_program_path: ("not_found", None),
            program_creation_callback=lambda candidate_program_path: object(),
        ),
    )
    monkeypatch.setattr(software_bundle_registry, "collect_installed_bundles", lambda: (installed_software_bundle,))

    async def verify_host_reuse():
        """Run two independent V3 discovery passes against the same host."""
        first_extension_instance = await project_entry_module.comfy_entrypoint()
        await first_extension_instance.on_load()
        first_host_application = load_host_extension()
        first_listener_controller = first_host_application.mcp_listener_controller
        first_node_types = await first_extension_instance.get_node_list()
        first_route_count = len(fake_prompt_server.routes)
        assert first_listener_controller is not None and first_route_count > 0
        assert {"PreviewTargetNodeAdapter", SDK_SOURCE_DEFINITION.node_type_identifier} <= {
            host_node_type.__name__ for host_node_type in first_node_types
        }

        second_extension_instance = await project_entry_module.comfy_entrypoint()
        await second_extension_instance.on_load()
        second_node_types = await second_extension_instance.get_node_list()
        assert second_node_types == first_node_types and second_node_types is not first_node_types
        assert load_host_extension(mcp_listener_factory=None) is first_host_application
        assert first_host_application.mcp_listener_controller is first_listener_controller
        assert len(fake_prompt_server.routes) == first_route_count
        assert len(fake_prompt_server.app.cleanup_ctx) == len(fake_prompt_server.app.on_shutdown) == 1
        detect_external_program.assert_called_once_with()

    asyncio.run(verify_host_reuse())


def test_project_entry_skips_core_resources_on_untrusted_host(monkeypatch, fake_host_environment, project_entry_module):
    fake_host_environment[1].multi_user = True
    installed_software_bundle = replace(SDK_EXAMPLE_BUNDLE, declared_node_definitions=(SDK_SOURCE_DEFINITION,))
    monkeypatch.setattr(software_bundle_registry, "collect_installed_bundles", lambda: (installed_software_bundle,))

    async def verify_untrusted_catalog():
        """Keep installed algorithms while withholding local resource and preview nodes."""
        loaded_extension_instance = await project_entry_module.comfy_entrypoint()
        await loaded_extension_instance.on_load()
        bound_host_application = load_host_extension()
        assert bound_host_application.workflow_router_service is None
        assert bound_host_application.registered_node_types == {SDK_SOURCE_DEFINITION.node_type_identifier}
        assert set(bound_host_application.software_registry_service.software_items_by_id) == {
            installed_software_bundle.registered_software_identifier
        }
        assert [host_node_type.__name__ for host_node_type in await loaded_extension_instance.get_node_list()] == [
            SDK_SOURCE_DEFINITION.node_type_identifier
        ]

    asyncio.run(verify_untrusted_catalog())


def test_duplicate_resource_id_leaves_host_unmodified(monkeypatch, fake_host_environment, project_entry_module):
    fake_prompt_server, _ = fake_host_environment
    resource_node_id = "AstroPhotoFileSource"
    conflicting_node_definition = replace(SDK_SOURCE_DEFINITION, node_type_identifier=resource_node_id)
    conflicting_software_bundle = replace(SDK_EXAMPLE_BUNDLE, declared_node_definitions=(conflicting_node_definition,))
    monkeypatch.setattr(software_bundle_registry, "collect_installed_bundles", lambda: (conflicting_software_bundle,))

    async def verify_registration_retry():
        """Failed discovery must not claim the host or prevent corrected discovery."""
        loaded_extension_instance = await project_entry_module.comfy_entrypoint()
        with pytest.raises(ValueError, match=resource_node_id):
            await loaded_extension_instance.on_load()
        assert not fake_prompt_server.routes and not fake_prompt_server.app.cleanup_ctx and not fake_prompt_server.app.on_shutdown
        monkeypatch.setattr(software_bundle_registry, "collect_installed_bundles", lambda: ())
        await loaded_extension_instance.on_load()
        assert await loaded_extension_instance.get_node_list()
        assert fake_prompt_server.routes and len(fake_prompt_server.app.cleanup_ctx) == 1

    asyncio.run(verify_registration_retry())


@pytest.mark.usefixtures("runtime_without_database")
def test_project_entry_reserves_host_port_before_site_start(
    project_entry_module,
    monkeypatch,
    fake_host_environment,
):
    monkeypatch.setattr(software_bundle_registry, "collect_installed_bundles", lambda: ())
    fake_prompt_server, fake_cli_arguments = fake_host_environment
    fake_cli_arguments.port = find_available_loopback_port()
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(fake_cli_arguments.port))
    assert project_entry_module.WEB_DIRECTORY == "./js"

    async def run_reserved_port_scenario():
        """Exercise the root entry with a reserved MCP listener port."""
        loaded_extension_instance = await project_entry_module.comfy_entrypoint()
        await loaded_extension_instance.on_load()
        fake_prompt_server.app.add_routes(fake_prompt_server.routes)
        aiohttp_test_runner = web.AppRunner(fake_prompt_server.app)
        await aiohttp_test_runner.setup()
        try:
            tcp_listening_site = web.TCPSite(
                aiohttp_test_runner,
                fake_cli_arguments.listen,
                fake_cli_arguments.port,
            )
            await tcp_listening_site.start()
            api_base_url = f"http://{fake_cli_arguments.listen}:{fake_cli_arguments.port}/astrophoto/v1"
            async with ClientSession() as http_client_session:
                request_header_values = {"X-AstroPhoto-Local": "1"}
                runtime_status_payload = await (
                    await http_client_session.get(
                        api_base_url + "/status",
                        headers=request_header_values,
                    )
                ).json()
                assert runtime_status_payload["storage"]["status"] == "ready"
                assert runtime_status_payload["mcp"] == {
                    "status": "failed",
                    "reason_code": "port_in_use",
                }
                request_header_values.update(
                    {
                        "X-AstroPhoto-Runtime-ID": runtime_status_payload["runtime_id"],
                        "Sec-Fetch-Site": "same-origin",
                    }
                )
                mcp_retry_payload = await (
                    await http_client_session.post(
                        api_base_url + "/mcp/retry",
                        json={},
                        headers=request_header_values,
                    )
                ).json()
                assert mcp_retry_payload["mcp"] == runtime_status_payload["mcp"]
                assert mcp_retry_payload["capabilities"] == runtime_status_payload["capabilities"]
                for capability_key_name in (
                    "equipment",
                    "equipment_setups",
                    "assets",
                    "asset_import",
                    "tasks",
                ):
                    assert runtime_status_payload["capabilities"][capability_key_name] == {"available": True}
                mcp_details_payload = await (
                    await http_client_session.get(
                        api_base_url + "/mcp",
                        headers=request_header_values,
                    )
                ).json()
                assert mcp_details_payload["error"] == {
                    "code": "PORT_IN_USE",
                    "port": fake_cli_arguments.port,
                }
                assert mcp_details_payload["url"] is None
                assert (
                    await http_client_session.get(
                        api_base_url + "/test/probe",
                        headers=request_header_values,
                    )
                ).status == 404
        finally:
            await aiohttp_test_runner.cleanup()

    asyncio.run(run_reserved_port_scenario())


def test_configuration_conflict_releases_library_and_keeps_host_available(tmp_path, fake_host_environment):
    fake_prompt_server, _ = fake_host_environment

    @fake_prompt_server.routes.get("/host")
    async def read_host_status(incoming_http_request):
        """Serve a route owned by the host.

        Args:
            incoming_http_request: Host health request.
        """
        return web.Response(text="ready")

    bound_host_application = load_host_extension()
    fake_prompt_server.app.add_routes(fake_prompt_server.routes)
    system_settings_path = tmp_path / "system.toml"
    edited_settings_bytes = b"[postgres]\nport_attempts = 6\n"
    system_settings_path.write_bytes(edited_settings_bytes)

    async def verify_failure_isolation():
        """A late configuration edit cannot prevent unrelated HTTP traffic."""
        async with TestClient(TestServer(fake_prompt_server.app)) as http_test_client:
            assert await (await http_test_client.get("/host")).text() == "ready"
            assert (await http_test_client.get("/astrophoto/v1/status")).status == 503
            assert bound_host_application.library_storage_manager.library_lifecycle_status == "closed"
            assert system_settings_path.read_bytes() == edited_settings_bytes
            assert not (tmp_path / "preferences.toml").exists()
            with FileLock(str(tmp_path) + ".lock", timeout=0):
                assert not (tmp_path / "database/postgres/postmaster.pid").exists()

    asyncio.run(verify_failure_isolation())
