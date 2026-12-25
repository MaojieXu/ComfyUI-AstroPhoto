"""Integration coverage for startup recovery of durable media operations."""

from threading import Event
from unittest.mock import patch as mocked_operation_patch

import numpy
import pytest
from astropy.io import fits
from sqlalchemy import select
from tests.support.media import create_asset_file, create_two_frame_sequence, mark_media_operation_unconfirmed

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.schemas.assets import AssetDeletionInput
from astrophoto.schemas.media import AssetRepairInput, HostPathsSource, MediaImportInput, SequenceAppendTarget
from astrophoto.services.media.deletion import delete_managed_asset, read_asset_deletion_impact
from astrophoto.services.media.frame_deletion import delete_managed_frame, read_frame_deletion_impact
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.operations import _update_operation_item
from astrophoto.services.media.receipts import read_operation_detail
from astrophoto.services.media.recovery.startup import recover_startup_operations
from astrophoto.services.media.repair import restore_managed_media_file
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import deletions as media_deletion_storage
from astrophoto.storage.media import publication as media_publication_storage
from astrophoto.storage.media import reading as media_file_reading
from astrophoto.storage.media import staging as media_file_staging


@pytest.mark.parametrize(
    ("is_unconfirmed_operation", "should_inject_conflict"),
    [(False, False), (True, False), (True, True)],
)
def test_startup_recovery_restores_an_uncommitted_asset_delete_stage(
    media_runtime_factory, isolated_transaction_manager, is_unconfirmed_operation, should_inject_conflict
):
    media_runtime_service, _media_operation_runner = media_runtime_factory()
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
    operation_stage_key = media_runtime_service.managed_media_paths.allocate_removal_stage_key(
        accepted_media_operation.media_operation_identifier
    )
    _update_operation_item(
        media_runtime_service,
        accepted_media_operation.media_operation_identifier,
        0,
        operation_item_stage="staging",
        operation_item_intent={"stage_key": operation_stage_key},
    )
    asset_file_identity_entries = dict(
        media_file_reading.list_asset_entries(media_runtime_service.managed_media_paths, "sequence", "Source")
    )
    media_deletion_storage.stage_asset_removal(
        media_runtime_service.managed_media_paths,
        "sequence",
        "Source",
        accepted_media_operation.media_operation_identifier,
        asset_file_identity_entries,
        requested_stage_key=operation_stage_key,
    )
    if is_unconfirmed_operation:
        _update_operation_item(
            media_runtime_service,
            accepted_media_operation.media_operation_identifier,
            0,
            operation_item_stage="staged",
        )
        mark_media_operation_unconfirmed(media_runtime_service, accepted_media_operation.media_operation_identifier)

    if should_inject_conflict:
        asset_directory_path = media_runtime_service.managed_media_paths.resolve_asset_directory("sequence", "Source")
        asset_directory_path.mkdir()
        replacement_file_path = asset_directory_path / "source.fit"
        replacement_file_path.write_bytes(b"other content")
        recover_startup_operations(media_runtime_service)
        is_operation_blocked = read_operation_detail(
            media_runtime_service, accepted_media_operation.media_operation_identifier
        )
        assert is_operation_blocked.operation_status_kind == "blocked" and is_operation_blocked.is_cleanup_pending
        assert media_deletion_storage.has_asset_directory_stage(media_runtime_service.managed_media_paths, operation_stage_key)
        assert replacement_file_path.read_bytes() == b"other content"
        replacement_file_path.unlink()
        asset_directory_path.rmdir()

    media_runtime_service.apply_media_settings(RuntimeMediaSettings(max_plan_items=1))
    recover_startup_operations(media_runtime_service)

    assert not media_deletion_storage.has_asset_directory_stage(media_runtime_service.managed_media_paths, operation_stage_key)
    assert media_file_reading.inspect_asset_entries(media_runtime_service.managed_media_paths, "sequence", "Source") == sorted(
        asset_file_identity_entries.items()
    )
    assert (
        read_operation_detail(
            media_runtime_service, accepted_media_operation.media_operation_identifier
        ).operation_status_kind
        == "blocked"
    )
    assert not read_operation_detail(
        media_runtime_service, accepted_media_operation.media_operation_identifier
    ).is_cleanup_pending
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
    storage_relative_key = media_runtime_service.managed_media_paths.build_asset_relative_key("sequence", "Source", "source.fit")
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
    _update_operation_item(
        media_runtime_service, accepted_media_operation.media_operation_identifier, 0, operation_item_stage="staged"
    )
    mark_media_operation_unconfirmed(media_runtime_service, accepted_media_operation.media_operation_identifier)

    if should_inject_conflict:
        replacement_file_path = media_runtime_service.managed_media_paths.resolve_managed_file_path(storage_relative_key)
        replacement_file_path.write_bytes(b"other frame")
        recover_startup_operations(media_runtime_service)
        is_operation_blocked = read_operation_detail(
            media_runtime_service, accepted_media_operation.media_operation_identifier
        )
        assert is_operation_blocked.operation_status_kind == "blocked" and is_operation_blocked.is_cleanup_pending
        assert media_deletion_storage.has_staged_file(media_runtime_service.managed_media_paths, operation_stage_key)
        assert replacement_file_path.read_bytes() == b"other frame"
        replacement_file_path.unlink()

    recover_startup_operations(media_runtime_service)

    media_operation_detail = read_operation_detail(
        media_runtime_service, accepted_media_operation.media_operation_identifier
    )
    assert media_operation_detail.operation_status_kind == "blocked" and not media_operation_detail.is_cleanup_pending
    assert (
        media_file_reading.read_managed_file_identity(media_runtime_service.managed_media_paths, storage_relative_key)
        == media_file_identity
    )
    assert not media_deletion_storage.has_staged_file(media_runtime_service.managed_media_paths, operation_stage_key)
    assert second_frame_path.read_bytes() == b"SECOND-FRAME"
    assert read_frame_deletion_impact(media_runtime_service, media_asset_id, managed_file_id).is_deletion_allowed
    with isolated_transaction_manager.open_read_session() as database_access_session:
        assert database_access_session.get(MediaAssetRecord, media_asset_id).asset_row_version == expected_asset_version
        assert database_access_session.get(ManagedFileRecord, managed_file_id).managed_file_position == 0


def test_startup_recovery_finishes_asset_delete_cleanup_after_database_commit(
    media_runtime_factory, isolated_transaction_manager, monkeypatch
):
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
    remove_staged_directory = media_deletion_storage.remove_staged_asset
    cleanup_attempt_count = 0

    def remove_staged_directory_once(asset_file_records, asset_removal_record):
        """Fail the first cleanup attempt so recovery must remove the stage.

        Args:
            asset_file_records: Managed media path context passed by production code.
            asset_removal_record: Recorded staged asset deletion to remove.

        Returns:
            Released byte count returned by the wrapped cleanup on later attempts.
        """
        nonlocal cleanup_attempt_count
        cleanup_attempt_count += 1
        if cleanup_attempt_count == 1:
            raise OSError("temporary cleanup failure")
        return remove_staged_directory(asset_file_records, asset_removal_record)

    monkeypatch.setattr(media_deletion_storage, "remove_staged_asset", remove_staged_directory_once)
    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    assert delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data).is_cleanup_pending

    recover_startup_operations(media_runtime_service)

    operation_receipt_record = delete_managed_asset(media_runtime_service, media_asset_id, delete_request_data)
    assert operation_receipt_record.is_asset_deleted
    assert not operation_receipt_record.is_cleanup_pending
    assert cleanup_attempt_count == 1


@pytest.mark.parametrize("is_unconfirmed_operation", [False, True])
def test_startup_recovery_commits_published_repair_identity(
    media_runtime_factory, isolated_transaction_manager, tmp_path, is_unconfirmed_operation
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    operation_target_value = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source") / "source.fit"
    operation_target_value.unlink()
    source_backup_path = tmp_path / "repair-restart.fit"
    expected_image_pixels = numpy.arange(4, dtype=numpy.int16).reshape(2, 2)
    fits.writeto(source_backup_path, expected_image_pixels)
    delete_request_data = AssetRepairInput(
        expected_version=expected_asset_version,
        source=HostPathsSource(kind="host_paths", paths=[str(source_backup_path)]),
        idempotency_key="repair-interruption",
    )
    import_operation_plan = restore_managed_media_file(media_runtime_service, media_asset_id, managed_file_id, delete_request_data)
    accepted_media_operation = restore_managed_media_file(
        media_runtime_service,
        media_asset_id,
        managed_file_id,
        delete_request_data.model_copy(
            update={"repair_confirmation_token": import_operation_plan.repair_confirmation_token}
        ),
    )
    with (
        mocked_operation_patch("astrophoto.services.media.repair._commit_repair_record", side_effect=KeyboardInterrupt),
        pytest.raises(KeyboardInterrupt),
    ):
        media_operation_runner.media_jobs_by_id.pop(accepted_media_operation.media_operation_identifier)(
            MediaOperationControlState(Event(), Event())
        )
    published_file_identity = media_file_reading.read_managed_file_identity(
        media_runtime_service.managed_media_paths,
        media_runtime_service.managed_media_paths.build_storage_relative_key(operation_target_value),
    )
    if is_unconfirmed_operation:
        mark_media_operation_unconfirmed(media_runtime_service, accepted_media_operation.media_operation_identifier)

    recover_startup_operations(media_runtime_service)

    with isolated_transaction_manager.open_read_session() as database_access_session:
        media_asset_record = database_access_session.get(MediaAssetRecord, media_asset_id)
        managed_file_record = database_access_session.get(ManagedFileRecord, managed_file_id)
        asset_row_version = media_asset_record.asset_row_version
        registered_file_fingerprint = dict(managed_file_record.managed_file_registered_fingerprint)
    assert asset_row_version == expected_asset_version + 1
    assert registered_file_fingerprint == published_file_identity.encode_file_identity()
    assert numpy.array_equal(fits.getdata(operation_target_value), expected_image_pixels)
    assert (
        read_operation_detail(
            media_runtime_service, accepted_media_operation.media_operation_identifier
        ).operation_status_kind
        == "completed"
    )


def test_startup_recovery_removes_an_uncommitted_published_sequence_append(
    media_runtime_factory, isolated_transaction_manager, tmp_path, fixture_fits_probe
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, _managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager,
        media_runtime_service.managed_media_paths,
        asset_media_type="sequence",
        asset_display_name="Ha",
        managed_file_name="Light_1.fit",
    )
    source_file_path = tmp_path / "Light_2.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    import_operation_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)]),
            order="explicit",
            append_to=SequenceAppendTarget(asset_id=media_asset_id, expected_version=expected_asset_version),
        ),
    )
    accepted_media_operation = commit_import_plan(
        media_runtime_service, import_operation_plan.import_preview_identifier, "interrupted-append"
    )
    media_operation_runner.media_jobs_by_id.pop(accepted_media_operation.media_operation_identifier)
    operation_item_record = import_operation_plan.import_plan_item_records[0]
    managed_stored_filename = operation_item_record.stored_file_name
    operation_stage_key = media_runtime_service.managed_media_paths.allocate_operation_stage_key(
        accepted_media_operation.media_operation_identifier, operation_item_record.plan_source_index
    )
    _update_operation_item(
        media_runtime_service,
        accepted_media_operation.media_operation_identifier,
        operation_item_record.plan_source_index,
        operation_item_stage="staging",
        operation_item_intent={"stage_key": operation_stage_key},
    )
    staged_media_file = media_file_staging.stage_source_copy(
        media_runtime_service.managed_media_paths,
        source_file_path,
        operation_stage_key=operation_stage_key,
        stage_budget_bytes=media_runtime_service.media_runtime_settings.max_upload_bytes,
    )
    _update_operation_item(
        media_runtime_service,
        accepted_media_operation.media_operation_identifier,
        operation_item_record.plan_source_index,
        operation_item_stage="staged",
        operation_item_intent={"stage_key": operation_stage_key, "stored_filename": managed_stored_filename},
        operation_result_payload={"fingerprint": staged_media_file.staged_file_fingerprint},
    )
    published_file_identity = media_publication_storage.publish_staged_file(
        media_runtime_service.managed_media_paths,
        staged_media_file,
        asset_media_type="sequence",
        media_asset_name="Ha",
        stored_media_filename=managed_stored_filename,
    )
    _update_operation_item(
        media_runtime_service,
        accepted_media_operation.media_operation_identifier,
        operation_item_record.plan_source_index,
        operation_item_stage="published",
        operation_result_payload={
            "relative_key": published_file_identity.published_relative_key,
            "fingerprint": published_file_identity.published_file_fingerprint,
        },
    )

    recover_startup_operations(media_runtime_service)

    asset_file_identity_entries = dict(media_file_reading.list_asset_entries(media_runtime_service.managed_media_paths, "sequence", "Ha"))
    assert set(asset_file_identity_entries) == {"Light_1.fit"}
    with isolated_transaction_manager.open_read_session() as database_access_session:
        managed_file_rows = list(
            database_access_session.scalars(select(ManagedFileRecord).where(ManagedFileRecord.media_asset_id == media_asset_id))
        )
        media_asset_record = database_access_session.get(MediaAssetRecord, media_asset_id)
        asset_row_version = media_asset_record.asset_row_version
    assert len(managed_file_rows) == 1
    assert asset_row_version == expected_asset_version
    assert (
        read_operation_detail(
            media_runtime_service, accepted_media_operation.media_operation_identifier
        ).operation_status_kind
        == "blocked"
    )


def test_startup_recovery_removes_published_sequence_without_asset_row(
    media_runtime_factory, isolated_transaction_manager, tmp_path, fixture_fits_probe
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    first_source_path = tmp_path / "001.fit"
    second_source_path = tmp_path / "002.fit"
    first_source_path.write_bytes(b"FRAME-1")
    second_source_path.write_bytes(b"FRAME-2")
    import_operation_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(first_source_path), str(second_source_path)]),
            order="explicit",
            name="Recovered",
        ),
    )
    accepted_media_operation = commit_import_plan(
        media_runtime_service, import_operation_plan.import_preview_identifier, "interrupted-sequence"
    )
    media_operation_runner.media_jobs_by_id.pop(accepted_media_operation.media_operation_identifier)
    first_operation_item = import_operation_plan.import_plan_item_records[0]
    operation_stage_key = media_runtime_service.managed_media_paths.allocate_asset_stage_key(
        accepted_media_operation.media_operation_identifier, first_operation_item.planned_unit_index
    )
    _update_operation_item(
        media_runtime_service,
        accepted_media_operation.media_operation_identifier,
        first_operation_item.plan_source_index,
        operation_item_stage="preparing",
        operation_item_intent={"asset_stage_key": operation_stage_key, "asset_name": "Recovered", "media_type": "sequence"},
    )
    asset_directory_stage = media_publication_storage.create_asset_stage(
        media_runtime_service.managed_media_paths,
        accepted_media_operation.media_operation_identifier,
        first_operation_item.planned_unit_index,
        "sequence",
        "Recovered",
        requested_stage_key=operation_stage_key,
    )
    asset_directory_identity = {
        "device": asset_directory_stage.stage_directory_identity.storage_device_id,
        "inode": asset_directory_stage.stage_directory_identity.storage_file_number,
    }
    _update_operation_item(
        media_runtime_service,
        accepted_media_operation.media_operation_identifier,
        first_operation_item.plan_source_index,
        operation_item_stage="preparing",
        operation_item_intent={"asset_stage_identity": asset_directory_identity},
    )
    for operation_item_record, replacement_file_path in zip(
        import_operation_plan.import_plan_item_records, (first_source_path, second_source_path), strict=True
    ):
        file_stage_key = media_runtime_service.managed_media_paths.allocate_operation_stage_key(
            accepted_media_operation.media_operation_identifier, operation_item_record.plan_source_index
        )
        _update_operation_item(
            media_runtime_service,
            accepted_media_operation.media_operation_identifier,
            operation_item_record.plan_source_index,
            operation_item_stage="staging",
            operation_item_intent={
                "asset_stage_key": operation_stage_key,
                "asset_stage_identity": asset_directory_identity,
                "stage_key": file_stage_key,
            },
        )
        staged_media_file = media_file_staging.stage_source_copy(
            media_runtime_service.managed_media_paths,
            replacement_file_path,
            operation_stage_key=file_stage_key,
            stage_budget_bytes=media_runtime_service.media_runtime_settings.max_upload_bytes,
        )
        _update_operation_item(
            media_runtime_service,
            accepted_media_operation.media_operation_identifier,
            operation_item_record.plan_source_index,
            operation_item_stage="staging",
            operation_item_intent={"stored_filename": operation_item_record.stored_file_name},
            operation_result_payload={"fingerprint": staged_media_file.staged_file_fingerprint},
        )
        asset_directory_stage = media_publication_storage.add_staged_file(
            media_runtime_service.managed_media_paths,
            asset_directory_stage,
            staged_media_file,
            operation_item_record.stored_file_name,
        )
        _update_operation_item(
            media_runtime_service,
            accepted_media_operation.media_operation_identifier,
            operation_item_record.plan_source_index,
            operation_item_stage="staged",
        )
    expected_file_identity_mapping = dict(asset_directory_stage.staged_file_entries)
    _update_operation_item(
        media_runtime_service,
        accepted_media_operation.media_operation_identifier,
        first_operation_item.plan_source_index,
        operation_item_stage="publishing",
        operation_item_intent={
            "expected_entries": {
                media_asset_name: media_file_identity.encode_file_identity()
                for media_asset_name, media_file_identity in expected_file_identity_mapping.items()
            }
        },
    )
    published_file_identity = media_publication_storage.publish_asset_stage(
        media_runtime_service.managed_media_paths, asset_directory_stage, expected_file_identity_mapping
    )
    for operation_item_record in import_operation_plan.import_plan_item_records:
        _update_operation_item(
            media_runtime_service,
            accepted_media_operation.media_operation_identifier,
            operation_item_record.plan_source_index,
            operation_item_stage="published",
            operation_item_intent={"directory_key": published_file_identity.published_relative_key, "asset_name": "Recovered"},
            operation_result_payload={"directory_key": published_file_identity.published_relative_key},
        )

    media_runtime_service.apply_media_settings(RuntimeMediaSettings(max_plan_items=1))
    recover_startup_operations(media_runtime_service)

    assert media_file_reading.inspect_asset_entries(media_runtime_service.managed_media_paths, "sequence", "Recovered") is None, (
        read_operation_detail(
            media_runtime_service, accepted_media_operation.media_operation_identifier
        ).operation_error_record
    )
    with isolated_transaction_manager.open_read_session() as database_access_session:
        assert (
            database_access_session.scalar(select(MediaAssetRecord.media_asset_id).where(MediaAssetRecord.media_asset_name == "Recovered"))
            is None
        )
    assert (
        read_operation_detail(
            media_runtime_service, accepted_media_operation.media_operation_identifier
        ).operation_status_kind
        == "blocked"
    )


def test_recovery_keeps_replacement_without_historical_identity(media_runtime_factory, tmp_path, fixture_fits_probe):
    media_runtime_service, _ = media_runtime_factory()
    source_file_path = tmp_path / "a.fit"
    source_file_path.write_bytes(b"original")
    import_operation_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
    )
    media_operation_id = commit_import_plan(
        media_runtime_service, import_operation_plan.import_preview_identifier, "interrupted"
    ).media_operation_identifier
    operation_stage_key = media_runtime_service.managed_media_paths.allocate_operation_stage_key(media_operation_id, 0)
    _update_operation_item(
        media_runtime_service,
        media_operation_id,
        0,
        operation_item_stage="staging",
        operation_item_intent={"stage_key": operation_stage_key},
    )
    media_file_staging.stage_source_copy(
        media_runtime_service.managed_media_paths, source_file_path, operation_stage_key=operation_stage_key, stage_budget_bytes=100
    )
    replacement_file_path = media_runtime_service.managed_media_paths.library_storage_root / operation_stage_key
    replacement_file_path.unlink()
    replacement_file_path.write_bytes(b"replacement")
    recover_startup_operations(media_runtime_service)
    assert replacement_file_path.read_bytes() == b"replacement"
    assert read_operation_detail(media_runtime_service, media_operation_id).is_cleanup_pending


def test_post_move_mismatch_requires_reconciliation(media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch):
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
    guarded_file_rename = media_deletion_storage.rename_without_replacement

    def replace_source_file(source_file_path, staged_file_path):
        """Replace the source path before moving it into deletion staging.

        Args:
            source_file_path: Original managed file path targeted by the move.
            staged_file_path: Private stage path receiving the moved file.
        """
        replacement_file_path.replace(source_file_path)
        guarded_file_rename(source_file_path, staged_file_path)

    monkeypatch.setattr(media_deletion_storage, "rename_without_replacement", replace_source_file)
    media_operation_runner.media_jobs_by_id[accepted_media_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    assert read_operation_detail(
        media_runtime_service, accepted_media_operation.media_operation_identifier
    ).is_cleanup_pending
    recover_startup_operations(media_runtime_service)
    assert read_operation_detail(
        media_runtime_service, accepted_media_operation.media_operation_identifier
    ).is_cleanup_pending
    assert media_runtime_service.asset_record_service.read_asset_detail(media_asset_id).asset_file_count == 2
