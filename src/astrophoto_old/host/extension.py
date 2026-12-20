"""ComfyUI V3 loading and node registration."""

import asyncio
import atexit
import logging
from pathlib import Path
from time import monotonic

from comfy_api.latest import ComfyAPI, ComfyExtension, io

from ..api.routes import existing_runtime, register_routes
from ..api.security import trusted_deployment
from ..nodes.registry import CORE_BUNDLE
from ..software.lifecycle import SoftwareLifecycle
from ..system.log_events import SLOW_HOST_STARTUP_MS
from ..system.startup_log import StartupLog
from ..workflow.results import prompt_result_cache_provider
from ..workflow.registry import SoftwareBundle, register_nodes
from .bootstrap import Runtime, bootstrap
from .events import bind_library_events
from .mcp_runtime import MCP_PORT, McpRuntime, make_event_sink
from .services import HostServices

logger = logging.getLogger(__name__)


class AstroPhotoExtension(ComfyExtension):
    def __init__(self, *, node_bundles: tuple[SoftwareBundle, ...] = ()):
        super().__init__()
        self.node_bundles = node_bundles
        self.registrations = register_nodes(CORE_BUNDLE, *node_bundles)

    def _bind_runtime(self, runtime: Runtime) -> None:
        self.runtime = runtime
        for entry in self.registrations:
            entry.node_type.runtime = runtime

    async def on_load(self) -> None:
        import folder_paths
        import nodes as host_nodes
        from server import PromptServer

        host = PromptServer.instance
        previous = existing_runtime(host.routes)
        if previous is not None:
            self._bind_runtime(previous)
            return

        def registered() -> bool:
            source = CORE_BUNDLE.registrations[0]
            return host_nodes.NODE_CLASS_MAPPINGS.get(source.node_id) is source.node_type

        def ready(storage):
            storage.software = SoftwareLifecycle(
                storage, self.node_bundles, lambda: host.prompt_queue.get_current_queue(),
                lambda key: host.send_sync("astrophoto.software_changed", {"id": key}),
            )
            bind_library_events(storage.db, host)

        runtime = bootstrap(registered, host_temp=folder_paths.get_temp_directory(), on_ready=ready)
        startup_log = StartupLog(Path(folder_paths.get_system_user_directory("astrophoto")) / "logs" / "pending",
                                 runtime.runtime_instance_id,
                                 existing_directory=runtime.config.data_home / "runtime" / "logs")
        runtime.startup_log = startup_log
        runtime.runlog.start(startup_log)
        runtime.previews = {entry.node_id: entry for entry in self.registrations}
        startup_started = monotonic()
        try:
            from comfy.cli_args import args
        except ImportError:
            args = None
        runtime.trusted_local = trusted_deployment(args)
        if runtime.trusted_local:
            directory = folder_paths.get_public_user_directory("default")
            if directory:
                runtime.workflow_root = Path(directory) / "workflows"
        listen = getattr(args, "listen", "").split(",")[0].strip() if args else ""
        port = getattr(args, "port", None)
        host_name = f"[{listen}]" if ":" in listen else listen
        host_url = f"http://{host_name}:{port}" if listen and port else None
        allowed = runtime.trusted_local and not getattr(args, "tls_keyfile", None) and not getattr(args, "tls_certfile", None)
        runtime.mcp = McpRuntime(host_url, allowed=allowed,
                                 event_sink=make_event_sink(runtime.runlog),
                                 on_started=lambda: runtime.runlog.record(
                                     "mcp.started", "finished", outcome="succeeded", source="mcp.server",
                                     attrs={"port": MCP_PORT}),
                                 services=HostServices(runtime, host_url))
        caching = ComfyAPI().caching
        provider = prompt_result_cache_provider(caching.CacheProvider)
        await caching.register_provider(provider)
        try:
            registered_runtime = register_routes(host.routes, runtime)
        except Exception:
            runtime.runlog.record("backend.failed", "finished", outcome="failed",
                                  error_code="ROUTE_REGISTRATION_FAILED", stage="register_routes",
                                  reason_code="handler_exception", failure_role="primary",
                                  source="host.lifecycle",
                                  duration_ms=(monotonic() - startup_started) * 1000)
            await caching.unregister_provider(provider)
            raise
        if registered_runtime is runtime:
            runtime.runlog.record("backend.started", "finished", outcome="succeeded", source="host.lifecycle",
                                  attrs=_host_versions())
            _install_cleanup(host, runtime, caching, provider)
            runtime.lifecycle.start()
            await runtime.mcp.start()
            elapsed = (monotonic() - startup_started) * 1000
            if elapsed >= SLOW_HOST_STARTUP_MS:
                runtime.runlog.record("host.startup", "finished", outcome="succeeded", source="host.lifecycle",
                                      attrs={"step": "registered"}, duration_ms=elapsed)
        else:
            await caching.unregister_provider(provider)
        self._bind_runtime(registered_runtime)

    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        """Expose the same ordered registrations used for previews and execution."""
        return [entry.node_type for entry in self.registrations]


def _install_cleanup(host, runtime: Runtime, caching, provider) -> None:
    def close() -> bool:
        try:
            runtime.lifecycle.close()
        except Exception:
            if not runtime.runlog.record("host.shutdown", "finished", outcome="failed",
                                         error_code="STORAGE_UNAVAILABLE", stage="close_storage",
                                         reason_code="store_closing", failure_role="primary",
                                         source="host.lifecycle", attrs={"step": "close_storage"}):
                logger.exception("Could not close the AstroPhoto library")
            return False
        runtime.runlog.close()
        atexit.unregister(close)
        return True

    async def cleanup(_app) -> None:
        await runtime.mcp.close()
        # Active prompts still need their end callback to release a formal result lease.
        if await asyncio.to_thread(close):
            await caching.unregister_provider(provider)

    atexit.register(close)
    if getattr(host, "app", None) is not None:
        host.app.on_cleanup.append(cleanup)


def _host_versions() -> dict[str, str | None]:
    """Record available diagnostics without imposing a version gate."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        import comfyui_version
        backend = comfyui_version.__version__
    except (ImportError, AttributeError):
        backend = None
    try:
        frontend = version("comfyui-frontend-package")
    except (PackageNotFoundError, ValueError, OSError):
        frontend = None
    return {"comfyui_version": backend, "frontend_version": frontend}
