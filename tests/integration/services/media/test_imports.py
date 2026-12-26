"""Integration coverage for media import planning, staging, and publication."""

from unittest.mock import patch

import pytest
from sqlalchemy import select
from tests.support.media import create_asset_file, read_fixture_pixels

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.core.errors.exceptions import WriteUnconfirmedError
from astrophoto.database.connection import transactions
from astrophoto.database.models.assets import AssetSourceRecord, ManagedFileRecord, MediaAssetRecord
from astrophoto.schemas.assets import CaptureMetadataInput
from astrophoto.schemas.media import (
    HostPathsSource,
    LibraryImagesSource,
    MediaImportInput,
    PlanSelectionSource,
    SequenceAppendTarget,
    SequenceFrameSource,
)
from astrophoto.services.media.decoding.ser import SER_HEADER_FORMAT
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_import_receipt, read_operation_detail
from astrophoto.storage.media import publication as media_publication_service
from astrophoto.storage.media import reading as media_reading_service


def test_fits_preflight_commit_and_task_receipt_create_one_managed_asset(media_runtime_factory, tmp_path, fixture_fits_probe):
    """Verify that fits preflight commit and task receipt create one managed asset."""
    source_file_path = tmp_path / "M 31.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    library_media_runtime, media_operation_runner = media_runtime_factory()

    import_preview_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="image",
            source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)]),
            role="master",
            is_calibrated=None,
            capture_fields=CaptureMetadataInput(
                target="M31",
                captured_at=None,
                exposure_s=120,
                gain=0,
                offset=5,
                iso=800,
                temperature_c=-10,
                bin=2,
                focal_length_mm=500,
                f_number=5,
            ),
        ),
    )
    assert import_preview_plan.import_plan_state == "ready"
    assert import_preview_plan.is_import_allowed
    assert import_preview_plan.planned_asset_count == 1
    assert import_preview_plan.import_plan_item_records[0].stored_file_name == "M 31.zarr"

    accepted_operation_receipt = commit_import_plan(library_media_runtime, import_preview_plan.import_preview_identifier, "import-m31")
    assert accepted_operation_receipt.operation_status_kind == "queued"
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    media_operation_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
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
    assert asset_detail_snapshot.is_asset_calibrated is None
    assert asset_detail_snapshot.capture_metadata_record.model_dump(by_alias=True) == {
        "target": "M31",
        "exposure_s": 120,
        "gain": 0,
        "offset": 5,
        "iso": 800,
        "temperature_c": -10,
        "bin": 2,
        "focal_length_mm": 500,
        "f_number": 5,
    }


@pytest.mark.parametrize(
    ("import_media_type", "import_asset_role", "expected_calibration_state"),
    [("image", "master", True), ("sequence", "capture", False)],
)
def test_lost_registration_acknowledgement_preserves_committed_files(
    media_runtime_factory, tmp_path, fixture_fits_probe, monkeypatch, import_media_type, import_asset_role, expected_calibration_state
):
    """Keep committed files and the matching asset row when registration loses its acknowledgement."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    source_file_path = tmp_path / "Light.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    import_preview_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type=import_media_type,
            source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)]),
            role=import_asset_role,
        ),
    )
    media_operation_id = commit_import_plan(
        library_media_runtime, import_preview_plan.import_preview_identifier, "lost-registration"
    ).media_operation_identifier
    commit_database_write = transactions._commit_write_transaction
    committed_asset_ids = []

    def commit_without_registration_reply(database_write_transaction):
        """Drop replies carrying the registered asset ID after the actual commit.

        Args:
            database_write_transaction: Test transaction with its operation reconciliation key.
        """
        commit_database_write(database_write_transaction)
        write_receipt_reference = database_write_transaction.write_receipt_reference or {}
        if write_receipt_reference.get("operation_id") == media_operation_id and "resource_id" in write_receipt_reference:
            committed_asset_ids.append(write_receipt_reference["resource_id"])
            raise WriteUnconfirmedError()

    monkeypatch.setattr(transactions, "_commit_write_transaction", commit_without_registration_reply)
    media_operation_runner.run_queued_operation(media_operation_id)
    import_receipt_record = read_import_receipt(library_media_runtime, media_operation_id)
    assert import_receipt_record.operation_status_kind == "unconfirmed"
    assert import_receipt_record.operation_phase_kind == "committing"
    assert not import_receipt_record.is_cleanup_pending
    assert len(committed_asset_ids) == 1
    committed_asset_detail = library_media_runtime.asset_record_service.read_asset_detail(committed_asset_ids[0])
    assert committed_asset_detail.is_asset_calibrated is expected_calibration_state
    asset_directory_path = library_media_runtime.managed_media_paths.resolve_asset_directory(
        import_media_type, committed_asset_detail.asset_display_name
    )
    assert (read_fixture_pixels(asset_directory_path / "Light.zarr") == source_file_path.read_bytes()[0]).all()


def test_sequence_import_preserves_one_asset_with_ordered_file_identities(
    media_runtime_factory, isolated_transaction_manager, tmp_path, fixture_fits_probe
):
    """Verify that sequence import preserves one asset with ordered file identities."""
    first_source_file_path = tmp_path / "Light_1.fit"
    second_source_file_path = tmp_path / "Light_2.fit"
    first_source_file_path.write_bytes(b"FIRST-FRAME")
    second_source_file_path.write_bytes(b"SECOND-FRAME")
    library_media_runtime, media_operation_runner = media_runtime_factory()
    sequence_preview_plan = build_import_preview(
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
        library_media_runtime, sequence_preview_plan.import_preview_identifier, "ordered-sequence"
    )
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    media_operation_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
    media_asset_id = media_operation_receipt.created_unit_results[0].created_asset_identifier

    with isolated_transaction_manager.open_read_session() as database_read_session:
        ordered_file_records = list(
            database_read_session.scalars(
                select(ManagedFileRecord)
                .where(ManagedFileRecord.media_asset_id == media_asset_id)
                .order_by(ManagedFileRecord.managed_file_position)
            )
        )
        second_frame_id = ordered_file_records[1].managed_file_id
        registered_frame_identities = [
            (
                managed_file_record.managed_file_position,
                managed_file_record.managed_file_original_filename,
                managed_file_record.managed_file_stored_filename,
                managed_file_record.managed_file_registered_fingerprint,
            )
            for managed_file_record in ordered_file_records
        ]
    asset_detail_snapshot = library_media_runtime.asset_record_service.read_asset_detail(media_asset_id)
    assert media_operation_receipt.created_asset_count == 1
    assert media_operation_receipt.created_unit_results[0].asset_media_type == "sequence"
    sequence_frame_source = SequenceFrameSource(
        kind="sequence_frame",
        asset_id=media_asset_id,
        expected_version=asset_detail_snapshot.asset_row_version,
        file_id=second_frame_id,
    )
    copied_import_plan = build_import_preview(library_media_runtime, MediaImportInput(media_type="image", source=sequence_frame_source))
    prefilled_capture_values = copied_import_plan.prefill_initial_values.model_dump(by_alias=True, exclude_unset=True)
    assert "captured_at" not in prefilled_capture_values.get("capture_fields", {})
    revised_import_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="image",
            source=sequence_frame_source,
            capture_fields=CaptureMetadataInput(captured_at="2026-12-02T00:45:00.654321+08:00"),
        ),
    )
    copied_operation_receipt = commit_import_plan(library_media_runtime, revised_import_plan.import_preview_identifier, "copy-with-offset")
    media_operation_runner.run_queued_operation(copied_operation_receipt.media_operation_identifier)
    copy_receipt_record = read_import_receipt(library_media_runtime, copied_operation_receipt.media_operation_identifier)
    copied_asset_id = copy_receipt_record.created_unit_results[0].created_asset_identifier
    copied_frame_detail = library_media_runtime.asset_record_service.read_asset_detail(copied_asset_id)
    assert copied_frame_detail.captured_at_timestamp == "2026-12-01T16:45:00.654321Z"
    assert (
        media_operation_receipt.created_unit_results[0].asset_file_count
        == asset_detail_snapshot.asset_file_count
        == len(registered_frame_identities)
        == 2
    )
    assert [managed_file_position for managed_file_position, _, _, _ in registered_frame_identities] == [0, 1]
    assert [managed_file_original_filename for _, managed_file_original_filename, _, _ in registered_frame_identities] == [
        "Light_1.fit",
        "Light_2.fit",
    ]
    for source_file_path, (_, _, stored_file_name, expected_file_fingerprint) in zip(
        (first_source_file_path, second_source_file_path), registered_frame_identities, strict=True
    ):
        stored_frame_path = (
            library_media_runtime.managed_media_paths.resolve_asset_directory("sequence", "Ordered Lights") / stored_file_name
        )
        assert (read_fixture_pixels(stored_frame_path) == source_file_path.read_bytes()[0]).all()
        assert (
            media_reading_service.read_managed_file_identity(
                library_media_runtime.managed_media_paths,
                library_media_runtime.managed_media_paths.build_asset_relative_key("sequence", "Ordered Lights", stored_file_name),
            ).encode_file_identity()
            == expected_file_fingerprint
        )


def test_video_ser_import_registers_one_standardized_file(media_runtime_factory, tmp_path):
    """Verify that video ser import registers one standardized file."""
    source_file_path = tmp_path / "capture.ser"
    source_ser_header = SER_HEADER_FORMAT.pack(b"LUCAM-RECORDER", 0, 8, 0, 2, 2, 8, 3, b"observer", 0, 0)
    source_frame_bytes = bytes(range(12))
    source_file_path.write_bytes(source_ser_header + source_frame_bytes)
    library_media_runtime, media_operation_runner = media_runtime_factory()
    video_preview_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="video",
            source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)]),
            name="Raw Capture",
        ),
    )
    accepted_operation_receipt = commit_import_plan(library_media_runtime, video_preview_plan.import_preview_identifier, "raw-video")
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    media_operation_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
    media_asset_id = media_operation_receipt.created_unit_results[0].created_asset_identifier
    asset_detail_snapshot = library_media_runtime.asset_record_service.read_asset_detail(media_asset_id)

    assert media_operation_receipt.created_asset_count == 1
    assert media_operation_receipt.created_unit_results[0].asset_media_type == asset_detail_snapshot.asset_media_type == "video"
    assert media_operation_receipt.created_unit_results[0].asset_file_count == asset_detail_snapshot.asset_file_count == 1
    stored_asset_bytes = (
        library_media_runtime.managed_media_paths.resolve_asset_directory("video", "Raw Capture") / "capture.ser"
    ).read_bytes()
    # SER stores ColorID at offset 18 and the first frame after its 178-byte header.
    assert stored_asset_bytes[178:] == source_frame_bytes
    assert stored_asset_bytes[18:22] == bytes(4)
    assert b"observer" not in stored_asset_bytes
    assert source_file_path.read_bytes() == source_ser_header + source_frame_bytes


def test_queued_import_rejects_source_changed_after_commit(media_runtime_factory, tmp_path, fixture_fits_probe):
    """Reject a source changed after plan acceptance but before the queued worker runs."""
    source_file_path = tmp_path / "Light.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    library_media_runtime, media_operation_runner = media_runtime_factory()
    import_preview_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
    )
    accepted_operation_receipt = commit_import_plan(library_media_runtime, import_preview_plan.import_preview_identifier, "changed-source")
    source_file_path.write_bytes(b"replacement")

    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    media_operation_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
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

    copy_preview_plan = build_import_preview(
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

    assert copy_preview_plan.is_import_allowed
    assert copy_preview_plan.prefill_initial_values is not None
    assert copy_preview_plan.prefill_initial_values.default_frame_type == "light"
    assert copy_preview_plan.prefill_initial_values.default_capture_metadata.exposure_duration_seconds == 300
    assert copy_preview_plan.prefill_source_records[0].source_asset_identifier == source_asset_id
    accepted_operation_receipt = commit_import_plan(library_media_runtime, copy_preview_plan.import_preview_identifier, "library-copy")
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    media_operation_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
    copied_asset_id = media_operation_receipt.created_unit_results[0].created_asset_identifier
    assert library_media_runtime.asset_record_service.read_asset_detail(copied_asset_id).asset_origin_kind == "library_copy"
    with isolated_transaction_manager.open_read_session() as database_read_session:
        source_record_pairs = database_read_session.execute(
            select(AssetSourceRecord.source_asset_id, AssetSourceRecord.source_file_id).where(
                AssetSourceRecord.result_asset_id == copied_asset_id
            )
        ).all()
    assert source_record_pairs == [(source_asset_id, managed_file_id)]


def test_library_copy_reads_once_per_checkpoint_and_checks_each_file(
    media_runtime_factory, isolated_transaction_manager, fixture_fits_probe, service_select_recorder
):
    """Verify that library copy reads once per checkpoint and checks each file."""
    library_media_runtime, media_operation_runner = media_runtime_factory(RuntimeMediaSettings(import_checkpoint_files=2))
    library_source_requests = []
    for source_image_index in range(5):
        media_asset_id, _, asset_row_version = create_asset_file(
            isolated_transaction_manager,
            library_media_runtime.managed_media_paths,
            asset_display_name=f"Image{source_image_index}",
            managed_file_name=f"file{source_image_index}.fit",
        )
        library_source_requests.append({"asset_id": media_asset_id, "expected_version": asset_row_version})
    library_images_source = LibraryImagesSource(kind="images", items=library_source_requests)
    for target_sequence_name in ("Original", "Replaced"):
        copy_preview_plan = build_import_preview(
            library_media_runtime, MediaImportInput(media_type="sequence", source=library_images_source, name=target_sequence_name)
        )
        assert copy_preview_plan.is_import_allowed
        media_operation_id = commit_import_plan(
            library_media_runtime, copy_preview_plan.import_preview_identifier, target_sequence_name
        ).media_operation_identifier
        if target_sequence_name == "Replaced":
            (library_media_runtime.managed_media_paths.resolve_asset_directory("image", "Image3") / "file3.zarr" / "c.0.0.0").write_bytes(
                b"wrong pixels"
            )
        with (
            patch.object(
                isolated_transaction_manager, "open_read_session", wraps=isolated_transaction_manager.open_read_session
            ) as recorded_read_sessions,
            service_select_recorder(
                isolated_transaction_manager._database_write_engine, "from managed_files ", "from assets "
            ) as source_validation_queries,
        ):
            media_operation_runner.run_queued_operation(media_operation_id)
        copy_receipt_record = read_import_receipt(library_media_runtime, media_operation_id)
        if target_sequence_name == "Original":
            # One cancellation read, three bounded source snapshots and no completion reread.
            assert recorded_read_sessions.call_count <= 4
            assert copy_receipt_record.created_unit_results[0].asset_file_count == 5
            assert len(source_validation_queries) == 1
        else:
            assert copy_receipt_record.operation_status_kind == "failed"
            assert not library_media_runtime.managed_media_paths.resolve_asset_directory("sequence", target_sequence_name).exists()


def test_library_append_retains_duplicate_sources_in_requested_order(media_runtime_factory, isolated_transaction_manager):
    """Repeat a source after a different frame and retain all three provenance positions."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    managed_media_paths = library_media_runtime.managed_media_paths
    target_asset_id, _, target_row_version = create_asset_file(
        isolated_transaction_manager, managed_media_paths, asset_media_type="sequence", asset_display_name="Stack"
    )
    first_source_id, first_file_id, first_source_version = create_asset_file(
        isolated_transaction_manager, managed_media_paths, asset_display_name="A", managed_file_name="a.fit"
    )
    second_source_id, second_file_id, second_source_version = create_asset_file(
        isolated_transaction_manager, managed_media_paths, asset_display_name="B", managed_file_name="b.fit"
    )
    first_source_request = {"asset_id": first_source_id, "expected_version": first_source_version}
    second_source_request = {"asset_id": second_source_id, "expected_version": second_source_version}
    append_preview_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="sequence",
            source=LibraryImagesSource(kind="images", items=[second_source_request, first_source_request, second_source_request]),
            append_to=SequenceAppendTarget(asset_id=target_asset_id, expected_version=target_row_version),
            keep_duplicates=True,
        ),
    )
    assert append_preview_plan.is_import_allowed, append_preview_plan.import_plan_blocker_messages
    media_operation_id = commit_import_plan(
        library_media_runtime, append_preview_plan.import_preview_identifier, "duplicate-library-sources"
    ).media_operation_identifier
    media_operation_runner.run_queued_operation(media_operation_id)
    append_receipt_record = read_import_receipt(library_media_runtime, media_operation_id)
    assert append_receipt_record.added_file_count == 3
    assert append_receipt_record.asset_file_count == 4
    with isolated_transaction_manager.open_read_session() as database_read_session:
        source_record_pairs = database_read_session.execute(
            select(AssetSourceRecord.source_asset_id, AssetSourceRecord.source_file_id)
            .where(AssetSourceRecord.result_asset_id == target_asset_id)
            .order_by(AssetSourceRecord.asset_source_position)
        ).all()
    assert source_record_pairs == [(second_source_id, second_file_id), (first_source_id, first_file_id), (second_source_id, second_file_id)]


@pytest.mark.parametrize("is_sequence_append", [False, True])
def test_library_source_revision_is_rechecked_after_publication(
    media_runtime_factory, isolated_transaction_manager, monkeypatch, is_sequence_append
):
    """Reject a stale library source inside registration and roll back only the new output."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    managed_media_paths = library_media_runtime.managed_media_paths
    source_asset_id, _, source_row_version = create_asset_file(isolated_transaction_manager, managed_media_paths)
    target_directory_path = managed_media_paths.resolve_asset_directory("sequence", "Stack")
    library_images_source = LibraryImagesSource(
        kind="images", items=[{"asset_id": source_asset_id, "expected_version": source_row_version}]
    )
    if is_sequence_append:
        target_asset_id, _, target_row_version = create_asset_file(
            isolated_transaction_manager,
            managed_media_paths,
            asset_media_type="sequence",
            asset_display_name="Stack",
            managed_file_name="existing.fit",
        )
        import_request_model = MediaImportInput(
            media_type="sequence",
            source=library_images_source,
            append_to=SequenceAppendTarget(asset_id=target_asset_id, expected_version=target_row_version),
        )
        publication_function_name = "publish_staged_file"
    else:
        import_request_model = MediaImportInput(media_type="sequence", source=library_images_source, name="Stack")
        publication_function_name = "publish_asset_stage"
    copy_preview_plan = build_import_preview(library_media_runtime, import_request_model)
    media_operation_id = commit_import_plan(
        library_media_runtime, copy_preview_plan.import_preview_identifier, "changed-library-row"
    ).media_operation_identifier
    publish_import_output = getattr(media_publication_service, publication_function_name)

    def publish_then_edit_source(*publish_positional_arguments, **publish_keyword_arguments):
        """Simulate a metadata edit after staging but before the registration lock.

        Args:
            publish_positional_arguments: Positional arguments for the real publication.
            publish_keyword_arguments: Keyword arguments for the real publication.
        """
        published_output_record = publish_import_output(*publish_positional_arguments, **publish_keyword_arguments)
        with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
            database_write_transaction.database_write_session.get(MediaAssetRecord, source_asset_id).asset_row_version += 1
        return published_output_record

    monkeypatch.setattr(media_publication_service, publication_function_name, publish_then_edit_source)
    media_operation_runner.run_queued_operation(media_operation_id)
    source_asset_detail = library_media_runtime.asset_record_service.read_asset_detail(source_asset_id)
    assert source_asset_detail.asset_row_version == source_row_version + 1
    copy_receipt_record = read_import_receipt(library_media_runtime, media_operation_id)
    assert copy_receipt_record.operation_status_kind == "failed" and not copy_receipt_record.is_cleanup_pending
    if is_sequence_append:
        assert [stored_file_path.name for stored_file_path in target_directory_path.iterdir()] == ["existing.zarr"]
        assert library_media_runtime.asset_record_service.read_asset_detail(target_asset_id).asset_row_version == target_row_version
    else:
        assert not target_directory_path.exists()
    with isolated_transaction_manager.open_read_session() as database_read_session:
        assert database_read_session.scalar(select(AssetSourceRecord)) is None


def test_sequence_append_adds_files_to_existing_asset_once(
    media_runtime_factory, isolated_transaction_manager, tmp_path, fixture_fits_probe, service_select_recorder
):
    """Confirm multiple native selections as one append to the same versioned sequence."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    sequence_asset_id, _, asset_row_version = create_asset_file(
        isolated_transaction_manager,
        library_media_runtime.managed_media_paths,
        asset_media_type="sequence",
        asset_display_name="Ha",
        managed_file_name="Light_1.fit",
    )
    source_file_path = tmp_path / "Light_2.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    append_import_request = MediaImportInput(
        media_type="sequence",
        source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)]),
        append_to=SequenceAppendTarget(asset_id=sequence_asset_id, expected_version=asset_row_version),
    )
    initial_append_plan = build_import_preview(library_media_runtime, append_import_request, should_defer_probe=True)
    additional_frame_path = tmp_path / "Light_3.fit"
    additional_frame_path.write_bytes(b"FITS-CONTENT")
    additional_frame_request = append_import_request.model_copy(
        update={"import_source_spec": HostPathsSource(kind="host_paths", paths=[str(additional_frame_path)])}
    )
    with service_select_recorder(isolated_transaction_manager._database_read_engine, "from managed_files ") as target_file_queries:
        append_preview_plan = build_import_preview(
            library_media_runtime,
            additional_frame_request,
            should_defer_probe=True,
            base_import_preview_id=initial_append_plan.import_preview_identifier,
        )
    assert len(target_file_queries) == 1
    assert "managed_file_conversion" not in target_file_queries[0]
    assert "managed_file_media_properties" not in target_file_queries[0]
    assert append_preview_plan.is_import_allowed
    assert append_preview_plan.planned_asset_count == 0
    assert append_preview_plan.sequence_append_target == {
        "asset_id": sequence_asset_id,
        "expected_version": asset_row_version,
        "before_count": 1,
        "added_count": 2,
        "after_count": 3,
    }
    accepted_operation_receipt = commit_import_plan(library_media_runtime, append_preview_plan.import_preview_identifier, "append-ha")
    pending_append_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
    assert pending_append_receipt.expected_asset_version == asset_row_version
    assert pending_append_receipt.added_file_count is None
    assert pending_append_receipt.asset_file_count is None
    assert pending_append_receipt.asset_row_version is None
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    media_operation_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
    assert media_operation_receipt.added_file_count == 2
    assert media_operation_receipt.asset_file_count == 3
    assert media_operation_receipt.asset_row_version == asset_row_version + 1
    assert library_media_runtime.asset_record_service.read_asset_detail(sequence_asset_id).asset_file_count == 3


def test_plan_selection_rechecks_only_selected_original_sources(empty_query_media_factory, tmp_path, fixture_fits_probe):
    """Verify that plan selection rechecks only selected original sources."""
    first_source_file_path = tmp_path / "Light_1.fit"
    second_source_file_path = tmp_path / "Light_2.fit"
    first_source_file_path.write_bytes(b"FITS-CONTENT")
    second_source_file_path.write_bytes(b"FITS-CONTENT")
    library_media_runtime, _ = empty_query_media_factory()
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
            source=PlanSelectionSource(kind="plan", preview_id=original_import_plan.import_preview_identifier, indices=[1]),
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
    append_preview_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(source_file_path) for source_file_path in source_file_paths]),
            append_to=SequenceAppendTarget(asset_id=media_asset_id, expected_version=asset_row_version),
        ),
    )
    publish_staged_file = media_publication_service.publish_staged_file
    replaced_target_path = library_media_runtime.managed_media_paths.resolve_asset_directory("sequence", "Source") / "a.zarr" / "c.0.0.0"

    def replace_first_then_fail_second_publication(*publish_positional_arguments, **publish_keyword_arguments):
        """Replace the first published frame and fail publication of the second.

        Args:
            *publish_positional_arguments: Positional arguments forwarded to the wrapped publisher.
            **publish_keyword_arguments: Keyword arguments forwarded to the wrapped publisher.
        """
        if publish_keyword_arguments["stored_media_filename"] == "b.zarr":
            replaced_target_path.write_bytes(b"externally replaced")
            raise OSError("second publication failed")
        return publish_staged_file(*publish_positional_arguments, **publish_keyword_arguments)

    monkeypatch.setattr(media_publication_service, "publish_staged_file", replace_first_then_fail_second_publication)
    accepted_operation_receipt = commit_import_plan(
        library_media_runtime, append_preview_plan.import_preview_identifier, "append-replacement"
    )
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    assert replaced_target_path.read_bytes() == b"externally replaced"
    assert read_operation_detail(library_media_runtime, accepted_operation_receipt.media_operation_identifier).is_cleanup_pending
