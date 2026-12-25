"""Integration coverage for sequence-frame deletion reference safety."""

from threading import Event

from sqlalchemy import select
from tests.support.media import create_two_frame_sequence

from astrophoto.database.models.assets import AssetSourceRecord, ManagedFileRecord, MediaAssetRecord
from astrophoto.domain.equipment import normalize_search_name_key
from astrophoto.schemas.assets import AssetDeletionInput
from astrophoto.services.media.frame_deletion import delete_managed_frame, read_frame_deletion_impact
from astrophoto.services.media.receipts import read_operation_detail
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import deletions as media_deletion_storage
from astrophoto.storage.media import reading as media_file_reading


def _create_derived_result_reference(database_transaction_manager, source_asset_id, source_file_id, media_asset_name):
    """Insert one completed result asset that directly references the source frame.

    Args:
        database_transaction_manager: Transaction manager owning the isolated library.
        source_asset_id: Asset containing the referenced frame.
        source_file_id: Frame identifier recorded as a derived source.
        media_asset_name: Unique name for the derived result asset.

    Returns:
        Identifier of the inserted derived result asset.
    """
    with database_transaction_manager.open_write_transaction() as database_write_transaction:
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
                source_asset_id=source_asset_id,
                asset_source_summary={},
                is_source_deleted=False,
                source_file_id=source_file_id,
            )
        )
        derived_result_asset_id = derived_result_asset.media_asset_id
    return derived_result_asset_id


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

    derived_result_asset_id = _create_derived_result_reference(
        isolated_transaction_manager, source_asset_id, source_file_id, "Queued Reference Result"
    )
    media_operation_runner.media_jobs_by_id[accepted_frame_delete.media_operation_identifier](MediaOperationControlState(Event(), Event()))

    frame_delete_detail = read_operation_detail(media_runtime_service, accepted_frame_delete.media_operation_identifier)
    assert frame_delete_detail.operation_status_kind == "failed"
    assert frame_delete_detail.operation_error_record.failure_reason_code == "frame_delete_plan_changed"
    assert second_frame_path.read_bytes() == b"SECOND-FRAME"
    with isolated_transaction_manager.open_read_session() as database_access_session:
        source_asset_record = database_access_session.get(MediaAssetRecord, source_asset_id)
        managed_file_rows = list(
            database_access_session.scalars(
                select(ManagedFileRecord)
                .where(ManagedFileRecord.media_asset_id == source_asset_id)
                .order_by(ManagedFileRecord.managed_file_position)
            )
        )
        derived_result_reference = database_access_session.get(AssetSourceRecord, (derived_result_asset_id, 0))
        assert source_asset_record.asset_row_version == expected_asset_version
        assert [
            (managed_file_row.managed_file_id, managed_file_row.managed_file_position, managed_file_row.media_asset_id)
            for managed_file_row in managed_file_rows
        ] == [
            (source_file_id, 0, source_asset_id),
            (second_file_id, 1, source_asset_id),
        ]
        assert derived_result_reference.source_asset_id == source_asset_id and derived_result_reference.source_file_id == source_file_id
        assert not derived_result_reference.is_source_deleted


def test_staged_frame_deletion_restores_file_after_new_reference(media_runtime_factory, isolated_transaction_manager, monkeypatch):
    """Restore a staged frame when a new derived result appears before commit."""
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_asset_id, source_file_id, _second_file_id, expected_asset_version, second_frame_path = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    storage_relative_key = media_runtime_service.managed_media_paths.build_asset_relative_key("sequence", "Source", "source.fit")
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
        _create_derived_result_reference(isolated_transaction_manager, source_asset_id, source_file_id, "Staged Reference Result")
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
    assert second_frame_path.read_bytes() == b"SECOND-FRAME"
    with isolated_transaction_manager.open_read_session() as database_access_session:
        assert database_access_session.get(MediaAssetRecord, source_asset_id).asset_row_version == expected_asset_version
        assert database_access_session.get(ManagedFileRecord, source_file_id).media_asset_id == source_asset_id
        assert (
            database_access_session.query(AssetSourceRecord)
            .join(MediaAssetRecord, MediaAssetRecord.media_asset_id == AssetSourceRecord.result_asset_id)
            .filter(MediaAssetRecord.media_asset_name == "Staged Reference Result")
            .one()
            .source_asset_id
            == source_asset_id
        )
