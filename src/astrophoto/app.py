"""One application per host lifetime. Admission and shutdown run on the host loop."""

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from typing import cast
from uuid import uuid4

from .core.concurrency import run_blocking_work
from .core.config import RuntimeAppSettings
from .core.config.manager import is_resource_tracing_enabled
from .core.errors.catalog import ApplicationErrorCode
from .core.errors.exceptions import AstroPhotoError
from .core.logging import RuntimeLogHandler, configure_runtime_logging, write_fallback_message
from .database.connection.transactions import DatabaseChangeScope, DatabaseTransactionManager
from .mcp.lifecycle import McpListenerController
from .runtime import ApplicationRuntimeContext
from .services import LibraryServiceRegistry, build_library_services
from .services.environment.service import EnvironmentSettingsService
from .services.media.recovery.startup import recover_startup_operations
from .services.media.runner import AssetOperationRunner
from .services.nodes.cache import CanvasResultCache
from .services.resources.manager import RuntimeResourceManager
from .services.software import SoftwareRegistryService
from .services.workflow import WorkflowClientRouterService
from .storage.library.layout import LibraryStorageLayout
from .storage.library.runtime import LibraryServiceBinding, LibraryStorageLifecycleManager


class ConfigurationPublicationError(RuntimeError):
    """Startup could not safely publish the configuration documents."""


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
        application_runtime_identifier = str(uuid4())
        self.runtime_resource_manager = RuntimeResourceManager(
            runtime_application_settings.runtime_preference_document.runtime_resource_preferences, application_runtime_id=application_runtime_identifier
        )
        if environment_settings_service:
            environment_settings_service.runtime_settings_manager.resource_settings_listener = (
                self.runtime_resource_manager.apply_resource_preferences
            )
        self.software_registry_service = SoftwareRegistryService(environment_settings_service, self.runtime_resource_manager)
        self.mcp_listener_controller = mcp_listener_instance
        self.workflow_router_service: WorkflowClientRouterService | None = None
        self.is_production_services_enabled = library_services_factory is None
        self.media_operation_runner = AssetOperationRunner(
            runtime_application_settings.effective_media_settings, self.runtime_resource_manager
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
                preview_runtime_limits=runtime_application_settings.runtime_system_settings.preview_runtime_limits,
                runtime_cache_settings=runtime_application_settings.runtime_system_settings.runtime_cache_settings,
            ),
            postgres_runtime_settings=runtime_application_settings.runtime_system_settings.runtime_postgres_settings,
            library_change_listener=partial(change_publication_callback, application_runtime_identifier)
            if change_publication_callback
            else None,
        )
        self.media_operation_runner.bind_library_storage(self.library_storage_manager)
        from .services.storage.offline import OfflineRecoveryService

        self.offline_recovery_service = OfflineRecoveryService(
            application_runtime_identifier,
            self.library_storage_manager,
            self.media_operation_runner,
            runtime_application_settings.runtime_system_settings.runtime_cache_settings,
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
        self.host_node_types: tuple[type, ...] = ()
        self.registered_node_types: frozenset[str] = frozenset()
        self._is_application_started = False
        self._archive_shutdown_event = asyncio.Event()
        self._archive_monitor_task: asyncio.Task[None] | None = None
        self._application_lifecycle_lock = asyncio.Lock()
        self._is_stopping_requests = False
        self._application_close_task: asyncio.Task[None] | None = None
        self._is_application_drained = False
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
                prepared_library_binding = await run_blocking_work(self._open_library_storage, worker_event_source="app")
                if self._is_stopping_requests:
                    return
                if prepared_library_binding is not None:
                    self.library_storage_manager.publish_library_services(prepared_library_binding)
                self.runtime_resource_manager.start_resource_monitor()
                if prepared_library_binding is not None and self.is_production_services_enabled:
                    from .services.storage.archival_policy import watch_archive_candidates

                    self._archive_monitor_task = asyncio.create_task(
                        watch_archive_candidates(prepared_library_binding.active_library_services, self._archive_shutdown_event)
                    )
                self._is_application_started = True
                if self.mcp_listener_controller:
                    self.mcp_listener_controller.start_listener_task()
                return
            except BaseException as application_startup_error:
                self.stop_accepting_application_requests()
                startup_failure_cause = application_startup_error

        # Release the startup lock before joining any concurrent close request.
        try:
            await self.close_application_lifecycle()
        except Exception as application_cleanup_error:
            raise application_cleanup_error from startup_failure_cause
        raise startup_failure_cause

    def _open_library_storage(self) -> LibraryServiceBinding[T] | None:
        """Recover private storage before the host loop admits the first lease.

        Returns:
            Prepared services, or None if the host must run without storage.
        """
        prepared_library_binding = self.library_storage_manager.open_library_storage()
        if prepared_library_binding is None:
            return None
        if self.environment_settings_service:
            try:
                self.environment_settings_service.runtime_settings_manager.ensure_runtime_document_files()
            except AstroPhotoError as configuration_publication_error:
                if configuration_publication_error.application_error_code not in (
                    ApplicationErrorCode.CONFIGURATION_ERROR,
                    ApplicationErrorCode.REVISION_CONFLICT,
                ):
                    raise
                raise ConfigurationPublicationError(
                    configuration_publication_error.application_error_code.value
                ) from configuration_publication_error
        try:
            self._runtime_log_handler = configure_runtime_logging(
                self.effective_runtime_settings,
                self.application_runtime_context.application_runtime_identifier,
            )
            runtime_resource_registry = self.runtime_resource_manager.runtime_resource_registry
            runtime_resource_registry.resource_event_writer.start_event_writer(self._runtime_log_handler.session_log_path.parent)
            runtime_resource_registry.set_resource_tracing(is_resource_tracing_enabled())
        except (OSError, RuntimeError):
            write_fallback_message("stage=open_session reason=unavailable")
        if not self.is_production_services_enabled:
            return prepared_library_binding
        active_library_services = cast(LibraryServiceRegistry, prepared_library_binding.active_library_services)
        try:
            recover_startup_operations(active_library_services.library_media_runtime)
        except (AstroPhotoError, OSError, ValueError) as media_recovery_error:
            write_fallback_message(f"stage=recover_media exception={type(media_recovery_error).__name__}")
            self._release_storage_resources()
            self.library_storage_manager.library_lifecycle_status = "unavailable"
            return None
        self._canvas_result_cache = active_library_services.canvas_result_cache
        self._canvas_result_cache.start_canvas_cache(self.registered_node_types)
        return prepared_library_binding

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
        if self._is_stopping_requests:
            return
        self._is_stopping_requests = True
        if self.workflow_router_service:
            self.workflow_router_service.close_workflow_bridge()
        self._archive_shutdown_event.set()
        self.media_operation_runner.stop_media_admission()
        self.runtime_resource_manager.stop_resource_admission()
        if self.mcp_listener_controller:
            self.mcp_listener_controller.stop_listener_admission()
        if self._is_application_started:
            self.library_storage_manager.stop_accepting_library_requests()

    async def close_application_lifecycle(self) -> None:
        """Withdraw admission immediately and finish the shared close even on cancellation."""
        self.stop_accepting_application_requests()
        if self._application_close_task is None:
            self._application_close_task = asyncio.create_task(self._finish_application_close())
        application_close_task = self._application_close_task
        is_close_cancelled = False
        while not application_close_task.done():
            try:
                await asyncio.shield(application_close_task)
            except asyncio.CancelledError:
                is_close_cancelled = True
        application_close_task.result()
        if is_close_cancelled:
            raise asyncio.CancelledError

    async def _finish_application_close(self) -> None:
        """Wait for startup and drain once, retrying only resources still owned."""
        try:
            async with self._application_lifecycle_lock:
                if not self._is_application_drained:
                    if self.mcp_listener_controller:
                        await self.mcp_listener_controller.close_listener_controller()
                    await self._idle_activity_event.wait()
                    if self._archive_monitor_task:
                        await self._archive_monitor_task
                    await self.media_operation_runner.wait_for_workers()
                    await self.library_storage_manager.wait_for_active_library_leases()
                    self._is_application_drained = True
                await asyncio.to_thread(self._release_application_resources)
                self._is_application_started = False
        except BaseException:
            self._application_close_task = None
            raise

    def _release_owned_resource(self, release_stage_name: str, release_resource_callback: Callable[[], None]) -> None:
        """Report a sanitized failure and preserve the original exception.

        Args:
            release_stage_name: Resource being released.
            release_resource_callback: Operation that relinquishes the resource on success.
        """
        try:
            release_resource_callback()
        except Exception as release_stage_error:
            if release_stage_name == "release_root" and self.library_storage_manager.is_postgres_shutdown_pending:
                release_stage_name = "stop_postgres"
            write_fallback_message(
                f"stage={release_stage_name} runtime_id={self.application_runtime_context.application_runtime_identifier} exception={type(release_stage_error).__name__}"
            )
            raise

    def _release_application_resources(self) -> None:
        """Release resources after host activity has drained."""
        self._release_owned_resource("shutdown_software", self.software_registry_service.shutdown_software_programs)
        if self._canvas_result_cache is not None:
            self._release_owned_resource("close_canvas_cache", self._canvas_result_cache.close_canvas_cache)
            self._canvas_result_cache = None
        self._release_owned_resource("close_resource_manager", self.runtime_resource_manager.close_resource_manager)
        if self.environment_settings_service:
            self.environment_settings_service.runtime_settings_manager.resource_settings_listener = None
        self._release_storage_resources()

    def _release_storage_resources(self) -> None:
        """Release a drained database and its log before unlocking the library root."""
        self._release_owned_resource("close_database", self.library_storage_manager.close_library_database_engines)
        if self._runtime_log_handler is not None:
            self._release_owned_resource("close_session", self._runtime_log_handler.close)
            self._runtime_log_handler = None
        self._release_owned_resource("release_root", self.library_storage_manager.release_library_root_lock)
