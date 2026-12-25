"""Integration coverage for media import planning, staging, and publication."""

from threading import Event
from unittest.mock import patch

from sqlalchemy import select
from tests.support.media import create_asset_file

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.database.models.assets import AssetSourceRecord, ManagedFileRecord
from astrophoto.schemas.assets import CaptureMetadataInput
from astrophoto.schemas.media import (
    HostPathsSource,
    LibraryImagesSource,
    MediaImportInput,
    PlanSelectionSource,
    SequenceAppendTarget,
    SequenceFrameSource,
)
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_import_receipt, read_operation_detail
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import publication as media_publication_service
from astrophoto.storage.media import reading as media_reading_service


def test_fits_preflight_commit_and_task_receipt_create_one_managed_asset(media_runtime_factory, tmp_path, fixture_fits_probe):
    """Verify that fits preflight commit and task receipt create one managed asset."""
    source_file_path = tmp_path / "M 31.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    library_media_runtime, media_operation_runner = media_runtime_factory()

    import_plan_snapshot = build_import_preview(
        library_media_runtime,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
    )
    assert import_plan_snapshot.import_plan_state == "ready"
    assert import_plan_snapshot.is_import_allowed
    assert import_plan_snapshot.planned_asset_count == 1
    assert import_plan_snapshot.import_plan_item_records[0].stored_file_name == "M 31.fit"

    accepted_operation_receipt = commit_import_plan(
        library_media_runtime, import_plan_snapshot.import_preview_identifier, "import-m31"
    )
    assert accepted_operation_receipt.operation_status_kind == "queued"
    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

    media_operation_receipt = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    )
    assert media_operation_receipt.operation_status_kind == "completed"
    assert media_operation_receipt.created_asset_count == 1
    assert media_operation_receipt.failed_unit_count == 0
    assert media_operation_receipt.remaining_unit_indices == []
    assert media_operation_receipt.created_unit_results[0].asset_media_type == "image"
    assert media_operation_receipt.created_unit_results[0].asset_file_count == 1
    asset_detail_snapshot = library_media_runtime.asset_record_service.read_asset_detail(
        media_operation_receipt.created_unit_results[0].created_asset_identifier
    )
    assert asset_detail_snapshot.asset_display_name == "M 31"
    assert asset_detail_snapshot.asset_file_count == 1
    assert asset_detail_snapshot.asset_origin_kind == "imported"


def test_sequence_import_preserves_one_asset_with_ordered_file_identities(
    media_runtime_factory, isolated_transaction_manager, tmp_path, fixture_fits_probe
):
    """Verify that sequence import preserves one asset with ordered file identities."""
    first_source_file_path = tmp_path / "Light_1.fit"
    second_source_file_path = tmp_path / "Light_2.fit"
    first_source_file_path.write_bytes(b"FIRST-FRAME")
    second_source_file_path.write_bytes(b"SECOND-FRAME")
    library_media_runtime, media_operation_runner = media_runtime_factory()
    import_plan_snapshot = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(first_source_file_path), str(second_source_file_path)]),
            name="Ordered Lights",
            capture_fields=CaptureMetadataInput(captured_at="2026-12-01T23:45:00.123456+08:00"),
            order="explicit",
        ),
    )
    accepted_operation_receipt = commit_import_plan(
        library_media_runtime, import_plan_snapshot.import_preview_identifier, "ordered-sequence"
    )
    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    media_operation_receipt = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    )
    media_asset_id = media_operation_receipt.created_unit_results[0].created_asset_identifier

    with isolated_transaction_manager.open_read_session() as database_read_session:
        managed_operation_rows = list(
            database_read_session.scalars(
                select(ManagedFileRecord)
                .where(ManagedFileRecord.media_asset_id == media_asset_id)
                .order_by(ManagedFileRecord.managed_file_position)
            )
        )
        managed_frame_id = managed_operation_rows[1].managed_file_id
        managed_file_row_records = [
            (
                managed_file_record.managed_file_position,
                managed_file_record.managed_file_original_filename,
                managed_file_record.managed_file_stored_filename,
                managed_file_record.managed_file_registered_fingerprint,
            )
            for managed_file_record in managed_operation_rows
        ]
    asset_detail_snapshot = library_media_runtime.asset_record_service.read_asset_detail(media_asset_id)
    assert media_operation_receipt.created_asset_count == 1
    assert media_operation_receipt.created_unit_results[0].asset_media_type == "sequence"
    sequence_frame_source = SequenceFrameSource(
        kind="sequence_frame",
        asset_id=media_asset_id,
        expected_version=asset_detail_snapshot.asset_row_version,
        file_id=managed_frame_id,
    )
    copied_import_plan = build_import_preview(library_media_runtime, MediaImportInput(media_type="image", source=sequence_frame_source))
    assert "captured_at" not in copied_import_plan.prefill_initial_values.model_dump(
        by_alias=True, exclude_unset=True
    ).get("capture_fields", {})
    revised_import_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="image",
            source=sequence_frame_source,
            capture_fields=CaptureMetadataInput(captured_at="2026-12-02T00:45:00.654321+08:00"),
        ),
    )
    copied_operation_receipt = commit_import_plan(
        library_media_runtime, revised_import_plan.import_preview_identifier, "copy-with-offset"
    )
    media_operation_runner.media_jobs_by_id[copied_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    copied_asset_id = read_import_receipt(
        library_media_runtime, copied_operation_receipt.media_operation_identifier
    ).created_unit_results[0].created_asset_identifier
    assert (
        library_media_runtime.asset_record_service.read_asset_detail(copied_asset_id).captured_at_timestamp
        == "2026-12-01T16:45:00.654321Z"
    )
    assert (
        media_operation_receipt.created_unit_results[0].asset_file_count
        == asset_detail_snapshot.asset_file_count
        == len(managed_operation_rows)
        == 2
    )
    assert [managed_file_position for managed_file_position, _, _, _ in managed_file_row_records] == [0, 1]
    assert [managed_file_original_filename for _, managed_file_original_filename, _, _ in managed_file_row_records] == [
        "Light_1.fit",
        "Light_2.fit",
    ]
    for source_file_path, (_, _, stored_file_name, expected_file_identity) in zip(
        (first_source_file_path, second_source_file_path), managed_file_row_records, strict=True
    ):
        stored_asset_bytes = (
            library_media_runtime.managed_media_paths.resolve_asset_directory("sequence", "Ordered Lights") / stored_file_name
        )
        assert stored_asset_bytes.read_bytes() == source_file_path.read_bytes()
        assert (
            media_reading_service.read_managed_file_identity(
                library_media_runtime.managed_media_paths,
                library_media_runtime.managed_media_paths.build_asset_relative_key("sequence", "Ordered Lights", stored_file_name),
            ).encode_file_identity()
            == expected_file_identity
        )


def test_video_ser_import_registers_one_standardized_file(media_runtime_factory, tmp_path):
    """Verify that video ser import registers one standardized file."""
    import struct

    source_file_path = tmp_path / "capture.ser"
    fits_file_header = struct.pack("<14s7I120sQQ", b"LUCAM-RECORDER", 0, 8, 0, 2, 2, 8, 3, b"observer", 0, 0)
    source_file_path.write_bytes(fits_file_header + bytes(range(12)))
    library_media_runtime, media_operation_runner = media_runtime_factory()
    import_plan_snapshot = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="video",
            source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)]),
            name="Raw Capture",
        ),
    )
    accepted_operation_receipt = commit_import_plan(
        library_media_runtime, import_plan_snapshot.import_preview_identifier, "raw-video"
    )
    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    media_operation_receipt = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    )
    media_asset_id = media_operation_receipt.created_unit_results[0].created_asset_identifier
    asset_detail_snapshot = library_media_runtime.asset_record_service.read_asset_detail(media_asset_id)

    assert media_operation_receipt.created_asset_count == 1
    assert (
        media_operation_receipt.created_unit_results[0].asset_media_type
        == asset_detail_snapshot.asset_media_type
        == "video"
    )
    assert (
        media_operation_receipt.created_unit_results[0].asset_file_count
        == asset_detail_snapshot.asset_file_count
        == 1
    )
    stored_asset_bytes = (
        library_media_runtime.managed_media_paths.resolve_asset_directory("video", "Raw Capture") / "capture.ser"
    ).read_bytes()
    assert stored_asset_bytes[178:] == bytes(range(12)) and stored_asset_bytes[18:22] == bytes(4)
    assert b"observer" not in stored_asset_bytes and source_file_path.read_bytes() == fits_file_header + bytes(range(12))


def test_preflight_rejects_source_changed_before_publication(media_runtime_factory, tmp_path, fixture_fits_probe):
    """Verify that preflight rejects source changed before publication."""
    source_file_path = tmp_path / "Light.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    library_media_runtime, media_operation_runner = media_runtime_factory()
    import_plan_snapshot = build_import_preview(
        library_media_runtime,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
    )
    accepted_operation_receipt = commit_import_plan(
        library_media_runtime, import_plan_snapshot.import_preview_identifier, "changed-source"
    )
    source_file_path.write_bytes(b"replacement")

    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

    media_operation_receipt = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    )
    assert media_operation_receipt.operation_status_kind == "failed"
    assert media_operation_receipt.created_asset_count == 0
    assert media_operation_receipt.failed_unit_count == 1
    assert media_operation_receipt.remaining_unit_indices == []


def test_library_images_copy_prefills_defaults_and_records_provenance(
    media_runtime_factory, isolated_transaction_manager, fixture_fits_probe
):
    """Verify that library images copy prefills defaults and records provenance."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    source_asset_id, managed_file_id, source_row_version = create_asset_file(
        isolated_transaction_manager, library_media_runtime.managed_media_paths
    )

    import_plan_snapshot = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="sequence",
            source=LibraryImagesSource(
                kind="images",
                items=[{"asset_id": source_asset_id, "expected_version": source_row_version}],
            ),
            name="Stack",
        ),
    )

    assert import_plan_snapshot.is_import_allowed
    assert import_plan_snapshot.prefill_initial_values is not None
    assert import_plan_snapshot.prefill_initial_values.default_frame_type == "light"
    assert import_plan_snapshot.prefill_initial_values.default_capture_metadata.exposure_duration_seconds == 300
    assert import_plan_snapshot.prefill_source_records[0].source_asset_identifier == source_asset_id
    accepted_operation_receipt = commit_import_plan(
        library_media_runtime, import_plan_snapshot.import_preview_identifier, "library-copy"
    )
    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    media_operation_receipt = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    )
    copied_asset_id = media_operation_receipt.created_unit_results[0].created_asset_identifier
    assert (
        library_media_runtime.asset_record_service.read_asset_detail(copied_asset_id).asset_origin_kind
        == "library_copy"
    )
    with isolated_transaction_manager.open_read_session() as database_read_session:
        asset_provenance_inputs = list(
            database_read_session.scalars(select(AssetSourceRecord).where(AssetSourceRecord.result_asset_id == copied_asset_id))
        )
        source_record_pairs = [
            (asset_source_record.source_asset_id, asset_source_record.source_file_id) for asset_source_record in asset_provenance_inputs
        ]
    assert len(asset_provenance_inputs) == 1
    assert source_record_pairs[0][0] == source_asset_id


def test_library_copy_reads_once_per_checkpoint_and_checks_each_file(
    media_runtime_factory, isolated_transaction_manager, fixture_fits_probe
):
    """Verify that library copy reads once per checkpoint and checks each file."""
    library_media_runtime, media_operation_runner = media_runtime_factory(RuntimeMediaSettings(import_checkpoint_files=2))
    library_source_requests = []
    for i in range(5):
        media_asset_id, _, asset_row_version = create_asset_file(
            isolated_transaction_manager, library_media_runtime.managed_media_paths, asset_display_name=f"Image{i}", managed_file_name=f"file{i}.fit"
        )
        library_source_requests.append({"asset_id": media_asset_id, "expected_version": asset_row_version})
    library_images_source = LibraryImagesSource(kind="images", items=library_source_requests)
    for source_file_name in ("Original", "Replaced"):
        import_plan_snapshot = build_import_preview(
            library_media_runtime, MediaImportInput(media_type="sequence", source=library_images_source, name=source_file_name)
        )
        assert import_plan_snapshot.is_import_allowed
        media_operation_id = commit_import_plan(
            library_media_runtime, import_plan_snapshot.import_preview_identifier, source_file_name
        ).media_operation_identifier
        if source_file_name == "Replaced":
            (library_media_runtime.managed_media_paths.resolve_asset_directory("image", "Image3") / "file3.fit").write_bytes(
                b"wrong pixels"
            )
        with patch.object(
            isolated_transaction_manager, "open_read_session", wraps=isolated_transaction_manager.open_read_session
        ) as recorded_read_sessions:
            media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
        operation_result_payload = read_import_receipt(library_media_runtime, media_operation_id)
        if source_file_name == "Original":
            # One cancellation read, three bounded source snapshots and no completion reread.
            assert recorded_read_sessions.call_count <= 4
            assert operation_result_payload.created_unit_results[0].asset_file_count == 5
        else:
            assert operation_result_payload.operation_status_kind == "failed"
            assert not library_media_runtime.managed_media_paths.resolve_asset_directory("sequence", source_file_name).exists()


def test_sequence_append_adds_files_to_existing_asset_once(
    media_runtime_factory, isolated_transaction_manager, tmp_path, fixture_fits_probe
):
    """Verify that sequence append adds files to existing asset once."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    sequence_asset_id, managed_file_id, asset_row_version = create_asset_file(
        isolated_transaction_manager,
        library_media_runtime.managed_media_paths,
        asset_media_type="sequence",
        asset_display_name="Ha",
        managed_file_name="Light_1.fit",
    )
    source_file_path = tmp_path / "Light_2.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    import_plan_snapshot = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)]),
            append_to=SequenceAppendTarget(asset_id=sequence_asset_id, expected_version=asset_row_version),
        ),
    )

    assert import_plan_snapshot.is_import_allowed
    assert import_plan_snapshot.planned_asset_count == 0
    assert import_plan_snapshot.sequence_append_target == {
        "asset_id": sequence_asset_id,
        "expected_version": asset_row_version,
        "before_count": 1,
        "added_count": 1,
        "after_count": 2,
    }
    accepted_operation_receipt = commit_import_plan(
        library_media_runtime, import_plan_snapshot.import_preview_identifier, "append-ha"
    )
    pending_append_receipt = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    )
    assert pending_append_receipt.expected_asset_version == asset_row_version
    assert pending_append_receipt.added_file_count is None
    assert pending_append_receipt.asset_file_count is None
    assert pending_append_receipt.asset_row_version is None
    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    media_operation_receipt = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    )
    assert media_operation_receipt.added_file_count == 1
    assert media_operation_receipt.asset_file_count == 2
    assert media_operation_receipt.asset_row_version == asset_row_version + 1
    assert library_media_runtime.asset_record_service.read_asset_detail(sequence_asset_id).asset_file_count == 2


def test_plan_selection_rechecks_only_selected_original_sources(media_runtime_factory, tmp_path, fixture_fits_probe):
    """Verify that plan selection rechecks only selected original sources."""
    first_source_file_path = tmp_path / "Light_1.fit"
    second_source_file_path = tmp_path / "Light_2.fit"
    first_source_file_path.write_bytes(b"FITS-CONTENT")
    second_source_file_path.write_bytes(b"FITS-CONTENT")
    library_media_runtime, media_operation_runner = media_runtime_factory()
    original_import_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(first_source_file_path), str(second_source_file_path)]),
            order="explicit",
        ),
    )

    revised_import_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="sequence",
            source=PlanSelectionSource(
                kind="plan", preview_id=original_import_plan.import_preview_identifier, indices=[1]
            ),
            order="explicit",
        ),
    )

    assert revised_import_plan.is_import_allowed
    assert revised_import_plan.input_file_count == 1
    assert revised_import_plan.import_plan_item_records[0].source_display_name == "Light_2.fit"


def test_append_rollback_keeps_replaced_file(
    media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch, fixture_fits_probe
):
    """Verify that append rollback keeps replaced file."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    media_asset_id, _, asset_row_version = create_asset_file(
        isolated_transaction_manager, library_media_runtime.managed_media_paths, asset_media_type="sequence"
    )
    source_file_paths = [tmp_path / source_file_name for source_file_name in ("a.fit", "b.fit")]
    for source_file_path in source_file_paths:
        source_file_path.write_bytes(b"FITS-CONTENT")
    import_plan_snapshot = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(source_file_path) for source_file_path in source_file_paths]),
            append_to=SequenceAppendTarget(asset_id=media_asset_id, expected_version=asset_row_version),
        ),
    )
    publication_stage_function = media_publication_service.publish_staged_file
    replaced_target_path = library_media_runtime.managed_media_paths.resolve_asset_directory("sequence", "Source") / "a.fit"

    def publish_second_with_replacement(*publish_positional_arguments, **publish_keyword_arguments):
        """Replace a target during publication and fail the second append frame.

        Args:
            *publish_positional_arguments: Positional arguments forwarded to the wrapped publisher.
            **publish_keyword_arguments: Keyword arguments forwarded to the wrapped publisher.
        """
        if publish_keyword_arguments["stored_media_filename"] == "b.fit":
            replaced_target_path.write_bytes(b"externally replaced")
            raise OSError("second publication failed")
        return publication_stage_function(*publish_positional_arguments, **publish_keyword_arguments)

    monkeypatch.setattr(media_publication_service, "publish_staged_file", publish_second_with_replacement)
    accepted_operation_receipt = commit_import_plan(
        library_media_runtime, import_plan_snapshot.import_preview_identifier, "append-replacement"
    )
    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    assert replaced_target_path.read_bytes() == b"externally replaced"
    assert read_operation_detail(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    ).is_cleanup_pending
