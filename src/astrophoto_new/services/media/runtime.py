"""Runtime for managed media."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ...core.config.media import MediaSettings
from ...database.session import Database
from ...domain.operations import OperationCallerScope
from ...storage.media import ManagedMediaFiles, SourceFingerprint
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
        database: Database,
        assets: AssetService,
        files: ManagedMediaFiles,
        runner: AssetOperationRunner,
        settings: MediaSettings,
        runtime_id: str,
    ) -> None:
        self.database = database
        self.assets = assets
        self.files = files
        self.runner = runner
        self.settings = settings
        self.runtime_id = runtime_id
        self._plans: dict[str, _Plan] = {}
        self._uploads: dict[str, tuple[datetime, OperationCallerScope, int]] = {}
        self._export_targets: dict[str, _ExportTarget] = {}
        self._export_jobs: dict[int, _ExportTarget] = {}
        self._repair_sources: dict[int, tuple[Path, SourceFingerprint]] = {}
        self._plans_lock = threading.RLock()
