"""ComfyUI V3 loading and node registration."""

import asyncio
import atexit
import logging
from pathlib import Path
from time import monotonic

from comfy_api.latest import ComfyAPI, ComfyExtension, io

from ..api.routes import existing_runtime, register_routes
from ..api.security import trusted_deployment
from ..nodes.bundle import node_types as core_node_types
from ..system.log_events import SLOW_HOST_STARTUP_MS
from ..system.startup_log import StartupLog
from ..workflow.results import prompt_result_cache_provider
from ..workflow.registry import SoftwareBundle, register_nodes
from .bootstrap import Runtime, bootstrap
from .bundles import ProcessingBundle
from .compatibility import payload as compatibility_payload
from .events import bind_library_events
from .mcp_runtime import MCP_PORT, McpRuntime, make_event_sink
from .services import HostServices

logger = logging.getLogger(__name__)


class AstroPhotoExtension(ComfyExtension):
    def __init__(self, *, extensions: tuple[ProcessingBundle, ...] = (), node_bundles: tuple[SoftwareBundle, ...] = ()):
        super().__init__()
        if len(extensions) > 1:
            raise ValueError("Only one processing extension is supported")
        self.extensions = extensions
        self.registrations = register_nodes(*node_bundles)
        self.processing_bundle = extensions[0] if extensions else None

    def _bind_runtime(self, runtime: Runtime) -> None:
        self.runtime = runtime
        self.processing_bundle = runtime.processing_bundle
        self.extensions = (self.processing_bundle,) if self.processing_bundle is not None else ()
        for node in core_node_types():
            node.runtime = runtime
        for extension in self.extensions:
            for node in extension.node_types():
                node.runtime = runtime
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
            file_source, *_ = core_node_types()
            return host_nodes.NODE_CLASS_MAPPINGS.get(file_source.astrophoto_registration.node_id) is file_source

        runtime = bootstrap(registered, processing_bundle=self.processing_bundle,
                            host_temp=folder_paths.get_temp_directory(),
                            on_ready=lambda storage: bind_library_events(storage.db, host))
        startup_log = StartupLog(Path(folder_paths.get_system_user_directory("astrophoto")) / "logs" / "pending",
                                 runtime.runtime_instance_id,
                                 existing_directory=runtime.config.data_home / "runtime" / "logs")
        runtime.startup_log = startup_log
        runtime.runlog.start(startup_log)
        node_types = await self.get_node_list()
        for node_type in node_types:
            registration = getattr(node_type, "astrophoto_registration", None)
            if registration is not None and registration.node_id == "AstroPhotoFileSource":
                runtime.previews[registration.node_id] = registration
                continue
            declaration = getattr(node_type, "astrophoto_definition", None)
            if declaration is not None and declaration.preview is not None:
                runtime.previews[declaration.node_id] = declaration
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
            components = {item["component"]: item["detected"]
                          for item in compatibility_payload(runtime)["components"]}
            runtime.runlog.record("backend.started", "finished", outcome="succeeded", source="host.lifecycle",
                                  attrs={"comfyui_version": components.get("backend"),
                                        "frontend_version": components.get("frontend")})
            _install_cleanup(host, runtime, caching, provider)
            await runtime.mcp.start()
            elapsed = (monotonic() - startup_started) * 1000
            if elapsed >= SLOW_HOST_STARTUP_MS:
                runtime.runlog.record("host.startup", "finished", outcome="succeeded", source="host.lifecycle",
                                      attrs={"step": "registered"}, duration_ms=elapsed)
        else:
            await caching.unregister_provider(provider)
        self._bind_runtime(registered_runtime)

    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        """Merge optional node-only bundles without requiring storage or processing hooks."""
        nodes = [*core_node_types(), *(node for extension in self.extensions for node in extension.node_types())]
        if self.registrations:
            occupied = {node.define_schema().node_id for node in nodes}
            for entry in self.registrations:
                if entry.node_id in occupied:
                    raise ValueError(f"Bundle {entry.bundle_id!r} conflicts with registered host node {entry.node_id!r}")
                nodes.append(entry.node_type)
        return nodes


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
