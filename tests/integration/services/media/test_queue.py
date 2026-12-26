"""Exercise operation admission, replay and cancellation against a real transaction manager."""

import asyncio
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from contextlib import contextmanager, nullcontext
from threading import Event

import numpy
import pytest
from astropy.io import fits
from tests.support.media import create_asset_file, read_fixture_pixels, remove_fixture_image

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.media import AssetExportRequestInput, AssetRepairInput, ExportDestinationInput, HostPathsSource, MediaImportInput
from astrophoto.services.media import MediaLibraryService
from astrophoto.services.media.exports.export import create_export_destination, schedule_asset_export
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.operations import cancel_media_operation
from astrophoto.services.media.receipts import read_export_receipt, read_import_receipt, read_operation_detail
from astrophoto.services.media.repair import restore_managed_media_file
from astrophoto.services.media.runner import AssetOperationRunner, MediaOperationControlState, MediaRunnerStoppedError
from astrophoto.storage.library.runtime import LibraryServiceBinding


@pytest.fixture
def single_slot_media_runtime(isolated_transaction_manager, asset_record_service, managed_media_paths, monkeypatch):
    """Provide an isolated media service with one worker and no waiting slots.

    Args:
        isolated_transaction_manager: Database backing the operation receipts.
        asset_record_service: Asset service used by the worker.
        managed_media_paths: Managed library paths.
        monkeypatch: Fixture replacing only the lease provider.
    """
    media_runtime_settings = RuntimeMediaSettings(max_workers=1, max_pending=0)
    media_operation_runner = AssetOperationRunner(media_runtime_settings)
    monkeypatch.setattr(
        media_operation_runner,
        "acquire_library_binding",
        lambda: nullcontext(LibraryServiceBinding(isolated_transaction_manager.library_instance_id, asset_record_service)),
    )
    try:
        yield MediaLibraryService(
            database_transaction_manager=isolated_transaction_manager,
            asset_record_service=asset_record_service,
            managed_media_paths=managed_media_paths,
            media_operation_runner=media_operation_runner,
            media_runtime_settings=media_runtime_settings,
        )
    finally:
        media_operation_runner.stop_media_admission()
        asyncio.run(media_operation_runner.wait_for_workers())


def build_export_request(library_media_runtime, export_target_dir, asset_row_version):
    """Grant an isolated export destination for a specific asset revision.

    Args:
        library_media_runtime: Library that owns the export.
        export_target_dir: Temporary directory to create.
        asset_row_version: Expected source asset revision.
    """
    export_target_dir.mkdir()
    export_destination_record = create_export_destination(library_media_runtime, ExportDestinationInput(directory=str(export_target_dir)))
    return AssetExportRequestInput(
        expected_version=asset_row_version,
        destination=export_destination_record.export_authorization_token,
        idempotency_key="queue-export",
    )


@contextmanager
def _run_blocking_job(media_operation_runner: AssetOperationRunner, media_operation_id: int) -> Iterator[None]:
    """Hold the only worker until the test finishes exercising admission.

    Args:
        media_operation_runner: Single-slot runner under test.
        media_operation_id: ID to keep registered, including when testing ID reuse.
    """
    worker_release_event = Event()
    worker_slot_ready_event = Event()
    occupying_job_future = media_operation_runner.submit_media_operation(
        media_operation_id, lambda _: worker_release_event.wait(timeout=10)
    )
    # Future.result can return before the runner's slot-release callback completes.
    occupying_job_future.add_done_callback(lambda _: worker_slot_ready_event.set())
    try:
        yield
    finally:
        worker_release_event.set()
    assert worker_slot_ready_event.wait(timeout=10)
    assert occupying_job_future.result() is True


def _record_job_submissions(
    submission_patch_scope: pytest.MonkeyPatch,
    media_operation_runner: AssetOperationRunner,
    before_submission_callback: Callable[[int], None] | None = None,
) -> list[Future[object]]:
    """Observe successful submissions while retaining the real queue and worker.

    Args:
        submission_patch_scope: Scope for the submission hook.
        media_operation_runner: Runner receiving the operation.
        before_submission_callback: Optional action after commit but before the runner knows the ID.
    """
    original_submit_callback = media_operation_runner.submit_media_operation
    submitted_worker_futures = []

    def record_submitted_job(media_operation_id, media_work_callback):
        """Record the future only after admission succeeds.

        Args:
            media_operation_id: Durable operation identifier.
            media_work_callback: Worker submitted by the service.
        """
        if before_submission_callback is not None:
            before_submission_callback(media_operation_id)
        submitted_worker_future = original_submit_callback(media_operation_id, media_work_callback)
        submitted_worker_futures.append(submitted_worker_future)
        return submitted_worker_future

    submission_patch_scope.setattr(media_operation_runner, "submit_media_operation", record_submitted_job)
    return submitted_worker_futures


def test_runner_shutdown_cancels_waiting_job_and_signals_running_worker():
    """A duplicate ID must leave the pending slot available for the next job."""
    media_operation_runner = AssetOperationRunner(RuntimeMediaSettings(max_workers=1, max_pending=1))
    worker_start_event = Event()
    worker_release_event = Event()
    queued_start_event = Event()

    def wait_for_worker_release(operation_control_state: MediaOperationControlState) -> MediaOperationControlState:
        """Keep the worker busy while a duplicate and a second operation arrive.

        Args:
            operation_control_state: Independent cancellation and shutdown signals.
        """
        worker_start_event.set()
        assert worker_release_event.wait(timeout=10)
        return operation_control_state

    try:
        running_job_future = media_operation_runner.submit_media_operation(1, wait_for_worker_release)
        assert worker_start_event.wait(timeout=10)
        with pytest.raises(ValueError, match="already scheduled"):
            media_operation_runner.submit_media_operation(1, wait_for_worker_release)
        queued_job_future = media_operation_runner.submit_media_operation(2, lambda _: queued_start_event.set())
        assert not media_operation_runner.request_operation_cancel(3)
        media_operation_runner.stop_media_admission()
        assert queued_job_future.cancelled() and not queued_start_event.is_set()
        with pytest.raises(MediaRunnerStoppedError):
            media_operation_runner.submit_media_operation(3, wait_for_worker_release)
    finally:
        worker_release_event.set()
        asyncio.run(media_operation_runner.wait_for_workers())
    running_job_control = running_job_future.result()
    assert running_job_control.host_shutdown_event.is_set() and running_job_control.is_stop_requested
    assert not running_job_control.operation_cancel_event.is_set()
    assert not media_operation_runner.request_operation_cancel(1)


def test_executor_rejection_blocks_receipt_and_releases_slot(single_slot_media_runtime, tmp_path, monkeypatch, fixture_fits_probe):
    import_source_path = tmp_path / "M31.fit"
    import_source_path.write_bytes(b"FITS-CONTENT")
    source_import_plan = build_import_preview(
        single_slot_media_runtime,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(import_source_path)])),
    )
    queued_worker_callbacks = []

    def submit_rejected_job(queued_worker_callback, *queued_worker_arguments):
        """Simulate a thread start failure after putting work on the executor queue.

        Args:
            queued_worker_callback: Work already handed to the executor.
            queued_worker_arguments: Bound arguments for this operation.
        """
        queued_worker_callbacks.append(lambda: queued_worker_callback(*queued_worker_arguments))
        raise RuntimeError("worker startup failed")

    with monkeypatch.context() as executor_failure_patch:
        executor_failure_patch.setattr(
            single_slot_media_runtime.media_operation_runner._media_worker_executor, "submit", submit_rejected_job
        )
        blocked_import_receipt = commit_import_plan(
            single_slot_media_runtime, source_import_plan.import_preview_identifier, "executor-rejection"
        )

    assert blocked_import_receipt.operation_status_kind == "blocked"
    with (
        _run_blocking_job(single_slot_media_runtime.media_operation_runner, blocked_import_receipt.media_operation_identifier),
        pytest.raises(MediaRunnerStoppedError),
    ):
        queued_worker_callbacks[0]()
    assert (
        read_operation_detail(
            single_slot_media_runtime, blocked_import_receipt.media_operation_identifier
        ).operation_error_record.failure_reason_code
        == "operation_queue_unavailable"
    )
    scheduled_import_futures = []
    for expected_import_status in ("queued", "completed"):
        replayed_import_receipt = commit_import_plan(
            single_slot_media_runtime,
            source_import_plan.import_preview_identifier,
            "executor-rejection",
            operation_scheduled_callback=scheduled_import_futures.append,
        )
        assert replayed_import_receipt.media_operation_identifier == blocked_import_receipt.media_operation_identifier
        assert replayed_import_receipt.operation_status_kind == expected_import_status
        assert len(scheduled_import_futures) == 1
        if expected_import_status == "queued":
            scheduled_import_futures[0].result(timeout=10)


@pytest.mark.parametrize("media_operation_kind", ["export", "repair"])
def test_full_queue_replays_original_operation_once(
    isolated_transaction_manager, single_slot_media_runtime, tmp_path, monkeypatch, media_operation_kind
):
    source_asset_id, managed_file_id, asset_row_version = create_asset_file(
        isolated_transaction_manager, single_slot_media_runtime.managed_media_paths
    )
    managed_file_path = single_slot_media_runtime.managed_media_paths.resolve_asset_directory("image", "Source") / "source.zarr"
    export_target_dir = tmp_path / "exported"
    if media_operation_kind == "export":
        operation_request_model = build_export_request(single_slot_media_runtime, export_target_dir, asset_row_version)
    else:
        backup_file_path = tmp_path / "backup.fit"
        remove_fixture_image(managed_file_path)
        fits.writeto(backup_file_path, numpy.arange(4, dtype=numpy.int16).reshape(2, 2))
        operation_request_model = AssetRepairInput(
            expected_version=asset_row_version,
            source=HostPathsSource(kind="host_paths", paths=[str(backup_file_path)]),
            idempotency_key="queue-repair",
        )
        repair_impact_report = restore_managed_media_file(
            single_slot_media_runtime, source_asset_id, managed_file_id, operation_request_model
        )
        operation_request_model = operation_request_model.model_copy(
            update={"repair_confirmation_token": repair_impact_report.repair_confirmation_token}
        )

    def submit_management_request(management_request_model):
        """Submit the same management request for each idempotency check.

        Args:
            management_request_model: Original request or a deliberately conflicting version.
        """
        if media_operation_kind == "export":
            return schedule_asset_export(single_slot_media_runtime, source_asset_id, management_request_model)
        return restore_managed_media_file(single_slot_media_runtime, source_asset_id, managed_file_id, management_request_model)

    with _run_blocking_job(single_slot_media_runtime.media_operation_runner, -1):
        blocked_operation_receipt = submit_management_request(operation_request_model)
        assert blocked_operation_receipt.operation_status_kind == "blocked"
        media_operation_detail = read_operation_detail(single_slot_media_runtime, blocked_operation_receipt.media_operation_identifier)
        assert media_operation_detail.operation_status_kind == "blocked"
        assert media_operation_detail.operation_error_record.failure_reason_code == "operation_queue_unavailable"
        assert submit_management_request(operation_request_model) == blocked_operation_receipt
        with pytest.raises(AstroPhotoError) as operation_conflict_error:
            submit_management_request(operation_request_model.model_copy(update={"expected_asset_version": asset_row_version + 1}))
        assert operation_conflict_error.value.application_error_code == ApplicationErrorCode.REVISION_CONFLICT
        assert operation_conflict_error.value.public_error_details["reason"] == "idempotency_key_conflict"

    submitted_worker_futures = _record_job_submissions(monkeypatch, single_slot_media_runtime.media_operation_runner)
    replayed_operation_receipt = submit_management_request(operation_request_model)
    assert replayed_operation_receipt.media_operation_identifier == blocked_operation_receipt.media_operation_identifier
    assert replayed_operation_receipt.operation_status_kind == "queued"
    submitted_worker_futures[0].result(timeout=10)
    completed_operation_receipt = submit_management_request(operation_request_model)
    assert completed_operation_receipt.media_operation_identifier == blocked_operation_receipt.media_operation_identifier
    assert completed_operation_receipt.operation_status_kind == "completed"
    assert len(submitted_worker_futures) == 1
    if media_operation_kind == "export":
        exported_file_path = export_target_dir / f"Source ({blocked_operation_receipt.media_operation_identifier})" / "source.zarr"
        numpy.testing.assert_array_equal(read_fixture_pixels(exported_file_path), read_fixture_pixels(managed_file_path))
    else:
        numpy.testing.assert_array_equal(read_fixture_pixels(managed_file_path)[:, :, 0], fits.getdata(backup_file_path))
        assert single_slot_media_runtime.asset_record_service.read_asset_detail(source_asset_id).asset_row_version == asset_row_version + 1


@pytest.mark.parametrize("media_operation_kind", ["import", "export"])
def test_cancel_before_runner_registration_prevents_file_publication(
    isolated_transaction_manager, single_slot_media_runtime, tmp_path, monkeypatch, fixture_fits_probe, media_operation_kind
):
    def cancel_before_submission(media_operation_id: int) -> None:
        """Cancel after the transaction commits and before registration.

        Args:
            media_operation_id: Identifier visible to cancellation.
        """
        cancellation_receipt_model = cancel_media_operation(
            single_slot_media_runtime, media_operation_id, operation_caller_scope="workbench", media_operation_kind=media_operation_kind
        )
        assert cancellation_receipt_model.is_cancellation_requested

    submitted_worker_futures = _record_job_submissions(
        monkeypatch, single_slot_media_runtime.media_operation_runner, cancel_before_submission
    )
    if media_operation_kind == "import":
        source_file_path = tmp_path / "M31.fit"
        source_file_path.write_bytes(b"FITS-CONTENT")
        media_import_plan = build_import_preview(
            single_slot_media_runtime,
            MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
        )
        accepted_operation_receipt = commit_import_plan(
            single_slot_media_runtime, media_import_plan.import_preview_identifier, "cancel-before-import"
        )
    else:
        source_asset_id, _, asset_row_version = create_asset_file(
            isolated_transaction_manager, single_slot_media_runtime.managed_media_paths
        )
        export_target_dir = tmp_path / "exported"
        accepted_operation_receipt = schedule_asset_export(
            single_slot_media_runtime,
            source_asset_id,
            build_export_request(single_slot_media_runtime, export_target_dir, asset_row_version),
        )
    assert len(submitted_worker_futures) == 1
    submitted_worker_futures[0].result(timeout=10)
    media_operation_detail = read_operation_detail(single_slot_media_runtime, accepted_operation_receipt.media_operation_identifier)
    assert media_operation_detail.operation_status_kind == "cancelled"
    assert media_operation_detail.is_cancellation_requested
    if media_operation_kind == "import":
        import_result_receipt = read_import_receipt(single_slot_media_runtime, accepted_operation_receipt.media_operation_identifier)
        assert import_result_receipt.created_asset_count == 0
        assert import_result_receipt.remaining_unit_indices == [0]
    else:
        assert read_export_receipt(single_slot_media_runtime, accepted_operation_receipt.media_operation_identifier).copied_file_count == 0
        assert list(export_target_dir.iterdir()) == []
