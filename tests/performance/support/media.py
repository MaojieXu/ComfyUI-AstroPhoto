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

from .runtime import InlineMediaOperationRunner


@dataclass(slots=True)
class IsolatedMediaEnvironment:
    """Hold one isolated media benchmark runtime and its owned resources."""

    benchmark_database_manager: BenchmarkDatabaseManager
    media_runtime_service: MediaLibraryService
    inline_media_runner: InlineMediaOperationRunner
    benchmark_storage_root: Path

    def close_isolated_environment(self) -> None:
        """Close the isolated benchmark database."""
        self.benchmark_database_manager.close_benchmark_database()


def create_isolated_media_environment(
    temporary_root_path: Path,
    *,
    conversion_worker_count: int = 4,
    import_checkpoint_file_count: int = 64,
    library_instance_identifier: str = "bench",
    database_change_callback: Callable[[DatabaseChangeScope], None] | None = None,
) -> IsolatedMediaEnvironment:
    """Prepare media fixtures in a private benchmark library.

    Args:
        temporary_root_path: Root directory hosting the temporary benchmark library.
        conversion_worker_count: Number of media conversion workers enabled for the runtime.
        import_checkpoint_file_count: Import checkpoint frequency in files.
        library_instance_identifier: Stable library instance identifier assigned to the fixture.
        database_change_callback: Optional callback receiving database change notifications.
    """
    temporary_root_path.mkdir(parents=True, exist_ok=True)
    benchmark_database_manager = BenchmarkDatabaseManager(
        database_change_listener=database_change_callback
    )
    benchmark_storage_root = temporary_root_path / ".astrophoto"
    benchmark_storage_root.mkdir()
    managed_media_paths = ManagedMediaPaths(
        LibraryStorageLayout(benchmark_storage_root)
    )
    runtime_media_settings = RuntimeMediaSettings(
        conversion_workers=conversion_worker_count,
        import_checkpoint_files=import_checkpoint_file_count,
    )
    inline_media_runner = InlineMediaOperationRunner(
        benchmark_database_manager,
        runtime_media_settings,
    )
    media_library_service = MediaLibraryService(
        database_transaction_manager=benchmark_database_manager,
        asset_record_service=AssetLibraryService(
            benchmark_database_manager,
            AssetTokenManager("bench", library_instance_identifier),
            managed_media_paths,
        ),
        managed_media_paths=managed_media_paths,
        media_operation_runner=inline_media_runner,
        media_runtime_settings=runtime_media_settings,
        application_runtime_id="bench",
    )
    return IsolatedMediaEnvironment(
        benchmark_database_manager,
        media_library_service,
        inline_media_runner,
        benchmark_storage_root,
    )


def run_inline_media_import(
    isolated_media_environment: IsolatedMediaEnvironment,
    media_import_request: MediaImportInput,
    import_idempotency_key: str,
    phase_timing_metrics: dict[str, float] | None = None,
    *,
    validate_import_plan_callback=lambda preview_plan_result: None,
):
    """Run the real preview, commit, inline worker and receipt path with phase timings.

    Args:
        isolated_media_environment: Isolated media runtime receiving the import.
        media_import_request: Validated media import input.
        import_idempotency_key: Stable idempotency key accepted by commit.
        phase_timing_metrics: Optional mapping receiving phase durations in milliseconds.
        validate_import_plan_callback: Optional callback inspecting the generated preview plan.
    """
    recorded_phase_timings = phase_timing_metrics if phase_timing_metrics is not None else {}
    import_started_timestamp = time.perf_counter()
    import_preview_plan = build_import_preview(
        isolated_media_environment.media_runtime_service, media_import_request
    )
    preview_completion_timestamp = time.perf_counter()
    recorded_phase_timings["preview_ms"] = round(
        (preview_completion_timestamp - import_started_timestamp) * 1000,
        6,
    )
    validate_import_plan_callback(import_preview_plan)
    accepted_operation_record = commit_import_plan(
        isolated_media_environment.media_runtime_service,
        import_preview_plan.import_preview_identifier,
        import_idempotency_key,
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
    queued_import_job = isolated_media_environment.inline_media_runner.queued_media_operations[
        accepted_operation_record.media_operation_identifier
    ]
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
        isolated_media_environment.media_runtime_service,
        accepted_operation_record.media_operation_identifier,
        maximum_item_count=isolated_media_environment.media_runtime_service.media_runtime_settings.max_plan_items,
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
        accepted_operation_record.media_operation_identifier,
    )
