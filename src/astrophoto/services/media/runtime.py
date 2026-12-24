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
from ..assets.service import AssetService
from .imports.models import _Plan
from .runner import AssetOperationRunner


@dataclass(frozen=True, slots=True)
class _ExportTarget:
    caller_scope: OperationCallerScope
    directory: Path
    device: int
    inode: int
    expires_at: datetime


class MediaRuntime:
    """Own the import/operation lifecycle for one verified storage instance."""

    def __init__(
        self,
        *,
        database: DatabaseTransactionManager,
        assets: AssetService,
        files: ManagedMediaPaths,
        runner: AssetOperationRunner,
        settings: RuntimeMediaSettings,
        runtime_id: str,
        image_demo: bool = False,
    ) -> None:
        self.database = database
        self.image_demo = image_demo
        self.assets = assets
        self.files = files
        self.runner = runner
        self.settings = settings
        self.runtime_id = runtime_id
        self._plans: dict[str, _Plan] = {}
        self._uploads: dict[str, tuple[datetime, OperationCallerScope, MediaFileIdentity]] = {}
        self._export_targets: dict[str, _ExportTarget] = {}
        self._export_jobs: dict[int, _ExportTarget] = {}
        self._repair_sources: dict[int, tuple[Path, MediaFileIdentity]] = {}
        self._plans_lock = threading.RLock()

    def apply_settings(self, settings: RuntimeMediaSettings) -> None:
        """Use the new budget for future work while existing plans retain their snapshot."""
        self.settings = settings
