"""Construct services only after the application has verified its storage."""

from __future__ import annotations

from dataclasses import dataclass

from ..core.config.system import RuntimeCacheSettings
from ..database.connection.transactions import DatabaseTransactionManager
from ..storage.library.layout import LibraryStorageLayout
from ..storage.media import ManagedMediaPaths
from .assets import AssetService, AssetTokens
from .assets.preview import AssetPreviewService
from .environment.service import Environment
from .equipment.devices import EquipmentService
from .equipment.setups import EquipmentSetupService
from .equipment.tokens import EquipmentTokens
from .media import MediaRuntime
from .media.runner import AssetOperationRunner
from .nodes.cache import CanvasCache


@dataclass(frozen=True, slots=True)
class Services:
    equipment: EquipmentService
    equipment_setups: EquipmentSetupService
    assets: AssetService
    media: MediaRuntime
    preview: AssetPreviewService
    cache: CanvasCache


def build_services(
    database: DatabaseTransactionManager,
    layout: LibraryStorageLayout,
    *,
    runtime_id: str,
    operation_runner: AssetOperationRunner,
    environment: Environment | None = None,
    cache_settings: RuntimeCacheSettings | None = None,
    image_demo: bool = False,
) -> Services:
    """Bind the opened library to the host budget and preview providers."""
    tokens = EquipmentTokens(runtime_id, database.library_instance_id)
    files = ManagedMediaPaths(layout)
    assets = AssetService(database, AssetTokens(runtime_id, database.library_instance_id), files)

    media = MediaRuntime(
        database=database,
        assets=assets,
        files=files,
        runner=operation_runner,
        image_demo=image_demo,
        settings=environment.manager.get_runtime_settings().effective_media_settings if environment else operation_runner.settings,
        runtime_id=runtime_id,
    )
    if environment:
        environment.manager.register_media_listener(media.apply_settings)
    return Services(
        EquipmentService(database, tokens),
        EquipmentSetupService(database, tokens),
        assets,
        media,
        AssetPreviewService(
            database,
            files,
            preferences=(lambda: environment.manager.current_saved_environment.preview.project_preview_settings()) if environment else None,
        ),
        CanvasCache(layout.library_root_path, cache_settings),
    )
