"""Runtime for managed media."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ...core.config.system import RuntimeMediaSettings
from ...database.connection.transactions import DatabaseTransactionManager
from ...domain.operations import OperationCallerScope
from ...storage.media import ManagedMediaPaths, MediaFileIdentity
from ..assets.service import AssetLibraryService
from .imports.models import _ImportPlanSnapshot
from .runner import AssetOperationRunner


@dataclass(frozen=True, slots=True)
class _ExportDirectoryToken:
    """Bind an expiring export grant to a caller and directory identity."""

    operation_caller_scope: OperationCallerScope
    export_target_dir: Path
    directory_device_id: int
    directory_inode_number: int
    expires_at_utc: datetime


class MediaLibraryService:
    """Own the import/operation lifecycle for one verified storage instance."""

    def __init__(
        self,
        *,
        database_transaction_manager: DatabaseTransactionManager,
        asset_record_service: AssetLibraryService,
        managed_media_paths: ManagedMediaPaths,
        media_operation_runner: AssetOperationRunner,
        media_runtime_settings: RuntimeMediaSettings,
        application_runtime_id: str,
        is_image_demo_enabled: bool = False,
    ) -> None:
        """Keep temporary grants and plans private to this library.

        Args:
            database_transaction_manager: Transaction provider for operation records.
            asset_record_service: Asset metadata service for this library.
            managed_media_paths: Library paths used for file handoffs.
            media_operation_runner: Application worker pool.
            media_runtime_settings: Initial limits for planning and uploads.
            application_runtime_id: Host identity used in operation scope.
            is_image_demo_enabled: Whether native image imports are enabled.
        """
        self.database_transaction_manager = database_transaction_manager
        self.is_image_demo_enabled = is_image_demo_enabled
        self.asset_record_service = asset_record_service
        self.managed_media_paths = managed_media_paths
        self.media_operation_runner = media_operation_runner
        self.media_runtime_settings = media_runtime_settings
        self.application_runtime_id = application_runtime_id
        self._import_plans_by_id: dict[str, _ImportPlanSnapshot] = {}
        self._browser_uploads_by_id: dict[str, tuple[datetime, OperationCallerScope, MediaFileIdentity]] = {}
        self._export_targets_by_token: dict[str, _ExportDirectoryToken] = {}
        self._export_targets_by_operation: dict[int, _ExportDirectoryToken] = {}
        self._repair_sources_by_operation: dict[int, tuple[Path, MediaFileIdentity]] = {}
        self._media_state_lock = threading.RLock()

    def apply_media_settings(self, media_runtime_settings: RuntimeMediaSettings) -> None:
        """Use the new budget for future work while existing plans retain their snapshot."""
        self.media_runtime_settings = media_runtime_settings
