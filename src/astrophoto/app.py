"""One application per host lifetime. Admission and shutdown run on the host loop."""

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from typing import cast
from uuid import uuid4

from .core.concurrency import run_blocking_work
from .core.config import RuntimeAppSettings
from .core.logging import RuntimeLogHandler, configure_runtime_logging, write_fallback_message
from .database.connection.transactions import DatabaseChangeScope, DatabaseTransactionManager
from .mcp.lifecycle import Listener
from .runtime import Runtime
from .services import LibraryServiceRegistry, build_library_services
from .services.environment.service import EnvironmentSettingsService
from .services.media.recovery.startup import recover_startup_operations
from .services.media.runner import AssetOperationRunner
from .services.nodes.cache import CanvasResultCache
from .services.software import SoftwareRegistryService
from .services.workflow import WorkflowClientRouterService
from .storage.library.layout import LibraryStorageLayout
from .storage.library.runtime import LibraryStorageLifecycleManager


class Application[T]:
    """Coordinate admission and shutdown for one host or isolated storage run."""

    def __init__(
        self,
        settings: RuntimeAppSettings,
        *,
        trusted_local: bool,
        image_demo: bool = False,
        services: Callable[[DatabaseTransactionManager, LibraryStorageLayout], T] | None = None,
        listener: Listener | None = None,
        environment: EnvironmentSettingsService | None = None,
        publish_change: Callable[[str, str, DatabaseChangeScope], None] | None = None,
    ) -> None:
        """Bind the host services without acquiring storage until startup."""
        self._settings = settings
        self.image_demo = image_demo
        if self.image_demo and not trusted_local:
            raise ValueError("Image demo requires a trusted local host")
        self.environment = environment
        self.software = SoftwareRegistryService(environment)
        self.listener = listener
        self.workflow: WorkflowClientRouterService | None = None
        self.production_services = services is None
        runtime_id = str(uuid4())
        self.media_operations = AssetOperationRunner(settings.effective_media_settings)
        self.storage = LibraryStorageLifecycleManager(
            settings.data_home,
            services
            if services is not None
            else partial(
                build_library_services,
                application_runtime_id=runtime_id,
                media_operation_runner=self.media_operations,
                environment_settings_service=environment,
                runtime_cache_settings=settings.runtime_system_settings.cache,
                is_image_demo_enabled=self.image_demo,
            ),
            postgres_runtime_settings=settings.runtime_system_settings.postgres,
            library_change_listener=partial(publish_change, runtime_id) if publish_change else None,
        )
        self.media_operations.bind_library_storage(self.storage)
        self.runtime = Runtime(
            runtime_id,
            trusted_local,
            storage_request=self.storage.request_library_service_binding,
            operation=self.operation,
            logging=settings.runtime_system_settings.logging,
        )
        self._log: RuntimeLogHandler | None = None
        self._cache: CanvasResultCache | None = None
        self.node_types: frozenset[str] = frozenset()
        self._started = False
        self._lifecycle = asyncio.Lock()
        self._stopping = False
        self._active = 0
        self._idle = asyncio.Event()
        self._idle.set()

    @property
    def settings(self) -> RuntimeAppSettings:
        """Expose the latest saved preferences without switching active storage."""
        return self.environment.runtime_settings_manager.get_runtime_settings() if self.environment else self._settings

    @property
    def stopping(self) -> bool:
        return self._stopping

    @property
    def node_cache(self) -> CanvasResultCache:
        if self._cache is None or not self._cache.is_cache_available:
            raise RuntimeError("Node cache is unavailable")
        return self._cache

    @property
    def cache_available(self) -> bool:
        return self._cache is not None and self._cache.is_cache_available

    async def start(self) -> None:
        async with self._lifecycle:
            if self._stopping:
                raise RuntimeError("Cannot restart a stopped application")
            if self._started:
                return
            try:
                await run_blocking_work(self._open, worker_event_source="app")
                self._started = True
                # stop_accepting can run while the storage worker is opening.
                if self.stopping:
                    self.storage.stop_accepting_library_requests()
                elif self.listener:
                    self.listener.start()
            except BaseException:
                self._started = True
                self.stop_accepting()
                await self._finish_close()
                raise

    def _open(self) -> None:
        """Open only the selected storage lifetime on the worker thread."""
        self.storage.open_library_storage()
        if self.storage.library_lifecycle_status != "ready":
            return
        if self.environment:
            self.environment.runtime_settings_manager.ensure_runtime_document_files()
        if self.production_services:
            with self.storage.acquire_library_service_binding() as binding:
                # Only the production branch uses build_services as its factory.
                services = cast(LibraryServiceRegistry, binding.active_library_services)
                recover_startup_operations(services.library_media_runtime)
                services.canvas_result_cache.start_canvas_cache(self.node_types)
                self._cache = services.canvas_result_cache
        try:
            session = configure_runtime_logging(self.settings, self.runtime.runtime_id)
        except OSError:
            write_fallback_message("stage=open_session reason=unavailable")
            return
        # RuntimeLogHandler still emits filtered stderr events if the file could not open.
        self._log = session

    @contextmanager
    def operation(self) -> Iterator[bool]:
        if self._stopping or not self._started:
            yield False
            return
        self._active += 1
        self._idle.clear()
        try:
            yield True
        finally:
            self._active -= 1
            if not self._active:
                self._idle.set()

    def stop_accepting(self) -> None:
        self._stopping = True
        if self.workflow:
            self.workflow.close_workflow_bridge()
        self.media_operations.stop_media_admission()
        if self.listener:
            self.listener.stop_accepting()
        if self._started:
            self.storage.stop_accepting_library_requests()

    async def close(self) -> None:
        async with self._lifecycle:
            self.stop_accepting()
            if not self._started:
                return
            await self._finish_close()

    async def _finish_close(self) -> None:
        cancelled = False
        while True:
            try:
                if self.listener:
                    await self.listener.close()
                await self._idle.wait()
                await self.media_operations.wait_for_workers()
                await self.storage.wait_for_active_library_leases()
                break
            except asyncio.CancelledError:
                cancelled = True
        cleanup = asyncio.get_running_loop().run_in_executor(None, self._release)
        while not cleanup.done():
            try:
                await asyncio.shield(cleanup)
            except asyncio.CancelledError:
                cancelled = True
        cleanup.result()
        self._started = False
        if cancelled:
            raise asyncio.CancelledError

    def _release(self) -> None:
        """Release resources after host activity has drained."""
        self.software.shutdown_software_programs()
        if self._cache is not None:
            self._cache.close_canvas_cache()
            self._cache = None
        stage = "close_database"
        try:
            self.storage.close_library_database_engines()
            if self._log is not None:
                stage = "close_session"
                self._log.close()
                self._log = None
            stage = "release_root"
            self.storage.release_library_root_lock()
        except Exception as exc:
            write_fallback_message(f"stage={stage} runtime_id={self.runtime.runtime_id} exception={type(exc).__name__}")
            raise
