"""Production media workflow benchmarks for queueing, append, cancel and retry paths."""

from __future__ import annotations

import tempfile
import time
from contextlib import nullcontext
from pathlib import Path
from threading import Event
from unittest.mock import patch

import numpy as np
from astropy.io import fits
from sqlalchemy import func, select
from tests.performance.support.async_bridge import BenchmarkEventLoopRunner
from tests.performance.support.media import IsolatedMedia, create_media, import_inline
from tests.performance.support.runtime import InlineRunner, open_test_application
from tests.performance.support.scenario import Scenario, ScenarioContext

from astrophoto.core.config import RuntimeAppSettings, RuntimeMediaSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database import DatabaseTransactionManager
from astrophoto.database.models import ManagedFileRecord, MediaAssetRecord
from astrophoto.database.repositories.assets.sources import append_asset_sources as real_append_sources
from astrophoto.schemas.assets import AssetQuery, DeleteInput
from astrophoto.schemas.media import (
    AppendTarget,
    ExportDestinationInput,
    ExportInput,
    HostPathsSource,
    LibraryImagesSource,
    MediaImportInput,
    RetryImportInput,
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
    """Begin benchmark phase.

    Args:
        benchmark_trial_record: Value supplied as benchmark trial record.
    """
    return benchmark_trial_record.profiler.span("scenario.total", declared_span_category="scenario") if benchmark_trial_record.profiler is not None else nullcontext()


def create_media_dataset(project_root_path: Path, recorded_item_count: int, declared_dataset_width_pixels: int, declared_dataset_height_pixels: int, declared_dataset_seed: int) -> tuple[list[Path], dict[str, int]]:
    """Create media dataset.

    Args:
        project_root_path: Value supplied as project root path.
        recorded_item_count: Value supplied as recorded item count.
        declared_dataset_width_pixels: Value supplied as declared dataset width pixels.
        declared_dataset_height_pixels: Value supplied as declared dataset height pixels.
        declared_dataset_seed: Value supplied as declared dataset seed.
    """
    fixture_source_path = project_root_path / "sources"
    fixture_source_path.mkdir(parents=True)
    dataset_rng_record = np.random.default_rng(declared_dataset_seed)
    dataset_paths_record_values: list[Path] = []
    expected_outcome_value: dict[str, int] = {}
    for item_position_index in range(recorded_item_count):
        recorded_measurement_value = int(dataset_rng_record.integers(0, 60_000))
        artifact_file_path = fixture_source_path / f"frame_{item_position_index:05d}.fits"
        fits.writeto(artifact_file_path, np.full((declared_dataset_height_pixels, declared_dataset_width_pixels), recorded_measurement_value, dtype=np.uint16), overwrite=True)
        dataset_paths_record_values.append(artifact_file_path)
        expected_outcome_value[artifact_file_path.name] = recorded_measurement_value
    return dataset_paths_record_values[:recorded_item_count], expected_outcome_value


def validate_media_products(
    managed_media_bundle: IsolatedMedia | None,
    *,
    assert_products_database: DatabaseTransactionManager | None = None,
    assert_products_storage_root: Path | None = None,
    recorded_item_count: int,
    assert_products_width_pixels: int,
    assert_products_height_pixels: int,
    assert_products_pixels: dict[str, int] | None = None,
) -> None:
    """Validate media products.

    Args:
        managed_media_bundle: Value supplied as managed media bundle.
        assert_products_database: Value supplied as assert products database.
        assert_products_storage_root: Value supplied as assert products storage root.
        recorded_item_count: Value supplied as recorded item count.
        assert_products_width_pixels: Value supplied as assert products width pixels.
        assert_products_height_pixels: Value supplied as assert products height pixels.
        assert_products_pixels: Value supplied as assert products pixels.
    """
    postgres_connection_object = assert_products_database or managed_media_bundle.database
    project_root_path = assert_products_storage_root or managed_media_bundle.storage_root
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
                assert np.all(assert_products_hdus[0].data == assert_products_pixels[artifact_file_path.stem + ".fits"])


def wait_operation_receipt(runtime_service_instance, poll_receipt_operation_id: int, page_size_limit_value: int, benchmark_profiler_instance, poll_receipt_phases: dict[str, int | float]):
    """Wait operation receipt.

    Args:
        runtime_service_instance: Value supplied as runtime service instance.
        poll_receipt_operation_id: Value supplied as poll receipt operation id.
        page_size_limit_value: Value supplied as page size limit value.
        benchmark_profiler_instance: Value supplied as benchmark profiler instance.
        poll_receipt_phases: Value supplied as poll receipt phases.
    """
    phase_start_timestamp = time.perf_counter()
    poll_receipt_polls = 0
    activation_scope_value = benchmark_profiler_instance.span("workflow.queue_wait", declared_span_category="wait") if benchmark_profiler_instance is not None else nullcontext()
    with activation_scope_value:
        while True:
            poll_receipt_record = read_import_receipt(runtime_service_instance, poll_receipt_operation_id, maximum_item_count=page_size_limit_value)
            poll_receipt_polls += 1
            if poll_receipt_record.status not in ("queued", "running"):
                break
            if time.perf_counter() - phase_start_timestamp > 60:
                raise TimeoutError("operation did not finish")
            time.sleep(0.001)
    poll_receipt_phases["queue_wait_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
    poll_receipt_phases["poll_count"] = poll_receipt_polls
    return poll_receipt_record


def run_formal_scenario(
    execution_context_record: ScenarioContext,
    *,
    formal_run_root: Path,
    formal_paths_record_values: list[Path],
    declared_formal_width_pixels: int,
    declared_formal_height_pixels: int,
    conversion_worker_count: int,
    declared_formal_checkpoint: int,
    declared_formal_label: str,
    benchmark_trial_index: int,
    is_declared_formal_warmup: bool,
    is_cancel_after_submit: bool,
) -> None:
    """Run formal scenario.

    Args:
        execution_context_record: Value supplied as execution context record.
        formal_run_root: Value supplied as formal run root.
        formal_paths_record_values: Value supplied as formal paths record values.
        declared_formal_width_pixels: Value supplied as declared formal width pixels.
        declared_formal_height_pixels: Value supplied as declared formal height pixels.
        conversion_worker_count: Value supplied as conversion worker count.
        declared_formal_checkpoint: Value supplied as declared formal checkpoint.
        declared_formal_label: Value supplied as declared formal label.
        benchmark_trial_index: Value supplied as benchmark trial index.
        is_declared_formal_warmup: Whether declared formal warmup.
        is_cancel_after_submit: Whether cancel after submit.
    """
    runtime_settings_record = RuntimeAppSettings(
        data_home=formal_run_root,
        media=RuntimeMediaSettings(conversion_workers=conversion_worker_count, import_checkpoint_files=declared_formal_checkpoint),
    )
    formal_bridge_record = BenchmarkEventLoopRunner()
    formal_manager_record = open_test_application(formal_run_root, settings=runtime_settings_record)
    isolated_application_instance = formal_bridge_record.run_coroutine_to_completion(formal_manager_record.__aenter__())
    try:
        with isolated_application_instance.library_storage_manager.acquire_library_service_binding() as formal_binding_record:
            managed_media_bundle = formal_binding_record.active_library_services.library_media_runtime
            benchmark_trial_record = execution_context_record.trial(
                declared_formal_label,
                benchmark_trial_index,
                is_declared_trial_warmup=is_declared_formal_warmup,
                declared_trial_load={"count": len(formal_paths_record_values), "workers": conversion_worker_count, "checkpoint": declared_formal_checkpoint, "queue": "formal"},
                declared_trial_database=managed_media_bundle.database,
            )
            formal_phases_record: dict[str, int | float] = {}
            http_request_payload = MediaImportInput(
                media_type="sequence",
                source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in formal_paths_record_values]),
            )

            def run_formal_operation():
                """Run formal operation.
                """
                with begin_benchmark_phase(benchmark_trial_record):
                    phase_start_timestamp = time.perf_counter()
                    operation_plan_record = build_import_preview(managed_media_bundle, http_request_payload)
                    operation_preview_end = time.perf_counter()
                    formal_phases_record["preview_ms"] = (operation_preview_end - phase_start_timestamp) * 1000
                    assert operation_plan_record.allowed, operation_plan_record.blockers
                    operation_accepted_record = commit_import_plan(managed_media_bundle, operation_plan_record.preview_id, f"formal-{declared_formal_label}-{benchmark_trial_index}")
                    operation_submit_end = time.perf_counter()
                    formal_phases_record["submit_ms"] = (operation_submit_end - operation_preview_end) * 1000
                    operation_cancelled_record = None
                    if is_cancel_after_submit:
                        operation_cancel_started = time.perf_counter()
                        operation_cancelled_record = cancel_media_operation(
                            managed_media_bundle, operation_accepted_record.operation_id, operation_caller_scope="workbench", media_operation_kind="import"
                        )
                        formal_phases_record["cancel_response_ms"] = (time.perf_counter() - operation_cancel_started) * 1000
                        formal_phases_record["cancel_requested"] = int(operation_cancelled_record.cancel_requested)
                    operation_receipt_record = wait_operation_receipt(managed_media_bundle, operation_accepted_record.operation_id, len(formal_paths_record_values) + 1, benchmark_trial_record.profiler, formal_phases_record)
                    formal_phases_record["receipt_ms"] = (time.perf_counter() - operation_submit_end) * 1000
                    return operation_receipt_record, operation_cancelled_record

            def validate_formal_result(declared_outcome_record) -> None:
                """Validate formal result.

                Args:
                    declared_outcome_record: Value supplied as declared outcome record.
                """
                receipt_record_value, cancelled_record_value = declared_outcome_record
                if is_cancel_after_submit:
                    assert receipt_record_value.status in ("completed", "cancelled", "partial"), receipt_record_value
                    assert receipt_record_value.failed_count == 0, receipt_record_value
                    assert cancelled_record_value is not None
                    if cancelled_record_value.cancel_requested:
                        assert receipt_record_value.status != "failed"
                else:
                    assert receipt_record_value.status == "completed" and receipt_record_value.failed_count == 0
                    assert receipt_record_value.created_count == 1 and receipt_record_value.created[0].file_count == len(formal_paths_record_values)
                product_count_record = len(list(managed_media_bundle.managed_media_paths.library_storage_root.rglob("*.fits")))
                if receipt_record_value.status == "completed":
                    assert product_count_record == len(formal_paths_record_values)
                else:
                    assert product_count_record == 0

            benchmark_trial_record.measure(
                run_formal_operation,
                validate_record_value_callback=validate_formal_result,
                declared_check_record=f"{declared_formal_label}: formal queue reaches a consistent terminal receipt",
                collected_metric_records=formal_phases_record,
            )
    finally:
        formal_bridge_record.run_coroutine_to_completion(formal_manager_record.__aexit__(None, None, None))
        formal_bridge_record.close_event_loop()


def _run_inline_variant(
    execution_context_record: ScenarioContext,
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
        execution_context_record: Value supplied as execution context record.
        project_root_path: Value supplied as project root path.
        inline_variant_paths: Value supplied as inline variant paths.
        expected_outcome_value: Value supplied as expected outcome value.
        inline_variant_label: Value supplied as inline variant label.
        benchmark_trial_index: Value supplied as benchmark trial index.
        is_inline_variant_warmup: Whether inline variant warmup.
        inline_variant_width_pixels: Value supplied as inline variant width pixels.
        inline_variant_height_pixels: Value supplied as inline variant height pixels.
        conversion_worker_count: Value supplied as conversion worker count.
        inline_variant_checkpoint: Value supplied as inline variant checkpoint.
        inline_variant_append_count: Value supplied as inline variant append count.
    """
    managed_media_bundle = create_media(project_root_path, workers=conversion_worker_count, checkpoint=inline_variant_checkpoint)
    try:
        benchmark_trial_record = execution_context_record.trial(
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
            declared_trial_database=managed_media_bundle.database,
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
                        operation_plan_record, operation_receipt_record, measurement_operation_id = import_inline(
                            managed_media_bundle,
                            http_request_payload,
                            f"inline-{benchmark_trial_index}",
                            inline_variant_phases,
                            validate_plan=lambda declared_operation_plan: validate_plan_allowed(declared_operation_plan),
                        )
                    return operation_receipt_record

                def validate_inline_result(declared_receipt_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_receipt_record: Value supplied as declared receipt record.
                    """
                    assert declared_receipt_record.status == "completed" and declared_receipt_record.created_count == 1
                    assert declared_receipt_record.created[0].file_count == len(inline_variant_paths)
                    validate_media_products(managed_media_bundle, recorded_item_count=len(inline_variant_paths), assert_products_width=inline_variant_width_pixels, assert_products_height_pixels=inline_variant_height_pixels, assert_products_pixels=expected_outcome_value)

                benchmark_trial_record.measure(run_inline_operation, validate_record_value_callback=validate_inline_result, declared_check_record="inline sequence import is complete", collected_metric_records=inline_variant_phases)
            elif inline_variant_label in {"append-one", "append-batch"}:
                inline_variant_initial_count = len(inline_variant_paths) - inline_variant_append_count
                inline_variant_initial_request = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_paths[:inline_variant_initial_count]]),
                )
                inline_variant_plan, inline_variant_initial_receipt, inline_variant_operation_id = import_inline(
                    managed_media_bundle,
                    inline_variant_initial_request,
                    f"append-setup-{benchmark_trial_index}",
                )
                inline_variant_asset_id = inline_variant_initial_receipt.created[0].asset_id
                inline_variant_version = managed_media_bundle.runtime.asset_record_service.read_asset_detail(inline_variant_asset_id).row_version
                inline_variant_append_paths = inline_variant_paths[inline_variant_initial_count:]
                http_request_payload = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_append_paths]),
                    append_to=AppendTarget(asset_id=inline_variant_asset_id, expected_version=inline_variant_version),
                )

                def run_inline_operation():
                    """Run inline operation.
                    """
                    with begin_benchmark_phase(benchmark_trial_record):
                        operation_plan_record, operation_receipt_record, measurement_operation_id = import_inline(
                            managed_media_bundle,
                            http_request_payload,
                            f"append-{benchmark_trial_index}",
                            inline_variant_phases,
                            validate_plan=lambda declared_operation_plan: validate_plan_allowed(declared_operation_plan),
                        )
                    return operation_receipt_record

                def validate_inline_result(declared_receipt_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_receipt_record: Value supplied as declared receipt record.
                    """
                    assert declared_receipt_record.status == "completed"
                    assert declared_receipt_record.added_count == len(inline_variant_append_paths)
                    assert declared_receipt_record.file_count == len(inline_variant_paths)
                    assert managed_media_bundle.runtime.asset_record_service.read_asset_detail(inline_variant_asset_id).file_count == len(inline_variant_paths)
                    validate_media_products(managed_media_bundle, recorded_item_count=len(inline_variant_paths), assert_products_width=inline_variant_width_pixels, assert_products_height_pixels=inline_variant_height_pixels, assert_products_pixels=expected_outcome_value)

                benchmark_trial_record.measure(run_inline_operation, validate_record_value_callback=validate_inline_result, declared_check_record="append preserves all frames", collected_metric_records=inline_variant_phases)
            elif inline_variant_label == "library-copy":
                inline_variant_copy_count = min(4, len(inline_variant_paths))
                inline_variant_source_request = MediaImportInput(
                    media_type="image",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_paths[:inline_variant_copy_count]]),
                )
                inline_variant_plan, inline_variant_source_receipt, inline_variant_operation_id = import_inline(
                    managed_media_bundle,
                    inline_variant_source_request,
                    f"copy-setup-{benchmark_trial_index}",
                )
                inline_variant_source_items = [
                    {
                        "asset_id": recorded_entry_measurement.asset_id,
                        "expected_version": managed_media_bundle.runtime.asset_record_service.read_asset_detail(recorded_entry_measurement.asset_id).row_version,
                    }
                    for recorded_entry_measurement in inline_variant_source_receipt.created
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
                        operation_plan_record, operation_receipt_record, measurement_operation_id = import_inline(
                            managed_media_bundle,
                            http_request_payload,
                            f"copy-{benchmark_trial_index}",
                            inline_variant_phases,
                            validate_plan=lambda declared_operation_plan: validate_plan_allowed(declared_operation_plan),
                        )
                    return operation_receipt_record

                def validate_inline_result(declared_receipt_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_receipt_record: Value supplied as declared receipt record.
                    """
                    assert declared_receipt_record.status == "completed" and declared_receipt_record.created_count == 1
                    assert declared_receipt_record.created[0].file_count == inline_variant_copy_count
                    assert len(list(managed_media_bundle.storage_root.rglob("*.fits"))) == (inline_variant_copy_count * 2)

                benchmark_trial_record.measure(run_inline_operation, validate_record_value_callback=validate_inline_result, declared_check_record="library copy creates a sequence from images", collected_metric_records=inline_variant_phases)
            elif inline_variant_label == "rollback-library-copy":
                inline_variant_copy_count = min(3, len(inline_variant_paths))
                inline_variant_source_request = MediaImportInput(
                    media_type="image",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_paths[:inline_variant_copy_count]]),
                )
                inline_variant_plan, inline_variant_source_receipt, inline_variant_operation_id = import_inline(
                    managed_media_bundle,
                    inline_variant_source_request,
                    f"rollback-setup-{benchmark_trial_index}",
                )
                inline_variant_source_items = [
                    {
                        "asset_id": recorded_entry_measurement.asset_id,
                        "expected_version": managed_media_bundle.runtime.asset_record_service.read_asset_detail(recorded_entry_measurement.asset_id).row_version,
                    }
                    for recorded_entry_measurement in inline_variant_source_receipt.created
                ]
                http_request_payload = MediaImportInput(
                    media_type="sequence",
                    source=LibraryImagesSource(kind="images", items=inline_variant_source_items),
                    name=f"Rollback {benchmark_trial_index}",
                )
                inline_variant_recorded_plan = build_import_preview(managed_media_bundle.runtime, http_request_payload)
                assert inline_variant_recorded_plan.allowed, inline_variant_recorded_plan.blockers
                inline_variant_accepted = commit_import_plan(managed_media_bundle.runtime, inline_variant_recorded_plan.preview_id, f"rollback-{benchmark_trial_index}")

                def record_registration_failure(fail_registration_session, fail_registration_result_id, fail_registration_inputs):
                    """Record registration failure.

                    Args:
                        fail_registration_session: Value supplied as fail registration session.
                        fail_registration_result_id: Value supplied as fail registration result id.
                        fail_registration_inputs: Value supplied as fail registration inputs.
                    """
                    real_append_sources(fail_registration_session, fail_registration_result_id, fail_registration_inputs)
                    raise RuntimeError("benchmark rollback after optimistic child writes")

                def run_inline_operation():
                    """Run inline operation.
                    """
                    with begin_benchmark_phase(benchmark_trial_record):
                        with patch.object(import_publish_module, "append_asset_sources", record_registration_failure):
                            managed_media_bundle.runner.jobs[inline_variant_accepted.operation_id](MediaOperationControlState(Event(), Event()))
                        operation_receipt_record = read_import_receipt(managed_media_bundle.runtime, inline_variant_accepted.operation_id, maximum_item_count=inline_variant_copy_count + 1)
                        return operation_receipt_record

                def validate_inline_result(declared_receipt_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_receipt_record: Value supplied as declared receipt record.
                    """
                    assert declared_receipt_record.status == "failed", declared_receipt_record
                    assert declared_receipt_record.created_count == 0 and declared_receipt_record.failed_count == 1
                    assert len(list(managed_media_bundle.storage_root.rglob("*.fits"))) == inline_variant_copy_count
                    assert managed_media_bundle.runtime.asset_record_service.list_asset_summaries(AssetQuery(limit=50)).total == inline_variant_copy_count

                benchmark_trial_record.measure(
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
                inline_variant_recorded_plan = build_import_preview(managed_media_bundle.runtime, http_request_payload)
                assert inline_variant_recorded_plan.allowed, inline_variant_recorded_plan.blockers
                inline_variant_submit_calls = [0]
                inline_variant_original_submit = managed_media_bundle.runner.submit_media_operation

                def record_operation_submission(*parsed_argument_values, **counted_submit_kwargs):
                    """Record operation submission.

                    Args:
                        parsed_argument_values: Value supplied as parsed argument values.
                        counted_submit_kwargs: Value supplied as counted submit kwargs.
                    """
                    inline_variant_submit_calls[0] += 1
                    return inline_variant_original_submit(*parsed_argument_values, **counted_submit_kwargs)

                managed_media_bundle.runner.submit_media_operation = record_operation_submission

                def run_inline_operation():
                    """Run inline operation.
                    """
                    with begin_benchmark_phase(benchmark_trial_record):
                        phase_start_timestamp = time.perf_counter()
                        operation_first_record = commit_import_plan(managed_media_bundle.runtime, inline_variant_recorded_plan.preview_id, "resend-key")
                        measurement_first_end = time.perf_counter()
                        operation_second_record = commit_import_plan(managed_media_bundle.runtime, inline_variant_recorded_plan.preview_id, "resend-key")
                        measurement_second_end = time.perf_counter()
                        inline_variant_phases["first_commit_ms"] = (measurement_first_end - phase_start_timestamp) * 1000
                        inline_variant_phases["duplicate_commit_ms"] = (measurement_second_end - measurement_first_end) * 1000
                        assert operation_first_record.operation_id == operation_second_record.operation_id
                        assert inline_variant_submit_calls[0] == 1
                        managed_media_bundle.runner.jobs[operation_first_record.operation_id](MediaOperationControlState(Event(), Event()))
                        operation_receipt_record = read_import_receipt(managed_media_bundle.runtime, operation_first_record.operation_id, maximum_item_count=len(inline_variant_paths) + 1)
                        return operation_receipt_record

                def validate_inline_result(declared_receipt_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_receipt_record: Value supplied as declared receipt record.
                    """
                    assert declared_receipt_record.status == "completed" and declared_receipt_record.created_count == 1
                    assert inline_variant_submit_calls[0] == 1
                    validate_media_products(managed_media_bundle, recorded_item_count=len(inline_variant_paths), assert_products_width=inline_variant_width_pixels, assert_products_height_pixels=inline_variant_height_pixels, assert_products_pixels=expected_outcome_value)

                benchmark_trial_record.measure(run_inline_operation, validate_record_value_callback=validate_inline_result, declared_check_record="same key schedules exactly one operation", collected_metric_records=inline_variant_phases)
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
                        operation_plan_record = build_import_preview(managed_media_bundle.runtime, http_request_payload)
                        assert operation_plan_record.allowed, operation_plan_record.blockers
                        operation_accepted_record = commit_import_plan(managed_media_bundle.runtime, operation_plan_record.preview_id, "partial-key")
                        inline_variant_original_paths[1].write_bytes(inline_variant_original_bytes[1][:-2048])
                        managed_media_bundle.runner.jobs[operation_accepted_record.operation_id](MediaOperationControlState(Event(), Event()))
                        operation_partial_record = read_import_receipt(managed_media_bundle.runtime, operation_accepted_record.operation_id, maximum_item_count=inline_variant_repair_count + 1)
                        assert operation_partial_record.status == "partial" and operation_partial_record.failed_count == 1, operation_partial_record
                        assert operation_partial_record.retryable_units == [1]
                        original_created_values = {recorded_entry_measurement.asset_id for recorded_entry_measurement in operation_partial_record.created}
                        inline_variant_original_paths[1].write_bytes(inline_variant_original_bytes[1])
                        measurement_retry_plan = build_import_preview(
                            managed_media_bundle.runtime,
                            MediaImportInput(
                                media_type="image",
                                source=HostPathsSource(kind="host_paths", paths=[str(inline_variant_original_paths[1])]),
                                retry_for={"operation_id": operation_accepted_record.operation_id, "unit_index": 1},
                            ),
                        )
                        assert measurement_retry_plan.allowed, measurement_retry_plan.blockers
                        operation_retried_record = retry_import_operation(
                            managed_media_bundle.runtime,
                            operation_accepted_record.operation_id,
                            RetryImportInput(
                                unit_indices=[1],
                                idempotency_key="retry-key",
                                preview_id=measurement_retry_plan.preview_id,
                            ),
                            operation_caller_scope="workbench",
                        )
                        managed_media_bundle.runner.jobs[operation_retried_record.operation_id](MediaOperationControlState(Event(), Event()))
                        operation_final_record = read_import_receipt(managed_media_bundle.runtime, operation_accepted_record.operation_id, maximum_item_count=inline_variant_repair_count + 1)
                        inline_variant_phases["retry_total_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
                        return operation_partial_record, operation_final_record, original_created_values

                def validate_inline_result(declared_outcome_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_outcome_record: Value supplied as declared outcome record.
                    """
                    partial_record_value, final_record_value, measurement_original_created = declared_outcome_record
                    assert partial_record_value.status == "partial" and partial_record_value.failed_count == 1
                    assert final_record_value.status == "completed" and final_record_value.failed_count == 0
                    assert final_record_value.created_count == inline_variant_repair_count
                    assert measurement_original_created.issubset({recorded_entry_measurement.asset_id for recorded_entry_measurement in final_record_value.created})
                    validate_media_products(managed_media_bundle, recorded_item_count=inline_variant_repair_count, assert_products_width=inline_variant_width_pixels, assert_products_height_pixels=inline_variant_height_pixels, assert_products_pixels=expected_outcome_value)

                benchmark_trial_record.measure(run_inline_operation, validate_record_value_callback=validate_inline_result, declared_check_record="retry completes failed unit without redoing successes", collected_metric_records=inline_variant_phases)
            elif inline_variant_label == "reopen-receipt":
                http_request_payload = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in inline_variant_paths]),
                )
                inline_variant_plan, inline_variant_receipt, inline_variant_operation_recorded_id = import_inline(managed_media_bundle, http_request_payload, f"reopen-{benchmark_trial_index}")
                assert inline_variant_receipt.status == "completed"
                managed_media_bundle.database.close_database_server()
                inline_variant_reopened: DatabaseTransactionManager | None = None

                def run_inline_operation():
                    """Run the measured media operation inside its assigned phase."""
                    nonlocal inline_variant_reopened
                    with begin_benchmark_phase(benchmark_trial_record):
                        inline_variant_reopened = (
                            managed_media_bundle.database.open_database_cluster()
                        )
                        if benchmark_trial_record.profiler is not None:
                            benchmark_trial_record.profiler.attach_engine(
                                inline_variant_reopened._database_read_engine
                            )
                            benchmark_trial_record.profiler.attach_engine(
                                inline_variant_reopened._database_write_engine
                            )
                        managed_file_records = ManagedMediaPaths(LibraryStorageLayout(managed_media_bundle.storage_root))
                        runtime_service_instance = MediaLibraryService(
                            database_transaction_manager=inline_variant_reopened,
                            asset_record_service=AssetLibraryService(
                                inline_variant_reopened,
                                AssetTokenManager("bench", "bench"),
                                managed_file_records,
                            ),
                            managed_media_paths=managed_file_records,
                            media_operation_runner=InlineRunner(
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
                        measurement_reopened_receipt: Value supplied as measurement reopened receipt.
                    """
                    assert measurement_reopened_receipt.status == "completed"
                    assert measurement_reopened_receipt.created_count == 1
                    assert measurement_reopened_receipt.created[0].asset_id == inline_variant_receipt.created[0].asset_id

                try:
                    benchmark_trial_record.measure(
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
                inline_variant_plan, inline_variant_initial_receipt, inline_variant_operation_id = import_inline(
                    managed_media_bundle,
                    inline_variant_initial_request,
                    f"recovery-setup-{benchmark_trial_index}",
                )
                inline_variant_asset_id = inline_variant_initial_receipt.created[0].asset_id
                inline_variant_version = managed_media_bundle.runtime.asset_record_service.read_asset_detail(inline_variant_asset_id).row_version
                inline_variant_append_request = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(inline_variant_extra_path)]),
                    append_to=AppendTarget(asset_id=inline_variant_asset_id, expected_version=inline_variant_version),
                )
                inline_variant_recorded_plan = build_import_preview(managed_media_bundle.runtime, inline_variant_append_request)
                assert inline_variant_recorded_plan.allowed, inline_variant_recorded_plan.blockers
                inline_variant_accepted = commit_import_plan(managed_media_bundle.runtime, inline_variant_recorded_plan.preview_id, f"recovery-{benchmark_trial_index}")
                inline_variant_original_publish = publication.publish_staged_file

                def record_publication_interruption(*parsed_argument_values, **declared_interrupted_kwargs):
                    """Record publication interruption.

                    Args:
                        parsed_argument_values: Value supplied as parsed argument values.
                        declared_interrupted_kwargs: Value supplied as declared interrupted kwargs.
                    """
                    inline_variant_original_publish(*parsed_argument_values, **declared_interrupted_kwargs)
                    raise AstroPhotoError(ApplicationErrorCode.WRITE_UNCONFIRMED)

                def run_inline_operation():
                    """Run the measured media operation inside its assigned phase."""
                    with begin_benchmark_phase(benchmark_trial_record):
                        with patch.object(publication, "publish_staged_file", record_publication_interruption):
                            managed_media_bundle.runner.jobs[inline_variant_accepted.operation_id](MediaOperationControlState(Event(), Event()))
                        operation_unconfirmed_record = read_import_receipt(managed_media_bundle.runtime, inline_variant_accepted.operation_id)
                        assert operation_unconfirmed_record.status == "unconfirmed", operation_unconfirmed_record
                        managed_media_bundle.database.close_database_server()
                        reopened_database_manager = (
                            managed_media_bundle.database.open_database_cluster()
                        )
                        try:
                            managed_file_records = ManagedMediaPaths(LibraryStorageLayout(managed_media_bundle.storage_root))
                            runtime_service_instance = MediaLibraryService(
                                database_transaction_manager=reopened_database_manager,
                                asset_record_service=AssetLibraryService(
                                    reopened_database_manager,
                                    AssetTokenManager("bench", "bench"),
                                    managed_file_records,
                                ),
                                managed_media_paths=managed_file_records,
                                media_operation_runner=InlineRunner(
                                    reopened_database_manager,
                                    RuntimeMediaSettings(conversion_workers=conversion_worker_count, import_checkpoint_files=inline_variant_checkpoint),
                                ),
                                media_runtime_settings=RuntimeMediaSettings(conversion_workers=conversion_worker_count, import_checkpoint_files=inline_variant_checkpoint),
                                application_runtime_id="bench",
                            )
                            recover_startup_operations(runtime_service_instance)
                            operation_detail_record = read_operation_detail(runtime_service_instance, inline_variant_accepted.operation_id)
                            inline_variant_phases["recovered"] = 1
                            return operation_detail_record, runtime_service_instance.asset_record_service.read_asset_detail(inline_variant_asset_id), managed_file_records
                        finally:
                            reopened_database_manager.close_database_engines()

                def validate_inline_result(declared_outcome_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_outcome_record: Value supplied as declared outcome record.
                    """
                    detail_record_value, managed_asset_record, managed_file_records = declared_outcome_record
                    assert not detail_record_value.cleanup_pending
                    assert managed_asset_record.file_count == 1
                    assert len(list(managed_file_records.library_storage_root.rglob("*.fits"))) == 1

                benchmark_trial_record.measure(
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
                inline_variant_plan, inline_variant_imported, inline_variant_operation_id = import_inline(
                    managed_media_bundle,
                    http_request_payload,
                    f"export-setup-{benchmark_trial_index}",
                )
                inline_variant_asset_id = inline_variant_imported.created[0].asset_id
                inline_variant_version = managed_media_bundle.runtime.asset_record_service.read_asset_detail(inline_variant_asset_id).row_version
                inline_variant_export_directory = project_root_path / "export-target"
                inline_variant_export_directory.mkdir()

                def run_inline_operation():
                    """Run inline operation.
                    """
                    with begin_benchmark_phase(benchmark_trial_record):
                        phase_start_timestamp = time.perf_counter()
                        operation_destination_record = create_export_destination(
                            managed_media_bundle.runtime,
                            ExportDestinationInput(directory=str(inline_variant_export_directory)),
                        )
                        operation_accepted_record = schedule_asset_export(
                            managed_media_bundle.runtime,
                            inline_variant_asset_id,
                            ExportInput(
                                expected_version=inline_variant_version,
                                destination=operation_destination_record.destination,
                                idempotency_key=f"export-{benchmark_trial_index}",
                            ),
                        )
                        managed_media_bundle.runner.jobs[operation_accepted_record.operation_id](MediaOperationControlState(Event(), Event()))
                        operation_exported_record = read_export_receipt(managed_media_bundle.runtime, operation_accepted_record.operation_id)
                        inline_variant_phases["export_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
                        assert operation_exported_record.status == "completed", operation_exported_record
                        assert operation_exported_record.copied_count == min(3, len(inline_variant_paths))
                        operation_impact_record = read_asset_deletion_impact(managed_media_bundle.runtime, inline_variant_asset_id)
                        assert operation_impact_record.allowed, operation_impact_record
                        operation_cleanup_started = time.perf_counter()
                        operation_deleted_record = delete_managed_asset(
                            managed_media_bundle.runtime,
                            inline_variant_asset_id,
                            DeleteInput(
                                expected_version=operation_impact_record.row_version,
                                confirmation=operation_impact_record.confirmation,
                                idempotency_key=f"delete-{benchmark_trial_index}",
                            ),
                        )
                        managed_media_bundle.runner.jobs[operation_deleted_record.operation_id](MediaOperationControlState(Event(), Event()))
                        operation_detail_record = read_operation_detail(managed_media_bundle.runtime, operation_deleted_record.operation_id)
                        inline_variant_phases["cleanup_ms"] = (time.perf_counter() - operation_cleanup_started) * 1000
                        inline_variant_phases["exported_files"] = len(list(inline_variant_export_directory.rglob("*.fits")))
                        return operation_detail_record, operation_exported_record

                def validate_inline_result(declared_outcome_record) -> None:
                    """Validate inline result.

                    Args:
                        declared_outcome_record: Value supplied as declared outcome record.
                    """
                    detail_record_value, exported_record_value = declared_outcome_record
                    assert detail_record_value.status == "completed" and not detail_record_value.cleanup_pending
                    assert detail_record_value.result and detail_record_value.result.get("deleted") is True
                    assert exported_record_value.copied_count == min(3, len(inline_variant_paths))
                    assert not list(managed_media_bundle.storage_root.rglob("*.fits"))

                benchmark_trial_record.measure(
                    run_inline_operation,
                    validate_record_value_callback=validate_inline_result,
                    declared_check_record="export copies every frame and cleanup removes the managed asset",
                    collected_metric_records=inline_variant_phases,
                )
            else:
                raise AssertionError(inline_variant_label)
        finally:
            if managed_media_bundle.database is not None:
                try:
                    managed_media_bundle.database.close_benchmark_database()
                except Exception:
                    pass
    finally:
        pass


def validate_plan_allowed(require_allowed_plan) -> None:
    """Validate plan allowed.

    Args:
        require_allowed_plan: Value supplied as require allowed plan.
    """
    if not require_allowed_plan.allowed:
        raise AssertionError(require_allowed_plan.blockers)


def run_workflow_lifecycle_benchmark(execution_context_record: ScenarioContext) -> None:
    """Run workflow lifecycle benchmark.

    Args:
        execution_context_record: Value supplied as execution context record.
    """
    query_parameter_mapping = execution_context_record.scale_parameters
    recorded_item_count = int(query_parameter_mapping["count"])
    width_record_value = int(query_parameter_mapping["width"])
    height_record_value = int(query_parameter_mapping["height"])
    conversion_worker_count = int(query_parameter_mapping["workers"])
    checkpoint_record_value = int(query_parameter_mapping["checkpoint"])
    append_count_record = int(query_parameter_mapping["append"])
    artifact_root_record = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root_record.mkdir(parents=True, exist_ok=True)
    variants_record_value = (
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
    if execution_context_record.mode == "trace":
        variants_record_value = ("formal-queue-sequence",)
    with tempfile.TemporaryDirectory(prefix="workflow-dataset-", dir=artifact_root_record) as dataset_temporary_record:
        paths_record_value, expected_outcome_value = create_media_dataset(Path(dataset_temporary_record), recorded_item_count, width_record_value, height_record_value, execution_context_record.seed)
        for label_record_value in variants_record_value:
            for item_position_index in range(execution_context_record.warmup + execution_context_record.runs):
                is_warmup_record_value = item_position_index < execution_context_record.warmup
                with tempfile.TemporaryDirectory(prefix="workflow-run-", dir=artifact_root_record) as run_temporary_record:
                    project_root_path = Path(run_temporary_record)
                    if label_record_value in {"formal-queue-sequence", "cancel-import"}:
                        run_formal_scenario(
                            execution_context_record,
                            formal_run_root=project_root_path / "data",
                            formal_paths_record_values=paths_record_value,
                            declared_formal_width_pixels=width_record_value,
                            declared_formal_height=height_record_value,
                            conversion_worker_count=conversion_worker_count,
                            declared_formal_checkpoint=checkpoint_record_value,
                            declared_formal_label=label_record_value,
                            benchmark_trial_index=item_position_index,
                            is_declared_formal_warmup=is_warmup_record_value,
                            is_cancel_after_submit=label_record_value == "cancel-import",
                        )
                    else:
                        _run_inline_variant(
                            execution_context_record,
                            project_root_path=project_root_path,
                            inline_variant_paths=paths_record_value,
                            expected_outcome_value=expected_outcome_value,
                            inline_variant_label=label_record_value,
                            benchmark_trial_index=item_position_index,
                            is_inline_variant_warmup=is_warmup_record_value,
                            inline_variant_width=width_record_value,
                            inline_variant_height=height_record_value,
                            conversion_worker_count=conversion_worker_count,
                            inline_variant_checkpoint=checkpoint_record_value,
                            inline_variant_append_count=append_count_record,
                        )


SCENARIOS = (
    Scenario(
        id="workflow.media_lifecycle",
        layer="workflow",
        business="media_operations",
        title="Media workflow lifecycle and concurrency",
        description="Inline versus formal queue, append windows, library copy, idempotent resend, cancel, partial retry and reopen receipts.",
        owner="tests/performance/workflow",
        entry="tests/performance/workflow/media_lifecycle.py",
        runner=run_workflow_lifecycle_benchmark,
        scales={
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
        tags=("v01", "v06", "v07", "v08", "v11", "queue", "cancel", "retry", "append"),
    ),
)
