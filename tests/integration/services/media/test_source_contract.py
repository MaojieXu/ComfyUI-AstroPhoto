"""Verify preview retry contracts and source identity without content hashing."""

from unittest.mock import patch

import numpy
import pytest
from PIL import Image
from sqlalchemy import select
from tests.support.media import create_asset_file

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.schemas.media import MediaImportInput, RetryImportInput
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.imports.retry import retry_import_operation
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.media.runner import MediaQueueFullError
from astrophoto.storage.media import publication


def test_conversion_retry_reselects_source_without_hashing(media_runtime_factory, isolated_transaction_manager, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_file_path = tmp_path / "M31.png"
    Image.fromarray(numpy.arange(16, dtype=numpy.uint16).reshape(4, 4)).save(media_file_path)
    media_import_request = MediaImportInput(
        media_type="image", source={"kind": "host_paths", "paths": [str(media_file_path)]}, notes="original"
    )
    original_preview_plan = build_import_preview(media_runtime_service, media_import_request)
    assert original_preview_plan.is_import_allowed
    media_operation_id = commit_import_plan(
        media_runtime_service, original_preview_plan.import_preview_identifier, "png"
    ).media_operation_identifier

    with patch.object(publication, "publish_asset_stage", side_effect=OSError("failed before publication")):
        media_operation_runner.run_queued_operation(media_operation_id)
    assert read_import_receipt(media_runtime_service, media_operation_id).operation_status_kind == "failed"
    media_runtime_service._import_plans_by_id.clear()
    replacement_import_request = MediaImportInput(
        media_type="image",
        source=media_import_request.import_source_spec,
        retry_for={"operation_id": media_operation_id, "unit_index": 0},
    )
    with pytest.raises(AstroPhotoError):
        build_import_preview(media_runtime_service, replacement_import_request, operation_caller_scope="agent")
    import_preview_plan = build_import_preview(media_runtime_service, replacement_import_request)
    preview_selection_request = {
        "kind": "plan",
        "preview_id": import_preview_plan.import_preview_identifier,
        "indices": [0],
    }
    with pytest.raises(AstroPhotoError) as retry_target_error:
        build_import_preview(
            media_runtime_service,
            MediaImportInput(
                media_type="image", source=preview_selection_request, retry_for={"operation_id": media_operation_id, "unit_index": 1}
            ),
        )
    assert retry_target_error.value.public_error_details["reason"] == "retry_target_changed"
    selected_preview_plan = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="image", source=preview_selection_request, notes="edited")
    )
    selected_plan_snapshot = media_runtime_service._import_plans_by_id[selected_preview_plan.import_preview_identifier]
    selected_import_request = selected_plan_snapshot.media_import_request
    assert selected_import_request.import_retry_target == replacement_import_request.import_retry_target
    assert selected_import_request.asset_capture_notes == "original"
    retry_import_operation(
        media_runtime_service,
        media_operation_id,
        RetryImportInput(
            unit_indices=[0],
            idempotency_key="second",
            preview_id=selected_preview_plan.import_preview_identifier,
        ),
        operation_caller_scope="workbench",
    )
    media_operation_runner.run_queued_operation(media_operation_id)
    assert read_import_receipt(media_runtime_service, media_operation_id).created_asset_count == 1
    with isolated_transaction_manager.open_read_session() as database_read_session:
        managed_file_record = database_read_session.scalar(select(ManagedFileRecord))
        assert "source_sha256" not in managed_file_record.managed_file_conversion
        assert set(managed_file_record.managed_file_registered_fingerprint) == {
            image_part_prefix + identity_field_name
            for image_part_prefix in ("", "metadata_", "chunk_")
            for identity_field_name in ("size_bytes", "modified_ns", "device", "inode")
        }


def test_library_plan_cannot_change_into_append_or_external_source(media_runtime_factory, isolated_transaction_manager, fixture_fits_probe):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_identifier, _, image_asset_row_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths, asset_display_name="Existing"
    )
    sequence_asset_identifier, _, sequence_asset_row_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths, asset_media_type="sequence", asset_display_name="Ha"
    )
    managed_image_directory = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Existing")
    for source_request_record in [
        {"kind": "host_paths", "paths": [str(managed_image_directory / "source.zarr")]},
        {"kind": "host_directory", "directory": str(managed_image_directory)},
    ]:
        with pytest.raises(AstroPhotoError) as managed_source_error:
            build_import_preview(media_runtime_service, MediaImportInput(media_type="image", source=source_request_record))
        assert managed_source_error.value.public_error_details == {"reason": "invalid_external_source"}
    import_preview_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(
            media_type="sequence",
            source={"kind": "images", "items": [{"asset_id": media_asset_identifier, "expected_version": image_asset_row_version}]},
        ),
    )
    with pytest.raises(AstroPhotoError):
        build_import_preview(
            media_runtime_service,
            MediaImportInput(
                media_type="sequence",
                source={
                    "kind": "plan",
                    "preview_id": import_preview_plan.import_preview_identifier,
                    "indices": [0],
                },
                append_to={"asset_id": sequence_asset_identifier, "expected_version": sequence_asset_row_version},
            ),
        )
    assert not media_operation_runner.media_jobs_by_id


def test_palette_is_budgeted_before_expansion(empty_query_media_factory, tmp_path, monkeypatch):
    media_runtime_service, _ = empty_query_media_factory(RuntimeMediaSettings(max_decoded_bytes=4))
    media_file_path = tmp_path / "palette.png"
    Image.new("P", (8, 8)).save(media_file_path)

    def assert_no_conversion(*operation_call_arguments, **conversion_keyword_options):
        """Fail if preflight attempts to expand palette pixels."""
        pytest.fail("Preflight must not expand pixels")

    monkeypatch.setattr(Image.Image, "convert", assert_no_conversion)
    import_preview_plan = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="image", source={"kind": "host_paths", "paths": [str(media_file_path)]})
    )
    assert not import_preview_plan.is_import_allowed and "decoded_memory_limit" in import_preview_plan.import_plan_blocker_messages


def test_calibration_confirmation_rechecks_selection_without_changing_sources(
    media_runtime_factory, isolated_transaction_manager, fixture_fits_probe
):
    media_runtime_service, _ = media_runtime_factory()
    source_image_references = []
    for source_asset_name, asset_calibration_state in (("Known", True), ("Other", None)):
        media_asset_identifier, _, asset_row_version = create_asset_file(
            isolated_transaction_manager,
            media_runtime_service.managed_media_paths,
            asset_display_name=source_asset_name,
            managed_file_name=source_asset_name + ".fit",
        )
        with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
            database_write_transaction.database_write_session.get(
                MediaAssetRecord, media_asset_identifier
            ).is_asset_calibrated = asset_calibration_state
        source_image_references.append({"asset_id": media_asset_identifier, "expected_version": asset_row_version})
    import_preview_plan = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="sequence", source={"kind": "images", "items": source_image_references})
    )
    assert not import_preview_plan.is_import_allowed and "confirm_calibrated" in import_preview_plan.import_plan_blocker_messages
    preview_selection_request = {
        "kind": "plan",
        "preview_id": import_preview_plan.import_preview_identifier,
        "indices": [0, 1],
    }
    confirmed_preview_plan = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="sequence", source=preview_selection_request, is_calibrated=True)
    )
    assert confirmed_preview_plan.is_import_allowed
    assert [
        media_runtime_service.asset_record_service.read_asset_detail(source_image_reference["asset_id"]).is_asset_calibrated
        for source_image_reference in source_image_references
    ] == [True, None]


def test_library_prefill_distinguishes_shared_values_from_sequence_compatibility(media_runtime_factory, isolated_transaction_manager):
    """Retain zeros, omit differing capture times and notes, and reject mismatched gain."""
    media_runtime_service, _ = media_runtime_factory()
    source_image_references = []
    for source_image_index in range(2):
        source_asset_id, _, source_row_version = create_asset_file(
            isolated_transaction_manager, media_runtime_service.managed_media_paths, asset_display_name=f"Master{source_image_index}"
        )
        with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
            source_asset_record = database_write_transaction.database_write_session.get(MediaAssetRecord, source_asset_id)
            source_asset_record.media_asset_role = "master"
            source_asset_record.media_asset_gain = 0
            source_asset_record.media_asset_offset = 5
            source_asset_record.media_asset_iso = 800
            source_asset_record.sensor_temperature_celsius = -10
            source_asset_record.sensor_binning_factor = 2
            source_asset_record.focal_length_mm = 500
            source_asset_record.lens_aperture_number = 5
            source_asset_record.captured_at_utc = f"2026-12-01T00:00:0{source_image_index}.000000Z"
            source_asset_record.media_asset_notes = f"Note {source_image_index}"
        source_image_references.append({"asset_id": source_asset_id, "expected_version": source_row_version})
    sequence_import_request = MediaImportInput(media_type="sequence", source={"kind": "images", "items": source_image_references})
    sequence_preview_plan = build_import_preview(media_runtime_service, sequence_import_request)
    assert sequence_preview_plan.is_import_allowed
    assert sequence_preview_plan.prefill_initial_values.model_dump(by_alias=True) == {
        "frame_type": "light",
        "is_calibrated": False,
        "capture_fields": {
            "target": "M31",
            "exposure_s": 300,
            "gain": 0,
            "offset": 5,
            "iso": 800,
            "temperature_c": -10,
            "bin": 2,
            "focal_length_mm": 500,
            "f_number": 5,
        },
    }
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.get(MediaAssetRecord, source_image_references[1]["asset_id"]).media_asset_gain = 1
    with pytest.raises(AstroPhotoError) as source_configuration_error:
        build_import_preview(media_runtime_service, sequence_import_request)
    assert source_configuration_error.value.public_error_details == {"reason": "configuration_conflict"}


def test_expired_export_target_is_removed(database_free_media_factory, tmp_path):
    from dataclasses import replace
    from datetime import UTC, datetime, timedelta

    from astrophoto.schemas.media import ExportDestinationInput
    from astrophoto.services.media.exports.export import create_export_destination

    media_runtime_service, _ = database_free_media_factory()
    export_directory_request = ExportDestinationInput(directory=str(tmp_path))
    export_destination_token = create_export_destination(media_runtime_service, export_directory_request).export_authorization_token
    media_runtime_service._export_targets_by_token[export_destination_token] = replace(
        media_runtime_service._export_targets_by_token[export_destination_token], expires_at_utc=datetime.now(UTC) - timedelta(seconds=1)
    )
    fresh_export_destination = create_export_destination(media_runtime_service, export_directory_request)
    assert list(media_runtime_service._export_targets_by_token) == [fresh_export_destination.export_authorization_token]


def test_blocked_plan_and_changed_append_version_do_not_schedule(
    media_runtime_factory, isolated_transaction_manager, tmp_path, fixture_fits_probe
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    sequence_asset_identifier, _, asset_row_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths, asset_media_type="sequence", asset_display_name="Ha"
    )
    media_file_path = tmp_path / "frame.fit"
    media_file_path.write_bytes(b"original")
    media_import_request = MediaImportInput(
        media_type="sequence",
        source={"kind": "host_paths", "paths": [str(media_file_path)]},
        append_to={"asset_id": sequence_asset_identifier, "expected_version": asset_row_version},
    )
    import_preview_plan = build_import_preview(media_runtime_service, media_import_request)

    with patch.object(media_operation_runner, "submit_media_operation", side_effect=MediaQueueFullError):
        media_operation_id = commit_import_plan(
            media_runtime_service, import_preview_plan.import_preview_identifier, "first-append"
        ).media_operation_identifier
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.get(MediaAssetRecord, sequence_asset_identifier).asset_row_version += 1
    next_preview_plan = build_import_preview(
        media_runtime_service,
        media_import_request.model_copy(
            update={
                "append_target_sequence": media_import_request.append_target_sequence.model_copy(
                    update={"expected_asset_version": asset_row_version + 1}
                )
            }
        ),
    )
    with pytest.raises(AstroPhotoError):
        retry_import_operation(
            media_runtime_service,
            media_operation_id,
            RetryImportInput(
                unit_indices=[0],
                preview_id=next_preview_plan.import_preview_identifier,
                idempotency_key="other-version",
            ),
            operation_caller_scope="workbench",
        )
    assert not media_operation_runner.media_jobs_by_id
    assert media_runtime_service.asset_record_service.read_asset_detail(sequence_asset_identifier).asset_file_count == 1
