"""Install the extension before ComfyUI materializes its route table."""

from collections.abc import AsyncIterator, Callable, Sequence
from functools import partial
from pathlib import Path
from typing import cast

from aiohttp import web

from ..api.middleware.security import trusted_deployment
from ..api.registry import build_routes
from ..api.router import Route, register_routes
from ..app import Application
from ..core.config import load_runtime_settings
from ..core.constants import DEFAULT_MCP_HOST
from ..database.connection.transactions import DatabaseTransactionManager
from ..mcp.discovery import Catalog
from ..mcp.lifecycle import Listener
from ..services.environment.service import EnvironmentSettingsService
from ..services.workflow import WorkflowClientRouterService
from ..storage.library.layout import LibraryStorageLayout
from .events import publish_activity, publish_change, publish_software

_APPLICATION = web.AppKey("astrophoto.application", Application)


async def _lifetime(host: web.Application) -> AsyncIterator[None]:
    application = host[_APPLICATION]
    try:
        await application.start()
        yield
    finally:
        await application.close()


async def _shutdown(host: web.Application) -> None:
    host[_APPLICATION].stop_accepting()


def install(host: web.Application, table: web.RouteTableDef, application: Application[object], routes: Sequence[Route] = ()) -> None:
    previous = host.get(_APPLICATION)
    if previous is not None and previous is not application:
        raise RuntimeError("Another application owns this host")
    if host.frozen or host.on_startup.frozen or host.on_shutdown.frozen or host.cleanup_ctx.frozen:
        raise RuntimeError("Host registration has closed")
    if register_routes(table, application.runtime, routes) is not application.runtime:
        raise RuntimeError("Another application owns these routes")
    if previous is None:
        host[_APPLICATION] = application
        host.cleanup_ctx.append(_lifetime)
        host.on_shutdown.append(_shutdown)


def _production_catalog(app: Application[object]) -> Catalog:
    """Defer catalog imports to isolate listener failures from HTTP startup."""
    from ..mcp.registry import build_catalog
    from ..services import LibraryServiceRegistry

    return build_catalog(cast(Application[LibraryServiceRegistry], app))


def _is_image_demo(home: Path) -> bool:
    """Select only the isolated development copy, never a redirected directory."""
    root = Path(__file__).resolve().parents[3]
    expected = root / ".artifact/image-demo/.astrophoto"
    if home != expected or not (root / "src/astrophoto_software/image_demo.py").is_file():
        return False
    if expected.resolve() != expected:
        raise ValueError("Image demo requires a dedicated physical data directory")
    return True


def load_extension(
    *,
    services: Callable[[DatabaseTransactionManager, LibraryStorageLayout], object] | None = None,
    listener_factory: Callable[..., Listener] | None = Listener,
    routes: Sequence[Route] = (),
    catalog: Callable[[Application[object]], Catalog] = _production_catalog,
) -> Application[object]:
    """Load one configuration snapshot before registering services and routes."""
    from comfy.cli_args import args
    from server import PromptServer

    server: PromptServer = PromptServer.instance
    existing = server.app.get(_APPLICATION)
    if existing is not None:
        return cast(Application[object], existing)
    trusted = trusted_deployment(args.listen, multi_user=args.multi_user, enable_cors_header=args.enable_cors_header)
    environment = EnvironmentSettingsService(args.port) if services is None else None
    settings = environment.runtime_settings_manager.get_runtime_settings() if environment else load_runtime_settings()
    application = Application(
        settings,
        image_demo=_is_image_demo(settings.data_home),
        environment=environment,
        trusted_local=trusted,
        services=services,
        publish_change=partial(publish_change, server.send_sync),
    )

    application.software.software_change_listener = partial(publish_software, server.send_sync, application.runtime.runtime_id)
    if listener_factory:
        if trusted and services is None:
            application.workflow = WorkflowClientRouterService(server.send_sync, lambda sid: sid in server.sockets)
        # aiohttp runs startup callbacks before TCPSite binds the host socket.
        addresses = {address.strip().lower() for address in args.listen.split(",")}
        reserved_port = args.port if addresses.intersection({DEFAULT_MCP_HOST, "localhost"}) else None
        application.listener = listener_factory(
            trusted_local=trusted,
            catalog_factory=partial(catalog, application),
            reserved_port=reserved_port,
            **(
                {"port": environment.runtime_settings_manager.startup_preference_values.mcp_port}
                if environment and "mcp_port" not in environment.runtime_settings_manager.external_process_overrides
                else {}
            ),
        )
        application.listener.on_activity = partial(publish_activity, server.send_sync, application.runtime.runtime_id)
    install(server.app, server.routes, application, build_routes(application, extra=routes))
    return application
