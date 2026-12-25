"""Integration coverage for managed asset and sequence-frame deletion."""

from shutil import copy2
from threading import Event

import pytest
from sqlalchemy import select
from tests.support.media import create_asset_file, create_two_frame_sequence

from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.schemas.assets import AssetDeletionInput
from astrophoto.services.media.deletion import delete_managed_asset, read_asset_deletion_impact
from astrophoto.services.media.frame_deletion import delete_managed_frame, read_frame_deletion_impact
from astrophoto.services.media.receipts import read_operation_detail
from astrophoto.services.media.runner import MediaOperationControlState, MediaQueueFullError
from astrophoto.storage.media import reading as media_file_reading


def test_asset_delete_stages_managed_files_then_removes_database_asset(media_runtime_factory, isolated_transaction_manager):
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
    accepted_media_operation = delete_managed_asset(
        media_runtime_service,
        media_asset_id,
        delete_request_data,
    )

    assert not accepted_media_operation.is_asset_deleted
    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

    operation_receipt_record = delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)
    assert operation_receipt_record.is_asset_deleted, read_operation_detail(
        media_runtime_service, accepted_media_operation.media_operation_identifier
    ).operation_error_record
    assert operation_receipt_record.managed_file_count == 1
    with isolated_transaction_manager.open_read_session() as database_access_session:
        assert database_access_session.get(MediaAssetRecord, media_asset_id) is None
    assert media_file_reading.inspect_asset_entries(media_runtime_service.managed_media_paths, "image", "Source") is None


def test_asset_delete_preserves_original_file_returned_after_acceptance(media_runtime_factory, isolated_transaction_manager, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    operation_target_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source") / "source.fit"
    moved_original_file_path = operation_target_path.rename(tmp_path / "moved.fit")
    deletion_impact_plan = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    assert deletion_impact_plan.is_deletion_allowed and deletion_impact_plan.missing_file_ids == [managed_file_id]
    delete_request_data = AssetDeletionInput(
        expected_version=expected_asset_version,
        confirmation=deletion_impact_plan.deletion_confirmation_token,
        idempotency_key="delete-missing",
    )
    accepted_media_operation = delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)

    moved_original_file_path.rename(operation_target_path)
    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

    media_operation_detail = read_operation_detail(
        media_runtime_service, accepted_media_operation.media_operation_identifier
    )
    assert media_operation_detail.operation_status_kind == "failed"
    assert media_operation_detail.operation_error_record.failure_reason_code == "delete_plan_changed"
    assert not delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data).is_asset_deleted
    assert operation_target_path.read_bytes() == b"FITS-CONTENT"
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
    operation_target_path = second_frame_path.with_name("source.fit")
    moved_original_file_path = operation_target_path.rename(tmp_path / "original.fit")
    copy2(moved_original_file_path, operation_target_path)
    replacement_file_identity = media_file_reading.read_source_fingerprint(operation_target_path)
    assert replacement_file_identity.storage_file_number != moved_original_file_path.stat().st_ino
    assert replacement_file_identity.media_modified_ns == moved_original_file_path.stat().st_mtime_ns

    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

    media_operation_detail = read_operation_detail(
        media_runtime_service, accepted_media_operation.media_operation_identifier
    )
    assert media_operation_detail.operation_status_kind == "failed"
    assert media_operation_detail.operation_error_record.failure_reason_code == (
        "frame_delete_snapshot_changed" if is_frame_delete else "asset_delete_blocked"
    )
    assert media_file_reading.read_source_fingerprint(operation_target_path) == replacement_file_identity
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
    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

    with isolated_transaction_manager.open_read_session() as database_access_session:
        remaining_operation_items = list(
            database_access_session.scalars(
                select(ManagedFileRecord)
                .where(ManagedFileRecord.media_asset_id == media_asset_id)
                .order_by(ManagedFileRecord.managed_file_position)
            )
        )
        remaining_position_rows = [
            (managed_file_record.managed_file_id, managed_file_record.managed_file_position)
            for managed_file_record in remaining_operation_items
        ]
        media_asset_record = database_access_session.get(MediaAssetRecord, media_asset_id)
        asset_row_version = media_asset_record.asset_row_version
    assert remaining_position_rows == [(second_file_id, 1)]
    assert asset_row_version == expected_asset_version + 1
    assert second_frame_path.is_file()
    media_operation_detail = read_operation_detail(
        media_runtime_service, accepted_media_operation.media_operation_identifier
    )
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
        """Simulate a full operation queue after the deletion is committed to storage."""
        raise MediaQueueFullError()

    monkeypatch.setattr(media_operation_runner, "submit_media_operation", stop_operation_submission)
    initial_delete_receipt = delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)
    assert (
        read_operation_detail(media_runtime_service, initial_delete_receipt.media_operation_identifier).operation_status_kind
        == "blocked"
    )
    monkeypatch.setattr(media_operation_runner, "submit_media_operation", submit_operation_job)
    replayed_delete_receipt = delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)
    assert replayed_delete_receipt.media_operation_identifier == initial_delete_receipt.media_operation_identifier
    media_operation_runner.media_jobs_by_id[replayed_delete_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    assert delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data).is_asset_deleted
