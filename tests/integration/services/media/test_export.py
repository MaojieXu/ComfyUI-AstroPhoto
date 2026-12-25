"""Integration coverage for managed asset export and verification."""

from shutil import copy2
from threading import Event
from unittest.mock import patch as mocked_operation_patch

from sqlalchemy import select
from tests.support.media import create_asset_file, create_two_frame_sequence, mark_media_operation_unconfirmed

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.database.models.assets import AssetSourceRecord, ManagedFileRecord, MediaAssetRecord
from astrophoto.database.models.media_operations import MediaOperationItemRecord
from astrophoto.domain.equipment import normalize_search_name_key
from astrophoto.schemas.assets import AssetDeletionInput
from astrophoto.schemas.media import (
    AssetExportRequestInput,
    ExportDestinationInput,
    ExportVerificationRequestInput,
    HostPathsSource,
    MediaImportInput,
    SequenceAppendTarget,
)
from astrophoto.services.media import operations as media_operation_records
from astrophoto.services.media.deletion import delete_managed_asset, read_asset_deletion_impact
from astrophoto.services.media.exports import export
from astrophoto.services.media.exports.export import create_export_destination, schedule_asset_export
from astrophoto.services.media.exports.verification import verify_export_operation
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_export_receipt, read_import_receipt
from astrophoto.services.media.recovery.startup import recover_startup_operations
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import reading as media_file_reading


def test_export_verify_and_delete_cover_every_frame_after_append_exceeds_plan_limit(
    media_runtime_factory, isolated_transaction_manager, tmp_path, fixture_fits_probe
):
    media_runtime_service, media_operation_runner = media_runtime_factory(RuntimeMediaSettings(max_plan_items=2))
    media_asset_id, _, _, expected_asset_version, _ = create_two_frame_sequence(isolated_transaction_manager, media_runtime_service)
    third_frame_path = tmp_path / "third.fit"
    third_frame_path.write_bytes(b"THIRD-FRAME!")
    import_operation_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(third_frame_path)]),
            append_to=SequenceAppendTarget(asset_id=media_asset_id, expected_version=expected_asset_version),
        ),
    )
    has_append_operation = commit_import_plan(media_runtime_service, import_operation_plan.import_preview_identifier, "append-third")
    media_operation_runner.media_jobs_by_id[has_append_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    added_import_receipt = read_import_receipt(media_runtime_service, has_append_operation.media_operation_identifier)
    assert (
        added_import_receipt.asset_file_count == 3
        and added_import_receipt.asset_row_version == expected_asset_version + 1
    )

    export_destination_path = tmp_path / "exported"
    export_destination_path.mkdir()
    asset_directory_path = ExportDestinationInput(directory=str(export_destination_path))
    initial_export_destination = create_export_destination(media_runtime_service, asset_directory_path)
    accepted_export_operation = schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=added_import_receipt.asset_row_version,
            destination=initial_export_destination.export_destination_path,
            idempotency_key="export-three",
        ),
    )
    with mocked_operation_patch.object(
        media_runtime_service.database_transaction_manager,
        "open_write_transaction",
        wraps=media_runtime_service.database_transaction_manager.open_write_transaction,
    ) as write_transaction_calls:
        media_operation_runner.media_jobs_by_id.pop(accepted_export_operation.media_operation_identifier)(
            MediaOperationControlState(Event(), Event())
        )
    assert write_transaction_calls.call_count == 3 * 2 + 1  # Copying and progress per file, then completion.
    operation_receipt_record = read_export_receipt(media_runtime_service, accepted_export_operation.media_operation_identifier)
    assert operation_receipt_record.operation_status_kind == "completed"
    assert (
        operation_receipt_record.copied_file_count
        == operation_receipt_record.exported_file_count
        == operation_receipt_record.processed_item_count
        == operation_receipt_record.total_item_count
        == 3
    )
    assert operation_receipt_record.output_file_name == f"Source ({accepted_export_operation.media_operation_identifier})"
    export_output_directory = export_destination_path / operation_receipt_record.output_file_name
    expected_output_bytes_by_name = {
        "source.fit": b"FITS-CONTENT",
        "second.fit": b"SECOND-FRAME",
        "third.fit": third_frame_path.read_bytes(),
    }
    assert {
        managed_file_path.name: managed_file_path.read_bytes() for managed_file_path in export_output_directory.iterdir()
    } == expected_output_bytes_by_name

    mark_media_operation_unconfirmed(media_runtime_service, accepted_export_operation.media_operation_identifier)
    renewed_export_destination = create_export_destination(media_runtime_service, asset_directory_path)
    export_verification_operation = verify_export_operation(
        media_runtime_service,
        accepted_export_operation.media_operation_identifier,
        ExportVerificationRequestInput(destination=renewed_export_destination.export_destination_path),
    )
    assert export_verification_operation.operation_status_kind == "queued"
    media_operation_runner.media_jobs_by_id[export_verification_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    verified_export_receipt = read_export_receipt(media_runtime_service, accepted_export_operation.media_operation_identifier)
    assert verified_export_receipt.operation_status_kind == "completed"
    assert (
        verified_export_receipt.copied_file_count
        == verified_export_receipt.exported_file_count
        == verified_export_receipt.processed_item_count
        == verified_export_receipt.total_item_count
        == 3
    )
    assert verified_export_receipt.verified_byte_count == sum(map(len, expected_output_bytes_by_name.values()))

    deletion_impact_plan = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    assert deletion_impact_plan.is_deletion_allowed and deletion_impact_plan.managed_file_count == 3
    confirmed_delete_request = AssetDeletionInput(
        expected_version=deletion_impact_plan.asset_row_version,
        confirmation=deletion_impact_plan.deletion_confirmation_token,
        idempotency_key="delete-three",
    )
    accepted_deletion_operation = delete_managed_asset(media_runtime_service, media_asset_id, confirmed_delete_request)
    media_operation_runner.media_jobs_by_id[accepted_deletion_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    is_asset_deleted = delete_managed_asset(media_runtime_service, media_asset_id, confirmed_delete_request)
    assert (
        is_asset_deleted.is_asset_deleted
        and is_asset_deleted.managed_file_count == 3
        and not is_asset_deleted.is_cleanup_pending
    )
    assert media_file_reading.inspect_asset_entries(media_runtime_service.managed_media_paths, "sequence", "Source") is None
    with isolated_transaction_manager.open_read_session() as database_access_session:
        assert database_access_session.get(MediaAssetRecord, media_asset_id) is None
        assert (
            database_access_session.scalar(
                select(ManagedFileRecord.managed_file_id).where(ManagedFileRecord.media_asset_id == media_asset_id)
            )
            is None
        )
        operation_item_stages = database_access_session.scalars(
            select(MediaOperationItemRecord.media_operation_item_stage).where(
                MediaOperationItemRecord.media_operation_id == accepted_deletion_operation.media_operation_identifier
            )
        )
        assert list(operation_item_stages) == ["committed"] * 3
    assert {
        managed_file_path.name: managed_file_path.read_bytes() for managed_file_path in export_output_directory.iterdir()
    } == expected_output_bytes_by_name


def test_export_copies_and_verifies_all_managed_files_to_runtime_destination(media_runtime_factory, isolated_transaction_manager, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    destination_root_directory = tmp_path / "exported"
    destination_root_directory.mkdir()
    export_destination_path = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(destination_root_directory))
    )
    accepted_media_operation = schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=export_destination_path.export_destination_path,
            idempotency_key="export-asset",
        ),
    )

    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    operation_receipt_record = read_export_receipt(media_runtime_service, accepted_media_operation.media_operation_identifier)

    assert operation_receipt_record.operation_status_kind == "completed"
    assert operation_receipt_record.copied_file_count == operation_receipt_record.exported_file_count == 1
    assert operation_receipt_record.verified_byte_count == len(b"FITS-CONTENT")
    assert (
        destination_root_directory
        / f"Source ({accepted_media_operation.media_operation_identifier})"
        / "source.fit"
    ).read_bytes() == b"FITS-CONTENT"


def test_export_rolls_back_item_and_progress_together(media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _, _, expected_asset_version, _ = create_two_frame_sequence(isolated_transaction_manager, media_runtime_service)
    export_output_directory = tmp_path / "out"
    export_output_directory.mkdir()
    initial_export_destination = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(export_output_directory))
    )
    media_operation_handle = schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=initial_export_destination.export_destination_path,
            idempotency_key="progress",
        ),
    ).media_operation_identifier
    update_operation_record = export.update_media_operation

    def write_second_progress_failure(database_access_session, media_operation_id, operation_column_changes):
        """Fail after persisting the second item's progress row.

        Args:
            database_access_session: Transaction session owned by the worker write.
            media_operation_id: Export operation being updated.
            operation_column_changes: Persisted progress and status fields.

        Returns:
            Result returned by the wrapped update for writes that should succeed.
        """
        operation_result_payload = update_operation_record(database_access_session, media_operation_id, operation_column_changes)
        if operation_column_changes.get("processed") == 2:
            database_access_session.flush()
            raise OSError("progress write failed")
        return operation_result_payload

    monkeypatch.setattr(export, "update_media_operation", write_second_progress_failure)
    media_operation_runner.media_jobs_by_id[media_operation_handle](MediaOperationControlState(Event(), Event()))
    operation_receipt_record = read_export_receipt(media_runtime_service, media_operation_handle)
    assert operation_receipt_record.operation_status_kind == "partial"
    assert operation_receipt_record.copied_file_count == operation_receipt_record.processed_item_count == 1
    assert operation_receipt_record.verified_byte_count == len(b"FITS-CONTENT")
    with isolated_transaction_manager.open_read_session() as database_access_session:
        assert database_access_session.get(MediaOperationItemRecord, (media_operation_handle, 0)).media_operation_item_stage == "committed"
        second_append_item = database_access_session.get(MediaOperationItemRecord, (media_operation_handle, 1))
        assert second_append_item.media_operation_item_stage == "copying" and not second_append_item.operation_item_receipt
    assert list(export_output_directory.iterdir()) == []


def test_published_export_can_be_verified_after_first_completion_write_fails(
    media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _, expected_asset_version = create_asset_file(isolated_transaction_manager, media_runtime_service.managed_media_paths)
    export_destination_path = tmp_path / "published"
    export_destination_path.mkdir()
    asset_directory_path = ExportDestinationInput(directory=str(export_destination_path))
    initial_export_destination = create_export_destination(media_runtime_service, asset_directory_path)
    accepted_media_operation = schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=initial_export_destination.export_destination_path,
            idempotency_key="export-write-failure",
        ),
    )
    media_operation_id = accepted_media_operation.media_operation_identifier
    export_output_directory = export_destination_path / f"Source ({media_operation_id})"
    published_output_file = export_output_directory / "source.fit"
    update_operation_record = media_operation_records.update_media_operation
    has_completion_failure = False

    def write_first_completion_failure(database_access_session, current_operation_id, operation_column_changes):
        """Fail after final publication while the completion write is in flight.

        Args:
            database_access_session: Transaction session owned by the worker write.
            current_operation_id: Export operation being completed.
            operation_column_changes: Persisted progress and status fields.

        Returns:
            Result returned by the wrapped update for writes that should succeed.
        """
        nonlocal has_completion_failure
        operation_result_payload = update_operation_record(database_access_session, current_operation_id, operation_column_changes)
        if (
            current_operation_id == media_operation_id
            and operation_column_changes.get("status") == "completed"
            and not has_completion_failure
        ):
            assert published_output_file.read_bytes() == b"FITS-CONTENT"
            has_completion_failure = True
            raise OSError("completion write failed after publication")
        return operation_result_payload

    monkeypatch.setattr(media_operation_records, "update_media_operation", write_first_completion_failure)
    media_operation_runner.media_jobs_by_id.pop(media_operation_id)(MediaOperationControlState(Event(), Event()))
    operation_receipt_record = read_export_receipt(media_runtime_service, media_operation_id)
    assert has_completion_failure and operation_receipt_record.media_operation_identifier == media_operation_id
    assert operation_receipt_record.operation_status_kind == "unconfirmed" and operation_receipt_record.can_verify_export
    assert operation_receipt_record.output_file_name == export_output_directory.name
    assert published_output_file.read_bytes() == b"FITS-CONTENT"

    recover_startup_operations(media_runtime_service)
    renewed_export_destination = create_export_destination(media_runtime_service, asset_directory_path)
    export_verification_operation = verify_export_operation(
        media_runtime_service,
        media_operation_id,
        ExportVerificationRequestInput(destination=renewed_export_destination.export_destination_path),
    )
    assert (
        export_verification_operation.media_operation_identifier == media_operation_id
        and export_verification_operation.operation_status_kind == "queued"
    )
    media_operation_runner.media_jobs_by_id.pop(media_operation_id)(MediaOperationControlState(Event(), Event()))
    verified_export_receipt = read_export_receipt(media_runtime_service, media_operation_id)
    assert (
        verified_export_receipt.operation_status_kind == "completed"
        and verified_export_receipt.output_file_name == export_output_directory.name
    )
    assert verified_export_receipt.verified_byte_count == len(b"FITS-CONTENT")
    assert list(export_destination_path.iterdir()) == [export_output_directory]
    assert published_output_file.read_bytes() == b"FITS-CONTENT"


def test_export_verification_after_restart_requires_recorded_copy_even_for_identical_content(
    media_runtime_factory, isolated_transaction_manager, tmp_path
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    destination_root_directory = tmp_path / "original-export"
    destination_root_directory.mkdir()
    initial_export_destination = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(destination_root_directory))
    )
    accepted_media_operation = schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=initial_export_destination.export_destination_path,
            idempotency_key="export-reconcile",
        ),
    )
    export_output_directory = destination_root_directory / f"Source ({accepted_media_operation.media_operation_identifier})"
    export_output_directory.mkdir()
    (export_output_directory / "source.fit").write_bytes(b"FITS-CONTENT")
    media_operation_runner.media_jobs_by_id.pop(accepted_media_operation.media_operation_identifier)
    recover_startup_operations(media_runtime_service)
    renewed_export_destination = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(destination_root_directory))
    )

    export_verification_operation = verify_export_operation(
        media_runtime_service,
        accepted_media_operation.media_operation_identifier,
        ExportVerificationRequestInput(destination=renewed_export_destination.export_destination_path),
    )
    assert export_verification_operation.operation_status_kind == "queued"
    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

    operation_receipt_record = read_export_receipt(media_runtime_service, accepted_media_operation.media_operation_identifier)
    assert operation_receipt_record.operation_status_kind == "unconfirmed"
    assert operation_receipt_record.operation_error_record.failure_reason_code == "operation_manifest_incomplete"
    assert (
        operation_receipt_record.copied_file_count
        == operation_receipt_record.verified_byte_count
        == operation_receipt_record.processed_item_count
        == 0
    )
    assert (export_output_directory / "source.fit").read_bytes() == b"FITS-CONTENT"


def test_export_verification_rejects_identical_replacement_and_never_reexports(
    media_runtime_factory, isolated_transaction_manager, tmp_path
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    destination_root_directory = tmp_path / "unknown-export"
    destination_root_directory.mkdir()
    initial_export_destination = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(destination_root_directory))
    )
    accepted_media_operation = schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=initial_export_destination.export_destination_path,
            idempotency_key="export-unknown",
        ),
    )
    export_output_directory = destination_root_directory / f"Source ({accepted_media_operation.media_operation_identifier})"
    media_operation_runner.media_jobs_by_id.pop(accepted_media_operation.media_operation_identifier)(
        MediaOperationControlState(Event(), Event())
    )
    published_output_file = export_output_directory / "source.fit"
    moved_original_file_path = published_output_file.rename(tmp_path / "original.fit")
    copy2(moved_original_file_path, published_output_file)
    replacement_file_identity = media_file_reading.read_source_fingerprint(published_output_file)
    assert replacement_file_identity.storage_file_number != moved_original_file_path.stat().st_ino
    assert replacement_file_identity.media_modified_ns == moved_original_file_path.stat().st_mtime_ns
    mark_media_operation_unconfirmed(media_runtime_service, accepted_media_operation.media_operation_identifier)
    recover_startup_operations(media_runtime_service)
    renewed_export_destination = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(destination_root_directory))
    )

    export_verification_operation = verify_export_operation(
        media_runtime_service,
        accepted_media_operation.media_operation_identifier,
        ExportVerificationRequestInput(destination=renewed_export_destination.export_destination_path),
    )
    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

    operation_receipt_record = read_export_receipt(media_runtime_service, accepted_media_operation.media_operation_identifier)
    assert (
        export_verification_operation.media_operation_kind
        == operation_receipt_record.media_operation_kind
        == "export"
    )
    assert operation_receipt_record.operation_status_kind == "unconfirmed"
    assert operation_receipt_record.operation_error_record.failure_reason_code == "export_manifest_mismatch"
    assert media_file_reading.read_source_fingerprint(published_output_file) == replacement_file_identity


def test_cancelled_export_never_publishes_final_directory(media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _, expected_asset_version = create_asset_file(isolated_transaction_manager, media_runtime_service.managed_media_paths)
    export_destination_path = tmp_path / "out"
    export_destination_path.mkdir()
    initial_export_destination = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(export_destination_path))
    )
    accepted_media_operation = schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=initial_export_destination.export_destination_path,
            idempotency_key="cancel-export",
        ),
    )
    operation_cancel_event = Event()
    original_copy_managed_file = media_file_reading.copy_managed_file

    def copy_and_cancel(*operation_call_arguments):
        """Cancel the worker immediately after its first file copy succeeds.

        Args:
            operation_call_arguments: Positional arguments forwarded to the file copy.

        Returns:
            Copy result returned by the wrapped implementation.
        """
        copied_file_count = original_copy_managed_file(*operation_call_arguments)
        assert not (
            export_destination_path / f"Source ({accepted_media_operation.media_operation_identifier})"
        ).exists()
        operation_cancel_event.set()
        return copied_file_count

    monkeypatch.setattr(media_file_reading, "copy_managed_file", copy_and_cancel)
    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(operation_cancel_event, Event())
    )
    assert (
        read_export_receipt(media_runtime_service, accepted_media_operation.media_operation_identifier).operation_status_kind
        == "cancelled"
    )
    assert list(export_destination_path.iterdir()) == []


def test_external_cleanup_pending_does_not_own_source(media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch):
    from pathlib import Path

    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _, expected_asset_version = create_asset_file(isolated_transaction_manager, media_runtime_service.managed_media_paths)
    export_output_directory = tmp_path / "out"
    export_output_directory.mkdir()
    export_authorization_token = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(export_output_directory))
    )
    media_operation_handle = schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=export_authorization_token.export_destination_path,
            idempotency_key="cancel",
        ),
    ).media_operation_identifier
    operation_cancel_event = Event()
    copy_file_operation = media_file_reading.copy_managed_file

    def stop_repair_worker(*operation_call_arguments):
        """Cancel after copying a staged export file.

        Args:
            operation_call_arguments: Positional arguments forwarded to the file copy.

        Returns:
            Copy result returned by the wrapped implementation.
        """
        operation_result_payload = copy_file_operation(*operation_call_arguments)
        operation_cancel_event.set()
        return operation_result_payload

    remove_export_file = Path.unlink

    def is_export_path_busy(managed_file_path, *operation_call_arguments, **operation_call_keywords):
        """Raise for export cleanup paths while allowing other unlinks.

        Args:
            managed_file_path: File path requested for unlinking.
            operation_call_arguments: Additional positional unlink arguments.
            operation_call_keywords: Additional keyword unlink arguments.

        Returns:
            Result returned by the wrapped unlink for unrelated paths.
        """
        if managed_file_path.is_relative_to(export_output_directory):
            raise PermissionError("busy")
        return remove_export_file(managed_file_path, *operation_call_arguments, **operation_call_keywords)

    with monkeypatch.context() as scoped_operation_patch:
        scoped_operation_patch.setattr(media_file_reading, "copy_managed_file", stop_repair_worker)
        scoped_operation_patch.setattr(Path, "unlink", is_export_path_busy)
        media_operation_runner.media_jobs_by_id[media_operation_handle](MediaOperationControlState(operation_cancel_event, Event()))
    assert read_export_receipt(media_runtime_service, media_operation_handle).is_cleanup_pending
    assert read_asset_deletion_impact(media_runtime_service, media_asset_id).is_deletion_allowed
    recover_startup_operations(media_runtime_service)
    assert read_asset_deletion_impact(media_runtime_service, media_asset_id).is_deletion_allowed
    assert list(export_output_directory.rglob("source.fit"))


def test_export_admission_checks_identity_outside_write_transaction(
    media_runtime_factory, isolated_transaction_manager, application_database_endpoint, tmp_path, monkeypatch
):
    from astrophoto.database.connection.engine import create_database_engine
    from astrophoto.storage.media import identity as media_file_identity

    media_runtime_service, _ = media_runtime_factory()
    media_asset_id, _, _, expected_asset_version, _ = create_two_frame_sequence(isolated_transaction_manager, media_runtime_service)
    export_destination_path = create_export_destination(media_runtime_service, ExportDestinationInput(directory=str(tmp_path)))
    identity_read_results = []
    original_read_media_file_identity = media_file_identity.read_media_file_identity

    def read_tracked_file_identity(managed_file_path, **operation_call_keywords):
        """Track the transaction state during identity verification.

        Args:
            managed_file_path: Managed or exported file whose identity is read.
            operation_call_keywords: Identity codec options forwarded unchanged.

        Returns:
            File identity returned by the wrapped implementation.
        """
        database_test_engine = create_database_engine(application_database_endpoint)
        try:
            with database_test_engine.begin() as concurrent_database_connection:
                is_operation_blocked = not concurrent_database_connection.exec_driver_sql(
                    "SELECT pg_try_advisory_xact_lock(1095980111)"
                ).scalar_one()
        finally:
            database_test_engine.dispose()
        operation_result_payload = original_read_media_file_identity(managed_file_path, **operation_call_keywords)
        identity_read_results.append((operation_result_payload.media_size_bytes, is_operation_blocked))
        return operation_result_payload

    monkeypatch.setattr(media_file_identity, "read_media_file_identity", read_tracked_file_identity)
    schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=export_destination_path.export_destination_path,
            idempotency_key="check-identity",
        ),
    )
    assert len(identity_read_results) == 2 and not any(is_operation_blocked for _, is_operation_blocked in identity_read_results), (
        identity_read_results
    )


def test_export_ignores_deletion_reference_limit(media_runtime_factory, isolated_transaction_manager, tmp_path):
    """Allow export when only the deletion preview limits visible derived references."""
    media_runtime_service, media_operation_runner = media_runtime_factory(RuntimeMediaSettings(max_plan_items=1))
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    for media_asset_name in ("First Derived Result", "Second Derived Result"):
        with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
            derived_result_asset = MediaAssetRecord(
                asset_media_type="image",
                media_asset_origin="imported",
                media_asset_name=media_asset_name,
                asset_name_key=normalize_search_name_key(media_asset_name),
                asset_frame_type="light",
                media_asset_role="capture",
                is_asset_calibrated=False,
            )
            database_write_transaction.database_write_session.add(derived_result_asset)
            database_write_transaction.database_write_session.flush()
            database_write_transaction.database_write_session.add(
                AssetSourceRecord(
                    result_asset_id=derived_result_asset.media_asset_id,
                    asset_source_position=0,
                    source_asset_id=media_asset_id,
                    asset_source_summary={},
                    is_source_deleted=False,
                    source_file_id=managed_file_id,
                )
            )

    deletion_impact_plan = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    assert (
        not deletion_impact_plan.is_deletion_allowed
        and "reference_limit_exceeded" in deletion_impact_plan.deletion_blocker_reasons
    )
    export_destination_path = tmp_path / "reference-export"
    export_destination_path.mkdir()
    initial_export_destination = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(export_destination_path))
    )
    accepted_media_operation = schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=initial_export_destination.export_destination_path,
            idempotency_key="export-despite-reference-limit",
        ),
    )

    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

    operation_receipt_record = read_export_receipt(media_runtime_service, accepted_media_operation.media_operation_identifier)
    assert operation_receipt_record.operation_status_kind == "completed" and operation_receipt_record.copied_file_count == 1
