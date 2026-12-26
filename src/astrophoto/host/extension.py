"""Install the extension before ComfyUI materializes its route table."""

from collections.abc import AsyncIterator, Callable, Sequence
from functools import partial
from pathlib import Path
from typing import cast

from aiohttp import web

from ..api.middleware.security import is_trusted_local_deployment
from ..api.registry import build_http_routes
from ..api.router import HttpRouteDefinition, register_http_routes
from ..app import AstroPhotoApplication, ConfigurationPublicationError
from ..core.config import load_runtime_settings
from ..core.constants import DEFAULT_MCP_HOST
from ..core.logging import write_fallback_message
from ..database.connection.transactions import DatabaseTransactionManager
from ..mcp.discovery import PublicOperationCatalog
from ..mcp.lifecycle import McpListenerController
from ..services.environment.service import EnvironmentSettingsService
from ..services.workflow import WorkflowClientRouterService
from ..storage.library.layout import LibraryStorageLayout
from .events import publish_mcp_activity, publish_resource_change, publish_software_change

_HOST_APPLICATION_KEY = web.AppKey("astrophoto.application", AstroPhotoApplication)


async def _run_application_lifetime(host_application_instance: web.Application) -> AsyncIterator[None]:
    """Start and close the bound application around the host lifetime.

    Args:
        host_application_instance: aiohttp host application owning the extension.

    Yields:
        Once after the bound application has opened and before it closes.
    """
    bound_application_instance = host_application_instance[_HOST_APPLICATION_KEY]
    try:
        await bound_application_instance.start_application_lifecycle()
    except ConfigurationPublicationError as configuration_publication_error:
        # Only a successfully drained configuration failure may leave the host running.
        write_fallback_message(f"stage=publish_configuration reason={configuration_publication_error}")
        yield
        return
    try:
        yield
    finally:
        await bound_application_instance.close_application_lifecycle()


async def _stop_application_requests(host_application_instance: web.Application) -> None:
    """Stop admitting new requests when the host begins shutdown."""
    host_application_instance[_HOST_APPLICATION_KEY].stop_accepting_application_requests()


def install_host_extension(
    host_application_instance: web.Application,
    host_route_table: web.RouteTableDef,
    bound_application_instance: AstroPhotoApplication[object],
    custom_route_entries: Sequence[HttpRouteDefinition] = (),
) -> None:
    """Install one application on a host before the host route table freezes.

    Args:
        host_application_instance: aiohttp host application receiving the extension.
        host_route_table: Host route table receiving the AstroPhoto routes.
        bound_application_instance: Application to bind to the host.
        custom_route_entries: Additional route declarations registered with the extension.
    """
    previous_application_instance = host_application_instance.get(_HOST_APPLICATION_KEY)
    if previous_application_instance is not None and previous_application_instance is not bound_application_instance:
        raise RuntimeError("Another application owns this host")
    if (
        host_application_instance.frozen
        or host_application_instance.on_startup.frozen
        or host_application_instance.on_shutdown.frozen
        or host_application_instance.cleanup_ctx.frozen
    ):
        raise RuntimeError("Host registration has closed")
    if (
        register_http_routes(
            host_route_table,
            bound_application_instance.application_runtime_context,
            custom_route_entries,
        )
        is not bound_application_instance.application_runtime_context
    ):
        raise RuntimeError("Another application owns these routes")
    if previous_application_instance is None:
        host_application_instance[_HOST_APPLICATION_KEY] = bound_application_instance
        host_application_instance.cleanup_ctx.append(_run_application_lifetime)
        host_application_instance.on_shutdown.append(_stop_application_requests)


def _build_production_catalog(bound_application_instance: AstroPhotoApplication[object]) -> PublicOperationCatalog:
    """Defer catalog imports to isolate listener failures from HTTP startup.

    Args:
        bound_application_instance: Application supplying registered domain services.

    Returns:
        Public operation catalog built from the production service bindings.
    """
    from ..mcp.registry import build_operation_catalog
    from ..services import LibraryServiceRegistry

    return build_operation_catalog(cast(AstroPhotoApplication[LibraryServiceRegistry], bound_application_instance))


def _is_dedicated_image_demo_home(configured_data_home_path: Path) -> bool:
    """Select only the isolated development copy, never a redirected directory.

    Args:
        configured_data_home_path: Candidate data root for the native IMAGE demo.

    Returns:
        True only for the dedicated physical development data directory.
    """
    repository_root_directory = Path(__file__).resolve().parents[3]
    expected_demo_data_home = repository_root_directory / ".artifact/image-demo/.astrophoto"
    if (
        configured_data_home_path != expected_demo_data_home
        or not (repository_root_directory / "src/astrophoto_software/image_demo.py").is_file()
    ):
        return False
    if expected_demo_data_home.resolve() != expected_demo_data_home:
        raise ValueError("Image demo requires a dedicated physical data directory")
    return True


def load_host_extension(
    *,
    node_catalog_factory: Callable[[AstroPhotoApplication[object]], tuple[type, ...]] | None = None,
    library_services_factory: Callable[[DatabaseTransactionManager, LibraryStorageLayout], object] | None = None,
    mcp_listener_factory: Callable[..., McpListenerController] | None = McpListenerController,
    configured_route_entries: Sequence[HttpRouteDefinition] = (),
    extension_catalog_factory: Callable[[AstroPhotoApplication[object]], PublicOperationCatalog] = _build_production_catalog,
) -> AstroPhotoApplication[object]:
    """Load one configuration snapshot before registering services and routes.

    Repeated calls return the application already installed on the host, so the
    first assembly and its injected dependencies remain effective.

    Args:
        node_catalog_factory: Build ComfyUI node classes during first assembly, before installing host callbacks.
        library_services_factory: Optional production service factory for the application.
        mcp_listener_factory: Optional MCP listener factory applied during first assembly.
        configured_route_entries: Additional route declarations installed with the host extension.
        extension_catalog_factory: Public catalog factory bound to the application on first assembly.

    Returns:
        The application instance bound to the current PromptServer host.
    """
    from comfy.cli_args import args
    from server import PromptServer

    prompt_server_instance: PromptServer = PromptServer.instance
    existing_application_instance = prompt_server_instance.app.get(_HOST_APPLICATION_KEY)
    if existing_application_instance is not None:
        return cast(AstroPhotoApplication[object], existing_application_instance)
    is_trusted_deployment = is_trusted_local_deployment(
        args.listen,
        is_multi_user_deployment=args.multi_user,
        configured_cors_header=args.enable_cors_header,
    )
    environment_settings_service = EnvironmentSettingsService(args.port) if library_services_factory is None else None
    runtime_application_settings = (
        environment_settings_service.runtime_settings_manager.get_runtime_settings()
        if environment_settings_service
        else load_runtime_settings()
    )
    host_application_instance = AstroPhotoApplication(
        runtime_application_settings,
        is_image_demo_enabled=_is_dedicated_image_demo_home(runtime_application_settings.library_root_path),
        environment_settings_service=environment_settings_service,
        is_trusted_local_host=is_trusted_deployment,
        library_services_factory=library_services_factory,
        change_publication_callback=partial(publish_resource_change, prompt_server_instance.send_sync),
    )

    if node_catalog_factory is not None:
        host_application_instance.host_node_types = node_catalog_factory(host_application_instance)

    host_application_instance.software_registry_service.software_change_listener = partial(
        publish_software_change,
        prompt_server_instance.send_sync,
        host_application_instance.application_runtime_context.application_runtime_identifier,
    )
    if mcp_listener_factory:
        if is_trusted_deployment and library_services_factory is None:
            host_application_instance.workflow_router_service = WorkflowClientRouterService(
                prompt_server_instance.send_sync,
                lambda client_socket_identifier: client_socket_identifier in prompt_server_instance.sockets,
            )
        # aiohttp runs startup callbacks before TCPSite binds the host socket.
        listen_address_values = {listen_address_text.strip().lower() for listen_address_text in args.listen.split(",")}
        reserved_listener_port = args.port if listen_address_values.intersection({DEFAULT_MCP_HOST, "localhost"}) else None
        host_application_instance.mcp_listener_controller = mcp_listener_factory(
            is_trusted_local=is_trusted_deployment,
            operation_catalog_factory=partial(extension_catalog_factory, host_application_instance),
            reserved_listener_port=reserved_listener_port,
            mcp_startup_configuration=environment_settings_service.runtime_settings_manager.mcp_startup_configuration
            if environment_settings_service
            else None,
        )
        host_application_instance.mcp_listener_controller.on_activity_callback = partial(
            publish_mcp_activity,
            prompt_server_instance.send_sync,
            host_application_instance.application_runtime_context.application_runtime_identifier,
        )
    install_host_extension(
        prompt_server_instance.app,
        prompt_server_instance.routes,
        host_application_instance,
        build_http_routes(
            host_application_instance,
            extra_route_definitions=configured_route_entries,
        ),
    )
    return host_application_instance
