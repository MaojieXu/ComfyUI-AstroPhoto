"""Exercise the thin entry with host API doubles and a real aiohttp application."""

import asyncio
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest
from aiohttp import ClientSession, web
from tests.support.listener import find_available_loopback_port


@pytest.fixture
def fake_host_environment(monkeypatch, tmp_path):
    """Install minimal ComfyUI host modules and return the fake prompt server.

    Args:
        monkeypatch: Pytest fixture used to install temporary host modules.
        tmp_path: Temporary directory used for host folder resolution.
    """
    host_web_application = web.Application()
    fake_prompt_server = SimpleNamespace(
        app=host_web_application,
        routes=web.RouteTableDef(),
        send_sync=lambda event_name_text, event_payload_value: None,
    )
    fake_cli_arguments = SimpleNamespace(
        listen="127.0.0.1",
        port=find_available_loopback_port(),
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
    monkeypatch.setitem(
        sys.modules,
        "folder_paths",
        SimpleNamespace(get_system_user_directory=lambda system_directory_name: tmp_path / system_directory_name),
    )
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


def test_v3_entrypoint_requires_explicit_home_and_loads_once(
    tmp_path,
    monkeypatch,
    fake_host_environment,
):
    host_web_application = fake_host_environment[0].app
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)
    extension_entry_module = load_extension_module(Path(__file__).parents[2] / "support/host/extension/__init__.py")

    async def run_entrypoint_scenario():
        """Exercise isolated extension loading and repeated entrypoint calls."""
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
        await (await extension_entry_module.comfy_entrypoint()).on_load()
        assert await loaded_extension_instance.get_node_list() == []
        assert len(host_web_application.cleanup_ctx) == 1
        aiohttp_test_runner = web.AppRunner(host_web_application)
        await aiohttp_test_runner.setup()
        try:
            assert (isolated_data_root / "logs").is_dir()
        finally:
            await aiohttp_test_runner.cleanup()

    asyncio.run(run_entrypoint_scenario())


def test_project_entry_registers_core_nodes(tmp_path, monkeypatch, fake_host_environment):
    from dataclasses import replace

    from tests.support.nodes.examples import SDK_EXAMPLE_BUNDLE, SDK_SOURCE_DEFINITION

    from astrophoto_software import registry as software_bundle_registry

    installed_software_bundle = replace(
        SDK_EXAMPLE_BUNDLE,
        registered_software_identifier="fixture",
        declared_node_definitions=(
            replace(SDK_SOURCE_DEFINITION, node_type_identifier="FixtureSource"),
        ),
    )
    monkeypatch.setattr(
        software_bundle_registry,
        "collect_installed_bundles",
        lambda: (installed_software_bundle,),
    )
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path))
    extension_entry_module = load_extension_module(Path(__file__).parents[3] / "__init__.py")

    async def run_project_entry_scenario():
        """Load the trusted host catalog and check the core registration."""
        loaded_extension_instance = await extension_entry_module.comfy_entrypoint()
        await loaded_extension_instance.on_load()
        registered_node_names = [host_node_class.__name__ for host_node_class in await loaded_extension_instance.get_node_list()]
        assert "PreviewTargetNodeAdapter" in registered_node_names and "FixtureSource" in registered_node_names

    asyncio.run(run_project_entry_scenario())


def test_project_entry_skips_core_resources_on_untrusted_host(
    tmp_path,
    monkeypatch,
    fake_host_environment,
):
    from dataclasses import replace

    from tests.support.nodes.examples import SDK_EXAMPLE_BUNDLE, SDK_SOURCE_DEFINITION

    from astrophoto.host import extension as host_extension_module
    from astrophoto_software import registry as software_bundle_registry

    extension_entry_module = load_extension_module(Path(__file__).parents[3] / "__init__.py")
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path))
    installed_software_bundle = replace(
        SDK_EXAMPLE_BUNDLE,
        registered_software_identifier="fixture",
        declared_node_definitions=(
            replace(SDK_SOURCE_DEFINITION, node_type_identifier="FixtureSource"),
        ),
    )
    monkeypatch.setattr(
        software_bundle_registry,
        "collect_installed_bundles",
        lambda: (installed_software_bundle,),
    )
    monkeypatch.setattr(
        host_extension_module,
        "is_trusted_local_deployment",
        lambda *unused_positional_arguments, **unused_keyword_arguments: False,
    )
    host_application_instance = host_extension_module.load_host_extension()

    async def run_untrusted_entrypoint_scenario():
        """Check resource exclusion at the untrusted entry point."""
        loaded_extension_instance = await extension_entry_module.comfy_entrypoint()
        await loaded_extension_instance.on_load()
        assert host_application_instance.registered_node_types == {"FixtureSource"}
        assert set(host_application_instance.software_registry_service.software_items_by_id) == {"fixture"}
        assert [host_node_class.__name__ for host_node_class in await loaded_extension_instance.get_node_list()] == ["FixtureSource"]

    asyncio.run(run_untrusted_entrypoint_scenario())


def test_project_entry_reserves_host_port_before_site_start(
    tmp_path,
    monkeypatch,
    fake_host_environment,
):
    from astrophoto_software import registry as software_bundle_registry

    monkeypatch.setattr(software_bundle_registry, "collect_installed_bundles", lambda: ())
    fake_prompt_server, fake_cli_arguments = fake_host_environment
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(fake_cli_arguments.port))
    extension_entry_module = load_extension_module(Path(__file__).parents[3] / "__init__.py")
    assert extension_entry_module.WEB_DIRECTORY == "./js"

    async def run_reserved_port_scenario():
        """Exercise the root entry with a reserved MCP listener port."""
        loaded_extension_instance = await extension_entry_module.comfy_entrypoint()
        await loaded_extension_instance.on_load()
        await (await extension_entry_module.comfy_entrypoint()).on_load()
        assert len(fake_prompt_server.app.cleanup_ctx) == 1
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


def test_repeated_load_extension_ignores_later_injections(
    tmp_path,
    monkeypatch,
    fake_host_environment,
):
    from tests.support.probe import IsolatedProbeService

    from astrophoto.host import extension as host_extension_module

    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path))
    first_listener_options = []

    def build_first_listener(**listener_keyword_options):
        """Build the first listener double and record its options.

        Args:
            listener_keyword_options: Options supplied by the extension loader.
        """
        first_listener_options.append(listener_keyword_options)
        return SimpleNamespace(
            on_activity_callback=None,
            read_listener_summary=lambda: SimpleNamespace(status="stopped"),
            read_listener_details=lambda: None,
            retry_listener_startup=lambda: None,
            start_listener_task=lambda: None,
            stop_listener_admission=lambda: None,
            close_listener_controller=lambda: None,
        )

    def build_second_listener(**listener_keyword_options):
        """Reject a second listener factory invocation."""
        raise AssertionError("Second listener factory was invoked")

    def create_second_services(database_transaction_manager, library_layout_directory):
        """Reject second service factory invocation."""
        raise AssertionError("Second services factory was invoked")

    first_application_instance = host_extension_module.load_host_extension(
        library_services_factory=IsolatedProbeService,
        mcp_listener_factory=build_first_listener,
        extension_catalog_factory=lambda bound_application_instance: SimpleNamespace(),
    )
    route_count_after_first = len(fake_host_environment[0].routes)
    runtime_identifier_after_first = first_application_instance.application_runtime_context.application_runtime_identifier

    second_application_instance = host_extension_module.load_host_extension(
        library_services_factory=create_second_services,
        mcp_listener_factory=build_second_listener,
        configured_route_entries=(object(),),
        extension_catalog_factory=lambda bound_application_instance: (_ for _ in ()).throw(
            AssertionError("Second catalog factory was invoked")
        ),
    )

    assert second_application_instance is first_application_instance
    assert len(first_listener_options) == 1
    assert len(fake_host_environment[0].app.cleanup_ctx) == 1
    assert len(fake_host_environment[0].app.on_shutdown) == 1
    assert len(fake_host_environment[0].routes) == route_count_after_first
    assert first_application_instance.application_runtime_context.application_runtime_identifier == runtime_identifier_after_first
    assert first_application_instance.is_production_services_enabled is False
