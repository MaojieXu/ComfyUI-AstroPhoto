"""Construct services only after the application has verified its storage."""

from __future__ import annotations

from dataclasses import dataclass

from ..core.config.system import RuntimeCacheSettings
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


@dataclass(frozen=True, slots=True)
class LibraryServiceRegistry:
    """Bind the services that share one verified library and transaction manager."""

    equipment_device_service: EquipmentProfileService
    equipment_setup_service: EquipmentSetupService
    asset_record_service: AssetLibraryService
    library_media_runtime: MediaLibraryService
    asset_preview_service: AssetPreviewService
    canvas_result_cache: CanvasResultCache


def build_library_services(
    database_transaction_manager: DatabaseTransactionManager,
    library_storage_layout: LibraryStorageLayout,
    *,
    application_runtime_id: str,
    media_operation_runner: AssetOperationRunner,
    environment_settings_service: EnvironmentSettingsService | None = None,
    runtime_cache_settings: RuntimeCacheSettings | None = None,
    is_image_demo_enabled: bool = False,
) -> LibraryServiceRegistry:
    """Assemble services after the library opens and subscribe to runtime budget changes.

    Args:
        database_transaction_manager: Transaction manager for the opened library.
        library_storage_layout: Verified filesystem locations.
        application_runtime_id: Host identity used to scope cursors.
        media_operation_runner: Application-owned worker pool.
        environment_settings_service: Preferences and media budget publisher when available.
        runtime_cache_settings: Limits for cached node results.
        is_image_demo_enabled: Whether the host permits the native image path.
    """
    equipment_cursor_tokens = EquipmentTokenCodec(application_runtime_id, database_transaction_manager.library_instance_id)
    managed_media_paths = ManagedMediaPaths(library_storage_layout)
    asset_record_service = AssetLibraryService(
        database_transaction_manager,
        AssetTokenManager(application_runtime_id, database_transaction_manager.library_instance_id),
        managed_media_paths,
    )

    library_media_runtime = MediaLibraryService(
        database_transaction_manager=database_transaction_manager,
        asset_record_service=asset_record_service,
        managed_media_paths=managed_media_paths,
        media_operation_runner=media_operation_runner,
        is_image_demo_enabled=is_image_demo_enabled,
        media_runtime_settings=environment_settings_service.runtime_settings_manager.get_runtime_settings().effective_media_settings
        if environment_settings_service
        else media_operation_runner.media_runtime_settings,
        application_runtime_id=application_runtime_id,
    )
    if environment_settings_service:
        environment_settings_service.runtime_settings_manager.register_media_listener(library_media_runtime.apply_media_settings)
    return LibraryServiceRegistry(
        EquipmentProfileService(database_transaction_manager, equipment_cursor_tokens),
        EquipmentSetupService(database_transaction_manager, equipment_cursor_tokens),
        asset_record_service,
        library_media_runtime,
        AssetPreviewService(
            database_transaction_manager,
            managed_media_paths,
            preview_preferences_provider=(
                lambda: environment_settings_service.runtime_settings_manager.current_saved_environment.runtime_preview_preferences.project_preview_settings()
            )
            if environment_settings_service
            else None,
        ),
        CanvasResultCache(library_storage_layout.library_root_path, runtime_cache_settings),
    )
