"""Production media workflow benchmarks for queueing, append, cancel and retry paths."""

from __future__ import annotations

import tempfile
import time
from contextlib import nullcontext
from pathlib import Path
from threading import Event
from unittest.mock import patch

import numpy
from astropy.io import fits
from sqlalchemy import func, select
from tests.performance.support.async_bridge import BenchmarkEventLoopRunner
from tests.performance.support.media import (
    IsolatedMediaEnvironment,
    create_isolated_media_environment,
    run_inline_media_import,
)
from tests.performance.support.runtime import (
    InlineMediaOperationRunner,
    open_test_application,
)
from tests.performance.support.scenario import (
    BenchmarkScenarioContext,
    BenchmarkScenarioDefinition,
)

from astrophoto.core.config import RuntimeAppSettings, RuntimeMediaSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database import DatabaseTransactionManager
from astrophoto.database.models import ManagedFileRecord, MediaAssetRecord
from astrophoto.database.repositories.assets.sources import append_asset_sources as real_append_sources
from astrophoto.schemas.assets import AssetDeletionInput, AssetPageQueryInput
from astrophoto.schemas.media import (
    AssetExportRequestInput,
    ExportDestinationInput,
    HostPathsSource,
    LibraryImagesSource,
    MediaImportInput,
    RetryImportInput,
    SequenceAppendTarget,
)
from astrophoto.services.assets import AssetLibraryService, AssetTokenManager
from astrophoto.services.media import MediaLibraryService
from astrophoto.services.media.deletion import delete_managed_asset, read_asset_deletion_impact
from astrophoto.services.media.exports.export import create_export_destination, schedule_asset_export
from astrophoto.services.media.imports import publish as import_publish_module
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.imports.retry import retry_import_operation
from astrophoto.services.media.operations import cancel_media_operation
from astrophoto.services.media.receipts import read_export_receipt, read_import_receipt, read_operation_detail
from astrophoto.services.media.recovery.startup import recover_startup_operations
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.media import ManagedMediaPaths, publication


def begin_benchmark_phase(benchmark_trial_record):
    """Open the outer scenario timing span for one measured benchmark trial.

    Args:
        benchmark_trial_record: Trial context whose optional profiler records the phase.
    """
    return (
        benchmark_trial_record.benchmark_profiler_engine.record_profile_span(
            "scenario.total", declared_span_category="scenario"
        )
        if benchmark_trial_record.benchmark_profiler_engine is not None
        else nullcontext()
    )


def create_media_dataset(project_root_path: Path, recorded_item_count: int, declared_dataset_width_pixels: int, declared_dataset_height_pixels: int, declared_dataset_seed: int) -> tuple[list[Path], dict[str, int]]:
    """Create constant-value FITS frames and record the expected value per filename.

    Args:
        project_root_path: Temporary trial root receiving the generated source frames.
        recorded_item_count: Number of FITS frames to generate.
        declared_dataset_width_pixels: Generated frame width in pixels.
        declared_dataset_height_pixels: Generated frame height in pixels.
        declared_dataset_seed: Seed controlling deterministic per-frame pixel constants.
    """
    fixture_source_path = project_root_path / "sources"
    fixture_source_path.mkdir(parents=True)
    dataset_rng_record = numpy.random.default_rng(declared_dataset_seed)
    generated_dataset_paths: list[Path] = []
    expected_outcome_value: dict[str, int] = {}
    for item_position_index in range(recorded_item_count):
        pixel_fill_value = int(dataset_rng_record.integers(0, 60_000))
        artifact_file_path = fixture_source_path / f"frame_{item_position_index:05d}.fits"
        fits.writeto(artifact_file_path, numpy.full((declared_dataset_height_pixels, declared_dataset_width_pixels), pixel_fill_value, dtype=numpy.uint16), overwrite=True)
        generated_dataset_paths.append(artifact_file_path)
        expected_outcome_value[artifact_file_path.name] = pixel_fill_value
    return generated_dataset_paths[:recorded_item_count], expected_outcome_value


def validate_media_products(
    managed_media_bundle: IsolatedMediaEnvironment | None,
    *,
    assert_products_database: DatabaseTransactionManager | None = None,
    assert_products_storage_root: Path | None = None,
    recorded_item_count: int,
    assert_products_width_pixels: int,
    assert_products_height_pixels: int,
    assert_products_pixels: dict[str, int] | None = None,
) -> None:
    """Verify published FITS files, database row counts and exact pixel constants.

    Args:
        managed_media_bundle: Isolated media environment holding the benchmark library.
        assert_products_database: Optional database manager overriding the environment owner.
        assert_products_storage_root: Optional storage root overriding the environment root.
        recorded_item_count: Expected number of published FITS files.
        assert_products_width_pixels: Expected image width in pixels.
        assert_products_height_pixels: Expected image height in pixels.
        assert_products_pixels: Optional filename-to-constant pixel mapping to verify.
    """
    postgres_connection_object = assert_products_database or managed_media_bundle.benchmark_database_manager
    project_root_path = assert_products_storage_root or managed_media_bundle.benchmark_storage_root
    assert_products_record = sorted(project_root_path.rglob("*.fits"))
    assert len(assert_products_record) == recorded_item_count, (len(assert_products_record), recorded_item_count)
    with postgres_connection_object.open_read_session() as assert_products_session:
        assert assert_products_session.scalar(select(func.count()).select_from(MediaAssetRecord)) is not None
        assert assert_products_session.scalar(select(func.count()).select_from(ManagedFileRecord)) == recorded_item_count
    for artifact_file_path in assert_products_record:
        with fits.open(artifact_file_path, memmap=False) as assert_products_hdus:
            assert len(assert_products_hdus) == 1
            assert assert_products_hdus[0].data.shape == (assert_products_height_pixels, assert_products_width_pixels)
            if assert_products_pixels is not None:
                assert numpy.all(assert_products_hdus[0].data == assert_products_pixels[artifact_file_path.stem + ".fits"])


def wait_operation_receipt(media_runtime_service, poll_receipt_operation_id: int, maximum_item_count: int, benchmark_profiler_engine, poll_receipt_phases: dict[str, int | float]):
    """Poll one async import receipt until it reaches a terminal status.

    Args:
        media_runtime_service: Production media library service exposing operation receipts.
        poll_receipt_operation_id: Accepted operation identifier to poll.
        maximum_item_count: Maximum receipt item count returned per poll.
        benchmark_profiler_engine: Optional profiler recording time spent waiting for the queue.
        poll_receipt_phases: Phase-metric mapping receiving wait time and poll count.
    """
    phase_start_timestamp = time.perf_counter()
    poll_receipt_polls = 0
    activation_scope_value = benchmark_profiler_engine.record_profile_span("workflow.queue_wait", declared_span_category="wait") if benchmark_profiler_engine is not None else nullcontext()
    with activation_scope_value:
        while True:
            poll_receipt_record = read_import_receipt(media_runtime_service, poll_receipt_operation_id, maximum_item_count=maximum_item_count)
            poll_receipt_polls += 1
            if poll_receipt_record.operation_status_kind not in ("queued", "running"):
                break
            if time.perf_counter() - phase_start_timestamp > 60:
                raise TimeoutError("operation did not finish")
            time.sleep(0.001)
    poll_receipt_phases["queue_wait_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
    poll_receipt_phases["poll_count"] = poll_receipt_polls
    return poll_receipt_record


def run_formal_scenario(
    execution_context_record: BenchmarkScenarioContext,
    *,
    formal_run_root: Path,
    formal_source_file_paths: list[Path],
    declared_formal_width_pixels: int,
    declared_formal_height_pixels: int,
    conversion_worker_count: int,
    declared_formal_checkpoint: int,
    declared_formal_label: str,
    benchmark_trial_index: int,
    is_declared_formal_warmup: bool,
    is_cancel_after_submit: bool,
) -> None:
    """Measure the formal queued import path inside one isolated application.

    Args:
        execution_context_record: Scenario context supplying mode, trial counts and result collection.
        formal_run_root: Temporary library root for the isolated application.
        formal_source_file_paths: Generated FITS sources imported through the queued path.
        declared_formal_width_pixels: Expected sequence frame width in pixels.
        declared_formal_height_pixels: Expected sequence frame height in pixels.
        conversion_worker_count: Configured media conversion worker count.
        declared_formal_checkpoint: Import checkpoint frequency in files.
        declared_formal_label: Variant label recorded in the trial row.
        benchmark_trial_index: Zero-based trial index used for idempotency keys.
        is_declared_formal_warmup: Whether the trial is discarded as warmup.
        is_cancel_after_submit: Whether to request cancellation immediately after commit.
    """
    runtime_settings_record = RuntimeAppSettings(
        library_root_path=formal_run_root,
        media=RuntimeMediaSettings(
            conversion_workers=conversion_worker_count,
            import_checkpoint_files=declared_formal_checkpoint,
        ),
    )
    formal_bridge_record = BenchmarkEventLoopRunner()
    formal_manager_record = open_test_application(
        formal_run_root, runtime_application_settings=runtime_settings_record
    )
    isolated_application_instance = formal_bridge_record.run_coroutine_to_completion(formal_manager_record.__aenter__())
    try:
        with isolated_application_instance.library_storage_manager.acquire_library_service_binding() as formal_binding_record:
            managed_media_bundle = formal_binding_record.active_library_services.library_media_runtime
            benchmark_trial_record = execution_context_record.create_trial_context(
                declared_formal_label,
                benchmark_trial_index,
                is_declared_trial_warmup=is_declared_formal_warmup,
                declared_trial_load={"count": len(formal_source_file_paths), "workers": conversion_worker_count, "checkpoint": declared_formal_checkpoint, "queue": "formal"},
                declared_trial_database=managed_media_bundle.database_transaction_manager,
            )
            formal_phases_record: dict[str, int | float] = {}
            http_request_payload = MediaImportInput(
                media_type="sequence",
                source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in formal_source_file_paths]),
            )

            def run_formal_operation():
                """Run formal operation.
                """
                with begin_benchmark_phase(benchmark_trial_record):
                    phase_start_timestamp = time.perf_counter()
                    operation_plan_record = build_import_preview(managed_media_bundle, http_request_payload)
                    operation_preview_end = time.perf_counter()
                    formal_phases_record["preview_ms"] = (operation_preview_end - phase_start_timestamp) * 1000
                    assert operation_plan_record.is_import_allowed, operation_plan_record.import_plan_blocker_messages
                    operation_accepted_record = commit_import_plan(managed_media_bundle, operation_plan_record.import_preview_identifier, f"formal-{declared_formal_label}-{benchmark_trial_index}")
                    operation_submit_end = time.perf_counter()
                    formal_phases_record["submit_ms"] = (operation_submit_end - operation_preview_end) * 1000
                    operation_cancelled_record = None
                    if is_cancel_after_submit:
                        operation_cancel_started = time.perf_counter()
                        operation_cancelled_record = cancel_media_operation(
                            managed_media_bundle, operation_accepted_record.media_operation_identifier, operation_caller_scope="workbench", media_operation_kind="import"
                        )
                        formal_phases_record["cancel_response_ms"] = (time.perf_counter() - operation_cancel_started) * 1000
                        formal_phases_record["cancel_requested"] = int(operation_cancelled_record.is_cancellation_requested)
                    operation_receipt_record = wait_operation_receipt(managed_media_bundle, operation_accepted_record.media_operation_identifier, len(formal_source_file_paths) + 1, benchmark_trial_record.benchmark_profiler_engine, formal_phases_record)
                    formal_phases_record["receipt_ms"] = (time.perf_counter() - operation_submit_end) * 1000
                    return operation_receipt_record, operation_cancelled_record

            def validate_formal_result(declared_outcome_record) -> None:
                """Validate formal result.

                Args:
                    declared_outcome_record: Terminal import receipt and optional cancellation receipt.
                """
                terminal_import_receipt, operation_cancellation_receipt = declared_outcome_record
                if is_cancel_after_submit:
                    assert terminal_import_receipt.operation_status_kind in ("completed", "cancelled", "partial"), terminal_import_receipt
                    assert terminal_import_receipt.failed_unit_count == 0, terminal_import_receipt
                    assert operation_cancellation_receipt is not None
                    if operation_cancellation_receipt.is_cancellation_requested:
                        assert terminal_import_receipt.operation_status_kind != "failed"
                else:
                    assert terminal_import_receipt.operation_status_kind == "completed" and terminal_import_receipt.failed_unit_count == 0
                    assert terminal_import_receipt.created_asset_count == 1 and terminal_import_receipt.created_unit_results[0].asset_file_count == len(formal_source_file_paths)
                product_count_record = len(list(managed_media_bundle.managed_media_paths.library_storage_root.rglob("*.fits")))
                if terminal_import_receipt.operation_status_kind == "completed":
                    assert product_count_record == len(formal_source_file_paths)
                else:
                    assert product_count_record == 0

            benchmark_trial_record.measure_operation_call(
                run_formal_operation,
                validate_record_value_callback=validate_formal_result,
                declared_check_record=f"{declared_formal_label}: formal queue reaches a consistent terminal receipt",
                collected_metric_records=formal_phases_record,
            )
    finally:
        formal_bridge_record.run_coroutine_to_completion(formal_manager_record.__aexit__(None, None, None))
        formal_bridge_record.close_event_loop()


def _run_inline_variant(
    execution_context_record: BenchmarkScenarioContext,
    *,
    project_root_path: Path,
    inline_variant_paths: list[Path],
    expected_outcome_value: dict[str, int],
    inline_variant_label: str,
    benchmark_trial_index: int,
    is_inline_variant_warmup: bool,
    inline_variant_width_pixels: int,
    inline_variant_height_pixels: int,
    conversion_worker_count: int,
    inline_variant_checkpoint: int,
    inline_variant_append_count: int,
) -> None:
    """Measure the selected media lifecycle in one isolated library.

    Args:
        execution_context_record: Scenario context supplying mode, trial counts and result collection.
        project_root_path: Temporary root hosting the isolated media environment.
        inline_variant_paths: Generated FITS source files used by this lifecycle case.
        expected_outcome_value: Filename-to-constant pixel mapping used to verify outputs.
        inline_variant_label: Lifecycle variant selected for this trial.
        benchmark_trial_index: Zero-based trial index used for deterministic operation keys.
        is_inline_variant_warmup: Whether this trial is discarded as warmup.
        inline_variant_width_pixels: Expected generated frame width in pixels.
        inline_variant_height_pixels: Expected generated frame height in pixels.
        conversion_worker_count: Configured media conversion worker count.
        inline_variant_checkpoint: Import checkpoint frequency in files.
        inline_variant_append_count: Number of frames appended by append variants.
    """
    managed_media_bundle = create_isolated_media_environment(
        project_root_path,
        conversion_worker_count=conversion_worker_count,
        import_checkpoint_file_count=inline_variant_checkpoint,
    )
    try:
        benchmark_trial_record = execution_context_record.create_trial_context(
            inline_variant_label,
            benchmark_trial_index,
            is_declared_trial_warmup=is_inline_variant_warmup,
            declared_trial_load={
                "count": len(inline_variant_paths),
                "append_count": inline_variant_append_count if inline_variant_label.startswith("append-") else 0,
                "workers": conversion_worker_count,
                "checkpoint": inline_variant_checkpoint,
                "queue": "inline",
            },
            declared_trial_database=managed_media_bundle.benchmark_database_manager,
        )
        inline_variant_phases: dict[str, int | float] = {}
        try:
            if inline_variant_label == "inline-sequence":
                http_request_payload = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_paths]),
                )

                def run_inline_operation():
                    """Run inline operation.
                    """
                    with begin_benchmark_phase(benchmark_trial_record):
                        operation_plan_record, operation_receipt_record, measurement_operation_id = run_inline_media_import(
                            managed_media_bundle,
                            http_request_payload,
                            f"inline-{benchmark_trial_index}",
                            inline_variant_phases,
                            validate_import_plan_callback=lambda declared_operation_plan: validate_plan_allowed(declared_operation_plan),
                        )
                    return operation_receipt_record

                def validate_inline_result(declared_receipt_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_receipt_record: Completed import receipt validated against the source files.
                    """
                    assert declared_receipt_record.operation_status_kind == "completed" and declared_receipt_record.created_asset_count == 1
                    assert declared_receipt_record.created_unit_results[0].asset_file_count == len(inline_variant_paths)
                    validate_media_products(managed_media_bundle, recorded_item_count=len(inline_variant_paths), assert_products_width_pixels=inline_variant_width_pixels, assert_products_height_pixels=inline_variant_height_pixels, assert_products_pixels=expected_outcome_value)

                benchmark_trial_record.measure_operation_call(run_inline_operation, validate_record_value_callback=validate_inline_result, declared_check_record="inline sequence import is complete", collected_metric_records=inline_variant_phases)
            elif inline_variant_label in {"append-one", "append-batch"}:
                inline_variant_initial_count = len(inline_variant_paths) - inline_variant_append_count
                inline_variant_initial_request = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_paths[:inline_variant_initial_count]]),
                )
                inline_variant_plan, inline_variant_initial_receipt, inline_variant_operation_id = run_inline_media_import(
                    managed_media_bundle,
                    inline_variant_initial_request,
                    f"append-setup-{benchmark_trial_index}",
                )
                inline_variant_asset_id = inline_variant_initial_receipt.created_unit_results[0].created_asset_identifier
                inline_variant_version = managed_media_bundle.media_runtime_service.asset_record_service.read_asset_detail(inline_variant_asset_id).asset_row_version
                inline_variant_append_paths = inline_variant_paths[inline_variant_initial_count:]
                http_request_payload = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_append_paths]),
                    append_to=SequenceAppendTarget(asset_id=inline_variant_asset_id, expected_version=inline_variant_version),
                )

                def run_inline_operation():
                    """Run inline operation.
                    """
                    with begin_benchmark_phase(benchmark_trial_record):
                        operation_plan_record, operation_receipt_record, measurement_operation_id = run_inline_media_import(
                            managed_media_bundle,
                            http_request_payload,
                            f"append-{benchmark_trial_index}",
                            inline_variant_phases,
                            validate_import_plan_callback=lambda declared_operation_plan: validate_plan_allowed(declared_operation_plan),
                        )
                    return operation_receipt_record

                def validate_inline_result(declared_receipt_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_receipt_record: Completed append receipt validated against the full frame count.
                    """
                    assert declared_receipt_record.operation_status_kind == "completed"
                    assert declared_receipt_record.added_file_count == len(inline_variant_append_paths)
                    assert declared_receipt_record.asset_file_count == len(inline_variant_paths)
                    assert managed_media_bundle.media_runtime_service.asset_record_service.read_asset_detail(inline_variant_asset_id).asset_file_count == len(inline_variant_paths)
                    validate_media_products(managed_media_bundle, recorded_item_count=len(inline_variant_paths), assert_products_width_pixels=inline_variant_width_pixels, assert_products_height_pixels=inline_variant_height_pixels, assert_products_pixels=expected_outcome_value)

                benchmark_trial_record.measure_operation_call(run_inline_operation, validate_record_value_callback=validate_inline_result, declared_check_record="append preserves all frames", collected_metric_records=inline_variant_phases)
            elif inline_variant_label == "library-copy":
                inline_variant_copy_count = min(4, len(inline_variant_paths))
                inline_variant_source_request = MediaImportInput(
                    media_type="image",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_paths[:inline_variant_copy_count]]),
                )
                inline_variant_plan, inline_variant_source_receipt, inline_variant_operation_id = run_inline_media_import(
                    managed_media_bundle,
                    inline_variant_source_request,
                    f"copy-setup-{benchmark_trial_index}",
                )
                inline_variant_source_items = [
                    {
                        "asset_id": recorded_entry_measurement.created_asset_identifier,
                        "expected_version": managed_media_bundle.media_runtime_service.asset_record_service.read_asset_detail(recorded_entry_measurement.created_asset_identifier).asset_row_version,
                    }
                    for recorded_entry_measurement in inline_variant_source_receipt.created_unit_results
                ]
                http_request_payload = MediaImportInput(
                    media_type="sequence",
                    source=LibraryImagesSource(kind="images", items=inline_variant_source_items),
                    name=f"Copied {benchmark_trial_index}",
                )

                def run_inline_operation():
                    """Run inline operation.
                    """
                    with begin_benchmark_phase(benchmark_trial_record):
                        operation_plan_record, operation_receipt_record, measurement_operation_id = run_inline_media_import(
                            managed_media_bundle,
                            http_request_payload,
                            f"copy-{benchmark_trial_index}",
                            inline_variant_phases,
                            validate_import_plan_callback=lambda declared_operation_plan: validate_plan_allowed(declared_operation_plan),
                        )
                    return operation_receipt_record

                def validate_inline_result(declared_receipt_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_receipt_record: Completed library-copy receipt to verify.
                    """
                    assert declared_receipt_record.operation_status_kind == "completed" and declared_receipt_record.created_asset_count == 1
                    assert declared_receipt_record.created_unit_results[0].asset_file_count == inline_variant_copy_count
                    assert len(list(managed_media_bundle.benchmark_storage_root.rglob("*.fits"))) == (inline_variant_copy_count * 2)

                benchmark_trial_record.measure_operation_call(run_inline_operation, validate_record_value_callback=validate_inline_result, declared_check_record="library copy creates a sequence from images", collected_metric_records=inline_variant_phases)
            elif inline_variant_label == "rollback-library-copy":
                inline_variant_copy_count = min(3, len(inline_variant_paths))
                inline_variant_source_request = MediaImportInput(
                    media_type="image",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_paths[:inline_variant_copy_count]]),
                )
                inline_variant_plan, inline_variant_source_receipt, inline_variant_operation_id = run_inline_media_import(
                    managed_media_bundle,
                    inline_variant_source_request,
                    f"rollback-setup-{benchmark_trial_index}",
                )
                inline_variant_source_items = [
                    {
                        "asset_id": recorded_entry_measurement.created_asset_identifier,
                        "expected_version": managed_media_bundle.media_runtime_service.asset_record_service.read_asset_detail(recorded_entry_measurement.created_asset_identifier).asset_row_version,
                    }
                    for recorded_entry_measurement in inline_variant_source_receipt.created_unit_results
                ]
                http_request_payload = MediaImportInput(
                    media_type="sequence",
                    source=LibraryImagesSource(kind="images", items=inline_variant_source_items),
                    name=f"Rollback {benchmark_trial_index}",
                )
                inline_variant_recorded_plan = build_import_preview(managed_media_bundle.media_runtime_service, http_request_payload)
                assert inline_variant_recorded_plan.is_import_allowed, inline_variant_recorded_plan.import_plan_blocker_messages
                inline_variant_accepted = commit_import_plan(managed_media_bundle.media_runtime_service, inline_variant_recorded_plan.import_preview_identifier, f"rollback-{benchmark_trial_index}")

                def record_registration_failure(fail_registration_session, fail_registration_result_id, fail_registration_inputs):
                    """Record registration failure.

                    Args:
                        fail_registration_session: Database session whose publish step is interrupted.
                        fail_registration_result_id: Asset identifier registered before the forced failure.
                        fail_registration_inputs: Source rows appended before rollback is triggered.
                    """
                    real_append_sources(fail_registration_session, fail_registration_result_id, fail_registration_inputs)
                    raise RuntimeError("benchmark rollback after optimistic child writes")

                def run_inline_operation():
                    """Run inline operation.
                    """
                    with begin_benchmark_phase(benchmark_trial_record):
                        with patch.object(import_publish_module, "append_asset_sources", record_registration_failure):
                            managed_media_bundle.inline_media_runner.queued_media_operations[inline_variant_accepted.media_operation_identifier](MediaOperationControlState(Event(), Event()))
                        operation_receipt_record = read_import_receipt(managed_media_bundle.media_runtime_service, inline_variant_accepted.media_operation_identifier, maximum_item_count=inline_variant_copy_count + 1)
                        return operation_receipt_record

                def validate_inline_result(declared_receipt_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_receipt_record: Failed import receipt after the forced publish rollback.
                    """
                    assert declared_receipt_record.operation_status_kind == "failed", declared_receipt_record
                    assert declared_receipt_record.created_asset_count == 0 and declared_receipt_record.failed_unit_count == 1
                    assert len(list(managed_media_bundle.benchmark_storage_root.rglob("*.fits"))) == inline_variant_copy_count
                    assert managed_media_bundle.media_runtime_service.asset_record_service.list_asset_summaries(AssetPageQueryInput(limit=50)).total_item_count == inline_variant_copy_count

                benchmark_trial_record.measure_operation_call(
                    run_inline_operation,
                    validate_record_value_callback=validate_inline_result,
                    declared_check_record="library-copy rollback leaves no sequence rows or published files",
                    collected_metric_records=inline_variant_phases,
                )
            elif inline_variant_label == "same-key-resend":
                http_request_payload = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_paths]),
                )
                inline_variant_recorded_plan = build_import_preview(managed_media_bundle.media_runtime_service, http_request_payload)
                assert inline_variant_recorded_plan.is_import_allowed, inline_variant_recorded_plan.import_plan_blocker_messages
                inline_variant_submit_calls = [0]
                inline_variant_original_submit = managed_media_bundle.inline_media_runner.submit_media_operation

                def record_operation_submission(*parsed_argument_values, **counted_submit_kwargs):
                    """Record operation submission.

                    Args:
                        parsed_argument_values: Positional arguments passed to the real submit method.
                        counted_submit_kwargs: Keyword arguments passed to the real submit method.
                    """
                    inline_variant_submit_calls[0] += 1
                    return inline_variant_original_submit(*parsed_argument_values, **counted_submit_kwargs)

                managed_media_bundle.inline_media_runner.submit_media_operation = record_operation_submission

                def run_inline_operation():
                    """Run inline operation.
                    """
                    with begin_benchmark_phase(benchmark_trial_record):
                        phase_start_timestamp = time.perf_counter()
                        operation_first_record = commit_import_plan(managed_media_bundle.media_runtime_service, inline_variant_recorded_plan.import_preview_identifier, "resend-key")
                        measurement_first_end = time.perf_counter()
                        operation_second_record = commit_import_plan(managed_media_bundle.media_runtime_service, inline_variant_recorded_plan.import_preview_identifier, "resend-key")
                        measurement_second_end = time.perf_counter()
                        inline_variant_phases["first_commit_ms"] = (measurement_first_end - phase_start_timestamp) * 1000
                        inline_variant_phases["duplicate_commit_ms"] = (measurement_second_end - measurement_first_end) * 1000
                        assert operation_first_record.media_operation_identifier == operation_second_record.media_operation_identifier
                        assert inline_variant_submit_calls[0] == 1
                        managed_media_bundle.inline_media_runner.queued_media_operations[operation_first_record.media_operation_identifier](MediaOperationControlState(Event(), Event()))
                        operation_receipt_record = read_import_receipt(managed_media_bundle.media_runtime_service, operation_first_record.media_operation_identifier, maximum_item_count=len(inline_variant_paths) + 1)
                        return operation_receipt_record

                def validate_inline_result(declared_receipt_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_receipt_record: Completed idempotent-resend import receipt.
                    """
                    assert declared_receipt_record.operation_status_kind == "completed" and declared_receipt_record.created_asset_count == 1
                    assert inline_variant_submit_calls[0] == 1
                    validate_media_products(managed_media_bundle, recorded_item_count=len(inline_variant_paths), assert_products_width_pixels=inline_variant_width_pixels, assert_products_height_pixels=inline_variant_height_pixels, assert_products_pixels=expected_outcome_value)

                benchmark_trial_record.measure_operation_call(run_inline_operation, validate_record_value_callback=validate_inline_result, declared_check_record="same key schedules exactly one operation", collected_metric_records=inline_variant_phases)
            elif inline_variant_label == "retry-partial":
                inline_variant_repair_count = min(3, len(inline_variant_paths))
                inline_variant_original_paths = inline_variant_paths[:inline_variant_repair_count]
                inline_variant_original_bytes = [artifact_file_path.read_bytes() for artifact_file_path in inline_variant_original_paths]
                http_request_payload = MediaImportInput(
                    media_type="image",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_original_paths]),
                )

                def run_inline_operation():
                    """Run inline operation.
                    """
                    with begin_benchmark_phase(benchmark_trial_record):
                        phase_start_timestamp = time.perf_counter()
                        operation_plan_record = build_import_preview(managed_media_bundle.media_runtime_service, http_request_payload)
                        assert operation_plan_record.is_import_allowed, operation_plan_record.import_plan_blocker_messages
                        operation_accepted_record = commit_import_plan(managed_media_bundle.media_runtime_service, operation_plan_record.import_preview_identifier, "partial-key")
                        inline_variant_original_paths[1].write_bytes(inline_variant_original_bytes[1][:-2048])
                        managed_media_bundle.inline_media_runner.queued_media_operations[operation_accepted_record.media_operation_identifier](MediaOperationControlState(Event(), Event()))
                        operation_partial_record = read_import_receipt(managed_media_bundle.media_runtime_service, operation_accepted_record.media_operation_identifier, maximum_item_count=inline_variant_repair_count + 1)
                        assert operation_partial_record.operation_status_kind == "partial" and operation_partial_record.failed_unit_count == 1, operation_partial_record
                        assert operation_partial_record.retryable_unit_indices == [1]
                        original_created_values = {recorded_entry_measurement.created_asset_identifier for recorded_entry_measurement in operation_partial_record.created_unit_results}
                        inline_variant_original_paths[1].write_bytes(inline_variant_original_bytes[1])
                        measurement_retry_plan = build_import_preview(
                            managed_media_bundle.media_runtime_service,
                            MediaImportInput(
                                media_type="image",
                                source=HostPathsSource(kind="host_paths", paths=[str(inline_variant_original_paths[1])]),
                                retry_for={"operation_id": operation_accepted_record.media_operation_identifier, "unit_index": 1},
                            ),
                        )
                        assert measurement_retry_plan.is_import_allowed, measurement_retry_plan.import_plan_blocker_messages
                        operation_retried_record = retry_import_operation(
                            managed_media_bundle.media_runtime_service,
                            operation_accepted_record.media_operation_identifier,
                            RetryImportInput(
                                unit_indices=[1],
                                idempotency_key="retry-key",
                                preview_id=measurement_retry_plan.import_preview_identifier,
                            ),
                            operation_caller_scope="workbench",
                        )
                        managed_media_bundle.inline_media_runner.queued_media_operations[operation_retried_record.media_operation_identifier](MediaOperationControlState(Event(), Event()))
                        operation_final_record = read_import_receipt(managed_media_bundle.media_runtime_service, operation_accepted_record.media_operation_identifier, maximum_item_count=inline_variant_repair_count + 1)
                        inline_variant_phases["retry_total_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
                        return operation_partial_record, operation_final_record, original_created_values

                def validate_inline_result(declared_outcome_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_outcome_record: Partial receipt, final receipt and initially created asset identifiers.
                    """
                    partial_import_receipt, final_import_receipt, measurement_original_created = declared_outcome_record
                    assert partial_import_receipt.operation_status_kind == "partial" and partial_import_receipt.failed_unit_count == 1
                    assert final_import_receipt.operation_status_kind == "completed" and final_import_receipt.failed_unit_count == 0
                    assert final_import_receipt.created_asset_count == inline_variant_repair_count
                    assert measurement_original_created.issubset({recorded_entry_measurement.created_asset_identifier for recorded_entry_measurement in final_import_receipt.created_unit_results})
                    validate_media_products(managed_media_bundle, recorded_item_count=inline_variant_repair_count, assert_products_width_pixels=inline_variant_width_pixels, assert_products_height_pixels=inline_variant_height_pixels, assert_products_pixels=expected_outcome_value)

                benchmark_trial_record.measure_operation_call(run_inline_operation, validate_record_value_callback=validate_inline_result, declared_check_record="retry completes failed unit without redoing successes", collected_metric_records=inline_variant_phases)
            elif inline_variant_label == "reopen-receipt":
                http_request_payload = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_paths]),
                )
                inline_variant_plan, inline_variant_receipt, inline_variant_operation_recorded_id = run_inline_media_import(managed_media_bundle, http_request_payload, f"reopen-{benchmark_trial_index}")
                assert inline_variant_receipt.operation_status_kind == "completed"
                managed_media_bundle.benchmark_database_manager.close_database_server()
                inline_variant_reopened: DatabaseTransactionManager | None = None

                def run_inline_operation():
                    """Run the measured media operation inside its assigned phase."""
                    nonlocal inline_variant_reopened
                    with begin_benchmark_phase(benchmark_trial_record):
                        inline_variant_reopened = (
                            managed_media_bundle.benchmark_database_manager.open_database_cluster()
                        )
                        if benchmark_trial_record.benchmark_profiler_engine is not None:
                            benchmark_trial_record.benchmark_profiler_engine.attach_database_engine(
                                inline_variant_reopened._database_read_engine
                            )
                            benchmark_trial_record.benchmark_profiler_engine.attach_database_engine(
                                inline_variant_reopened._database_write_engine
                            )
                        managed_file_records = ManagedMediaPaths(LibraryStorageLayout(managed_media_bundle.benchmark_storage_root))
                        runtime_service_instance = MediaLibraryService(
                            database_transaction_manager=inline_variant_reopened,
                            asset_record_service=AssetLibraryService(
                                inline_variant_reopened,
                                AssetTokenManager("bench", "bench"),
                                managed_file_records,
                            ),
                            managed_media_paths=managed_file_records,
                            media_operation_runner=InlineMediaOperationRunner(
                                inline_variant_reopened,
                                RuntimeMediaSettings(),
                            ),
                            media_runtime_settings=RuntimeMediaSettings(),
                            application_runtime_id="bench",
                        )
                        return read_import_receipt(runtime_service_instance, inline_variant_operation_recorded_id, maximum_item_count=len(inline_variant_paths) + 1)

                def validate_inline_result(measurement_reopened_receipt) -> None:
                    """Validate inline result.

                    Args:
                        measurement_reopened_receipt: Receipt read after reopening the benchmark database.
                    """
                    assert measurement_reopened_receipt.operation_status_kind == "completed"
                    assert measurement_reopened_receipt.created_asset_count == 1
                    assert measurement_reopened_receipt.created_unit_results[0].created_asset_identifier == inline_variant_receipt.created_unit_results[0].created_asset_identifier

                try:
                    benchmark_trial_record.measure_operation_call(
                        run_inline_operation,
                        validate_record_value_callback=validate_inline_result,
                        declared_check_record="reopened database returns the same completed receipt",
                        collected_metric_records=inline_variant_phases,
                    )
                finally:
                    if inline_variant_reopened is not None:
                        inline_variant_reopened.close_database_engines()
            elif inline_variant_label == "recovery-unconfirmed":
                inline_variant_initial_path = inline_variant_paths[0]
                inline_variant_extra_path = inline_variant_paths[1]
                inline_variant_initial_request = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(inline_variant_initial_path)]),
                )
                inline_variant_plan, inline_variant_initial_receipt, inline_variant_operation_id = run_inline_media_import(
                    managed_media_bundle,
                    inline_variant_initial_request,
                    f"recovery-setup-{benchmark_trial_index}",
                )
                inline_variant_asset_id = inline_variant_initial_receipt.created_unit_results[0].created_asset_identifier
                inline_variant_version = managed_media_bundle.media_runtime_service.asset_record_service.read_asset_detail(inline_variant_asset_id).asset_row_version
                inline_variant_append_request = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(inline_variant_extra_path)]),
                    append_to=SequenceAppendTarget(asset_id=inline_variant_asset_id, expected_version=inline_variant_version),
                )
                inline_variant_recorded_plan = build_import_preview(managed_media_bundle.media_runtime_service, inline_variant_append_request)
                assert inline_variant_recorded_plan.is_import_allowed, inline_variant_recorded_plan.import_plan_blocker_messages
                inline_variant_accepted = commit_import_plan(managed_media_bundle.media_runtime_service, inline_variant_recorded_plan.import_preview_identifier, f"recovery-{benchmark_trial_index}")
                inline_variant_original_publish = publication.publish_staged_file

                def record_publication_interruption(*parsed_argument_values, **declared_interrupted_kwargs):
                    """Record publication interruption.

                    Args:
                        parsed_argument_values: Positional arguments forwarded to the real publish function.
                        declared_interrupted_kwargs: Keyword arguments forwarded to the real publish function.
                    """
                    inline_variant_original_publish(*parsed_argument_values, **declared_interrupted_kwargs)
                    raise AstroPhotoError(ApplicationErrorCode.WRITE_UNCONFIRMED)

                def run_inline_operation():
                    """Run the measured media operation inside its assigned phase."""
                    with begin_benchmark_phase(benchmark_trial_record):
                        with patch.object(publication, "publish_staged_file", record_publication_interruption):
                            managed_media_bundle.inline_media_runner.queued_media_operations[inline_variant_accepted.media_operation_identifier](MediaOperationControlState(Event(), Event()))
                        operation_unconfirmed_record = read_import_receipt(managed_media_bundle.media_runtime_service, inline_variant_accepted.media_operation_identifier)
                        assert operation_unconfirmed_record.operation_status_kind == "unconfirmed", operation_unconfirmed_record
                        managed_media_bundle.benchmark_database_manager.close_database_server()
                        reopened_database_manager = (
                            managed_media_bundle.benchmark_database_manager.open_database_cluster()
                        )
                        try:
                            managed_file_records = ManagedMediaPaths(LibraryStorageLayout(managed_media_bundle.benchmark_storage_root))
                            runtime_service_instance = MediaLibraryService(
                                database_transaction_manager=reopened_database_manager,
                                asset_record_service=AssetLibraryService(
                                    reopened_database_manager,
                                    AssetTokenManager("bench", "bench"),
                                    managed_file_records,
                                ),
                                managed_media_paths=managed_file_records,
                                media_operation_runner=InlineMediaOperationRunner(
                                    reopened_database_manager,
                                    RuntimeMediaSettings(conversion_workers=conversion_worker_count, import_checkpoint_files=inline_variant_checkpoint),
                                ),
                                media_runtime_settings=RuntimeMediaSettings(conversion_workers=conversion_worker_count, import_checkpoint_files=inline_variant_checkpoint),
                                application_runtime_id="bench",
                            )
                            recover_startup_operations(runtime_service_instance)
                            operation_detail_record = read_operation_detail(runtime_service_instance, inline_variant_accepted.media_operation_identifier)
                            inline_variant_phases["recovered"] = 1
                            return operation_detail_record, runtime_service_instance.asset_record_service.read_asset_detail(inline_variant_asset_id), managed_file_records
                        finally:
                            reopened_database_manager.close_database_engines()

                def validate_inline_result(declared_outcome_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_outcome_record: Recovered operation detail, asset detail and managed file paths.
                    """
                    recovery_operation_detail, managed_asset_record, managed_file_records = declared_outcome_record
                    assert not recovery_operation_detail.is_cleanup_pending
                    assert managed_asset_record.asset_file_count == 1
                    assert len(list(managed_file_records.library_storage_root.rglob("*.fits"))) == 1

                benchmark_trial_record.measure_operation_call(
                    run_inline_operation,
                    validate_record_value_callback=validate_inline_result,
                    declared_check_record="unconfirmed publication is recovered without replacing registered content",
                    collected_metric_records=inline_variant_phases,
                )
            elif inline_variant_label == "export-cleanup":
                http_request_payload = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_paths[: min(3, len(inline_variant_paths))]]),
                )
                inline_variant_plan, inline_variant_imported, inline_variant_operation_id = run_inline_media_import(
                    managed_media_bundle,
                    http_request_payload,
                    f"export-setup-{benchmark_trial_index}",
                )
                inline_variant_asset_id = inline_variant_imported.created_unit_results[0].created_asset_identifier
                inline_variant_version = managed_media_bundle.media_runtime_service.asset_record_service.read_asset_detail(inline_variant_asset_id).asset_row_version
                inline_variant_export_directory = project_root_path / "export-target"
                inline_variant_export_directory.mkdir()

                def run_inline_operation():
                    """Run inline operation.
                    """
                    with begin_benchmark_phase(benchmark_trial_record):
                        phase_start_timestamp = time.perf_counter()
                        operation_destination_record = create_export_destination(
                            managed_media_bundle.media_runtime_service,
                            ExportDestinationInput(directory=str(inline_variant_export_directory)),
                        )
                        operation_accepted_record = schedule_asset_export(
                            managed_media_bundle.media_runtime_service,
                            inline_variant_asset_id,
                            AssetExportRequestInput(
                                expected_version=inline_variant_version,
                                destination=operation_destination_record.export_destination_path,
                                idempotency_key=f"export-{benchmark_trial_index}",
                            ),
                        )
                        managed_media_bundle.inline_media_runner.queued_media_operations[operation_accepted_record.media_operation_identifier](MediaOperationControlState(Event(), Event()))
                        operation_exported_record = read_export_receipt(managed_media_bundle.media_runtime_service, operation_accepted_record.media_operation_identifier)
                        inline_variant_phases["export_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
                        assert operation_exported_record.operation_status_kind == "completed", operation_exported_record
                        assert operation_exported_record.copied_file_count == min(3, len(inline_variant_paths))
                        operation_impact_record = read_asset_deletion_impact(managed_media_bundle.media_runtime_service, inline_variant_asset_id)
                        assert operation_impact_record.is_deletion_allowed, operation_impact_record
                        operation_cleanup_started = time.perf_counter()
                        operation_deleted_record = delete_managed_asset(
                            managed_media_bundle.media_runtime_service,
                            inline_variant_asset_id,
                            AssetDeletionInput(
                                expected_version=operation_impact_record.asset_row_version,
                                confirmation=operation_impact_record.deletion_confirmation_token,
                                idempotency_key=f"delete-{benchmark_trial_index}",
                            ),
                        )
                        managed_media_bundle.inline_media_runner.queued_media_operations[operation_deleted_record.media_operation_identifier](MediaOperationControlState(Event(), Event()))
                        operation_detail_record = read_operation_detail(managed_media_bundle.media_runtime_service, operation_deleted_record.media_operation_identifier)
                        inline_variant_phases["cleanup_ms"] = (time.perf_counter() - operation_cleanup_started) * 1000
                        inline_variant_phases["exported_files"] = len(list(inline_variant_export_directory.rglob("*.fits")))
                        return operation_detail_record, operation_exported_record

                def validate_inline_result(declared_outcome_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_outcome_record: Completed deletion detail and export receipt to verify.
                    """
                    deletion_operation_detail, completed_export_receipt = declared_outcome_record
                    assert deletion_operation_detail.operation_status_kind == "completed" and not deletion_operation_detail.is_cleanup_pending
                    assert deletion_operation_detail.operation_result_payload and deletion_operation_detail.operation_result_payload.get("deleted") is True
                    assert completed_export_receipt.copied_file_count == min(3, len(inline_variant_paths))
                    assert not list(managed_media_bundle.benchmark_storage_root.rglob("*.fits"))

                benchmark_trial_record.measure_operation_call(
                    run_inline_operation,
                    validate_record_value_callback=validate_inline_result,
                    declared_check_record="export copies every frame and cleanup removes the managed asset",
                    collected_metric_records=inline_variant_phases,
                )
            else:
                raise AssertionError(inline_variant_label)
        finally:
            if managed_media_bundle.benchmark_database_manager is not None:
                try:
                    managed_media_bundle.benchmark_database_manager.close_benchmark_database()
                except Exception:
                    pass
    finally:
        pass


def validate_plan_allowed(require_allowed_plan) -> None:
    """Raise an assertion when an import preview contains blocking messages.

    Args:
        require_allowed_plan: Import preview whose admission decision is asserted.
    """
    if not require_allowed_plan.is_import_allowed:
        raise AssertionError(require_allowed_plan.import_plan_blocker_messages)


def run_workflow_lifecycle_benchmark(
    execution_context_record: BenchmarkScenarioContext,
) -> None:
    """Measure inline and queued media lifecycle variants against one dataset.

    Args:
        execution_context_record: Scenario context supplying workload scale, trials and result collection.
    """
    query_parameter_mapping = execution_context_record.scale_parameter_mapping
    recorded_item_count = int(query_parameter_mapping["count"])
    source_width_pixels = int(query_parameter_mapping["width"])
    source_height_pixels = int(query_parameter_mapping["height"])
    conversion_worker_count = int(query_parameter_mapping["workers"])
    checkpoint_file_count = int(query_parameter_mapping["checkpoint"])
    append_count_record = int(query_parameter_mapping["append"])
    artifact_root_record = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root_record.mkdir(parents=True, exist_ok=True)
    selected_variant_labels = (
        "inline-sequence",
        "formal-queue-sequence",
        "append-one",
        "append-batch",
        "library-copy",
        "rollback-library-copy",
        "same-key-resend",
        "cancel-import",
        "retry-partial",
        "reopen-receipt",
        "recovery-unconfirmed",
        "export-cleanup",
    )
    if execution_context_record.execution_mode_name == "trace":
        selected_variant_labels = ("formal-queue-sequence",)
    with tempfile.TemporaryDirectory(prefix="workflow-dataset-", dir=artifact_root_record) as dataset_temporary_directory:
        generated_source_file_paths, expected_pixel_values = create_media_dataset(Path(dataset_temporary_directory), recorded_item_count, source_width_pixels, source_height_pixels, execution_context_record.random_generation_seed)
        for variant_label_text in selected_variant_labels:
            for item_position_index in range(
                execution_context_record.warmup_trial_count
                + execution_context_record.formal_trial_count
            ):
                is_warmup_round = (
                    item_position_index < execution_context_record.warmup_trial_count
                )
                with tempfile.TemporaryDirectory(prefix="workflow-run-", dir=artifact_root_record) as run_temporary_directory:
                    project_root_path = Path(run_temporary_directory)
                    if variant_label_text in {"formal-queue-sequence", "cancel-import"}:
                        run_formal_scenario(
                            execution_context_record,
                            formal_run_root=project_root_path / "data",
                            formal_source_file_paths=generated_source_file_paths,
                            declared_formal_width_pixels=source_width_pixels,
                            declared_formal_height_pixels=source_height_pixels,
                            conversion_worker_count=conversion_worker_count,
                            declared_formal_checkpoint=checkpoint_file_count,
                            declared_formal_label=variant_label_text,
                            benchmark_trial_index=item_position_index,
                            is_declared_formal_warmup=is_warmup_round,
                            is_cancel_after_submit=variant_label_text == "cancel-import",
                        )
                    else:
                        _run_inline_variant(
                            execution_context_record,
                            project_root_path=project_root_path,
                            inline_variant_paths=generated_source_file_paths,
                            expected_outcome_value=expected_pixel_values,
                            inline_variant_label=variant_label_text,
                            benchmark_trial_index=item_position_index,
                            is_inline_variant_warmup=is_warmup_round,
                            inline_variant_width_pixels=source_width_pixels,
                            inline_variant_height_pixels=source_height_pixels,
                            conversion_worker_count=conversion_worker_count,
                            inline_variant_checkpoint=checkpoint_file_count,
                            inline_variant_append_count=append_count_record,
                        )


WORKFLOW_MEDIA_LIFECYCLE_SCENARIOS = (
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="workflow.media_lifecycle",
        scenario_layer_name="workflow",
        business_domain_name="media_operations",
        scenario_display_title="Media workflow lifecycle and concurrency",
        scenario_description_text="Inline versus formal queue, append windows, library copy, idempotent resend, cancel, partial retry and reopen receipts.",
        scenario_owner_name="tests/performance/workflow",
        scenario_entry_file_path="tests/performance/workflow/media_lifecycle.py",
        scenario_runner_callback=run_workflow_lifecycle_benchmark,
        scale_definitions_by_name={
            "smoke": {
                "count": 8,
                "append": 2,
                "width": 512,
                "height": 384,
                "workers": 4,
                "checkpoint": 64,
            },
            "standard": {
                "count": 32,
                "append": 8,
                "width": 512,
                "height": 384,
                "workers": 4,
                "checkpoint": 64,
            },
            "large": {
                "count": 100,
                "append": 20,
                "width": 1024,
                "height": 768,
                "workers": 4,
                "checkpoint": 64,
            },
        },
        search_tag_names=("v01", "v06", "v07", "v08", "v11", "queue", "cancel", "retry", "append"),
    ),
)
