"""ComfyUI V3 loading and node registration."""

import asyncio
import atexit
import logging
from pathlib import Path

from comfy_api.latest import ComfyAPI, ComfyExtension, io

from ...extension.core.bundle import node_types as core_node_types
from ...extension.node_components.preview import registered_widgets
from ..api.routes import existing_runtime, register_routes
from ..api.security import trusted_deployment
from ..workflow.preview.candidates import registered_candidates
from ..workflow.preview.definition import registered_file_previews
from ..workflow.results import prompt_result_cache_provider
from .bootstrap import Runtime, bootstrap
from .bundles import ProcessingBundle
from .events import bind_library_events
from .mcp_runtime import McpRuntime

logger = logging.getLogger(__name__)


class AstroPhotoExtension(ComfyExtension):
    def __init__(self, *, extensions: tuple[ProcessingBundle, ...] = ()):
        super().__init__()
        if len(extensions) > 1:
            raise ValueError("Only one processing extension is supported")
        self.extensions = extensions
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
            return host_nodes.NODE_CLASS_MAPPINGS.get(file_source.astrophoto_definition.node_id) is file_source

        runtime = bootstrap(registered, processing_bundle=self.processing_bundle,
                            host_temp=folder_paths.get_temp_directory(),
                            on_ready=lambda storage: bind_library_events(storage.db, host))
        node_types = await self.get_node_list()
        runtime.preview_candidates = registered_candidates(node_types)
        runtime.preview_widgets = registered_widgets(node_types)
        runtime.file_previews = registered_file_previews(node_types)
        runtime.runlog.record("host.startup", "started", source="host.lifecycle")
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
        def ready_root():
            snapshot, storage = runtime.lifecycle.view()
            return storage.root if snapshot["status"] == "ready" and storage is not None else None

        runtime.mcp = McpRuntime(host_url, runtime.runtime_instance_id, allowed=allowed, root_provider=ready_root,
                                 route_prefix=runtime.mcp_route_prefix + "/")
        caching = ComfyAPI().caching
        provider = prompt_result_cache_provider(caching.CacheProvider)
        await caching.register_provider(provider)
        try:
            registered_runtime = register_routes(host.routes, runtime)
        except Exception:
            await caching.unregister_provider(provider)
            runtime.runlog.record("host.startup", "finished", outcome="failed", error_code="INTERNAL_STORAGE_ERROR", source="host.lifecycle")
            raise
        runtime.runlog.record("host.startup", "finished", outcome="succeeded", source="host.lifecycle")
        if registered_runtime is runtime:
            _install_cleanup(host, runtime, caching, provider)
            await runtime.mcp.start()
        else:
            await caching.unregister_provider(provider)
        self._bind_runtime(registered_runtime)

    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [*core_node_types(), *(node for extension in self.extensions for node in extension.node_types())]


def _install_cleanup(host, runtime: Runtime, caching, provider) -> None:
    def close() -> bool:
        runtime.runlog.record("host.shutdown", "started", source="host.lifecycle")
        try:
            runtime.lifecycle.close()
        except Exception:
            logger.exception("Could not close the AstroPhoto library")
            runtime.runlog.record("host.shutdown", "finished", outcome="failed", source="host.lifecycle")
            return False
        runtime.runlog.record("host.shutdown", "finished", outcome="succeeded", source="host.lifecycle")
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
