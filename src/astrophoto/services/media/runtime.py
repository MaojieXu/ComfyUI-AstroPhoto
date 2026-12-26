"""Keep short-lived media grants, previews and worker dependencies scoped to one library."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ...core.config.system import RuntimeMediaSettings
from ...database.connection.transactions import DatabaseTransactionManager
from ...domain.operations import OperationCallerScope
from ...storage.media import ManagedMediaPaths, MediaDirectoryIdentity, MediaFileIdentity
from ..assets.service import AssetLibraryService
from .imports.models import _ImportPlanSnapshot
from .runner import AssetOperationRunner


@dataclass(frozen=True, slots=True)
class _BrowserUploadRecord:
    """Bind a temporary upload to its owner, expiry and verified file identity."""

    expires_at_utc: datetime
    operation_caller_scope: OperationCallerScope
    uploaded_file_identity: MediaFileIdentity


@dataclass(frozen=True, slots=True)
class _ExportAuthorizationRecord:
    """Bind the destination to its caller and identity beyond consumption of the token."""

    operation_caller_scope: OperationCallerScope
    export_target_dir: Path
    authorized_directory_identity: MediaDirectoryIdentity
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
    ) -> None:
        """Keep temporary grants and plans private to this library.

        Args:
            database_transaction_manager: Transaction provider for operation records.
            asset_record_service: Asset metadata service for this library.
            managed_media_paths: Library paths used for file handoffs.
            media_operation_runner: Application worker pool.
            media_runtime_settings: Initial limits for planning and uploads.
        """
        self.database_transaction_manager = database_transaction_manager
        self.asset_record_service = asset_record_service
        self.managed_media_paths = managed_media_paths
        self.media_operation_runner = media_operation_runner
        self.media_runtime_settings = media_runtime_settings
        self._import_plans_by_id: dict[str, _ImportPlanSnapshot] = {}
        self._browser_uploads_by_id: dict[str, _BrowserUploadRecord] = {}
        self._export_targets_by_token: dict[str, _ExportAuthorizationRecord] = {}
        self._export_targets_by_operation: dict[int, _ExportAuthorizationRecord] = {}
        self._repair_sources_by_operation: dict[int, tuple[Path, MediaFileIdentity]] = {}
        self._media_state_lock = threading.RLock()
        self.import_submission_condition = threading.Condition(self._media_state_lock)
        self.pending_import_submissions: set[str] = set()
        self.prepared_counts_by_operation: dict[int, int] = {}

    def apply_media_settings(self, media_runtime_settings: RuntimeMediaSettings) -> None:
        """Update live limits without rewriting snapshots of earlier conversion budgets.

        Args:
            media_runtime_settings: Effective limits published after a preferences change.
        """
        self.media_runtime_settings = media_runtime_settings
