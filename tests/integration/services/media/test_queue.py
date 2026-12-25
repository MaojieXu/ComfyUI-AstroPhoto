"""Exercise operation admission, replay and cancellation against a real transaction manager."""

import asyncio
from contextlib import nullcontext
from threading import Event

import numpy
import pytest
from astropy.io import fits
from tests.support.media import create_asset_file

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
from astrophoto.services.media.runner import AssetOperationRunner, MediaRunnerStoppedError
from astrophoto.storage.library.runtime import LibraryServiceBinding


@pytest.fixture
def bounded_media_queue(isolated_transaction_manager, asset_record_service, managed_media_paths, monkeypatch):
    """Provide a single-slot executor with a lease on the isolated library.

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
            application_runtime_id="queue-test",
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
    export_target_token = create_export_destination(library_media_runtime, ExportDestinationInput(directory=str(export_target_dir)))
    return AssetExportRequestInput(
        expected_version=asset_row_version,
        destination=export_target_token.export_destination_path,
        idempotency_key="queue-export",
    )


def test_executor_rejection_blocks_receipt_and_releases_slot(bounded_media_queue, tmp_path, monkeypatch, fixture_fits_probe):
    import_source_path = tmp_path / "M31.fit"
    import_source_path.write_bytes(b"FITS-CONTENT")
    source_import_plan = build_import_preview(
        bounded_media_queue,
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
        executor_failure_patch.setattr(bounded_media_queue.media_operation_runner._media_worker_executor, "submit", submit_rejected_job)
        blocked_import_receipt = commit_import_plan(
            bounded_media_queue, source_import_plan.import_preview_identifier, "executor-rejection"
        )

    assert blocked_import_receipt.operation_status_kind == "blocked"
    assert bounded_media_queue.media_operation_runner.submit_media_operation(-1, lambda _: 42).result(timeout=5) == 42
    with pytest.raises(MediaRunnerStoppedError):
        queued_worker_callbacks[0]()
    assert (
        read_operation_detail(
            bounded_media_queue, blocked_import_receipt.media_operation_identifier
        ).operation_error_record.failure_reason_code
        == "operation_queue_unavailable"
    )


@pytest.mark.parametrize("media_operation_kind", ["export", "repair"])
def test_full_queue_replays_original_operation_once(
    isolated_transaction_manager, bounded_media_queue, tmp_path, monkeypatch, media_operation_kind
):
    library_media_runtime = bounded_media_queue
    source_asset_id, managed_file_id, asset_row_version = create_asset_file(
        isolated_transaction_manager, library_media_runtime.managed_media_paths
    )
    managed_file_path = library_media_runtime.managed_media_paths.resolve_asset_directory("image", "Source") / "source.fit"
    export_target_dir = tmp_path / "exported"
    if media_operation_kind == "export":
        operation_request_model = build_export_request(library_media_runtime, export_target_dir, asset_row_version)
    else:
        backup_file_path = tmp_path / "backup.fit"
        managed_file_path.unlink()
        fits.writeto(backup_file_path, numpy.arange(4, dtype=numpy.int16).reshape(2, 2))
        operation_request_model = AssetRepairInput(
            expected_version=asset_row_version,
            source=HostPathsSource(kind="host_paths", paths=[str(backup_file_path)]),
            idempotency_key="queue-repair",
        )
        repair_impact_report = restore_managed_media_file(library_media_runtime, source_asset_id, managed_file_id, operation_request_model)
        operation_request_model = operation_request_model.model_copy(
            update={"repair_confirmation_token": repair_impact_report.repair_confirmation_token}
        )

    def submit_management_request(management_request_model):
        """Submit the same management request for each idempotency check.

        Args:
            management_request_model: Original request or a deliberately conflicting version.
        """
        if media_operation_kind == "export":
            return schedule_asset_export(library_media_runtime, source_asset_id, management_request_model)
        return restore_managed_media_file(library_media_runtime, source_asset_id, managed_file_id, management_request_model)

    worker_release_event = Event()
    worker_slot_ready_event = Event()
    blocked_worker_future = library_media_runtime.media_operation_runner.submit_media_operation(
        -1, lambda _: worker_release_event.wait(timeout=10)
    )
    blocked_worker_future.add_done_callback(lambda _: worker_slot_ready_event.set())
    try:
        blocked_operation_receipt = submit_management_request(operation_request_model)
        assert blocked_operation_receipt.operation_status_kind == "blocked"
        media_operation_detail = read_operation_detail(
            library_media_runtime, blocked_operation_receipt.media_operation_identifier
        )
        assert media_operation_detail.operation_status_kind == "blocked"
        assert media_operation_detail.operation_error_record.failure_reason_code == "operation_queue_unavailable"
        assert submit_management_request(operation_request_model) == blocked_operation_receipt
        with pytest.raises(AstroPhotoError) as operation_conflict_error:
            submit_management_request(
                operation_request_model.model_copy(update={"expected_asset_version": asset_row_version + 1})
            )
        assert operation_conflict_error.value.application_error_code == ApplicationErrorCode.REVISION_CONFLICT
    finally:
        worker_release_event.set()
    assert worker_slot_ready_event.wait(timeout=10)

    original_submit_callback = library_media_runtime.media_operation_runner.submit_media_operation
    submitted_worker_futures = []

    def record_submitted_job(media_operation_id, media_work_callback):
        """Observe accepted futures without changing worker scheduling.

        Args:
            media_operation_id: Durable operation identifier.
            media_work_callback: Worker submitted by the service.
        """
        submitted_worker_future = original_submit_callback(media_operation_id, media_work_callback)
        submitted_worker_futures.append(submitted_worker_future)
        return submitted_worker_future

    monkeypatch.setattr(library_media_runtime.media_operation_runner, "submit_media_operation", record_submitted_job)
    replayed_operation_receipt = submit_management_request(operation_request_model)
    assert replayed_operation_receipt.media_operation_identifier == blocked_operation_receipt.media_operation_identifier
    assert replayed_operation_receipt.operation_status_kind == "queued"
    submitted_worker_futures[0].result(timeout=10)
    completed_operation_receipt = submit_management_request(operation_request_model)
    assert completed_operation_receipt.media_operation_identifier == blocked_operation_receipt.media_operation_identifier
    assert completed_operation_receipt.operation_status_kind == "completed"
    assert len(submitted_worker_futures) == 1
    if media_operation_kind == "export":
        exported_file_path = (
            export_target_dir
            / f"Source ({blocked_operation_receipt.media_operation_identifier})"
            / "source.fit"
        )
        assert exported_file_path.read_bytes() == managed_file_path.read_bytes()
    else:
        numpy.testing.assert_array_equal(fits.getdata(managed_file_path), fits.getdata(backup_file_path))
        assert (
            library_media_runtime.asset_record_service.read_asset_detail(source_asset_id).asset_row_version
            == asset_row_version + 1
        )


@pytest.mark.parametrize("media_operation_kind", ["import", "export"])
def test_cancel_after_commit_before_runner_registration(
    isolated_transaction_manager, bounded_media_queue, tmp_path, monkeypatch, fixture_fits_probe, media_operation_kind
):
    library_media_runtime = bounded_media_queue
    original_submit_callback = library_media_runtime.media_operation_runner.submit_media_operation
    submitted_worker_futures = []

    def cancel_before_submission(media_operation_id, media_work_callback):
        """Cancel after the transaction commits and before registration.

        Args:
            media_operation_id: Identifier visible to cancellation.
            media_work_callback: Work about to enter the queue.
        """
        cancellation_receipt_model = cancel_media_operation(
            library_media_runtime, media_operation_id, operation_caller_scope="workbench", media_operation_kind=media_operation_kind
        )
        assert cancellation_receipt_model.is_cancellation_requested
        submitted_worker_future = original_submit_callback(media_operation_id, media_work_callback)
        submitted_worker_futures.append(submitted_worker_future)
        return submitted_worker_future

    monkeypatch.setattr(library_media_runtime.media_operation_runner, "submit_media_operation", cancel_before_submission)
    if media_operation_kind == "import":
        source_file_path = tmp_path / "M31.fit"
        source_file_path.write_bytes(b"FITS-CONTENT")
        media_import_plan = build_import_preview(
            library_media_runtime,
            MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
        )
        accepted_operation_receipt = commit_import_plan(
            library_media_runtime, media_import_plan.import_preview_identifier, "cancel-before-import"
        )
    else:
        source_asset_id, _, asset_row_version = create_asset_file(isolated_transaction_manager, library_media_runtime.managed_media_paths)
        export_target_dir = tmp_path / "exported"
        accepted_operation_receipt = schedule_asset_export(
            library_media_runtime, source_asset_id, build_export_request(library_media_runtime, export_target_dir, asset_row_version)
        )
    submitted_worker_futures[0].result(timeout=10)
    media_operation_detail = read_operation_detail(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    )
    assert media_operation_detail.operation_status_kind == "cancelled"
    assert media_operation_detail.is_cancellation_requested
    if media_operation_kind == "import":
        import_result_receipt = read_import_receipt(
            library_media_runtime, accepted_operation_receipt.media_operation_identifier
        )
        assert import_result_receipt.created_asset_count == 0
        assert import_result_receipt.remaining_unit_indices == [0]
    else:
        assert (
            read_export_receipt(
                library_media_runtime, accepted_operation_receipt.media_operation_identifier
            ).copied_file_count
            == 0
        )
        assert list(export_target_dir.iterdir()) == []
