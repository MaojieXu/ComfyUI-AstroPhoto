"""Integration coverage for restoring missing managed media files."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch as mocked_operation_patch

import numpy
import pytest
import tifffile
from astropy.io import fits
from tests.support.media import (
    create_asset_file,
    create_two_frame_sequence,
    mark_media_operation_unconfirmed,
    measure_image_bytes,
    read_fixture_pixels,
    remove_fixture_image,
)

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.database.models.media_operations import MediaOperationItemRecord, MediaOperationRecord
from astrophoto.schemas.media import AssetRepairInput, HostPathsSource
from astrophoto.services.media import repair
from astrophoto.services.media.decoding.formats import SER_MAGIC_SIGNATURE
from astrophoto.services.media.decoding.ser import SER_HEADER_FORMAT
from astrophoto.services.media.receipts import read_operation_detail
from astrophoto.services.media.recovery.startup import recover_startup_operations
from astrophoto.services.media.repair import restore_managed_media_file
from astrophoto.storage.media import reading as media_file_reading


def _create_missing_image(isolated_transaction_manager, media_runtime_service) -> tuple[int, int, int, Path]:
    """Leave the registered image and its directory in place after removing only the file.

    Args:
        isolated_transaction_manager: Database for this repair test.
        media_runtime_service: Library containing the image.

    Returns:
        Asset ID, file ID, starting version and missing managed path.
    """
    managed_media_paths = media_runtime_service.managed_media_paths
    media_asset_id, managed_file_id, expected_asset_version = create_asset_file(isolated_transaction_manager, managed_media_paths)
    managed_file_path = managed_media_paths.resolve_asset_directory("image", "Source") / "source.zarr"
    remove_fixture_image(managed_file_path)
    return media_asset_id, managed_file_id, expected_asset_version, managed_file_path


def _create_repair_input(expected_asset_version: int, repair_source_path: Path) -> AssetRepairInput:
    """Build an unconfirmed repair request for one managed file.

    Args:
        expected_asset_version: Asset version required by the repair.
        repair_source_path: Host source path selected for the repair.

    Returns:
        Unconfirmed repair request with a stable idempotency key.
    """
    return AssetRepairInput(
        expected_version=expected_asset_version,
        source=HostPathsSource(kind="host_paths", paths=[str(repair_source_path)]),
        idempotency_key="repair",
    )


def _submit_repair_request(media_runtime_service, media_asset_id: int, managed_file_id: int, repair_request_data: AssetRepairInput) -> int:
    """Preview a repair request and submit it with the issued confirmation.

    Args:
        media_runtime_service: Runtime owning the repair service.
        media_asset_id: Asset containing the missing managed file.
        managed_file_id: File to restore.
        repair_request_data: Unconfirmed repair request.

    Returns:
        ID of the operation queued after confirmation.
    """
    repair_preview_result = restore_managed_media_file(media_runtime_service, media_asset_id, managed_file_id, repair_request_data)
    confirmed_repair_request = repair_request_data.model_copy(
        update={"repair_confirmation_token": repair_preview_result.repair_confirmation_token}
    )
    accepted_repair_operation = restore_managed_media_file(media_runtime_service, media_asset_id, managed_file_id, confirmed_repair_request)
    return accepted_repair_operation.media_operation_identifier


def test_repair_converts_tiff_and_registers_new_identity_for_same_file_id(media_runtime_factory, isolated_transaction_manager, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version, managed_file_path = _create_missing_image(
        isolated_transaction_manager, media_runtime_service
    )
    source_backup_path = tmp_path / "different.tiff"
    expected_image_pixels = numpy.arange(4, dtype=numpy.int16).reshape(2, 2)
    tifffile.imwrite(source_backup_path, expected_image_pixels)
    original_source_bytes = source_backup_path.read_bytes()
    repair_operation_id = _submit_repair_request(
        media_runtime_service, media_asset_id, managed_file_id, _create_repair_input(expected_asset_version, source_backup_path)
    )

    with mocked_operation_patch.object(
        media_runtime_service.database_transaction_manager,
        "open_write_transaction",
        wraps=media_runtime_service.database_transaction_manager.open_write_transaction,
    ) as write_transaction_calls:
        media_operation_runner.run_queued_operation(repair_operation_id)
    assert write_transaction_calls.call_count == 5  # Staging, staged, published, business commit, completion.

    with isolated_transaction_manager.open_read_session() as database_access_session:
        media_asset_record = database_access_session.get(MediaAssetRecord, media_asset_id)
        managed_file_record = database_access_session.get(ManagedFileRecord, managed_file_id)
        asset_row_version = media_asset_record.asset_row_version
        registered_file_fingerprint = dict(managed_file_record.managed_file_registered_fingerprint)
        assert managed_file_record.managed_file_size_bytes == measure_image_bytes(managed_file_path)
        assert managed_file_record.managed_file_conversion["source_format"] == "tiff"
        assert managed_file_record.managed_file_media_properties["array_shape"] == [2, 2, 1]
    numpy.testing.assert_array_equal(read_fixture_pixels(managed_file_path)[:, :, 0], expected_image_pixels)
    assert source_backup_path.read_bytes() == original_source_bytes
    assert (
        registered_file_fingerprint
        == media_file_reading.read_managed_file_identity(
            media_runtime_service.managed_media_paths,
            media_runtime_service.managed_media_paths.build_asset_relative_key("image", "Source", "source.zarr"),
        ).encode_file_identity()
    )
    assert asset_row_version == expected_asset_version + 1
    assert read_operation_detail(media_runtime_service, repair_operation_id).operation_status_kind == "completed"


def test_repair_recreates_missing_asset_directory(media_runtime_factory, isolated_transaction_manager, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version, managed_file_path = _create_missing_image(
        isolated_transaction_manager, media_runtime_service
    )
    managed_file_path.parent.rmdir()
    source_backup_path = tmp_path / "backup-directory.fit"
    fits.writeto(source_backup_path, numpy.arange(4, dtype=numpy.int16).reshape(2, 2))
    repair_operation_id = _submit_repair_request(
        media_runtime_service, media_asset_id, managed_file_id, _create_repair_input(expected_asset_version, source_backup_path)
    )

    media_operation_runner.run_queued_operation(repair_operation_id)

    numpy.testing.assert_array_equal(read_fixture_pixels(managed_file_path)[:, :, 0], fits.getdata(source_backup_path))
    assert read_operation_detail(media_runtime_service, repair_operation_id).operation_status_kind == "completed"


@pytest.mark.parametrize("interruption_stage_name", ["staged", "published", "committing", "unconfirmed", "committed"])
def test_real_repair_intent_survives_worker_interruption(
    media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch, interruption_stage_name
):
    class InterruptedRepairError(BaseException):
        """Abort the worker without rolling back persisted transaction state."""

    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version, managed_file_path = _create_missing_image(
        isolated_transaction_manager, media_runtime_service
    )
    source_backup_path = tmp_path / "original.fit"
    fits.writeto(source_backup_path, numpy.arange(4, dtype=numpy.int16).reshape(2, 2))
    media_operation_id = _submit_repair_request(
        media_runtime_service, media_asset_id, managed_file_id, _create_repair_input(expected_asset_version, source_backup_path)
    )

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
            updated_operation_record = original_update_media_operation(
                database_access_session, media_operation_id, operation_column_changes
            )
            if operation_column_changes.get("phase") == "committing":
                database_access_session.flush()
                raise InterruptedRepairError
            return updated_operation_record

        monkeypatch.setattr(repair, "update_media_operation", stop_after_publish_write)
    elif interruption_stage_name in ("committing", "unconfirmed"):
        monkeypatch.setattr(repair, "_commit_repair_record", stop_repair_worker)
    else:
        monkeypatch.setattr(repair, "_finish_management_operation", stop_repair_worker)
    with pytest.raises(InterruptedRepairError):
        media_operation_runner.run_queued_operation(media_operation_id)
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
    if interruption_stage_name == "unconfirmed":
        mark_media_operation_unconfirmed(media_runtime_service, media_operation_id)
    media_runtime_service, _ = media_runtime_factory()
    recover_startup_operations(media_runtime_service)
    recovered_operation_detail = read_operation_detail(media_runtime_service, media_operation_id)
    assert not recovered_operation_detail.is_cleanup_pending
    is_repair_published = interruption_stage_name != "staged"
    assert recovered_operation_detail.operation_status_kind == ("completed" if is_repair_published else "blocked")
    assert media_runtime_service.asset_record_service.read_asset_detail(media_asset_id).asset_row_version == (
        expected_asset_version + int(is_repair_published)
    )
    assert managed_file_path.exists() == is_repair_published
    if is_repair_published:
        numpy.testing.assert_array_equal(read_fixture_pixels(managed_file_path)[:, :, 0], fits.getdata(source_backup_path))
        with isolated_transaction_manager.open_read_session() as database_access_session:
            managed_file_row = database_access_session.get(ManagedFileRecord, managed_file_id)
            assert managed_file_row.managed_file_size_bytes == measure_image_bytes(managed_file_path)
            assert (
                managed_file_row.managed_file_registered_fingerprint
                == media_file_reading.read_authorized_source_identity(
                    managed_file_path, is_single_link_required=True
                ).encode_file_identity()
            )
            assert managed_file_row.managed_file_media_properties["array_shape"] == [2, 2, 1]
            assert managed_file_row.managed_file_conversion["conversion_method"] == "blosc_bitshuffle_lz4"


@pytest.mark.parametrize(
    "source_array_shape,source_array_dtype",
    [((2, 3), "int16"), ((3, 2), "int16"), ((2, 2), "uint16"), ((2, 2), "int32"), ((3, 2, 2), "int16")],
)
def test_repair_rejects_layout_mismatch(
    media_runtime_factory, isolated_transaction_manager, tmp_path, source_array_shape, source_array_dtype
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version, _ = _create_missing_image(isolated_transaction_manager, media_runtime_service)
    repair_source_path = tmp_path / "wrong.fits"
    fits.writeto(repair_source_path, numpy.zeros(source_array_shape, dtype=source_array_dtype))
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
    managed_file_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source") / "source.zarr"
    repair_source_path = tmp_path / "new.fits"
    fits.writeto(repair_source_path, numpy.ones((2, 2), dtype=numpy.int16))
    repair_request_data = _create_repair_input(expected_asset_version, repair_source_path)
    with pytest.raises(AstroPhotoError) as caught_operation_failure:
        restore_managed_media_file(media_runtime_service, media_asset_id, managed_file_id, repair_request_data)
    assert caught_operation_failure.value.public_error_details["reason"] == "repair_target_not_missing"
    remove_fixture_image(managed_file_path)
    repair_preview_result = restore_managed_media_file(media_runtime_service, media_asset_id, managed_file_id, repair_request_data)
    assert repair_preview_result.managed_file_name == "source.zarr" and not managed_file_path.exists()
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


@pytest.mark.parametrize("is_probed_frame_count_unknown,source_frame_count", [(False, 1), (False, 2), (True, 1), (True, 2)])
def test_repair_normalizes_ser_and_checks_frame_count(
    media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch, is_probed_frame_count_unknown, source_frame_count
):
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
    ser_header_bytes = SER_HEADER_FORMAT.pack(SER_MAGIC_SIGNATURE, 0, 0, 0, 2, 2, 8, source_frame_count, b"observer", 0, 0)
    repair_source_path.write_bytes(ser_header_bytes + bytes(range(source_frame_count * 4)))
    if is_probed_frame_count_unknown:
        # Only the probe lacks a count. The real converter still reads the complete stream.
        source_video_probe = repair.decoding.probe_media_input(repair_source_path, "video")
        source_video_facts = source_video_probe.media_probe_facts
        unknown_count_facts = replace(
            source_video_facts, media_format_properties={**source_video_facts.media_format_properties, "frame_count": 0}
        )
        monkeypatch.setattr(
            repair.decoding, "probe_media_input", lambda *_: replace(source_video_probe, media_probe_facts=unknown_count_facts)
        )
    elif source_frame_count == 1:
        with pytest.raises(AstroPhotoError) as layout_mismatch_error:
            restore_managed_media_file(media_runtime_service, media_asset_id, managed_file_id, repair_request_data)
        assert layout_mismatch_error.value.public_error_details["reason"] == "repair_source_layout_mismatch"
        assert not media_operation_runner.media_jobs_by_id
        return
    repair_operation_id = _submit_repair_request(media_runtime_service, media_asset_id, managed_file_id, repair_request_data)
    media_operation_runner.run_queued_operation(repair_operation_id)
    repair_operation_detail = read_operation_detail(media_runtime_service, repair_operation_id)
    if source_frame_count == 1:
        assert repair_operation_detail.operation_status_kind == "failed"
        assert repair_operation_detail.operation_error_record.failure_reason_code == "repair_source_layout_mismatch"
        assert not managed_file_path.exists()
        return
    assert repair_operation_detail.operation_status_kind == "completed"
    restored_ser_bytes = managed_file_path.read_bytes()
    assert b"observer" not in restored_ser_bytes and b"observer" in repair_source_path.read_bytes()
    assert restored_ser_bytes[SER_HEADER_FORMAT.size :] == bytes(range(8))


@pytest.mark.parametrize("should_interrupt_cleanup", [False, True])
def test_repair_rejects_failed_registration_and_removes_its_publication(
    media_runtime_factory, isolated_transaction_manager, tmp_path, should_interrupt_cleanup
):
    """Rollback only the repair's own file, including after interrupted stage removal."""
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version, managed_file_path = _create_missing_image(
        isolated_transaction_manager, media_runtime_service
    )
    repair_source_path = tmp_path / "backup.fit"
    fits.writeto(repair_source_path, numpy.ones((2, 2), dtype=numpy.int16))
    repair_operation_id = _submit_repair_request(
        media_runtime_service, media_asset_id, managed_file_id, _create_repair_input(expected_asset_version, repair_source_path)
    )
    with (
        mocked_operation_patch.object(repair, "_commit_repair_record", side_effect=OSError("registration failed")),
        mocked_operation_patch.object(
            repair.media_deletion_storage,
            "remove_staged_file",
            wraps=repair.media_deletion_storage.remove_staged_file,
            side_effect=OSError("cleanup failed") if should_interrupt_cleanup else None,
        ) as cleanup_removal_mock,
    ):
        media_operation_runner.run_queued_operation(repair_operation_id)
    cleanup_removal_mock.assert_called_once()
    cleanup_stage_key = cleanup_removal_mock.call_args.args[1]
    failed_operation_detail = read_operation_detail(media_runtime_service, repair_operation_id)
    assert failed_operation_detail.operation_status_kind == "failed"
    assert failed_operation_detail.is_cleanup_pending == should_interrupt_cleanup
    assert (
        repair.media_deletion_storage.has_staged_file(media_runtime_service.managed_media_paths, cleanup_stage_key)
        == should_interrupt_cleanup
    )
    if should_interrupt_cleanup:
        media_runtime_service, _ = media_runtime_factory(media_runtime_service.media_runtime_settings)
        recover_startup_operations(media_runtime_service)
        recovered_operation_detail = read_operation_detail(media_runtime_service, repair_operation_id)
        assert recovered_operation_detail.operation_status_kind == "blocked" and not recovered_operation_detail.is_cleanup_pending
        assert not repair.media_deletion_storage.has_staged_file(media_runtime_service.managed_media_paths, cleanup_stage_key)
    assert not managed_file_path.exists() and repair_source_path.is_file()
    assert media_runtime_service.asset_record_service.read_asset_detail(media_asset_id).asset_row_version == expected_asset_version


def test_repair_preserves_sequence_position_and_exclusion(media_runtime_factory, isolated_transaction_manager, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, first_frame_file_id, second_frame_file_id, expected_asset_version, managed_file_path = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.get(ManagedFileRecord, second_frame_file_id).is_file_excluded = True
    remove_fixture_image(managed_file_path)
    repair_source_path = tmp_path / "frame.fit"
    fits.writeto(repair_source_path, numpy.ones((2, 2), dtype=numpy.int16))
    repair_operation_id = _submit_repair_request(
        media_runtime_service,
        media_asset_id,
        second_frame_file_id,
        _create_repair_input(expected_asset_version, repair_source_path),
    )
    media_operation_runner.run_queued_operation(repair_operation_id)
    assert read_operation_detail(media_runtime_service, repair_operation_id).operation_status_kind == "completed"
    with isolated_transaction_manager.open_read_session() as database_access_session:
        managed_file_row = database_access_session.get(ManagedFileRecord, second_frame_file_id)
        assert (
            managed_file_row.media_asset_id == media_asset_id
            and managed_file_row.managed_file_position == 1
            and managed_file_row.is_file_excluded
        )
        assert database_access_session.get(ManagedFileRecord, first_frame_file_id).managed_file_position == 0


@pytest.mark.parametrize("change_scenario_name", ["source", "target", "replaced_after_publish"])
def test_repair_does_not_accept_changed_source_or_overwrite_another_file(
    media_runtime_factory, isolated_transaction_manager, tmp_path, change_scenario_name
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_id, managed_file_id, expected_asset_version, managed_file_path = _create_missing_image(
        isolated_transaction_manager, media_runtime_service
    )
    repair_source_path = tmp_path / "new.fit"
    fits.writeto(repair_source_path, numpy.ones((2, 2), dtype=numpy.int16))
    repair_operation_id = _submit_repair_request(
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
            media_operation_runner.run_queued_operation(repair_operation_id)
        (managed_file_path / "c.0.0.0").write_bytes(b"unrelated")
        media_runtime_service, _ = media_runtime_factory(media_runtime_service.media_runtime_settings)
        recover_startup_operations(media_runtime_service)
    else:
        (repair_source_path if change_scenario_name == "source" else managed_file_path).write_bytes(b"unrelated")
        media_operation_runner.run_queued_operation(repair_operation_id)
    assert read_operation_detail(media_runtime_service, repair_operation_id).operation_status_kind in ("blocked", "failed")
    assert media_runtime_service.asset_record_service.read_asset_detail(media_asset_id).asset_row_version == expected_asset_version
    if change_scenario_name == "source":
        assert not managed_file_path.exists()
    elif change_scenario_name == "replaced_after_publish":
        assert (managed_file_path / "c.0.0.0").read_bytes() == b"unrelated"
    else:
        assert managed_file_path.read_bytes() == b"unrelated"
