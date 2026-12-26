"""Integration coverage for managed asset export and verification."""

from pathlib import Path
from shutil import copy2, copytree
from threading import Event
from unittest.mock import patch as mocked_operation_patch

import pytest
from sqlalchemy import select
from tests.support.media import (
    create_asset_file,
    create_derived_result_reference,
    create_two_frame_sequence,
    mark_media_operation_unconfirmed,
    measure_image_bytes,
    read_fixture_pixels,
)

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.connection.transactions import DATABASE_WRITER_LOCK_KEY
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.database.models.media_operations import MediaOperationItemRecord
from astrophoto.schemas.assets import AssetDeletionInput
from astrophoto.schemas.media import (
    AssetExportRequestInput,
    ExportDestinationInput,
    ExportVerificationRequestInput,
    HostPathsSource,
    MediaImportInput,
    SequenceAppendTarget,
)
from astrophoto.services.media import operations as media_operation_service
from astrophoto.services.media.deletion import delete_managed_asset, read_asset_deletion_impact
from astrophoto.services.media.exports import export
from astrophoto.services.media.exports.export import create_export_destination, schedule_asset_export
from astrophoto.services.media.exports.verification import verify_export_operation
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_export_receipt, read_import_receipt
from astrophoto.services.media.recovery.startup import recover_startup_operations
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import identity as media_file_identity_codec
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
    accepted_append_operation = commit_import_plan(media_runtime_service, import_operation_plan.import_preview_identifier, "append-third")
    media_operation_runner.media_jobs_by_id[accepted_append_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    added_import_receipt = read_import_receipt(media_runtime_service, accepted_append_operation.media_operation_identifier)
    assert added_import_receipt.asset_file_count == 3 and added_import_receipt.asset_row_version == expected_asset_version + 1

    export_destination_path = tmp_path / "exported"
    export_destination_path.mkdir()
    export_directory_request = ExportDestinationInput(directory=str(export_destination_path))
    initial_export_destination = create_export_destination(media_runtime_service, export_directory_request)
    export_authorization_token = initial_export_destination.export_authorization_token
    assert initial_export_destination.model_dump(by_alias=True)["destination"] == export_authorization_token
    assert str(export_destination_path) not in export_authorization_token
    asset_export_request = AssetExportRequestInput(
        expected_version=added_import_receipt.asset_row_version,
        destination=export_authorization_token,
        idempotency_key="export-three",
    )
    assert asset_export_request.model_dump(by_alias=True)["destination"] == export_authorization_token
    accepted_export_operation = schedule_asset_export(media_runtime_service, media_asset_id, asset_export_request)
    assert export_authorization_token not in media_runtime_service._export_targets_by_token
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
    replayed_export_operation = schedule_asset_export(media_runtime_service, media_asset_id, asset_export_request)
    assert replayed_export_operation.media_operation_identifier == accepted_export_operation.media_operation_identifier
    assert replayed_export_operation.media_operation_identifier not in media_operation_runner.media_jobs_by_id
    with pytest.raises(AstroPhotoError) as conflicting_export_error:
        schedule_asset_export(
            media_runtime_service,
            media_asset_id,
            asset_export_request.model_copy(update={"expected_asset_version": expected_asset_version}),
        )
    assert conflicting_export_error.value.public_error_details == {"reason": "idempotency_key_conflict"}
    assert (
        operation_receipt_record.copied_file_count
        == operation_receipt_record.exported_file_count
        == operation_receipt_record.processed_item_count
        == operation_receipt_record.total_item_count
        == 3
    )
    assert operation_receipt_record.output_file_name == f"Source ({accepted_export_operation.media_operation_identifier})"
    export_output_directory = export_destination_path / operation_receipt_record.output_file_name
    source_sequence_directory = media_runtime_service.managed_media_paths.resolve_asset_directory("sequence", "Source")
    expected_output_bytes_by_name = {
        image_part_path.relative_to(source_sequence_directory).as_posix(): image_part_path.read_bytes()
        for image_part_path in source_sequence_directory.glob("*.zarr/*")
    }
    assert {image_store_path.name for image_store_path in export_output_directory.iterdir()} == {"source.zarr", "second.zarr", "third.zarr"}
    assert {
        exported_file_path.relative_to(export_output_directory).as_posix(): exported_file_path.read_bytes()
        for exported_file_path in export_output_directory.glob("*.zarr/*")
    } == expected_output_bytes_by_name

    mark_media_operation_unconfirmed(media_runtime_service, accepted_export_operation.media_operation_identifier)
    renewed_export_destination = create_export_destination(media_runtime_service, export_directory_request)
    export_verification_request = ExportVerificationRequestInput(destination=renewed_export_destination.export_authorization_token)
    assert export_verification_request.model_dump(by_alias=True) == {"destination": renewed_export_destination.export_authorization_token}
    export_verification_operation = verify_export_operation(
        media_runtime_service,
        accepted_export_operation.media_operation_identifier,
        export_verification_request,
    )
    assert export_verification_operation.operation_status_kind == "queued"
    verification_operation_id = export_verification_operation.media_operation_identifier
    scheduled_verification_job = media_operation_runner.media_jobs_by_id[verification_operation_id]
    replay_destination_record = create_export_destination(media_runtime_service, export_directory_request)
    replay_verification_request = ExportVerificationRequestInput(destination=replay_destination_record.export_authorization_token)
    replayed_verification_operation = verify_export_operation(media_runtime_service, verification_operation_id, replay_verification_request)
    assert replayed_verification_operation == export_verification_operation
    assert media_operation_runner.media_jobs_by_id.pop(verification_operation_id) is scheduled_verification_job
    scheduled_verification_job(MediaOperationControlState(Event(), Event()))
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
    completed_verification_operation = verify_export_operation(
        media_runtime_service, verification_operation_id, replay_verification_request
    )
    assert completed_verification_operation.operation_status_kind == "completed"
    assert verification_operation_id not in media_operation_runner.media_jobs_by_id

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
    asset_deletion_receipt = delete_managed_asset(media_runtime_service, media_asset_id, confirmed_delete_request)
    assert (
        asset_deletion_receipt.is_asset_deleted
        and asset_deletion_receipt.managed_file_count == 3
        and not asset_deletion_receipt.is_cleanup_pending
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
        exported_file_path.relative_to(export_output_directory).as_posix(): exported_file_path.read_bytes()
        for exported_file_path in export_output_directory.glob("*.zarr/*")
    } == expected_output_bytes_by_name


def test_export_rejects_managed_destination_before_issuing_token(database_free_media_factory):
    media_runtime_service, _ = database_free_media_factory()
    managed_storage_root = media_runtime_service.managed_media_paths.library_storage_root
    with pytest.raises(AstroPhotoError) as export_destination_error:
        create_export_destination(media_runtime_service, ExportDestinationInput(directory=str(managed_storage_root)))
    assert export_destination_error.value.application_error_code == ApplicationErrorCode.INVALID_REQUEST
    assert export_destination_error.value.public_error_details == {"reason": "export_into_managed_storage"}
    assert not media_runtime_service._export_targets_by_token


@pytest.mark.parametrize("is_already_queued", [False, True])
def test_export_rejects_directory_replaced_after_authorization(
    media_runtime_factory, isolated_transaction_manager, tmp_path, is_already_queued
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _, expected_asset_version = create_asset_file(isolated_transaction_manager, media_runtime_service.managed_media_paths)
    export_destination_path = tmp_path / "chosen"
    export_destination_path.mkdir()
    authorized_export_directory = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(export_destination_path))
    )
    asset_export_request = AssetExportRequestInput(
        expected_version=expected_asset_version,
        destination=authorized_export_directory.export_authorization_token,
        idempotency_key="changed-directory",
    )
    if is_already_queued:
        export_operation_id = schedule_asset_export(media_runtime_service, media_asset_id, asset_export_request).media_operation_identifier
    original_directory_path = export_destination_path.rename(tmp_path / "original")
    export_destination_path.mkdir()
    if is_already_queued:
        media_operation_runner.media_jobs_by_id.pop(export_operation_id)(MediaOperationControlState(Event(), Event()))
        failed_export_receipt = read_export_receipt(media_runtime_service, export_operation_id)
        assert failed_export_receipt.operation_status_kind == "failed"
        assert failed_export_receipt.operation_error_record.failure_reason_code == "export_destination_changed"
    else:
        with pytest.raises(AstroPhotoError) as changed_directory_error:
            schedule_asset_export(media_runtime_service, media_asset_id, asset_export_request)
        assert changed_directory_error.value.public_error_details == {"reason": "export_destination_changed"}
    assert not media_operation_runner.media_jobs_by_id
    assert not list(original_directory_path.iterdir())
    assert not list(export_destination_path.iterdir())


def test_export_copies_and_verifies_all_managed_files_to_runtime_destination(media_runtime_factory, isolated_transaction_manager, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    destination_root_directory = tmp_path / "exported"
    destination_root_directory.mkdir()
    export_destination_record = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(destination_root_directory))
    )
    accepted_media_operation = schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=export_destination_record.export_authorization_token,
            idempotency_key="export-asset",
        ),
    )

    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    operation_receipt_record = read_export_receipt(media_runtime_service, accepted_media_operation.media_operation_identifier)

    assert operation_receipt_record.operation_status_kind == "completed"
    assert operation_receipt_record.copied_file_count == operation_receipt_record.exported_file_count == 1
    exported_image_path = destination_root_directory / f"Source ({accepted_media_operation.media_operation_identifier})" / "source.zarr"
    assert operation_receipt_record.verified_byte_count == measure_image_bytes(exported_image_path)
    assert (read_fixture_pixels(exported_image_path) == 0).all()


def test_export_rolls_back_item_and_progress_together(media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _, _, expected_asset_version, _ = create_two_frame_sequence(isolated_transaction_manager, media_runtime_service)
    export_output_directory = tmp_path / "out"
    export_output_directory.mkdir()
    initial_export_destination = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(export_output_directory))
    )
    export_operation_id = schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=initial_export_destination.export_authorization_token,
            idempotency_key="progress",
        ),
    ).media_operation_identifier
    update_operation_record = export.update_media_operation

    def raise_after_second_progress_flush(database_access_session, media_operation_id, operation_column_changes):
        """Raise after flushing the second item's progress but before commit.

        Args:
            database_access_session: Transaction session owned by the worker write.
            media_operation_id: Export operation being updated.
            operation_column_changes: Persisted progress and status fields.

        Returns:
            Result returned by the wrapped update for writes that should succeed.
        """
        updated_operation_record = update_operation_record(database_access_session, media_operation_id, operation_column_changes)
        if operation_column_changes.get("processed") == 2:
            database_access_session.flush()
            raise OSError("progress write failed")
        return updated_operation_record

    monkeypatch.setattr(export, "update_media_operation", raise_after_second_progress_flush)
    media_operation_runner.media_jobs_by_id[export_operation_id](MediaOperationControlState(Event(), Event()))
    operation_receipt_record = read_export_receipt(media_runtime_service, export_operation_id)
    assert operation_receipt_record.operation_status_kind == "partial"
    assert operation_receipt_record.copied_file_count == operation_receipt_record.processed_item_count == 1
    assert operation_receipt_record.verified_byte_count == measure_image_bytes(
        media_runtime_service.managed_media_paths.resolve_asset_directory("sequence", "Source") / "source.zarr"
    )
    with isolated_transaction_manager.open_read_session() as database_access_session:
        first_export_item = database_access_session.get(MediaOperationItemRecord, (export_operation_id, 0))
        assert first_export_item.media_operation_item_stage == "committed"
        second_export_item = database_access_session.get(MediaOperationItemRecord, (export_operation_id, 1))
        assert second_export_item.media_operation_item_stage == "copying" and not second_export_item.operation_item_receipt
    assert list(export_output_directory.iterdir()) == []


def test_published_export_can_be_verified_after_first_completion_write_fails(
    media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _, expected_asset_version = create_asset_file(isolated_transaction_manager, media_runtime_service.managed_media_paths)
    export_destination_path = tmp_path / "published"
    export_destination_path.mkdir()
    export_directory_request = ExportDestinationInput(directory=str(export_destination_path))
    initial_export_destination = create_export_destination(media_runtime_service, export_directory_request)
    accepted_media_operation = schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=initial_export_destination.export_authorization_token,
            idempotency_key="export-write-failure",
        ),
    )
    media_operation_id = accepted_media_operation.media_operation_identifier
    export_output_directory = export_destination_path / f"Source ({media_operation_id})"
    published_output_file = export_output_directory / "source.zarr"
    update_operation_record = media_operation_service.update_media_operation
    has_completion_failure = False

    def raise_on_first_completion_write(database_access_session, current_operation_id, operation_column_changes):
        """Fail after final publication while the completion write is in flight.

        Args:
            database_access_session: Transaction session owned by the worker write.
            current_operation_id: Export operation being completed.
            operation_column_changes: Persisted progress and status fields.

        Returns:
            Result returned by the wrapped update for writes that should succeed.
        """
        nonlocal has_completion_failure
        updated_operation_record = update_operation_record(database_access_session, current_operation_id, operation_column_changes)
        if (
            current_operation_id == media_operation_id
            and operation_column_changes.get("status") == "completed"
            and not has_completion_failure
        ):
            assert (read_fixture_pixels(published_output_file) == 0).all()
            has_completion_failure = True
            raise OSError("completion write failed after publication")
        return updated_operation_record

    monkeypatch.setattr(media_operation_service, "update_media_operation", raise_on_first_completion_write)
    media_operation_runner.media_jobs_by_id.pop(media_operation_id)(MediaOperationControlState(Event(), Event()))
    operation_receipt_record = read_export_receipt(media_runtime_service, media_operation_id)
    assert has_completion_failure and operation_receipt_record.media_operation_identifier == media_operation_id
    assert operation_receipt_record.operation_status_kind == "unconfirmed" and operation_receipt_record.can_verify_export
    assert operation_receipt_record.output_file_name == export_output_directory.name
    assert (read_fixture_pixels(published_output_file) == 0).all()

    media_runtime_service, media_operation_runner = media_runtime_factory(media_runtime_service.media_runtime_settings)
    recover_startup_operations(media_runtime_service)
    verification_cancel_event = Event()

    def cancel_during_verification(*directory_verification_arguments) -> int | None:
        """Signal cancellation after reading the published files.

        Args:
            directory_verification_arguments: Arguments forwarded to the real directory verifier.

        Returns:
            Verified size in bytes or None on a manifest mismatch.
        """
        verified_byte_count = verify_published_directory(*directory_verification_arguments)
        verification_cancel_event.set()
        return verified_byte_count

    verify_published_directory = media_file_reading.verify_export_directory
    for is_cancelled_before_read in (True, False):
        if is_cancelled_before_read:
            verification_cancel_event.set()
        else:
            verification_cancel_event.clear()
        retry_destination_record = create_export_destination(media_runtime_service, export_directory_request)
        verify_export_operation(
            media_runtime_service,
            media_operation_id,
            ExportVerificationRequestInput(destination=retry_destination_record.export_authorization_token),
        )
        with mocked_operation_patch.object(
            media_file_reading, "verify_export_directory", side_effect=cancel_during_verification
        ) as directory_verification_calls:
            media_operation_runner.media_jobs_by_id.pop(media_operation_id)(MediaOperationControlState(verification_cancel_event, Event()))
        assert directory_verification_calls.call_count == (0 if is_cancelled_before_read else 1)
        cancelled_verification_receipt = read_export_receipt(media_runtime_service, media_operation_id)
        assert cancelled_verification_receipt.operation_status_kind == "unconfirmed"
        assert cancelled_verification_receipt.operation_error_record.failure_reason_code == "verification_cancelled"

    renewed_export_destination = create_export_destination(media_runtime_service, export_directory_request)
    export_verification_operation = verify_export_operation(
        media_runtime_service,
        media_operation_id,
        ExportVerificationRequestInput(destination=renewed_export_destination.export_authorization_token),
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
    assert verified_export_receipt.verified_byte_count == measure_image_bytes(published_output_file)
    assert list(export_destination_path.iterdir()) == [export_output_directory]
    assert (read_fixture_pixels(published_output_file) == 0).all()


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
            destination=initial_export_destination.export_authorization_token,
            idempotency_key="export-reconcile",
        ),
    )
    export_output_directory = destination_root_directory / f"Source ({accepted_media_operation.media_operation_identifier})"
    export_output_directory.mkdir()
    source_image_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source") / "source.zarr"
    copytree(source_image_path, export_output_directory / "source.zarr")
    media_operation_runner.media_jobs_by_id.pop(accepted_media_operation.media_operation_identifier)
    media_runtime_service, media_operation_runner = media_runtime_factory(media_runtime_service.media_runtime_settings)
    recover_startup_operations(media_runtime_service)
    renewed_export_destination = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(destination_root_directory))
    )

    export_verification_operation = verify_export_operation(
        media_runtime_service,
        accepted_media_operation.media_operation_identifier,
        ExportVerificationRequestInput(destination=renewed_export_destination.export_authorization_token),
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
    assert (read_fixture_pixels(export_output_directory / "source.zarr") == 0).all()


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
            destination=initial_export_destination.export_authorization_token,
            idempotency_key="export-unknown",
        ),
    )
    export_output_directory = destination_root_directory / f"Source ({accepted_media_operation.media_operation_identifier})"
    media_operation_runner.media_jobs_by_id.pop(accepted_media_operation.media_operation_identifier)(
        MediaOperationControlState(Event(), Event())
    )
    published_output_file = export_output_directory / "source.zarr" / "c.0.0.0"
    moved_original_file_path = published_output_file.rename(tmp_path / "original_chunk")
    copy2(moved_original_file_path, published_output_file)
    replacement_file_identity = media_file_reading.read_source_fingerprint(published_output_file)
    assert replacement_file_identity.storage_file_number != moved_original_file_path.stat().st_ino
    assert replacement_file_identity.media_modified_ns == moved_original_file_path.stat().st_mtime_ns
    mark_media_operation_unconfirmed(media_runtime_service, accepted_media_operation.media_operation_identifier)
    media_runtime_service, media_operation_runner = media_runtime_factory(media_runtime_service.media_runtime_settings)
    recover_startup_operations(media_runtime_service)
    renewed_export_destination = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(destination_root_directory))
    )

    export_verification_operation = verify_export_operation(
        media_runtime_service,
        accepted_media_operation.media_operation_identifier,
        ExportVerificationRequestInput(destination=renewed_export_destination.export_authorization_token),
    )
    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

    operation_receipt_record = read_export_receipt(media_runtime_service, accepted_media_operation.media_operation_identifier)
    assert export_verification_operation.media_operation_kind == operation_receipt_record.media_operation_kind == "export"
    assert operation_receipt_record.operation_status_kind == "unconfirmed"
    assert operation_receipt_record.operation_error_record.failure_reason_code == "export_manifest_mismatch"
    assert media_file_reading.read_source_fingerprint(published_output_file) == replacement_file_identity


@pytest.mark.parametrize("export_cleanup_scenario", ["cancelled", "busy_file", "replaced_directory"])
def test_interrupted_export_preserves_cleanup_ownership(
    media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch, export_cleanup_scenario
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _, expected_asset_version = create_asset_file(isolated_transaction_manager, media_runtime_service.managed_media_paths)
    export_destination_path = tmp_path / "out"
    export_destination_path.mkdir()
    initial_export_destination = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(export_destination_path))
    )
    export_operation_id = schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=initial_export_destination.export_authorization_token,
            idempotency_key="cancel-export",
        ),
    ).media_operation_identifier
    published_export_path = export_destination_path / f"Source ({export_operation_id})"
    operation_cancel_event = Event()
    original_copy_managed_file = media_file_reading.copy_managed_file

    def copy_then_interrupt_export(*file_copy_arguments, **file_copy_options):
        """Interrupt after the real copy succeeds and before the worker publishes.

        Args:
            file_copy_arguments: Positional arguments forwarded to the file copy.
            file_copy_options: Optional encoder forwarded for packed assets.

        Returns:
            Copy result returned by the wrapped implementation.
        """
        file_copy_result = original_copy_managed_file(*file_copy_arguments, **file_copy_options)
        assert not published_export_path.exists()
        if export_cleanup_scenario == "replaced_directory":
            # Keep the exact same file in a different directory at the original path.
            (staged_export_directory,) = export_destination_path.iterdir()
            moved_stage_path = staged_export_directory.rename(tmp_path / "original-stage")
            staged_export_directory.mkdir()
            (moved_stage_path / "source.zarr").rename(staged_export_directory / "source.zarr")
        else:
            operation_cancel_event.set()
        return file_copy_result

    original_path_unlink = Path.unlink

    def raise_on_export_file_unlink(unlink_target_path, *operation_call_arguments, **operation_call_keywords):
        """Raise for export cleanup paths while allowing other unlinks.

        Args:
            unlink_target_path: File path requested for unlinking.
            operation_call_arguments: Additional positional unlink arguments.
            operation_call_keywords: Additional keyword unlink arguments.

        Returns:
            Result returned by the wrapped unlink for unrelated paths.
        """
        if unlink_target_path.is_relative_to(export_destination_path):
            raise PermissionError("busy")
        return original_path_unlink(unlink_target_path, *operation_call_arguments, **operation_call_keywords)

    with monkeypatch.context() as scoped_operation_patch:
        scoped_operation_patch.setattr(media_file_reading, "copy_managed_file", copy_then_interrupt_export)
        if export_cleanup_scenario == "busy_file":
            scoped_operation_patch.setattr(Path, "unlink", raise_on_export_file_unlink)
        media_operation_runner.media_jobs_by_id.pop(export_operation_id)(MediaOperationControlState(operation_cancel_event, Event()))
    interrupted_export_receipt = read_export_receipt(media_runtime_service, export_operation_id)
    assert interrupted_export_receipt.operation_status_kind == (
        "partial" if export_cleanup_scenario == "replaced_directory" else "cancelled"
    )
    assert not published_export_path.exists()
    if export_cleanup_scenario == "cancelled":
        assert not interrupted_export_receipt.is_cleanup_pending
        assert list(export_destination_path.iterdir()) == []
        return
    assert interrupted_export_receipt.is_cleanup_pending
    assert read_asset_deletion_impact(media_runtime_service, media_asset_id).is_deletion_allowed
    media_runtime_service, _ = media_runtime_factory(media_runtime_service.media_runtime_settings)
    recover_startup_operations(media_runtime_service)
    assert read_export_receipt(media_runtime_service, export_operation_id).is_cleanup_pending
    assert read_asset_deletion_impact(media_runtime_service, media_asset_id).is_deletion_allowed
    (preserved_file_path,) = export_destination_path.rglob("source.zarr")
    assert (read_fixture_pixels(preserved_file_path) == 0).all()


def test_export_admission_checks_identity_outside_write_transaction(
    media_runtime_factory, isolated_transaction_manager, application_database_endpoint, tmp_path, monkeypatch
):
    from astrophoto.database.connection.engine import create_database_engine

    media_runtime_service, _ = media_runtime_factory()
    media_asset_id, _, _, expected_asset_version, _ = create_two_frame_sequence(isolated_transaction_manager, media_runtime_service)
    export_destination_record = create_export_destination(media_runtime_service, ExportDestinationInput(directory=str(tmp_path)))
    writer_lock_states = []
    original_read_media_file_identity = media_file_identity_codec.read_media_file_identity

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
                is_writer_lock_held = not concurrent_database_connection.exec_driver_sql(
                    f"SELECT pg_try_advisory_xact_lock({DATABASE_WRITER_LOCK_KEY})"
                ).scalar_one()
        finally:
            database_test_engine.dispose()
        observed_file_identity = original_read_media_file_identity(managed_file_path, **operation_call_keywords)
        writer_lock_states.append(is_writer_lock_held)
        return observed_file_identity

    monkeypatch.setattr(media_file_identity_codec, "read_media_file_identity", read_tracked_file_identity)
    schedule_asset_export(
        media_runtime_service,
        media_asset_id,
        AssetExportRequestInput(
            expected_version=expected_asset_version,
            destination=export_destination_record.export_authorization_token,
            idempotency_key="check-identity",
        ),
    )
    assert writer_lock_states == [False, False]


def test_export_ignores_deletion_reference_limit(media_runtime_factory, isolated_transaction_manager, tmp_path):
    """Allow export when only the deletion preview limits visible derived references."""
    media_runtime_service, media_operation_runner = media_runtime_factory(RuntimeMediaSettings(max_plan_items=1))
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    for result_asset_name in ("First Derived Result", "Second Derived Result"):
        create_derived_result_reference(isolated_transaction_manager, media_asset_id, managed_file_id, result_asset_name)

    deletion_impact_plan = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    assert not deletion_impact_plan.is_deletion_allowed and "reference_limit_exceeded" in deletion_impact_plan.deletion_blocker_reasons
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
            destination=initial_export_destination.export_authorization_token,
            idempotency_key="export-despite-reference-limit",
        ),
    )

    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

    operation_receipt_record = read_export_receipt(media_runtime_service, accepted_media_operation.media_operation_identifier)
    assert operation_receipt_record.operation_status_kind == "completed" and operation_receipt_record.copied_file_count == 1
