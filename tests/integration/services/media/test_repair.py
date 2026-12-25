"""Integration coverage for restoring missing managed media files."""

from threading import Event
from unittest.mock import patch as mocked_operation_patch

import numpy
import pytest
import tifffile
from astropy.io import fits
from tests.support.media import create_asset_file, create_two_frame_sequence

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.database.models.media_operations import MediaOperationItemRecord, MediaOperationRecord
from astrophoto.schemas.media import AssetRepairInput, HostPathsSource
from astrophoto.services.media import repair
from astrophoto.services.media.decoding.ser import SER_HEADER_FORMAT, SER_MAGIC_SIGNATURE
from astrophoto.services.media.receipts import read_operation_detail
from astrophoto.services.media.recovery.startup import recover_startup_operations
from astrophoto.services.media.repair import restore_managed_media_file
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import reading as media_file_reading


def _create_repair_input(expected_asset_version, managed_file_path):
    """Build an unconfirmed repair request for one managed file.

    Args:
        expected_asset_version: Asset version required by the repair.
        managed_file_path: Host source path selected for the repair.

    Returns:
        Unconfirmed repair request with a stable idempotency key.
    """
    return AssetRepairInput(
        expected_version=expected_asset_version,
        source=HostPathsSource(kind="host_paths", paths=[str(managed_file_path)]),
        idempotency_key="repair",
    )


def _submit_repair_request(media_runtime_service, media_asset_id, managed_file_id, repair_request_data):
    """Preview a repair request and submit it with the issued confirmation.

    Args:
        media_runtime_service: Runtime owning the repair service.
        media_asset_id: Asset containing the missing managed file.
        managed_file_id: File to restore.
        repair_request_data: Unconfirmed repair request.

    Returns:
        Accepted repair operation returned after confirmation.
    """
    repair_preview_result = restore_managed_media_file(media_runtime_service, media_asset_id, managed_file_id, repair_request_data)
    confirmed_repair_request = repair_request_data.model_copy(
        update={"repair_confirmation_token": repair_preview_result.repair_confirmation_token}
    )
    return restore_managed_media_file(media_runtime_service, media_asset_id, managed_file_id, confirmed_repair_request)


def test_repair_converts_different_source_and_preserves_file_identity(media_runtime_factory, isolated_transaction_manager, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    managed_file_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source") / "source.fit"
    managed_file_path.unlink()
    source_backup_path = tmp_path / "different.tiff"
    expected_image_pixels = numpy.arange(4, dtype=numpy.int16).reshape(2, 2)
    tifffile.imwrite(source_backup_path, expected_image_pixels)
    original_source_bytes = source_backup_path.read_bytes()
    accepted_repair_operation = _submit_repair_request(
        media_runtime_service,
        media_asset_id,
        managed_file_id,
        AssetRepairInput(
            expected_version=expected_asset_version,
            source=HostPathsSource(kind="host_paths", paths=[str(source_backup_path)]),
            idempotency_key="repair-file",
        ),
    )

    with mocked_operation_patch.object(
        media_runtime_service.database_transaction_manager,
        "open_write_transaction",
        wraps=media_runtime_service.database_transaction_manager.open_write_transaction,
    ) as write_transaction_calls:
        media_operation_runner.media_jobs_by_id[accepted_repair_operation.media_operation_identifier](
            MediaOperationControlState(Event(), Event())
        )
    assert write_transaction_calls.call_count == 5  # Staging, staged, published, business commit, completion.

    with isolated_transaction_manager.open_read_session() as database_access_session:
        media_asset_record = database_access_session.get(MediaAssetRecord, media_asset_id)
        managed_file_record = database_access_session.get(ManagedFileRecord, managed_file_id)
        asset_row_version = media_asset_record.asset_row_version
        registered_file_fingerprint = dict(managed_file_record.managed_file_registered_fingerprint)
        assert managed_file_record.managed_file_size_bytes == managed_file_path.stat().st_size
        assert managed_file_record.managed_file_conversion["source_format"] == "tiff"
        assert managed_file_record.managed_file_media_properties == {"array_shape": [2, 2]}
    numpy.testing.assert_array_equal(fits.getdata(managed_file_path), expected_image_pixels)
    assert source_backup_path.read_bytes() == original_source_bytes
    assert (
        registered_file_fingerprint
        == media_file_reading.read_managed_file_identity(
            media_runtime_service.managed_media_paths,
            media_runtime_service.managed_media_paths.build_asset_relative_key("image", "Source", "source.fit"),
        ).encode_file_identity()
    )
    assert asset_row_version == expected_asset_version + 1
    assert (
        read_operation_detail(media_runtime_service, accepted_repair_operation.media_operation_identifier).operation_status_kind
        == "completed"
    )


def test_repair_recreates_missing_asset_directory(media_runtime_factory, isolated_transaction_manager, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    asset_directory_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source")
    (asset_directory_path / "source.fit").unlink()
    asset_directory_path.rmdir()
    source_backup_path = tmp_path / "backup-directory.fit"
    fits.writeto(source_backup_path, numpy.arange(4, dtype=numpy.int16).reshape(2, 2))
    accepted_repair_operation = _submit_repair_request(
        media_runtime_service,
        media_asset_id,
        managed_file_id,
        AssetRepairInput(
            expected_version=expected_asset_version,
            source=HostPathsSource(kind="host_paths", paths=[str(source_backup_path)]),
            idempotency_key="repair-missing-directory",
        ),
    )

    media_operation_runner.media_jobs_by_id[accepted_repair_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

    numpy.testing.assert_array_equal(fits.getdata(asset_directory_path / "source.fit"), fits.getdata(source_backup_path))
    assert (
        read_operation_detail(media_runtime_service, accepted_repair_operation.media_operation_identifier).operation_status_kind
        == "completed"
    )


@pytest.mark.parametrize("interruption_stage_name", ["staged", "published", "committing", "committed"])
def test_real_repair_intent_survives_worker_interruption(
    media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch, interruption_stage_name
):
    class InterruptedRepairError(BaseException):
        """Abort the worker without rolling back persisted transaction state."""

        pass

    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    managed_file_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source") / "source.fit"
    managed_file_path.unlink()
    source_backup_path = tmp_path / "original.fit"
    fits.writeto(source_backup_path, numpy.arange(4, dtype=numpy.int16).reshape(2, 2))
    media_operation_id = _submit_repair_request(
        media_runtime_service,
        media_asset_id,
        managed_file_id,
        AssetRepairInput(
            expected_version=expected_asset_version,
            source=HostPathsSource(kind="host_paths", paths=[str(source_backup_path)]),
            idempotency_key="repair",
        ),
    ).media_operation_identifier

    def stop_repair_worker(*operation_call_arguments, **operation_call_keywords):
        """Raise at the configured persistence boundary."""
        raise InterruptedRepairError

    if interruption_stage_name == "staged":
        monkeypatch.setattr(repair.media_publication_storage, "publish_staged_file", stop_repair_worker)
    elif interruption_stage_name == "published":
        original_update_media_operation = repair.update_media_operation

        def stop_after_publish_write(database_access_session, media_operation_id, operation_column_changes):
            """Flush the publish transaction and abort before commit persistence.

            Args:
                database_access_session: Transaction session owned by the worker write.
                media_operation_id: Repair operation whose phase is updated.
                operation_column_changes: Persisted phase and status fields.

            Returns:
                Result returned by the wrapped update for other phases.
            """
            operation_result_payload = original_update_media_operation(
                database_access_session, media_operation_id, operation_column_changes
            )
            if operation_column_changes.get("phase") == "committing":
                database_access_session.flush()
                raise InterruptedRepairError
            return operation_result_payload

        monkeypatch.setattr(repair, "update_media_operation", stop_after_publish_write)
    elif interruption_stage_name == "committing":
        monkeypatch.setattr(repair, "_commit_repair_record", stop_repair_worker)
    else:
        monkeypatch.setattr(repair, "_finish_management_operation", stop_repair_worker)
    with pytest.raises(InterruptedRepairError):
        media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
    if interruption_stage_name in ("published", "committing"):
        with isolated_transaction_manager.open_read_session() as database_access_session:
            operation_item_record = database_access_session.get(MediaOperationItemRecord, (media_operation_id, 0))
            operation_phase_name = database_access_session.get(MediaOperationRecord, media_operation_id).media_operation_phase
            assert (operation_item_record.media_operation_item_stage, operation_phase_name) == (
                ("staged", "publishing") if interruption_stage_name == "published" else ("published", "committing")
            )
            assert ("published_fingerprint" in operation_item_record.media_operation_item_intent) == (
                interruption_stage_name == "committing"
            )
    monkeypatch.undo()
    recover_startup_operations(media_runtime_service)
    operation_receipt_record = read_operation_detail(media_runtime_service, media_operation_id)
    assert not operation_receipt_record.is_cleanup_pending
    assert operation_receipt_record.operation_status_kind == (
        "blocked" if interruption_stage_name == "staged" else "completed"
    )
    assert media_runtime_service.asset_record_service.read_asset_detail(media_asset_id).asset_row_version == expected_asset_version + (
        interruption_stage_name != "staged"
    )
    assert managed_file_path.exists() == (interruption_stage_name != "staged")
    if interruption_stage_name != "staged":
        with isolated_transaction_manager.open_read_session() as database_access_session:
            managed_file_row = database_access_session.get(ManagedFileRecord, managed_file_id)
            assert managed_file_row.managed_file_size_bytes == managed_file_path.stat().st_size
            assert managed_file_row.managed_file_media_properties == {"array_shape": [2, 2]}
            assert managed_file_row.managed_file_conversion["conversion_method"] == "to_fits"


@pytest.mark.parametrize(
    "expected_array_shape,expected_array_dtype",
    [((2, 3), "int16"), ((3, 2), "int16"), ((2, 2), "uint16"), ((2, 2), "int32"), ((3, 2, 2), "int16")],
)
def test_repair_rejects_layout_mismatch(
    media_runtime_factory, isolated_transaction_manager, tmp_path, expected_array_shape, expected_array_dtype
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    (media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source") / "source.fit").unlink()
    repair_source_path = tmp_path / "wrong.fits"
    fits.writeto(repair_source_path, numpy.zeros(expected_array_shape, dtype=expected_array_dtype))
    with pytest.raises(AstroPhotoError) as caught_operation_failure:
        restore_managed_media_file(
            media_runtime_service,
            media_asset_id,
            managed_file_id,
            _create_repair_input(expected_asset_version, repair_source_path),
        )
    assert caught_operation_failure.value.public_error_details["reason"] == "repair_source_layout_mismatch"
    assert not media_operation_runner.media_jobs_by_id


def test_repair_requires_missing_target_and_confirmation_bound_to_caller_and_source(
    media_runtime_factory, isolated_transaction_manager, tmp_path
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    managed_file_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source") / "source.fit"
    repair_source_path = tmp_path / "new.fits"
    fits.writeto(repair_source_path, numpy.ones((2, 2), dtype=numpy.int16))
    repair_request_data = _create_repair_input(expected_asset_version, repair_source_path)
    with pytest.raises(AstroPhotoError) as caught_operation_failure:
        restore_managed_media_file(media_runtime_service, media_asset_id, managed_file_id, repair_request_data)
    assert caught_operation_failure.value.public_error_details["reason"] == "repair_target_not_missing"
    managed_file_path.unlink()
    repair_preview_result = restore_managed_media_file(media_runtime_service, media_asset_id, managed_file_id, repair_request_data)
    assert repair_preview_result.managed_file_name == "source.fit" and not managed_file_path.exists()
    confirmed_repair_request = repair_request_data.model_copy(
        update={"repair_confirmation_token": repair_preview_result.repair_confirmation_token}
    )
    with pytest.raises(AstroPhotoError) as caught_operation_failure:
        restore_managed_media_file(
            media_runtime_service,
            media_asset_id,
            managed_file_id,
            confirmed_repair_request,
            operation_caller_scope="agent",
        )
    assert caught_operation_failure.value.public_error_details["reason"] == "confirmation_invalid"
    repair_source_path.write_bytes(b"changed")
    with pytest.raises(AstroPhotoError) as caught_operation_failure:
        restore_managed_media_file(media_runtime_service, media_asset_id, managed_file_id, confirmed_repair_request)
    assert caught_operation_failure.value.public_error_details["reason"] == "confirmation_invalid"
    assert not media_operation_runner.media_jobs_by_id


def test_repair_normalizes_ser_and_checks_frame_count(media_runtime_factory, isolated_transaction_manager, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths, asset_media_type="video", managed_file_name="source.ser"
    )
    managed_file_path = media_runtime_service.managed_media_paths.resolve_asset_directory("video", "Source") / "source.ser"
    managed_file_path.unlink()
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        managed_file_row = database_write_transaction.database_write_session.get(ManagedFileRecord, managed_file_id)
        managed_file_row.managed_file_format = "ser"
        managed_file_row.managed_file_sample_type = "uint8"
        managed_file_row.managed_file_bit_depth = 8
        managed_file_row.managed_file_media_properties = {"frame_count": 2, "container": "ser"}
    repair_source_path = tmp_path / "camera.ser"
    repair_request_data = _create_repair_input(expected_asset_version, repair_source_path)
    for matching_file_count in (1, 2):
        ser_file_header = SER_HEADER_FORMAT.pack(SER_MAGIC_SIGNATURE, 0, 0, 0, 2, 2, 8, matching_file_count, b"observer", 0, 0)
        repair_source_path.write_bytes(ser_file_header + bytes(range(matching_file_count * 4)))
        if matching_file_count == 1:
            with pytest.raises(AstroPhotoError) as caught_operation_failure:
                restore_managed_media_file(media_runtime_service, media_asset_id, managed_file_id, repair_request_data)
            assert caught_operation_failure.value.public_error_details["reason"] == "repair_source_layout_mismatch"
    media_operation_id = _submit_repair_request(media_runtime_service, media_asset_id, managed_file_id, repair_request_data)
    media_operation_runner.media_jobs_by_id[media_operation_id.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    assert (
        read_operation_detail(media_runtime_service, media_operation_id.media_operation_identifier).operation_status_kind
        == "completed"
    )
    assert b"observer" not in managed_file_path.read_bytes() and b"observer" in repair_source_path.read_bytes()
    assert managed_file_path.read_bytes()[SER_HEADER_FORMAT.size :] == bytes(range(8))


def test_repair_preserves_sequence_position_and_exclusion(media_runtime_factory, isolated_transaction_manager, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, first_operation_item, second_frame_file_id, expected_asset_version, managed_file_path = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.get(ManagedFileRecord, second_frame_file_id).is_file_excluded = True
    managed_file_path.unlink()
    repair_source_path = tmp_path / "frame.fit"
    fits.writeto(repair_source_path, numpy.ones((2, 2), dtype=numpy.int16))
    media_operation_id = _submit_repair_request(
        media_runtime_service,
        media_asset_id,
        second_frame_file_id,
        _create_repair_input(expected_asset_version, repair_source_path),
    )
    media_operation_runner.media_jobs_by_id[media_operation_id.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    assert (
        read_operation_detail(media_runtime_service, media_operation_id.media_operation_identifier).operation_status_kind
        == "completed"
    )
    with isolated_transaction_manager.open_read_session() as database_access_session:
        managed_file_row = database_access_session.get(ManagedFileRecord, second_frame_file_id)
        assert (
            managed_file_row.media_asset_id == media_asset_id
            and managed_file_row.managed_file_position == 1
            and managed_file_row.is_file_excluded
        )
        assert database_access_session.get(ManagedFileRecord, first_operation_item).managed_file_position == 0


@pytest.mark.parametrize("change_scenario_name", ["source", "target", "replaced_after_publish"])
def test_repair_does_not_accept_changed_source_or_overwrite_another_file(
    media_runtime_factory, isolated_transaction_manager, tmp_path, change_scenario_name
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    managed_file_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source") / "source.fit"
    managed_file_path.unlink()
    repair_source_path = tmp_path / "new.fit"
    fits.writeto(repair_source_path, numpy.ones((2, 2), dtype=numpy.int16))
    media_operation_id = _submit_repair_request(
        media_runtime_service,
        media_asset_id,
        managed_file_id,
        _create_repair_input(expected_asset_version, repair_source_path),
    )
    if change_scenario_name == "replaced_after_publish":
        with (
            mocked_operation_patch.object(repair, "_commit_repair_record", side_effect=KeyboardInterrupt),
            pytest.raises(KeyboardInterrupt),
        ):
            media_operation_runner.media_jobs_by_id[media_operation_id.media_operation_identifier](
                MediaOperationControlState(Event(), Event())
            )
        managed_file_path.write_bytes(b"unrelated")
        recover_startup_operations(media_runtime_service)
    else:
        (repair_source_path if change_scenario_name == "source" else managed_file_path).write_bytes(b"unrelated")
        media_operation_runner.media_jobs_by_id[media_operation_id.media_operation_identifier](
            MediaOperationControlState(Event(), Event())
        )
    assert read_operation_detail(
        media_runtime_service, media_operation_id.media_operation_identifier
    ).operation_status_kind in ("blocked", "failed")
    assert (
        media_runtime_service.asset_record_service.read_asset_detail(media_asset_id).asset_row_version
        == expected_asset_version
    )
    if change_scenario_name == "source":
        assert not managed_file_path.exists()
    else:
        assert managed_file_path.read_bytes() == b"unrelated"
