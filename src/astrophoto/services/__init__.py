"""Construct services only after the application has verified its storage."""

from __future__ import annotations

from dataclasses import dataclass

from ..core.config.cache import CacheSettings
from ..database.session import Database
from ..storage.layout import StorageLayout
from ..storage.media import ManagedMediaFiles
from .assets import AssetService, AssetTokens
from .assets.preview import AssetPreviewService
from .cache import CanvasCache
from .environment import Environment
from .equipment.devices import EquipmentService
from .equipment.setups import EquipmentSetupService
from .equipment.tokens import EquipmentTokens
from .media import MediaRuntime
from .media.runner import AssetOperationRunner
from .projects import ProjectService


@dataclass(frozen=True, slots=True)
class Services:
    equipment: EquipmentService
    equipment_setups: EquipmentSetupService
    assets: AssetService
    media: MediaRuntime
    projects: ProjectService
    preview: AssetPreviewService
    cache: CanvasCache


def build_services(
    database: Database,
    layout: StorageLayout,
    *,
    runtime_id: str,
    operation_runner: AssetOperationRunner,
    environment: Environment | None = None,
    cache_settings: CacheSettings = CacheSettings(),
) -> Services:
    tokens = EquipmentTokens(runtime_id, database.instance_id)
    files = ManagedMediaFiles(layout)
    assets = AssetService(database, AssetTokens(runtime_id, database.instance_id), files)

    media = MediaRuntime(
        database=database,
        assets=assets,
        files=files,
        runner=operation_runner,
        settings=environment.saved.values.media(operation_runner.settings) if environment else operation_runner.settings,
        runtime_id=runtime_id,
    )
    return Services(
        EquipmentService(database, tokens),
        EquipmentSetupService(database, tokens),
        assets,
        media,
        ProjectService(database, assets.tokens),
        AssetPreviewService(database, files, preferences=(lambda: environment.saved.values.preview()) if environment else None),
        CanvasCache(layout.root, cache_settings),
    )
