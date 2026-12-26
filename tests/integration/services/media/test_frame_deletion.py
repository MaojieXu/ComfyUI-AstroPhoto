"""Integration coverage for sequence-frame deletion reference safety."""

from threading import Event

import pytest
from sqlalchemy import select
from tests.support.media import (
    create_derived_result_reference,
    create_two_frame_sequence,
    measure_image_bytes,
    read_fixture_pixels,
    remove_fixture_image,
)

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import AssetSourceRecord, ManagedFileRecord, MediaAssetRecord
from astrophoto.schemas.assets import AssetDeletionInput
from astrophoto.services.media.frame_deletion import delete_managed_frame, read_frame_deletion_impact
from astrophoto.services.media.receipts import read_operation_detail
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import deletions as media_deletion_storage
from astrophoto.storage.media import reading as media_file_reading


@pytest.mark.parametrize("is_target_missing,is_target_excluded,is_survivor_excluded", [(False, True, False), (True, False, True)])
def test_frame_receipt_counts_only_survivors(
    media_runtime_factory,
    isolated_transaction_manager,
    service_select_recorder,
    is_target_missing,
    is_target_excluded,
    is_survivor_excluded,
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_asset_id, target_file_id, survivor_file_id, expected_asset_version, survivor_file_path = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    target_image_path = survivor_file_path.with_name("source.zarr")
    target_image_bytes = measure_image_bytes(target_image_path)
    if is_target_missing:
        remove_fixture_image(target_image_path)
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_session = database_write_transaction.database_write_session
        database_write_session.get(ManagedFileRecord, target_file_id).is_file_excluded = is_target_excluded
        database_write_session.get(ManagedFileRecord, survivor_file_id).is_file_excluded = is_survivor_excluded

    frame_delete_impact = read_frame_deletion_impact(media_runtime_service, source_asset_id, target_file_id)
    assert frame_delete_impact.is_file_missing is is_target_missing
    frame_delete_request = AssetDeletionInput(
        expected_version=expected_asset_version,
        confirmation=frame_delete_impact.deletion_confirmation_token,
        idempotency_key="delete-one-frame",
    )
    accepted_delete_receipt = delete_managed_frame(media_runtime_service, source_asset_id, target_file_id, frame_delete_request)
    assert accepted_delete_receipt.asset_file_count == 2 and accepted_delete_receipt.excluded_file_count == 1
    with service_select_recorder(isolated_transaction_manager._database_write_engine, "count(managed_files.") as frame_count_queries:
        media_operation_runner.media_jobs_by_id.pop(accepted_delete_receipt.media_operation_identifier)(
            MediaOperationControlState(Event(), Event())
        )
    completed_delete_receipt = delete_managed_frame(media_runtime_service, source_asset_id, target_file_id, frame_delete_request)
    assert completed_delete_receipt.asset_file_count == 1
    assert completed_delete_receipt.excluded_file_count == int(is_survivor_excluded)
    assert completed_delete_receipt.released_storage_bytes == (0 if is_target_missing else target_image_bytes)
    assert (read_fixture_pixels(survivor_file_path) == 1).all()
    with pytest.raises(AstroPhotoError) as conflicting_delete_error:
        delete_managed_frame(media_runtime_service, source_asset_id, survivor_file_id, frame_delete_request)
    assert conflicting_delete_error.value.public_error_details == {"reason": "idempotency_key_conflict"}

    last_frame_impact = read_frame_deletion_impact(media_runtime_service, source_asset_id, survivor_file_id)
    assert last_frame_impact.is_asset_deletion_required and not last_frame_impact.is_deletion_allowed
    assert "confirmation" not in last_frame_impact.model_dump(by_alias=True)
    with pytest.raises(AstroPhotoError) as last_frame_error:
        delete_managed_frame(
            media_runtime_service,
            source_asset_id,
            survivor_file_id,
            AssetDeletionInput(
                expected_version=completed_delete_receipt.asset_row_version,
                confirmation=frame_delete_impact.deletion_confirmation_token,
                idempotency_key="delete-last-frame",
            ),
        )
    assert last_frame_error.value.application_error_code == ApplicationErrorCode.INVALID_REQUEST
    assert last_frame_error.value.public_error_details == {"reason": "last_frame_requires_asset_delete"}
    assert not media_operation_runner.media_jobs_by_id
    assert not frame_count_queries


def test_queued_frame_deletion_rejects_new_derived_result(media_runtime_factory, isolated_transaction_manager):
    """Reject a queued frame deletion after its confirmed reference set changes."""
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_asset_id, source_file_id, second_file_id, expected_asset_version, second_frame_path = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    frame_deletion_impact_plan = read_frame_deletion_impact(media_runtime_service, source_asset_id, source_file_id)
    accepted_frame_delete = delete_managed_frame(
        media_runtime_service,
        source_asset_id,
        source_file_id,
        AssetDeletionInput(
            expected_version=expected_asset_version,
            confirmation=frame_deletion_impact_plan.deletion_confirmation_token,
            idempotency_key="queued-reference",
        ),
    )

    derived_result_asset_id = create_derived_result_reference(
        isolated_transaction_manager, source_asset_id, source_file_id, "Queued Reference Result"
    )
    media_operation_runner.media_jobs_by_id[accepted_frame_delete.media_operation_identifier](MediaOperationControlState(Event(), Event()))

    frame_delete_detail = read_operation_detail(media_runtime_service, accepted_frame_delete.media_operation_identifier)
    assert frame_delete_detail.operation_status_kind == "failed"
    assert frame_delete_detail.operation_error_record.failure_reason_code == "frame_delete_plan_changed"
    assert (read_fixture_pixels(second_frame_path) == 1).all()
    with isolated_transaction_manager.open_read_session() as database_access_session:
        source_asset_record = database_access_session.get(MediaAssetRecord, source_asset_id)
        registered_frame_positions = list(
            database_access_session.execute(
                select(ManagedFileRecord.managed_file_id, ManagedFileRecord.managed_file_position, ManagedFileRecord.media_asset_id)
                .where(ManagedFileRecord.media_asset_id == source_asset_id)
                .order_by(ManagedFileRecord.managed_file_position)
            )
        )
        derived_result_reference = database_access_session.get(AssetSourceRecord, (derived_result_asset_id, 0))
        assert source_asset_record.asset_row_version == expected_asset_version
        assert registered_frame_positions == [(source_file_id, 0, source_asset_id), (second_file_id, 1, source_asset_id)]
        assert derived_result_reference.source_asset_id == source_asset_id and derived_result_reference.source_file_id == source_file_id
        assert not derived_result_reference.is_source_deleted


def test_staged_frame_deletion_restores_file_after_new_reference(media_runtime_factory, isolated_transaction_manager, monkeypatch):
    """Restore a staged frame when a new derived result appears before commit."""
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_asset_id, source_file_id, _second_file_id, expected_asset_version, second_frame_path = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    storage_relative_key = media_runtime_service.managed_media_paths.build_asset_relative_key("sequence", "Source", "source.zarr")
    original_file_identity = media_file_reading.read_managed_file_identity(media_runtime_service.managed_media_paths, storage_relative_key)
    frame_deletion_impact_plan = read_frame_deletion_impact(media_runtime_service, source_asset_id, source_file_id)
    accepted_frame_delete = delete_managed_frame(
        media_runtime_service,
        source_asset_id,
        source_file_id,
        AssetDeletionInput(
            expected_version=expected_asset_version,
            confirmation=frame_deletion_impact_plan.deletion_confirmation_token,
            idempotency_key="staged-reference",
        ),
    )
    stage_file_deletion = media_deletion_storage.stage_file_deletion

    def stage_then_add_reference(*operation_call_arguments, **operation_call_keywords):
        """Stage the frame and then insert a derived reference before returning.

        Args:
            operation_call_arguments: Positional arguments forwarded to staging.
            operation_call_keywords: Keyword arguments forwarded to staging.

        Returns:
            Staged file record returned by the wrapped staging implementation.
        """
        staged_file_record = stage_file_deletion(*operation_call_arguments, **operation_call_keywords)
        create_derived_result_reference(isolated_transaction_manager, source_asset_id, source_file_id, "Staged Reference Result")
        return staged_file_record

    monkeypatch.setattr(media_deletion_storage, "stage_file_deletion", stage_then_add_reference)
    media_operation_runner.media_jobs_by_id[accepted_frame_delete.media_operation_identifier](MediaOperationControlState(Event(), Event()))

    frame_delete_detail = read_operation_detail(media_runtime_service, accepted_frame_delete.media_operation_identifier)
    assert frame_delete_detail.operation_status_kind == "failed"
    assert frame_delete_detail.operation_error_record.failure_reason_code == "frame_delete_plan_changed"
    assert not frame_delete_detail.is_cleanup_pending
    assert (
        media_file_reading.read_managed_file_identity(media_runtime_service.managed_media_paths, storage_relative_key)
        == original_file_identity
    )
    assert (read_fixture_pixels(second_frame_path) == 1).all()
    with isolated_transaction_manager.open_read_session() as database_access_session:
        assert database_access_session.get(MediaAssetRecord, source_asset_id).asset_row_version == expected_asset_version
        assert database_access_session.get(ManagedFileRecord, source_file_id).media_asset_id == source_asset_id
        staged_result_reference = database_access_session.scalars(
            select(AssetSourceRecord)
            .join(MediaAssetRecord, MediaAssetRecord.media_asset_id == AssetSourceRecord.result_asset_id)
            .where(MediaAssetRecord.media_asset_name == "Staged Reference Result")
        ).one()
        assert staged_result_reference.source_asset_id == source_asset_id and staged_result_reference.source_file_id == source_file_id
        assert not staged_result_reference.is_source_deleted
