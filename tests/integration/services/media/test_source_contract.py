"""Verify preview retry contracts and source identity without content hashing."""

from threading import Event

import numpy
import pytest
from PIL import Image
from sqlalchemy import select
from tests.support.media import create_asset_file

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import ManagedFileRecord
from astrophoto.schemas.media import MediaImportInput, RetryImportInput
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.imports.retry import retry_import_operation
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import publication


def test_conversion_retry_reselects_source_without_hashing(media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_file_path = tmp_path / "M31.png"
    Image.fromarray(numpy.arange(16, dtype=numpy.uint16).reshape(4, 4)).save(media_file_path)
    media_import_request = MediaImportInput(
        media_type="image", source={"kind": "host_paths", "paths": [str(media_file_path)]}, notes="original"
    )
    original_preview_plan = build_import_preview(media_runtime_service, media_import_request)
    assert original_preview_plan.is_import_allowed
    media_operation_record = commit_import_plan(
        media_runtime_service, original_preview_plan.import_preview_identifier, "png"
    ).media_operation_identifier

    def report_publication_failure(*operation_call_arguments, **publication_keyword_options):
        """Raise before publication to exercise retry source selection."""
        raise OSError("failed before publication")

    with monkeypatch.context() as pytest_monkeypatch_context:
        pytest_monkeypatch_context.setattr(publication, "publish_asset_stage", report_publication_failure)
        media_operation_runner.media_jobs_by_id[media_operation_record](MediaOperationControlState(Event(), Event()))
    assert read_import_receipt(media_runtime_service, media_operation_record).operation_status_kind == "failed"
    media_runtime_service._import_plans_by_id.clear()
    replacement_import_request = MediaImportInput(
        media_type="image",
        source=media_import_request.import_source_spec,
        retry_for={"operation_id": media_operation_record, "unit_index": 0},
    )
    with pytest.raises(AstroPhotoError):
        build_import_preview(media_runtime_service, replacement_import_request, operation_caller_scope="agent")
    import_preview_plan = build_import_preview(media_runtime_service, replacement_import_request)
    preview_selection_request = {
        "kind": "plan",
        "preview_id": import_preview_plan.import_preview_identifier,
        "indices": [0],
    }
    with pytest.raises(AstroPhotoError) as captured_exception_error:
        build_import_preview(
            media_runtime_service,
            MediaImportInput(
                media_type="image", source=preview_selection_request, retry_for={"operation_id": media_operation_record, "unit_index": 1}
            ),
        )
    assert captured_exception_error.value.public_error_details["reason"] == "retry_target_changed"
    import_preview_plan = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="image", source=preview_selection_request, notes="edited")
    )
    assert (
        media_runtime_service._import_plans_by_id[import_preview_plan.import_preview_identifier]
        .media_import_request.import_retry_target
        == replacement_import_request.import_retry_target
    )
    assert (
        media_runtime_service._import_plans_by_id[import_preview_plan.import_preview_identifier]
        .media_import_request.asset_capture_notes
        == "original"
    )
    retry_import_operation(
        media_runtime_service,
        media_operation_record,
        RetryImportInput(
            unit_indices=[0],
            idempotency_key="second",
            preview_id=import_preview_plan.import_preview_identifier,
        ),
        operation_caller_scope="workbench",
    )
    media_operation_runner.media_jobs_by_id[media_operation_record](MediaOperationControlState(Event(), Event()))
    assert read_import_receipt(media_runtime_service, media_operation_record).created_asset_count == 1
    with isolated_transaction_manager.open_read_session() as database_read_session:
        managed_file_record = database_read_session.scalar(select(ManagedFileRecord))
        assert "source_sha256" not in managed_file_record.managed_file_conversion
        assert set(managed_file_record.managed_file_registered_fingerprint) == {"size_bytes", "modified_ns", "device", "inode"}


def test_library_plan_cannot_change_into_append_or_external_source(media_runtime_factory, isolated_transaction_manager, fixture_fits_probe):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_asset_identifier, _, image_asset_row_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths, asset_display_name="Existing"
    )
    sequence_asset_identifier, _, sequence_asset_row_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths, asset_media_type="sequence", asset_display_name="Ha"
    )
    test_directory_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Existing")
    for source_request_record in [
        {"kind": "host_paths", "paths": [str(test_directory_path / "source.fit")]},
        {"kind": "host_directory", "directory": str(test_directory_path)},
    ]:
        with pytest.raises(AstroPhotoError):
            build_import_preview(media_runtime_service, MediaImportInput(media_type="image", source=source_request_record))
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


def test_palette_is_budgeted_before_expansion(media_runtime_factory, tmp_path, monkeypatch):
    media_runtime_service, _ = media_runtime_factory(RuntimeMediaSettings(max_decoded_bytes=4))
    media_file_path = tmp_path / "palette.png"
    Image.new("P", (8, 8)).save(media_file_path)

    def assert_no_conversion(*operation_call_arguments, **conversion_keyword_options):
        """Fail if preflight attempts to expand palette pixels."""
        pytest.fail("Preflight must not expand pixels")

    monkeypatch.setattr(Image.Image, "convert", assert_no_conversion)
    import_preview_plan = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="image", source={"kind": "host_paths", "paths": [str(media_file_path)]})
    )
    assert (
        not import_preview_plan.is_import_allowed
        and "decoded_memory_limit" in import_preview_plan.import_plan_blocker_messages
    )


def test_calibration_confirmation_rechecks_selection_without_changing_sources(
    media_runtime_factory, isolated_transaction_manager, fixture_fits_probe
):
    from astrophoto.database.models.assets import MediaAssetRecord

    media_runtime_service, _ = media_runtime_factory()
    source_image_paths = []
    for preview_name_value, asset_calibration_state in (("Known", True), ("Other", None)):
        media_asset_identifier, _, asset_row_version = create_asset_file(
            isolated_transaction_manager,
            media_runtime_service.managed_media_paths,
            asset_display_name=preview_name_value,
            managed_file_name=preview_name_value + ".fit",
        )
        with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
            database_write_transaction.database_write_session.get(
                MediaAssetRecord, media_asset_identifier
            ).is_asset_calibrated = asset_calibration_state
        source_image_paths.append({"asset_id": media_asset_identifier, "expected_version": asset_row_version})
    import_preview_plan = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="sequence", source={"kind": "images", "items": source_image_paths})
    )
    assert (
        not import_preview_plan.is_import_allowed
        and "confirm_calibrated" in import_preview_plan.import_plan_blocker_messages
    )
    preview_selection_request = {
        "kind": "plan",
        "preview_id": import_preview_plan.import_preview_identifier,
        "indices": [0, 1],
    }
    confirmed_preview_plan = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="sequence", source=preview_selection_request, is_calibrated=True)
    )
    assert confirmed_preview_plan.is_import_allowed
    assert media_runtime_service.asset_record_service.read_asset_detail(media_asset_identifier).is_asset_calibrated is None


def test_expired_export_target_is_removed(media_runtime_factory, tmp_path):
    from dataclasses import replace
    from datetime import UTC, datetime, timedelta

    from astrophoto.schemas.media import ExportDestinationInput
    from astrophoto.services.media.exports.export import create_export_destination

    media_runtime_service, _ = media_runtime_factory()
    export_directory_request = ExportDestinationInput(directory=str(tmp_path))
    export_destination_token = create_export_destination(
        media_runtime_service, export_directory_request
    ).export_destination_path
    media_runtime_service._export_targets_by_token[export_destination_token] = replace(
        media_runtime_service._export_targets_by_token[export_destination_token], expires_at_utc=datetime.now(UTC) - timedelta(seconds=1)
    )
    fresh_export_destination = create_export_destination(media_runtime_service, export_directory_request)
    assert list(media_runtime_service._export_targets_by_token) == [fresh_export_destination.export_destination_path]


def test_blocked_plan_and_changed_append_version_do_not_schedule(
    media_runtime_factory, isolated_transaction_manager, tmp_path, fixture_fits_probe, monkeypatch
):
    from astrophoto.database.models.assets import MediaAssetRecord
    from astrophoto.services.media.runner import MediaQueueFullError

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

    def report_full_operation_queue(*operation_call_arguments):
        """Raise a full-queue failure when operation submission is attempted."""
        raise MediaQueueFullError

    with monkeypatch.context() as pytest_monkeypatch_context:
        pytest_monkeypatch_context.setattr(media_operation_runner, "submit_media_operation", report_full_operation_queue)
        media_operation_record = commit_import_plan(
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
            media_operation_record,
            RetryImportInput(
                unit_indices=[0],
                preview_id=next_preview_plan.import_preview_identifier,
                idempotency_key="other-version",
            ),
            operation_caller_scope="workbench",
        )
    assert not media_operation_runner.media_jobs_by_id
    assert (
        media_runtime_service.asset_record_service.read_asset_detail(sequence_asset_identifier).asset_file_count
        == 1
    )
