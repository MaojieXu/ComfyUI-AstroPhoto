"""Isolated production media runtime and synchronous import helper for benchmarks."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Event

from astrophoto_new.core.config.media import MediaSettings
from astrophoto_new.database import ChangeScope, Database
from astrophoto_new.database.schema import create_database
from astrophoto_new.schemas.media import MediaImportInput
from astrophoto_new.services.assets import AssetService, AssetTokens
from astrophoto_new.services.media import MediaRuntime
from astrophoto_new.services.media.imports.commit import commit
from astrophoto_new.services.media.imports.preview import preview
from astrophoto_new.services.media.receipts import import_receipt
from astrophoto_new.services.media.runner import OperationControl
from astrophoto_new.storage.layout import StorageLayout
from astrophoto_new.storage.media import ManagedMediaFiles

from .runtime import InlineRunner


@dataclass(slots=True)
class IsolatedMedia:
    database: Database
    runtime: MediaRuntime
    runner: InlineRunner
    storage_root: Path

    def close(self) -> None:
        self.database.close()


def create_media(
    root: Path,
    *,
    workers: int = 4,
    checkpoint: int = 64,
    instance_id: str = "bench",
    on_change: Callable[[ChangeScope], None] | None = None,
) -> IsolatedMedia:
    root.mkdir(parents=True, exist_ok=True)
    database_path = root / "bench.sqlite3"
    create_database(database_path, instance_id)
    database = Database(database_path, instance_id=instance_id, on_change=on_change)
    storage_root = root / ".astrophoto"
    storage_root.mkdir()
    files = ManagedMediaFiles(StorageLayout(storage_root))
    settings = MediaSettings(conversion_workers=workers, import_checkpoint_files=checkpoint)
    runner = InlineRunner(database, settings)
    runtime = MediaRuntime(
        database=database,
        assets=AssetService(database, AssetTokens("bench", instance_id), files),
        files=files,
        runner=runner,
        settings=settings,
        runtime_id="bench",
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
    plan = preview(media.runtime, request)
    preview_end = time.perf_counter()
    phases["preview_ms"] = round((preview_end - started) * 1000, 6)
    validate_plan(plan)
    accepted = commit(media.runtime, plan.preview_id, idempotency_key)
    submitted_end = time.perf_counter()
    phases["submit_ms"] = round((submitted_end - preview_end) * 1000, 6)
    job = media.runner.jobs[accepted.operation_id]
    execute_start = time.perf_counter()
    phases["runner_handoff_ms"] = round((execute_start - submitted_end) * 1000, 6)
    job(OperationControl(Event(), Event()))
    execute_end = time.perf_counter()
    phases["execute_ms"] = round((execute_end - execute_start) * 1000, 6)
    receipt = import_receipt(media.runtime, accepted.operation_id, limit=media.runtime.settings.max_plan_items)
    receipt_end = time.perf_counter()
    phases["receipt_ms"] = round((receipt_end - execute_end) * 1000, 6)
    phases["total_ms"] = round((receipt_end - started) * 1000, 6)
    return plan, receipt, accepted.operation_id
