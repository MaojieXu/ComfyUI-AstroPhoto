"""Isolated production media runtime and synchronous import helper for benchmarks."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Event

from tests.performance.support.postgres import BenchmarkDatabaseManager

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.database import DatabaseChangeScope
from astrophoto.schemas.media import MediaImportInput
from astrophoto.services.assets import AssetLibraryService, AssetTokenManager
from astrophoto.services.media import MediaLibraryService
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.media import ManagedMediaPaths

from .runtime import InlineRunner


@dataclass(slots=True)
class IsolatedMedia:
    database: BenchmarkDatabaseManager
    runtime: MediaLibraryService
    runner: InlineRunner
    storage_root: Path

    def close(self) -> None:
        self.database.close_benchmark_database()


def create_media(
    root: Path,
    *,
    workers: int = 4,
    checkpoint: int = 64,
    instance_id: str = "bench",
    on_change: Callable[[DatabaseChangeScope], None] | None = None,
) -> IsolatedMedia:
    """Prepare media fixtures in a private benchmark library."""
    root.mkdir(parents=True, exist_ok=True)
    database = BenchmarkDatabaseManager(database_change_listener=on_change)
    storage_root = root / ".astrophoto"
    storage_root.mkdir()
    files = ManagedMediaPaths(LibraryStorageLayout(storage_root))
    settings = RuntimeMediaSettings(conversion_workers=workers, import_checkpoint_files=checkpoint)
    runner = InlineRunner(database, settings)
    runtime = MediaLibraryService(
        database_transaction_manager=database,
        asset_record_service=AssetLibraryService(database, AssetTokenManager("bench", instance_id), files),
        managed_media_paths=files,
        media_operation_runner=runner,
        media_runtime_settings=settings,
        application_runtime_id="bench",
    )
    return IsolatedMedia(database, runtime, runner, storage_root)


def import_inline(
    media: IsolatedMedia,
    request: MediaImportInput,
    idempotency_key: str,
    phases: dict[str, float] | None = None,
    *,
    validate_plan=lambda plan: None,
):
    """Run the real preview, commit, inline worker and receipt path with phase timings."""
    phases = phases if phases is not None else {}
    started = time.perf_counter()
    plan = build_import_preview(media.runtime, request)
    preview_end = time.perf_counter()
    phases["preview_ms"] = round((preview_end - started) * 1000, 6)
    validate_plan(plan)
    accepted = commit_import_plan(media.runtime, plan.preview_id, idempotency_key)
    submitted_end = time.perf_counter()
    phases["submit_ms"] = round((submitted_end - preview_end) * 1000, 6)
    job = media.runner.jobs[accepted.operation_id]
    execute_start = time.perf_counter()
    phases["runner_handoff_ms"] = round((execute_start - submitted_end) * 1000, 6)
    job(MediaOperationControlState(Event(), Event()))
    execute_end = time.perf_counter()
    phases["execute_ms"] = round((execute_end - execute_start) * 1000, 6)
    receipt = read_import_receipt(
        media.runtime, accepted.operation_id, maximum_item_count=media.runtime.media_runtime_settings.max_plan_items
    )
    receipt_end = time.perf_counter()
    phases["receipt_ms"] = round((receipt_end - execute_end) * 1000, 6)
    phases["total_ms"] = round((receipt_end - started) * 1000, 6)
    return plan, receipt, accepted.operation_id
