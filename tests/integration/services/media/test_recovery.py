"""Integration coverage for startup recovery of durable media operations."""

from unittest.mock import patch as mocked_operation_patch

import pytest
from tests.support.media import (
    create_asset_file,
    create_two_frame_sequence,
    mark_media_operation_unconfirmed,
    measure_image_bytes,
    read_fixture_pixels,
)

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.database.models.media_operations import MediaOperationItemRecord
from astrophoto.database.repositories.media_operations import MediaOperationInput, create_media_operation
from astrophoto.schemas.assets import AssetDeletionInput
from astrophoto.services.media import deletion
from astrophoto.services.media.deletion import delete_managed_asset, read_asset_deletion_impact
from astrophoto.services.media.frame_deletion import delete_managed_frame, read_frame_deletion_impact
from astrophoto.services.media.operations import _update_operation_item
from astrophoto.services.media.receipts import read_operation_detail
from astrophoto.services.media.recovery import startup as startup_recovery_service
from astrophoto.services.media.recovery.startup import recover_startup_operations
from astrophoto.storage.media import deletions as media_deletion_storage
from astrophoto.storage.media import identity as media_file_identity_module
from astrophoto.storage.media import reading as media_file_reading


@pytest.mark.parametrize(
    ("is_unconfirmed_operation", "should_inject_conflict"),
    [(False, False), (True, False), (True, True)],
)
def test_startup_recovery_restores_an_uncommitted_asset_delete_stage(
    media_runtime_factory, isolated_transaction_manager, is_unconfirmed_operation, should_inject_conflict
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _managed_file_id, _second_file_id, expected_asset_version, _second_frame_path = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    deletion_impact_plan = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    delete_request_data = AssetDeletionInput(
        expected_version=expected_asset_version,
        confirmation=deletion_impact_plan.deletion_confirmation_token,
        idempotency_key="interrupted-delete",
    )
    accepted_media_operation = delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)
    asset_file_identity_entries = dict(
        media_file_reading.list_asset_entries(media_runtime_service.managed_media_paths, "sequence", "Source")
    )
    with mocked_operation_patch.object(deletion, "mark_source_deleted", side_effect=KeyboardInterrupt), pytest.raises(KeyboardInterrupt):
        media_operation_runner.run_queued_operation(accepted_media_operation.media_operation_identifier)
    with isolated_transaction_manager.open_read_session() as database_read_session:
        operation_item_record = database_read_session.get(
            MediaOperationItemRecord, (accepted_media_operation.media_operation_identifier, 0)
        )
        operation_stage_key = operation_item_record.media_operation_item_intent["stage_key"]
    if is_unconfirmed_operation:
        mark_media_operation_unconfirmed(media_runtime_service, accepted_media_operation.media_operation_identifier)

    if should_inject_conflict:
        asset_directory_path = media_runtime_service.managed_media_paths.resolve_asset_directory("sequence", "Source")
        asset_directory_path.mkdir()
        replacement_file_path = asset_directory_path / "source.zarr"
        replacement_file_path.write_bytes(b"other content")
        media_runtime_service, _ = media_runtime_factory(media_runtime_service.media_runtime_settings)
        recover_startup_operations(media_runtime_service)
        blocked_operation_detail = read_operation_detail(media_runtime_service, accepted_media_operation.media_operation_identifier)
        assert blocked_operation_detail.operation_status_kind == "blocked" and blocked_operation_detail.is_cleanup_pending
        assert media_deletion_storage.has_asset_directory_stage(media_runtime_service.managed_media_paths, operation_stage_key)
        assert replacement_file_path.read_bytes() == b"other content"
        replacement_file_path.unlink()
        asset_directory_path.rmdir()

    media_runtime_service.apply_media_settings(RuntimeMediaSettings(max_plan_items=1))
    media_runtime_service, _ = media_runtime_factory(media_runtime_service.media_runtime_settings)
    recover_startup_operations(media_runtime_service)

    assert not media_deletion_storage.has_asset_directory_stage(media_runtime_service.managed_media_paths, operation_stage_key)
    assert media_file_reading.inspect_asset_entries(media_runtime_service.managed_media_paths, "sequence", "Source") == sorted(
        asset_file_identity_entries.items()
    )
    restored_operation_detail = read_operation_detail(media_runtime_service, accepted_media_operation.media_operation_identifier)
    assert restored_operation_detail.operation_status_kind == "blocked" and not restored_operation_detail.is_cleanup_pending
    assert restored_operation_detail.operation_error_record.application_error_code == "asset_delete_interrupted"
    assert restored_operation_detail.operation_error_record.failure_reason_code == "deletion_not_committed_confirm_again"
    assert read_asset_deletion_impact(media_runtime_service, media_asset_id).is_deletion_allowed


@pytest.mark.parametrize("should_inject_conflict", [False, True])
def test_startup_recovery_restores_unconfirmed_frame_delete_without_pending_cleanup(
    media_runtime_factory, isolated_transaction_manager, should_inject_conflict
):
    media_runtime_service, _media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, _, expected_asset_version, second_frame_path = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    deletion_impact_plan = read_frame_deletion_impact(media_runtime_service, media_asset_id, managed_file_id)
    delete_request_data = AssetDeletionInput(
        expected_version=expected_asset_version,
        confirmation=deletion_impact_plan.deletion_confirmation_token,
        idempotency_key="interrupted-frame-delete",
    )
    accepted_media_operation = delete_managed_frame(media_runtime_service, media_asset_id, managed_file_id, delete_request_data)
    storage_relative_key = media_runtime_service.managed_media_paths.build_asset_relative_key("sequence", "Source", "source.zarr")
    media_file_identity = media_file_reading.read_managed_file_identity(media_runtime_service.managed_media_paths, storage_relative_key)
    operation_stage_key = media_runtime_service.managed_media_paths.allocate_operation_stage_key(
        accepted_media_operation.media_operation_identifier, 0
    )
    _update_operation_item(
        media_runtime_service,
        accepted_media_operation.media_operation_identifier,
        0,
        operation_item_stage="staging",
        operation_item_intent={"stage_key": operation_stage_key},
    )
    media_deletion_storage.stage_file_deletion(
        media_runtime_service.managed_media_paths,
        storage_relative_key,
        accepted_media_operation.media_operation_identifier,
        media_file_identity,
        requested_stage_key=operation_stage_key,
    )
    _update_operation_item(media_runtime_service, accepted_media_operation.media_operation_identifier, 0, operation_item_stage="staged")
    mark_media_operation_unconfirmed(media_runtime_service, accepted_media_operation.media_operation_identifier)

    if should_inject_conflict:
        replacement_file_path = media_runtime_service.managed_media_paths.resolve_managed_file_path(storage_relative_key)
        replacement_file_path.write_bytes(b"other frame")
        media_runtime_service, _ = media_runtime_factory(media_runtime_service.media_runtime_settings)
        recover_startup_operations(media_runtime_service)
        blocked_operation_detail = read_operation_detail(media_runtime_service, accepted_media_operation.media_operation_identifier)
        assert blocked_operation_detail.operation_status_kind == "blocked" and blocked_operation_detail.is_cleanup_pending
        assert media_deletion_storage.has_staged_file(media_runtime_service.managed_media_paths, operation_stage_key)
        assert replacement_file_path.read_bytes() == b"other frame"
        replacement_file_path.unlink()

    media_runtime_service, _ = media_runtime_factory(media_runtime_service.media_runtime_settings)
    recover_startup_operations(media_runtime_service)

    media_operation_detail = read_operation_detail(media_runtime_service, accepted_media_operation.media_operation_identifier)
    assert media_operation_detail.operation_status_kind == "blocked" and not media_operation_detail.is_cleanup_pending
    assert media_operation_detail.operation_error_record.application_error_code == "frame_delete_interrupted"
    assert media_operation_detail.operation_error_record.failure_reason_code == "deletion_not_committed_confirm_again"
    assert (
        media_file_reading.read_managed_file_identity(media_runtime_service.managed_media_paths, storage_relative_key)
        == media_file_identity
    )
    assert not media_deletion_storage.has_staged_file(media_runtime_service.managed_media_paths, operation_stage_key)
    assert (read_fixture_pixels(second_frame_path) == 1).all()
    assert read_frame_deletion_impact(media_runtime_service, media_asset_id, managed_file_id).is_deletion_allowed
    with isolated_transaction_manager.open_read_session() as database_access_session:
        assert database_access_session.get(MediaAssetRecord, media_asset_id).asset_row_version == expected_asset_version
        assert database_access_session.get(ManagedFileRecord, managed_file_id).managed_file_position == 0


def test_startup_recovery_finishes_frame_cleanup_without_restoring_the_deleted_frame(media_runtime_factory, isolated_transaction_manager):
    """Finish a committed file deletion once and preserve the remaining frame."""
    media_runtime_service, media_operation_runner = media_runtime_factory()
    sequence_asset_id, target_file_id, _, expected_asset_version, survivor_file_path = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    target_image_bytes = measure_image_bytes(survivor_file_path.with_name("source.zarr"))
    frame_deletion_impact = read_frame_deletion_impact(media_runtime_service, sequence_asset_id, target_file_id)
    frame_deletion_request = AssetDeletionInput(
        expected_version=expected_asset_version,
        confirmation=frame_deletion_impact.deletion_confirmation_token,
        idempotency_key="cleanup-frame",
    )
    accepted_delete_receipt = delete_managed_frame(media_runtime_service, sequence_asset_id, target_file_id, frame_deletion_request)
    with mocked_operation_patch.object(media_deletion_storage, "remove_staged_file", side_effect=OSError("cleanup interrupted")):
        media_operation_runner.run_queued_operation(accepted_delete_receipt.media_operation_identifier)
    assert read_operation_detail(media_runtime_service, accepted_delete_receipt.media_operation_identifier).is_cleanup_pending

    media_runtime_service, _ = media_runtime_factory(media_runtime_service.media_runtime_settings)
    recover_startup_operations(media_runtime_service)
    completed_delete_receipt = delete_managed_frame(media_runtime_service, sequence_asset_id, target_file_id, frame_deletion_request)
    assert completed_delete_receipt.released_storage_bytes == target_image_bytes
    assert not completed_delete_receipt.is_cleanup_pending and completed_delete_receipt.asset_file_count == 1
    assert completed_delete_receipt.asset_row_version == expected_asset_version + 1
    assert not survivor_file_path.with_name("source.zarr").exists()
    assert (read_fixture_pixels(survivor_file_path) == 1).all()
    media_runtime_service, _ = media_runtime_factory(media_runtime_service.media_runtime_settings)
    recover_startup_operations(media_runtime_service)
    assert (
        delete_managed_frame(media_runtime_service, sequence_asset_id, target_file_id, frame_deletion_request) == completed_delete_receipt
    )


def test_startup_recovery_finishes_asset_delete_cleanup_after_database_commit(media_runtime_factory, isolated_transaction_manager):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    deletion_impact_plan = read_asset_deletion_impact(media_runtime_service, media_asset_id)
    delete_request_data = AssetDeletionInput(
        expected_version=expected_asset_version,
        confirmation=deletion_impact_plan.deletion_confirmation_token,
        idempotency_key="cleanup-delete",
    )
    accepted_media_operation = delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)
    with mocked_operation_patch.object(media_deletion_storage, "remove_staged_asset", side_effect=OSError("temporary cleanup failure")):
        media_operation_runner.run_queued_operation(accepted_media_operation.media_operation_identifier)
        assert delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data).is_cleanup_pending
    with mocked_operation_patch.object(media_deletion_storage, "recover_asset_removal", side_effect=PermissionError):
        media_runtime_service, _ = media_runtime_factory()
        recover_startup_operations(media_runtime_service)
    pending_deletion_detail = read_operation_detail(media_runtime_service, accepted_media_operation.media_operation_identifier)
    assert pending_deletion_detail.operation_status_kind == "completed" and pending_deletion_detail.is_cleanup_pending
    media_runtime_service, _ = media_runtime_factory()
    recover_startup_operations(media_runtime_service)

    operation_receipt_record = delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)
    assert operation_receipt_record.is_asset_deleted
    assert not operation_receipt_record.is_cleanup_pending
    assert operation_receipt_record.released_storage_bytes == deletion_impact_plan.estimated_release_bytes > 0


def test_post_move_conflict_preserves_next_page_export_verification(
    media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, _, expected_asset_version, _ = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    deletion_impact_plan = read_frame_deletion_impact(media_runtime_service, media_asset_id, managed_file_id)
    accepted_media_operation = delete_managed_frame(
        media_runtime_service,
        media_asset_id,
        managed_file_id,
        AssetDeletionInput(
            expected_version=expected_asset_version,
            confirmation=deletion_impact_plan.deletion_confirmation_token,
            idempotency_key="move-race",
        ),
    )
    replacement_file_path = tmp_path / "replacement.fit"
    replacement_file_path.write_bytes(b"replacement")
    guarded_file_rename = media_file_identity_module.rename_without_replacement
    staged_file_paths = []

    def replace_source_file(source_file_path, staged_file_path):
        """Replace the source path before moving it into deletion staging.

        Args:
            source_file_path: Original managed file path targeted by the move.
            staged_file_path: Private stage path receiving the moved file.
        """
        replacement_file_path.replace(source_file_path / "c.0.0.0")
        guarded_file_rename(source_file_path, staged_file_path)
        staged_file_paths.append(staged_file_path)

    with monkeypatch.context() as deletion_race_patch:
        deletion_race_patch.setattr(media_file_identity_module, "rename_without_replacement", replace_source_file)
        media_operation_runner.run_queued_operation(accepted_media_operation.media_operation_identifier)
    assert read_operation_detail(media_runtime_service, accepted_media_operation.media_operation_identifier).is_cleanup_pending
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        export_operation_id = create_media_operation(
            database_write_transaction.database_write_session,
            MediaOperationInput(
                media_operation_kind="export",
                media_operation_caller_scope="workbench",
                media_operation_idempotency_key="restart-export",
                media_operation_request_digest="a" * 64,
            ),
        ).media_operation_id
    monkeypatch.setattr(startup_recovery_service, "_MIN_RECOVERY_PAGE_ITEMS", 1)
    media_runtime_service, _ = media_runtime_factory(RuntimeMediaSettings(max_plan_items=1))
    recover_startup_operations(media_runtime_service)
    blocked_deletion_detail = read_operation_detail(media_runtime_service, accepted_media_operation.media_operation_identifier)
    assert blocked_deletion_detail.operation_status_kind == "blocked" and blocked_deletion_detail.is_cleanup_pending
    assert blocked_deletion_detail.operation_error_record.application_error_code == "operation_recovery_conflict"
    assert (staged_file_paths[0] / "c.0.0.0").read_bytes() == b"replacement"
    assert media_runtime_service.asset_record_service.read_asset_detail(media_asset_id).asset_file_count == 2
    export_operation_detail = read_operation_detail(media_runtime_service, export_operation_id)
    assert export_operation_detail.operation_status_kind == "unconfirmed" and export_operation_detail.can_verify_export
    assert export_operation_detail.operation_error_record.failure_reason_code == "export_destination_reselection_required"
