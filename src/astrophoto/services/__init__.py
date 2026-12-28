"""Construct services only after the application has verified its storage."""

from __future__ import annotations

from dataclasses import dataclass

from ..core.config.system import RUNTIME_DEFAULT_PREVIEW_LIMITS, RuntimeCacheSettings, RuntimePreviewLimits
from ..database.connection.transactions import DatabaseTransactionManager
from ..storage.library.layout import LibraryStorageLayout
from ..storage.media import ManagedMediaPaths
from .assets import AssetLibraryService, AssetTokenManager
from .assets.preview import AssetPreviewService
from .environment.service import EnvironmentSettingsService
from .equipment.devices import EquipmentProfileService
from .equipment.setups import EquipmentSetupService
from .equipment.tokens import EquipmentTokenCodec
from .media import MediaLibraryService
from .media.runner import AssetOperationRunner
from .nodes.cache import CanvasResultCache
from .storage.service import StorageManagementService


@dataclass(frozen=True, slots=True)
class LibraryServiceRegistry:
    """Bind the services that share one verified library and transaction manager."""

    equipment_device_service: EquipmentProfileService
    equipment_setup_service: EquipmentSetupService
    asset_record_service: AssetLibraryService
    library_media_runtime: MediaLibraryService
    asset_preview_service: AssetPreviewService
    canvas_result_cache: CanvasResultCache
    storage_management_service: StorageManagementService


def build_library_services(
    database_transaction_manager: DatabaseTransactionManager,
    library_storage_layout: LibraryStorageLayout,
    *,
    application_runtime_id: str,
    media_operation_runner: AssetOperationRunner,
    environment_settings_service: EnvironmentSettingsService | None = None,
    runtime_cache_settings: RuntimeCacheSettings | None = None,
    preview_runtime_limits: RuntimePreviewLimits = RUNTIME_DEFAULT_PREVIEW_LIMITS,
) -> LibraryServiceRegistry:
    """Assemble services after the library opens and subscribe to runtime budget changes.

    Args:
        database_transaction_manager: Transaction manager for the opened library.
        library_storage_layout: Verified filesystem locations.
        application_runtime_id: Host identity used to scope cursors.
        media_operation_runner: Application-owned worker pool.
        environment_settings_service: Preferences and media budget publisher when available.
        runtime_cache_settings: Limits for cached node results.
        preview_runtime_limits: Node preview cache and resize limits.
    """
    equipment_cursor_tokens = EquipmentTokenCodec(application_runtime_id, database_transaction_manager.library_instance_id)
    asset_token_manager = AssetTokenManager(application_runtime_id, database_transaction_manager.library_instance_id)
    storage_management_service = StorageManagementService(
        database_transaction_manager, library_storage_layout.library_root_path,
        asset_token_manager, runtime_cache_settings or RuntimeCacheSettings(),
    )
    managed_media_paths = ManagedMediaPaths(library_storage_layout, location_root_provider=storage_management_service.resolve_location_root)
    asset_record_service = AssetLibraryService(database_transaction_manager, asset_token_manager, managed_media_paths)
    library_media_runtime = MediaLibraryService(
        database_transaction_manager=database_transaction_manager,
        asset_record_service=asset_record_service,
        managed_media_paths=managed_media_paths,
        media_operation_runner=media_operation_runner,
        media_runtime_settings=media_operation_runner.media_runtime_settings,
        storage_management_service=storage_management_service,
    )
    if environment_settings_service:
        environment_settings_service.runtime_settings_manager.register_media_listener(library_media_runtime.apply_media_settings)
    library_service_registry = LibraryServiceRegistry(
        EquipmentProfileService(database_transaction_manager, equipment_cursor_tokens),
        EquipmentSetupService(database_transaction_manager, equipment_cursor_tokens),
        asset_record_service,
        library_media_runtime,
        AssetPreviewService(
            database_transaction_manager,
            managed_media_paths,
            preview_preferences_provider=(
                lambda: (
                    environment_settings_service.runtime_settings_manager.current_saved_environment.runtime_preview_preferences.project_preview_settings()
                )
            )
            if environment_settings_service
            else None,
        ),
        CanvasResultCache(library_storage_layout.library_root_path, runtime_cache_settings, preview_runtime_limits, storage_management_service),
        storage_management_service,
    )
    runtime_resource_manager = media_operation_runner.runtime_resource_manager
    if runtime_resource_manager:
        asset_preview_service = library_service_registry.asset_preview_service
        asset_preview_service.runtime_resource_manager = runtime_resource_manager
        node_result_store = library_service_registry.canvas_result_cache.node_result_store
        node_result_store.runtime_resource_manager = runtime_resource_manager
        runtime_resource_manager.register_reclaimable_cache(
            "assets",asset_preview_service.read_preview_bytes,asset_preview_service.release_idle_frames
        )
        node_display_cache = node_result_store.preview_display_cache
        runtime_resource_manager.register_reclaimable_cache(
            "node-preview",lambda:node_display_cache.used_display_bytes,node_display_cache.release_idle_pixels
        )
    return library_service_registry
