"""Integration coverage for managed asset and sequence-frame deletion."""

from shutil import copytree
from unittest.mock import patch as mocked_operation_patch

import pytest
from sqlalchemy import select
from tests.support.media import create_asset_file, create_two_frame_sequence, read_fixture_pixels

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, WriteUnconfirmedError
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.database.models.media_operations import MediaOperationItemRecord
from astrophoto.schemas.assets import AssetDeletionInput
from astrophoto.services.media import deletion
from astrophoto.services.media.deletion import delete_managed_asset, read_asset_deletion_impact
from astrophoto.services.media.frame_deletion import delete_managed_frame, read_frame_deletion_impact
from astrophoto.services.media.receipts import read_operation_detail
from astrophoto.services.media.recovery.startup import recover_startup_operations
from astrophoto.services.media.runner import MediaQueueFullError
from astrophoto.storage.media import directories
from astrophoto.storage.media import reading as media_file_reading


def test_deletion_distinguishes_unreadable_storage_from_absent_directory(media_runtime_factory, isolated_transaction_manager, tmp_path):
    """Only a successful directory inspection can identify missing registered files."""
    media_runtime_service, _ = media_runtime_factory()
    media_asset_id, managed_file_id, _ = create_asset_file(isolated_transaction_manager, media_runtime_service.managed_media_paths)
    asset_directory_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source")
    asset_directory_path.rename(tmp_path / "detached")

    with mocked_operation_patch.object(media_file_reading, "inspect_asset_entries", side_effect=PermissionError):
        unavailable_storage_impact = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    assert unavailable_storage_impact.deletion_blocker_reasons == ["storage_unavailable"]
    assert not unavailable_storage_impact.is_deletion_allowed and not unavailable_storage_impact.missing_file_ids
    assert "confirmation" not in unavailable_storage_impact.model_dump(by_alias=True)

    absent_directory_impact = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    assert absent_directory_impact.is_deletion_allowed and absent_directory_impact.missing_file_ids == [managed_file_id]
    assert "confirmation" in absent_directory_impact.model_dump(by_alias=True)


def test_deletion_preserves_blocker_order_for_changed_and_unregistered_files(media_runtime_factory, isolated_transaction_manager):
    """An invalid fingerprint still reserves its registered filename and blocks deletion."""
    media_runtime_service, _ = media_runtime_factory()
    media_asset_id, managed_file_id, _ = create_asset_file(isolated_transaction_manager, media_runtime_service.managed_media_paths)
    asset_directory_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source")
    (asset_directory_path / "source.zarr" / "c.0.0.0").write_bytes(b"changed")
    (asset_directory_path / "foreign.fit").write_bytes(b"unregistered")
    changed_file_impact = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    assert changed_file_impact.deletion_blocker_reasons == ["managed_file_changed", "unregistered_file"]
    assert not changed_file_impact.is_deletion_allowed and not changed_file_impact.missing_file_ids

    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        managed_file_record = database_write_transaction.database_write_session.get(ManagedFileRecord, managed_file_id)
        managed_file_record.managed_file_registered_fingerprint = {}
    (asset_directory_path / "foreign.fit").unlink()
    invalid_identity_impact = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    assert invalid_identity_impact.deletion_blocker_reasons == ["registered_file_identity_invalid"]
    assert not invalid_identity_impact.is_deletion_allowed and not invalid_identity_impact.missing_file_ids


def test_asset_delete_stages_managed_files_then_removes_database_asset(
    media_runtime_factory, isolated_transaction_manager, service_select_recorder
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    deletion_impact_plan = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    delete_request_data = AssetDeletionInput(
        expected_version=expected_asset_version,
        confirmation=deletion_impact_plan.deletion_confirmation_token,
        idempotency_key="delete-asset",
    )
    accepted_delete_receipt = delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)
    assert not accepted_delete_receipt.is_asset_deleted
    delete_operation_id = accepted_delete_receipt.media_operation_identifier
    with service_select_recorder(isolated_transaction_manager._database_write_engine, "from managed_files ") as file_manifest_queries:
        media_operation_runner.run_queued_operation(delete_operation_id, should_dequeue_job=True)

    completed_delete_receipt = delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)
    assert completed_delete_receipt.is_asset_deleted, read_operation_detail(
        media_runtime_service, delete_operation_id
    ).operation_error_record
    assert completed_delete_receipt.managed_file_count == 1
    assert completed_delete_receipt.released_storage_bytes == deletion_impact_plan.estimated_release_bytes > 0
    with isolated_transaction_manager.open_read_session() as database_access_session:
        assert database_access_session.get(MediaAssetRecord, media_asset_id) is None
    assert media_file_reading.inspect_asset_entries(media_runtime_service.managed_media_paths, "image", "Source") is None
    assert len(file_manifest_queries) == 1
    assert "managed_file_media_properties" not in file_manifest_queries[0]
    assert "managed_file_conversion" not in file_manifest_queries[0]


@pytest.mark.parametrize("injected_failure_stage", ["registration_changed", "write_failed", "unconfirmed", "rollback_failed"])
def test_asset_delete_respects_staged_directory_ownership(
    media_runtime_factory, isolated_transaction_manager, monkeypatch, injected_failure_stage
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    managed_file_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source") / "source.zarr"
    original_file_identity = media_file_reading.read_authorized_source_identity(managed_file_path, is_single_link_required=True)
    deletion_impact_plan = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    delete_operation_id = delete_managed_asset(
        media_runtime_service,
        media_asset_id,
        AssetDeletionInput(
            expected_version=expected_asset_version,
            confirmation=deletion_impact_plan.deletion_confirmation_token,
            idempotency_key="staged-asset",
        ),
    ).media_operation_identifier
    stage_asset_removal = deletion.media_deletion_storage.stage_asset_removal

    def change_registration_after_staging(*asset_removal_arguments, **asset_removal_options):
        """Change only the registered file identity before the worker takes the write lock.

        Args:
            *asset_removal_arguments: Asset directory and manifest passed to the real move.
            **asset_removal_options: Operation-owned stage key and optional directory identity.
        """
        staged_asset_removal = stage_asset_removal(*asset_removal_arguments, **asset_removal_options)
        with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
            managed_file_record = database_write_transaction.database_write_session.get(ManagedFileRecord, managed_file_id)
            managed_file_record.managed_file_registered_fingerprint = {
                **original_file_identity.encode_file_identity(),
                "inode": original_file_identity.storage_file_number + 1,
            }
        return staged_asset_removal

    if injected_failure_stage == "rollback_failed":
        move_asset_directory = directories.rename_without_replacement
        unexpected_file_paths = []

        def move_and_corrupt_stage(asset_source_directory, target_stage_directory):
            """Prevent post-move verification and rollback by changing the manifest.

            Args:
                asset_source_directory: Managed asset directory.
                target_stage_directory: Preallocated operation stage.
            """
            move_asset_directory(asset_source_directory, target_stage_directory)
            unexpected_file_paths.append(target_stage_directory / "unexpected.fit")
            unexpected_file_paths[0].write_bytes(b"external")

        with mocked_operation_patch.object(directories, "rename_without_replacement", move_and_corrupt_stage):
            media_operation_runner.run_queued_operation(delete_operation_id)
        assert read_operation_detail(media_runtime_service, delete_operation_id).is_cleanup_pending
        assert unexpected_file_paths[0].read_bytes() == b"external" and not managed_file_path.exists()
        unexpected_file_paths[0].unlink()
    elif injected_failure_stage == "registration_changed":
        monkeypatch.setattr(deletion.media_deletion_storage, "stage_asset_removal", change_registration_after_staging)
        media_operation_runner.run_queued_operation(delete_operation_id, should_dequeue_job=True)
    else:
        injected_write_error = WriteUnconfirmedError() if injected_failure_stage == "unconfirmed" else OSError()
        with mocked_operation_patch.object(deletion, "mark_source_deleted", side_effect=injected_write_error):
            media_operation_runner.run_queued_operation(delete_operation_id, should_dequeue_job=True)

    deletion_operation_detail = read_operation_detail(media_runtime_service, delete_operation_id)
    if injected_failure_stage in ("unconfirmed", "rollback_failed"):
        assert deletion_operation_detail.operation_status_kind == ("unconfirmed" if injected_failure_stage == "unconfirmed" else "failed")
        assert not managed_file_path.exists()
        media_runtime_service, _ = media_runtime_factory(media_runtime_service.media_runtime_settings)
        recover_startup_operations(media_runtime_service)
        assert read_operation_detail(media_runtime_service, delete_operation_id).operation_status_kind == "blocked"
    else:
        assert deletion_operation_detail.operation_status_kind == "failed"
        assert deletion_operation_detail.operation_error_record.failure_reason_code == (
            "managed_file_records_changed" if injected_failure_stage == "registration_changed" else "OSError"
        )
    assert media_file_reading.read_authorized_source_identity(managed_file_path, is_single_link_required=True) == original_file_identity
    with isolated_transaction_manager.open_read_session() as database_read_session:
        assert database_read_session.get(ManagedFileRecord, managed_file_id).media_asset_id == media_asset_id


def test_asset_delete_preserves_original_file_returned_after_acceptance(media_runtime_factory, isolated_transaction_manager, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    operation_target_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source") / "source.zarr"
    moved_original_file_path = operation_target_path.rename(tmp_path / "moved.zarr")
    deletion_impact_plan = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    assert deletion_impact_plan.is_deletion_allowed and deletion_impact_plan.missing_file_ids == [managed_file_id]
    delete_request_data = AssetDeletionInput(
        expected_version=expected_asset_version,
        confirmation=deletion_impact_plan.deletion_confirmation_token,
        idempotency_key="delete-missing",
    )
    accepted_media_operation = delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)

    with isolated_transaction_manager.open_read_session() as database_read_session:
        missing_file_item = database_read_session.get(MediaOperationItemRecord, (accepted_media_operation.media_operation_identifier, 0))
        assert missing_file_item.media_operation_item_stage == "missing"
        assert missing_file_item.media_operation_item_intent["missing"] is True
        assert missing_file_item.managed_file_id == managed_file_id
    moved_original_file_path.rename(operation_target_path)
    media_operation_runner.run_queued_operation(accepted_media_operation.media_operation_identifier)

    media_operation_detail = read_operation_detail(media_runtime_service, accepted_media_operation.media_operation_identifier)
    assert media_operation_detail.operation_status_kind == "failed"
    assert media_operation_detail.operation_error_record.failure_reason_code == "delete_plan_changed"
    assert not delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data).is_asset_deleted
    assert (read_fixture_pixels(operation_target_path) == 0).all()
    with isolated_transaction_manager.open_read_session() as database_access_session:
        assert database_access_session.get(MediaAssetRecord, media_asset_id).asset_row_version == expected_asset_version
        assert database_access_session.get(ManagedFileRecord, managed_file_id).media_asset_id == media_asset_id


@pytest.mark.parametrize("is_frame_delete", [False, True])
def test_delete_preserves_identical_replacement_after_acceptance(
    media_runtime_factory, isolated_transaction_manager, tmp_path, is_frame_delete
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, _, expected_asset_version, second_frame_path = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    deletion_impact_plan = (
        read_frame_deletion_impact(media_runtime_service, media_asset_id, managed_file_id)
        if is_frame_delete
        else read_asset_deletion_impact(media_runtime_service, media_asset_id)
    )
    delete_request_data = AssetDeletionInput(
        expected_version=expected_asset_version,
        confirmation=deletion_impact_plan.deletion_confirmation_token,
        idempotency_key="delete-replaced",
    )
    accepted_media_operation = (
        delete_managed_frame(media_runtime_service, media_asset_id, managed_file_id, delete_request_data)
        if is_frame_delete
        else delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)
    )
    operation_target_path = second_frame_path.with_name("source.zarr")
    moved_original_file_path = operation_target_path.rename(tmp_path / "original.zarr")
    copytree(moved_original_file_path, operation_target_path)
    replacement_file_identity = media_file_reading.read_authorized_source_identity(operation_target_path, is_single_link_required=True)
    assert replacement_file_identity.storage_file_number != moved_original_file_path.stat().st_ino
    assert replacement_file_identity.media_modified_ns == max(
        image_part_path.stat().st_mtime_ns for image_part_path in moved_original_file_path.iterdir()
    )

    media_operation_runner.run_queued_operation(accepted_media_operation.media_operation_identifier)

    media_operation_detail = read_operation_detail(media_runtime_service, accepted_media_operation.media_operation_identifier)
    assert media_operation_detail.operation_status_kind == "failed"
    assert media_operation_detail.operation_error_record.failure_reason_code == (
        "frame_delete_snapshot_changed" if is_frame_delete else "asset_delete_blocked"
    )
    assert (
        media_file_reading.read_authorized_source_identity(operation_target_path, is_single_link_required=True) == replacement_file_identity
    )
    with isolated_transaction_manager.open_read_session() as database_access_session:
        assert database_access_session.get(ManagedFileRecord, managed_file_id).media_asset_id == media_asset_id


def test_sequence_frame_delete_preserves_survivor_position(media_runtime_factory, isolated_transaction_manager):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, first_file_id, second_file_id, expected_asset_version, second_frame_path = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    deletion_impact_plan = read_frame_deletion_impact(media_runtime_service, media_asset_id, first_file_id)
    delete_request_data = AssetDeletionInput(
        expected_version=deletion_impact_plan.asset_row_version,
        confirmation=deletion_impact_plan.deletion_confirmation_token,
        idempotency_key="delete-frame",
    )
    accepted_media_operation = delete_managed_frame(media_runtime_service, media_asset_id, first_file_id, delete_request_data)
    media_operation_runner.run_queued_operation(accepted_media_operation.media_operation_identifier)

    with isolated_transaction_manager.open_read_session() as database_access_session:
        remaining_position_rows = list(
            database_access_session.execute(
                select(ManagedFileRecord.managed_file_id, ManagedFileRecord.managed_file_position)
                .where(ManagedFileRecord.media_asset_id == media_asset_id)
                .order_by(ManagedFileRecord.managed_file_position)
            )
        )
        media_asset_record = database_access_session.get(MediaAssetRecord, media_asset_id)
        asset_row_version = media_asset_record.asset_row_version
    assert remaining_position_rows == [(second_file_id, 1)]
    assert asset_row_version == expected_asset_version + 1
    assert second_frame_path.is_dir()
    media_operation_detail = read_operation_detail(media_runtime_service, accepted_media_operation.media_operation_identifier)
    assert media_operation_detail.operation_status_kind == "completed" and not media_operation_detail.is_cleanup_pending
    operation_receipt_record = delete_managed_frame(media_runtime_service, media_asset_id, first_file_id, delete_request_data)
    assert (
        operation_receipt_record.media_operation_identifier == accepted_media_operation.media_operation_identifier
        and not operation_receipt_record.is_cleanup_pending
    )
    assert operation_receipt_record.asset_file_count == 1 and operation_receipt_record.asset_row_version == asset_row_version
    deletion_impact_plan = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    assert deletion_impact_plan.is_deletion_allowed and deletion_impact_plan.managed_file_count == 1


def test_queue_full_keeps_delete_receipt_replayable(media_runtime_factory, isolated_transaction_manager, monkeypatch):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _, expected_asset_version = create_asset_file(isolated_transaction_manager, media_runtime_service.managed_media_paths)
    deletion_impact_plan = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    delete_request_data = AssetDeletionInput(
        expected_version=expected_asset_version,
        confirmation=deletion_impact_plan.deletion_confirmation_token,
        idempotency_key="queue-full",
    )
    submit_operation_job = media_operation_runner.submit_media_operation

    def stop_operation_submission(*operation_call_arguments):
        """Refuse submission after the intent has been recorded but before staging."""
        raise MediaQueueFullError()

    monkeypatch.setattr(media_operation_runner, "submit_media_operation", stop_operation_submission)
    initial_delete_receipt = delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)
    assert (
        read_operation_detail(media_runtime_service, initial_delete_receipt.media_operation_identifier).operation_status_kind == "blocked"
    )
    monkeypatch.setattr(media_operation_runner, "submit_media_operation", submit_operation_job)
    with pytest.raises(AstroPhotoError) as conflicting_delete_error:
        delete_managed_asset(
            media_runtime_service,
            media_asset_id,
            delete_request_data.model_copy(update={"expected_asset_version": expected_asset_version + 1}),
        )
    assert conflicting_delete_error.value.application_error_code == ApplicationErrorCode.REVISION_CONFLICT
    assert conflicting_delete_error.value.public_error_details == {"reason": "idempotency_key_conflict"}
    assert not media_operation_runner.media_jobs_by_id
    replayed_delete_receipt = delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)
    assert replayed_delete_receipt.media_operation_identifier == initial_delete_receipt.media_operation_identifier
    media_operation_runner.run_queued_operation(replayed_delete_receipt.media_operation_identifier)
    assert delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data).is_asset_deleted
