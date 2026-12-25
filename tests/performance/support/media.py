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
    """Hold one isolated media benchmark runtime and its owned resources."""

    database: BenchmarkDatabaseManager
    runtime: MediaLibraryService
    runner: InlineRunner
    storage_root: Path

    def close(self) -> None:
        """Close the isolated benchmark database."""
        self.database.close_benchmark_database()


def create_media(
    root: Path,
    *,
    workers: int = 4,
    checkpoint: int = 64,
    instance_id: str = "bench",
    on_change: Callable[[DatabaseChangeScope], None] | None = None,
) -> IsolatedMedia:
    """Prepare media fixtures in a private benchmark library.

    Args:
        root: Root directory hosting the temporary benchmark library.
        workers: Number of media conversion workers enabled for the runtime.
        checkpoint: Import checkpoint frequency in files.
        instance_id: Stable library instance identifier assigned to the fixture.
        on_change: Optional callback receiving database change notifications.
    """
    root.mkdir(parents=True, exist_ok=True)
    benchmark_database_manager = BenchmarkDatabaseManager(
        database_change_listener=on_change
    )
    benchmark_storage_root = root / ".astrophoto"
    benchmark_storage_root.mkdir()
    managed_media_paths = ManagedMediaPaths(
        LibraryStorageLayout(benchmark_storage_root)
    )
    runtime_media_settings = RuntimeMediaSettings(
        conversion_workers=workers,
        import_checkpoint_files=checkpoint,
    )
    inline_media_runner = InlineRunner(
        benchmark_database_manager,
        runtime_media_settings,
    )
    media_library_service = MediaLibraryService(
        database_transaction_manager=benchmark_database_manager,
        asset_record_service=AssetLibraryService(
            benchmark_database_manager,
            AssetTokenManager("bench", instance_id),
            managed_media_paths,
        ),
        managed_media_paths=managed_media_paths,
        media_operation_runner=inline_media_runner,
        media_runtime_settings=runtime_media_settings,
        application_runtime_id="bench",
    )
    return IsolatedMedia(
        benchmark_database_manager,
        media_library_service,
        inline_media_runner,
        benchmark_storage_root,
    )


def import_inline(
    media: IsolatedMedia,
    request: MediaImportInput,
    idempotency_key: str,
    phases: dict[str, float] | None = None,
    *,
    validate_plan=lambda preview_plan_result: None,
):
    """Run the real preview, commit, inline worker and receipt path with phase timings.

    Args:
        media: Isolated media runtime receiving the import.
        request: Validated media import input.
        idempotency_key: Stable idempotency key accepted by commit.
        phases: Optional mapping receiving phase durations in milliseconds.
        validate_plan: Optional callback inspecting the generated preview plan.
    """
    recorded_phase_timings = phases if phases is not None else {}
    import_started_timestamp = time.perf_counter()
    import_preview_plan = build_import_preview(media.runtime, request)
    preview_completion_timestamp = time.perf_counter()
    recorded_phase_timings["preview_ms"] = round(
        (preview_completion_timestamp - import_started_timestamp) * 1000,
        6,
    )
    validate_plan(import_preview_plan)
    accepted_operation_record = commit_import_plan(
        media.runtime,
        import_preview_plan.preview_id,
        idempotency_key,
    )
    submission_completion_timestamp = time.perf_counter()
    recorded_phase_timings["submit_ms"] = round(
        (
            submission_completion_timestamp
            - preview_completion_timestamp
        )
        * 1000,
        6,
    )
    queued_import_job = media.runner.jobs[accepted_operation_record.operation_id]
    execution_start_timestamp = time.perf_counter()
    recorded_phase_timings["runner_handoff_ms"] = round(
        (
            execution_start_timestamp
            - submission_completion_timestamp
        )
        * 1000,
        6,
    )
    queued_import_job(MediaOperationControlState(Event(), Event()))
    execution_completion_timestamp = time.perf_counter()
    recorded_phase_timings["execute_ms"] = round(
        (
            execution_completion_timestamp
            - execution_start_timestamp
        )
        * 1000,
        6,
    )
    import_operation_receipt = read_import_receipt(
        media.runtime,
        accepted_operation_record.operation_id,
        maximum_item_count=media.runtime.media_runtime_settings.max_plan_items,
    )
    receipt_completion_timestamp = time.perf_counter()
    recorded_phase_timings["receipt_ms"] = round(
        (
            receipt_completion_timestamp
            - execution_completion_timestamp
        )
        * 1000,
        6,
    )
    recorded_phase_timings["total_ms"] = round(
        (receipt_completion_timestamp - import_started_timestamp) * 1000,
        6,
    )
    return (
        import_preview_plan,
        import_operation_receipt,
        accepted_operation_record.operation_id,
    )
