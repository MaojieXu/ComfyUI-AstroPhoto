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
from .mcp.lifecycle import McpListenerController
from .runtime import ApplicationRuntimeContext
from .services import LibraryServiceRegistry, build_library_services
from .services.environment.service import EnvironmentSettingsService
from .services.media.recovery.startup import recover_startup_operations
from .services.media.runner import AssetOperationRunner
from .services.nodes.cache import CanvasResultCache
from .services.software import SoftwareRegistryService
from .services.workflow import WorkflowClientRouterService
from .storage.library.layout import LibraryStorageLayout
from .storage.library.runtime import LibraryStorageLifecycleManager


class AstroPhotoApplication[T]:
    """Coordinate admission and shutdown for one host or isolated storage run."""

    def __init__(
        self,
        runtime_application_settings: RuntimeAppSettings,
        *,
        is_trusted_local_host: bool,
        is_image_demo_enabled: bool = False,
        library_services_factory: Callable[[DatabaseTransactionManager, LibraryStorageLayout], T] | None = None,
        mcp_listener_instance: McpListenerController | None = None,
        environment_settings_service: EnvironmentSettingsService | None = None,
        change_publication_callback: Callable[[str, str, DatabaseChangeScope], None] | None = None,
    ) -> None:
        """Bind the host services without acquiring storage until startup.

        Args:
            runtime_application_settings: Effective runtime configuration for this lifetime.
            is_trusted_local_host: Whether the deployment is a trusted local host.
            is_image_demo_enabled: Whether the isolated native IMAGE demo is enabled.
            library_services_factory: Optional production service factory for tests or hosts.
            mcp_listener_instance: Optional MCP listener owned by the application.
            environment_settings_service: Optional environment settings service.
            change_publication_callback: Optional host callback for committed data changes.
        """
        self._runtime_application_settings = runtime_application_settings
        self.is_image_demo_enabled = is_image_demo_enabled
        if self.is_image_demo_enabled and not is_trusted_local_host:
            raise ValueError("Image demo requires a trusted local host")
        self.environment_settings_service = environment_settings_service
        self.software_registry_service = SoftwareRegistryService(
            environment_settings_service
        )
        self.mcp_listener_controller = mcp_listener_instance
        self.workflow_router_service: WorkflowClientRouterService | None = None
        self.is_production_services_enabled = library_services_factory is None
        application_runtime_identifier = str(uuid4())
        self.media_operation_runner = AssetOperationRunner(
            runtime_application_settings.effective_media_settings
        )
        self.library_storage_manager = LibraryStorageLifecycleManager(
            runtime_application_settings.library_root_path,
            library_services_factory
            if library_services_factory is not None
            else partial(
                build_library_services,
                application_runtime_id=application_runtime_identifier,
                media_operation_runner=self.media_operation_runner,
                environment_settings_service=environment_settings_service,
                runtime_cache_settings=runtime_application_settings.runtime_system_settings.runtime_cache_settings,
                is_image_demo_enabled=self.is_image_demo_enabled,
            ),
            postgres_runtime_settings=runtime_application_settings.runtime_system_settings.runtime_postgres_settings,
            library_change_listener=partial(change_publication_callback, application_runtime_identifier)
            if change_publication_callback
            else None,
        )
        self.media_operation_runner.bind_library_storage(
            self.library_storage_manager
        )
        self.application_runtime_context = ApplicationRuntimeContext(
            application_runtime_identifier,
            is_trusted_local_host,
            storage_binding_request_callback=self.library_storage_manager.request_library_service_binding,
            operation_admission_callback=self.request_application_operation,
            runtime_logging_settings=runtime_application_settings.runtime_system_settings.runtime_logging_settings,
        )
        self._runtime_log_handler: RuntimeLogHandler | None = None
        self._canvas_result_cache: CanvasResultCache | None = None
        self.registered_node_types: frozenset[str] = frozenset()
        self._is_application_started = False
        self._application_lifecycle_lock = asyncio.Lock()
        self._is_stopping_requests = False
        self._active_operation_count = 0
        self._idle_activity_event = asyncio.Event()
        self._idle_activity_event.set()

    @property
    def effective_runtime_settings(self) -> RuntimeAppSettings:
        """Expose the latest saved preferences without switching active storage."""
        return (
            self.environment_settings_service.runtime_settings_manager.get_runtime_settings()
            if self.environment_settings_service
            else self._runtime_application_settings
        )

    @property
    def is_stopping_requests(self) -> bool:
        """Return whether the application has stopped accepting new operations."""
        return self._is_stopping_requests

    @property
    def canvas_result_cache(self) -> CanvasResultCache:
        """Return the active node result cache or reject unavailable access."""
        if self._canvas_result_cache is None or not self._canvas_result_cache.is_cache_available:
            raise RuntimeError("Node cache is unavailable")
        return self._canvas_result_cache

    @property
    def is_cache_available(self) -> bool:
        """Return whether the node result cache currently accepts operations."""
        return self._canvas_result_cache is not None and self._canvas_result_cache.is_cache_available

    async def start_application_lifecycle(self) -> None:
        """Open storage and begin admitting host operations once."""
        async with self._application_lifecycle_lock:
            if self._is_stopping_requests:
                raise RuntimeError("Cannot restart a stopped application")
            if self._is_application_started:
                return
            try:
                await run_blocking_work(self._open_library_storage, worker_event_source="app")
                self._is_application_started = True
                # stop_accepting can run while the storage worker is opening.
                if self.is_stopping_requests:
                    self.library_storage_manager.stop_accepting_library_requests()
                elif self.mcp_listener_controller:
                    self.mcp_listener_controller.start_listener_task()
            except BaseException:
                self._is_application_started = True
                self.stop_accepting_application_requests()
                await self._finish_application_close()
                raise

    def _open_library_storage(self) -> None:
        """Open only the selected storage lifetime on the worker thread."""
        self.library_storage_manager.open_library_storage()
        if self.library_storage_manager.library_lifecycle_status != "ready":
            return
        if self.environment_settings_service:
            self.environment_settings_service.runtime_settings_manager.ensure_runtime_document_files()
        if self.is_production_services_enabled:
            with self.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                # Only the production branch uses build_services as its factory.
                active_library_services = cast(LibraryServiceRegistry, library_service_binding.active_library_services)
                recover_startup_operations(active_library_services.library_media_runtime)
                active_library_services.canvas_result_cache.start_canvas_cache(
                    self.registered_node_types
                )
                self._canvas_result_cache = active_library_services.canvas_result_cache
        try:
            runtime_log_handler = configure_runtime_logging(
                self.effective_runtime_settings,
                self.application_runtime_context.application_runtime_identifier,
            )
        except OSError:
            write_fallback_message("stage=open_session reason=unavailable")
            return
        # RuntimeLogHandler still emits filtered stderr events if the file could not open.
        self._runtime_log_handler = runtime_log_handler

    @contextmanager
    def request_application_operation(self) -> Iterator[bool]:
        """Admit one operation while the application accepts requests.

        Yields:
            True when the operation is admitted and False otherwise.
        """
        if self._is_stopping_requests or not self._is_application_started:
            yield False
            return
        self._active_operation_count += 1
        self._idle_activity_event.clear()
        try:
            yield True
        finally:
            self._active_operation_count -= 1
            if not self._active_operation_count:
                self._idle_activity_event.set()

    def stop_accepting_application_requests(self) -> None:
        """Prevent new work from entering while existing operations drain."""
        self._is_stopping_requests = True
        if self.workflow_router_service:
            self.workflow_router_service.close_workflow_bridge()
        self.media_operation_runner.stop_media_admission()
        if self.mcp_listener_controller:
            self.mcp_listener_controller.stop_listener_admission()
        if self._is_application_started:
            self.library_storage_manager.stop_accepting_library_requests()

    async def close_application_lifecycle(self) -> None:
        """Stop admission and release all resources owned by this application."""
        async with self._application_lifecycle_lock:
            self.stop_accepting_application_requests()
            if not self._is_application_started:
                return
            await self._finish_application_close()

    async def _finish_application_close(self) -> None:
        """Drain active work and release resources in a retryable order."""
        is_close_cancelled = False
        while True:
            try:
                if self.mcp_listener_controller:
                    await self.mcp_listener_controller.close_listener_controller()
                await self._idle_activity_event.wait()
                await self.media_operation_runner.wait_for_workers()
                await self.library_storage_manager.wait_for_active_library_leases()
                break
            except asyncio.CancelledError:
                is_close_cancelled = True
        resource_cleanup_future = asyncio.get_running_loop().run_in_executor(None, self._release_application_resources)
        while not resource_cleanup_future.done():
            try:
                await asyncio.shield(resource_cleanup_future)
            except asyncio.CancelledError:
                is_close_cancelled = True
        resource_cleanup_future.result()
        self._is_application_started = False
        if is_close_cancelled:
            raise asyncio.CancelledError

    def _release_application_resources(self) -> None:
        """Release resources after host activity has drained."""
        application_release_stage = "shutdown_software"
        try:
            self.software_registry_service.shutdown_software_programs()
            if self._canvas_result_cache is not None:
                application_release_stage = "close_canvas_cache"
                self._canvas_result_cache.close_canvas_cache()
                self._canvas_result_cache = None
            application_release_stage = "close_database"
            self.library_storage_manager.close_library_database_engines()
            if self._runtime_log_handler is not None:
                application_release_stage = "close_session"
                self._runtime_log_handler.close()
                self._runtime_log_handler = None
            application_release_stage = "release_root"
            self.library_storage_manager.release_library_root_lock()
        except Exception as release_stage_error:
            write_fallback_message(
                f"stage={application_release_stage} runtime_id={self.application_runtime_context.application_runtime_identifier} exception={type(release_stage_error).__name__}"
            )
            raise
