"""Safety and accounting at the new-asset publish boundary."""

import asyncio
import os
from pathlib import Path
from threading import Event
from unittest.mock import patch

import numpy
import pytest
import zarr
from astropy.io import fits
from sqlalchemy import select

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models import ManagedFileRecord, MediaAssetRecord, MediaOperationItemRecord
from astrophoto.domain.assets import AssetMediaType
from astrophoto.domain.equipment import normalize_search_name_key
from astrophoto.schemas.media import (
    AssetExportRequestInput,
    ExportDestinationInput,
    HostDirectorySource,
    HostPathsSource,
    MediaImportInput,
    PlanSelectionSource,
)
from astrophoto.services.assets.preview import AssetPreviewService
from astrophoto.services.media.exports.export import create_export_destination, schedule_asset_export
from astrophoto.services.media.imports import commit as import_commit_service
from astrophoto.services.media.imports import publish as import_publish_service
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_export_receipt, read_import_receipt
from astrophoto.services.media.recovery.startup import recover_startup_operations
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.services.nodes.preview.frames import convert_fits_working_file, inspect_preview_input, open_fits_image
from astrophoto.services.nodes.resources import resolve_asset_node_source, resolve_matrix_source_record
from astrophoto.storage.media import directories, publication, staging
from astrophoto.storage.media import identity as media_file_identity


def write_source_frame(source_file_path: Path, pixel_sample_value: int) -> None:
    """Write one two-block FITS frame whose samples identify the source.

    Args:
        source_file_path: Original or replacement file for the import scenario.
        pixel_sample_value: Unsigned value stored in every pixel.
    """
    fits.writeto(source_file_path, numpy.full((3, 7), pixel_sample_value, dtype=numpy.uint16), header=fits.Header({"OBJECT": "strip"}))


def schedule_import_operation(
    media_runtime_factory, temporary_directory_path: Path, imported_media_type: AssetMediaType = "sequence", source_file_count: int = 5
):
    """Create and enqueue one import operation over controlled test files.

    Args:
        media_runtime_factory: Factory creating an isolated runtime and inline operation runner.
        temporary_directory_path: Per-test temporary filesystem directory.
        imported_media_type: How to group the FITS files for import.
        source_file_count: Number of FITS files to create.
    """
    media_runtime_service, media_operation_runner = media_runtime_factory(
        RuntimeMediaSettings(import_checkpoint_files=2, conversion_workers=2)
    )
    source_input_directory = temporary_directory_path / "sky"
    source_input_directory.mkdir()
    for source_frame_index in range(source_file_count):
        write_source_frame(source_input_directory / f"p{source_frame_index}.fit", source_frame_index)
    import_request_model = MediaImportInput(
        media_type=imported_media_type, source=HostDirectorySource(kind="host_directory", directory=str(source_input_directory))
    )
    import_preview_result = build_import_preview(media_runtime_service, import_request_model)
    media_operation_id = commit_import_plan(
        media_runtime_service, import_preview_result.import_preview_identifier, "fast-import"
    ).media_operation_identifier
    return media_runtime_service, media_operation_id, media_operation_runner.media_jobs_by_id[media_operation_id]


@pytest.mark.parametrize(
    ("imported_media_type", "has_damaged_frame", "expected_asset_count"),
    [
        ("sequence", False, 1),
        ("sequence", True, 0),
        ("image", True, 1),
        ("image", False, 2),
    ],
)
def test_deferred_import_preserves_pixels_and_publication_scope(
    media_runtime_factory, tmp_path, imported_media_type, has_damaged_frame, expected_asset_count
):
    """Verify native selection, confirmation replay, original independence and failed file attribution."""
    media_runtime_service, media_operation_runner = media_runtime_factory(
        RuntimeMediaSettings(import_checkpoint_files=2, conversion_workers=2)
    )
    original_image_pixels = numpy.array([[0, 49152, 65535], [3, 5, 7]], dtype=numpy.uint16)
    fits.writeto(tmp_path / "z.fit", original_image_pixels)
    if has_damaged_frame:
        (tmp_path / "a.fit").write_bytes(b"invalid")
    else:
        fits.writeto(tmp_path / "a.fit", original_image_pixels + 1)
    (tmp_path / "notes.txt").write_text("skip")
    initial_selection_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(
            media_type=imported_media_type,
            order="explicit",
            source=HostPathsSource(kind="host_paths", paths=[str(tmp_path / "z.fit"), str(tmp_path / "notes.txt")]),
        ),
        should_defer_probe=True,
    )
    import_preview_result = build_import_preview(
        media_runtime_service,
        MediaImportInput(
            media_type=imported_media_type,
            order="explicit",
            source=HostPathsSource(kind="host_paths", paths=[str(tmp_path / "a.fit")]),
        ),
        should_defer_probe=True,
        base_import_preview_id=initial_selection_plan.import_preview_identifier,
    )
    assert import_preview_result.is_import_allowed
    assert import_preview_result.ignored_source_names == ["notes.txt"]
    assert import_preview_result.selected_source_bytes == sum(
        (tmp_path / source_file_name).stat().st_size for source_file_name in ("z.fit", "a.fit")
    )
    import_preview_id = import_preview_result.import_preview_identifier
    confirmed_import_request = MediaImportInput(
        media_type=imported_media_type,
        order="explicit",
        source=PlanSelectionSource(
            kind="plan",
            preview_id=import_preview_id,
            indices=[selected_plan_item["source_index"] for selected_plan_item in import_preview_result.model_dump(by_alias=True)["items"]],
        ),
        **({"name": "Orion"} if imported_media_type == "sequence" else {}),
    )
    media_operation_id = commit_import_plan(
        media_runtime_service,
        import_preview_id,
        "native-import",
        confirmed_import_request=confirmed_import_request,
    ).media_operation_identifier
    media_operation_runner.run_queued_operation(media_operation_id)
    import_receipt_record = read_import_receipt(media_runtime_service, media_operation_id)
    assert import_receipt_record.created_asset_count == expected_asset_count, import_receipt_record.model_dump(by_alias=True)
    assert (
        commit_import_plan(
            media_runtime_service,
            import_preview_id,
            "native-import",
            confirmed_import_request=confirmed_import_request,
        ).media_operation_identifier
        == media_operation_id
    )
    if has_damaged_frame:
        assert import_receipt_record.failed_unit_results[0].model_dump(by_alias=True)["filename"] == "a.fit"
    (tmp_path / "z.fit").unlink()
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        managed_file_records = list(
            database_read_session.scalars(select(ManagedFileRecord).order_by(ManagedFileRecord.managed_file_position))
        )
        assert len(managed_file_records) == (expected_asset_count if has_damaged_frame else 2)
        if imported_media_type == "sequence" and managed_file_records:
            managed_file_path = (
                media_runtime_service.managed_media_paths.resolve_asset_directory("sequence", "Orion")
                / managed_file_records[0].managed_file_stored_filename
            )
            assert managed_file_path.name == "z.zarr" and managed_file_path.is_dir()
    if imported_media_type != "sequence" or has_damaged_frame:
        return
    inspected_node_frame, estimated_working_bytes = inspect_preview_input(managed_file_path)
    assert inspected_node_frame.working_pixel_dimensions == (3, 2) and estimated_working_bytes > 0
    stored_image_array = zarr.open_array(managed_file_path, mode="r")
    assert stored_image_array.shape == stored_image_array.chunks == (2, 3, 1)
    numpy.testing.assert_array_equal(stored_image_array[:, :, 0], original_image_pixels, strict=True)
    with open_fits_image(managed_file_path) as node_image_frame:
        numpy.testing.assert_allclose(node_image_frame.published_matrix_pixels, original_image_pixels / 65535, rtol=1e-6)
    working_fits_path = tmp_path / "node.fits"
    convert_fits_working_file(managed_file_path, working_fits_path)
    numpy.testing.assert_allclose(fits.getdata(working_fits_path), original_image_pixels / 65535, rtol=1e-6)
    destination_root_directory = tmp_path / "exported"
    destination_root_directory.mkdir()
    export_destination_record = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(destination_root_directory))
    )
    imported_sequence_receipt = import_receipt_record.created_unit_results[0]
    asset_preview_service = AssetPreviewService(
        media_runtime_service.database_transaction_manager, media_runtime_service.managed_media_paths
    )
    rendered_image_preview = asyncio.run(
        asset_preview_service.load_asset_preview(
            imported_sequence_receipt.created_asset_identifier, imported_sequence_receipt.asset_row_version
        )
    )
    assert (rendered_image_preview.image_width_pixels, rendered_image_preview.image_height_pixels) == (3, 2)
    export_operation_id = schedule_asset_export(
        media_runtime_service,
        imported_sequence_receipt.created_asset_identifier,
        AssetExportRequestInput(
            expected_version=imported_sequence_receipt.asset_row_version,
            destination=export_destination_record.export_authorization_token,
            idempotency_key="export-orion",
        ),
    ).media_operation_identifier
    media_operation_runner.run_queued_operation(export_operation_id)
    assert read_export_receipt(media_runtime_service, export_operation_id).operation_status_kind == "completed"
    exported_frame_path = destination_root_directory / f"Orion ({export_operation_id})" / "z.zarr"
    numpy.testing.assert_array_equal(zarr.open_array(exported_frame_path, mode="r")[:, :, 0], original_image_pixels, strict=True)


def test_native_selection_defers_database_and_rejects_queued_name_collision(media_runtime_factory, tmp_path):
    """A queued name remains reserved across callers while a rejected manifest remains editable."""
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_image_path = tmp_path / "dark.fit"
    write_source_frame(source_image_path, 7)
    proposed_import_request = MediaImportInput(
        media_type="sequence", name="Dark", source=HostPathsSource(kind="host_paths", paths=[str(source_image_path)])
    )
    with (
        patch.object(media_runtime_service.database_transaction_manager, "open_read_session", side_effect=AssertionError),
        patch.object(media_runtime_service.database_transaction_manager, "open_write_transaction", side_effect=AssertionError),
    ):
        agent_preview_id = build_import_preview(
            media_runtime_service, proposed_import_request, operation_caller_scope="agent", should_defer_probe=True
        ).import_preview_identifier
        browser_preview_id = build_import_preview(
            media_runtime_service, proposed_import_request, should_defer_probe=True
        ).import_preview_identifier
        with pytest.raises(AstroPhotoError) as foreign_selection_error:
            build_import_preview(
                media_runtime_service, proposed_import_request, should_defer_probe=True, base_import_preview_id=agent_preview_id
            )
        assert foreign_selection_error.value.application_error_code == ApplicationErrorCode.RESOURCE_NOT_FOUND
        with pytest.raises(AstroPhotoError) as changed_selection_error:
            build_import_preview(
                media_runtime_service,
                proposed_import_request.model_copy(update={"imported_media_type": "image"}),
                should_defer_probe=True,
                base_import_preview_id=browser_preview_id,
            )
        assert changed_selection_error.value.public_error_details["reason"] == "plan_target_changed"
        additional_source_directory = tmp_path / "second"
        additional_source_directory.mkdir()
        write_source_frame(additional_source_directory / "dark.fit", 9)
        combined_selection_plan = build_import_preview(
            media_runtime_service,
            MediaImportInput(
                media_type="sequence",
                name="Dark",
                source=HostDirectorySource(kind="host_directory", directory=str(additional_source_directory)),
            ),
            should_defer_probe=True,
            base_import_preview_id=browser_preview_id,
        )
        assert combined_selection_plan.total_item_count == 2
        browser_preview_id = combined_selection_plan.import_preview_identifier
    with pytest.raises(AstroPhotoError):
        commit_import_plan(media_runtime_service, agent_preview_id, "wrong-owner")
    agent_operation_id = commit_import_plan(
        media_runtime_service, agent_preview_id, "agent-import", operation_caller_scope="agent"
    ).media_operation_identifier
    with pytest.raises(AstroPhotoError) as duplicate_name_error:
        commit_import_plan(media_runtime_service, browser_preview_id, "browser-import")
    conflict_public_fields = duplicate_name_error.value.public_error_details
    assert conflict_public_fields["reason"] == "import_name_conflict"
    assert conflict_public_fields["suggested_name"] != "Dark"
    confirmed_import_request = MediaImportInput(
        media_type="sequence",
        name=conflict_public_fields["suggested_name"],
        source=PlanSelectionSource(kind="plan", preview_id=browser_preview_id, indices=[0, 1]),
    )
    browser_operation_id = commit_import_plan(
        media_runtime_service, browser_preview_id, "browser-import", confirmed_import_request=confirmed_import_request
    ).media_operation_identifier
    with pytest.raises(AstroPhotoError):
        commit_import_plan(media_runtime_service, browser_preview_id, "browser-import")
    with pytest.raises(AstroPhotoError) as consumed_selection_error:
        build_import_preview(
            media_runtime_service, proposed_import_request, should_defer_probe=True, base_import_preview_id=browser_preview_id
        )
    assert consumed_selection_error.value.public_error_details["reason"] == "plan_already_consumed"
    media_operation_runner.run_queued_operation(agent_operation_id)
    media_operation_runner.run_queued_operation(browser_operation_id)
    assert read_import_receipt(media_runtime_service, browser_operation_id).created_asset_count == 1


def test_import_persists_manifest_without_content_digest(media_runtime_factory, tmp_path, monkeypatch):
    """Require durable physical identities before publication without hashing file contents."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(media_runtime_factory, tmp_path)
    publish_asset_stage = publication.publish_asset_stage

    def verify_durable_manifest(managed_media_paths, staged_asset_directory, expected_identities_by_name):
        """Assert durable item fingerprints before delegating verified directory publication.

        Args:
            managed_media_paths: Storage layout for this library.
            staged_asset_directory: Private operation-owned directory receiving staged files.
            expected_identities_by_name: Physical identities of the staged files by stored name.
        """
        with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
            operation_work_items = list(database_read_session.scalars(select(MediaOperationItemRecord)))
            assert len(operation_work_items) == len(expected_identities_by_name) == 5
            for operation_work_item in operation_work_items:
                operation_item_intent = operation_work_item.media_operation_item_intent
                staged_file_identity = expected_identities_by_name[operation_item_intent["stored_filename"]]
                assert operation_work_item.operation_item_receipt == {"fingerprint": staged_file_identity.encode_file_identity()}
                assert set(operation_item_intent["source_fingerprint"]) == {"size_bytes", "modified_ns", "device", "inode"}
                assert {"source_sha256", "source_size_bytes", "stage_key"}.isdisjoint(operation_item_intent)
        return publish_asset_stage(managed_media_paths, staged_asset_directory, expected_identities_by_name)

    monkeypatch.setattr(publication, "publish_asset_stage", verify_durable_manifest)
    with (
        patch("hashlib.file_digest") as file_digest_mock,
        patch.object(
            media_runtime_service.database_transaction_manager,
            "open_write_transaction",
            wraps=media_runtime_service.database_transaction_manager.open_write_transaction,
        ) as recorded_write_transactions,
    ):
        import_operation_job(MediaOperationControlState(Event(), Event()))
        file_digest_mock.assert_not_called()
        # 3 member checkpoints, up to 4 fixed transactions for preparation, registration and completion.
        assert recorded_write_transactions.call_count <= 7
    assert read_import_receipt(media_runtime_service, media_operation_id).operation_status_kind == "completed"
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        for source_frame_index, managed_file_record in enumerate(
            database_read_session.scalars(select(ManagedFileRecord).order_by(ManagedFileRecord.managed_file_position))
        ):
            managed_file_path = (
                media_runtime_service.managed_media_paths.resolve_asset_directory("sequence", "sky")
                / managed_file_record.managed_file_stored_filename
            )
            assert (
                managed_file_record.managed_file_registered_fingerprint
                == media_file_identity.read_media_file_identity(managed_file_path, is_single_link_required=True).encode_file_identity()
            )
            assert (
                managed_file_record.managed_file_conversion["source_size_bytes"]
                == (tmp_path / "sky" / managed_file_record.managed_file_original_filename).stat().st_size
            )
            assert "source_sha256" not in managed_file_record.managed_file_conversion
            assert numpy.all(zarr.open_array(managed_file_path, mode="r")[:] == source_frame_index)


def test_independent_image_batch_checks_each_read_once_and_batches_commits(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that independent image batch checks each read once and batches commits."""
    media_runtime_service, media_operation_runner = media_runtime_factory(
        RuntimeMediaSettings(import_checkpoint_files=4, conversion_workers=4)
    )
    source_input_directory = tmp_path / "batch"
    source_input_directory.mkdir()
    for source_frame_index in range(10):
        write_source_frame(source_input_directory / f"p{source_frame_index:02d}.fit", source_frame_index)
    media_import_request = MediaImportInput(
        media_type="image",
        source=HostDirectorySource(kind="host_directory", directory=str(source_input_directory)),
    )
    import_preview_result = build_import_preview(media_runtime_service, media_import_request)
    media_operation_id = commit_import_plan(
        media_runtime_service, import_preview_result.import_preview_identifier, "batched-images"
    ).media_operation_identifier
    expected_source_paths = set(source_input_directory.glob("*.fit"))
    opened_source_paths = []
    original_path_open = Path.open

    def record_source_open(source_file_path, *open_positional_arguments, **open_keyword_arguments):
        """Record each expected source path opened by the importer.

        Args:
            source_file_path: Filesystem path of the source file.
            *open_positional_arguments: Positional arguments forwarded to the wrapped path open.
            **open_keyword_arguments: Keyword arguments forwarded to the wrapped path open.
        """
        if source_file_path in expected_source_paths:
            opened_source_paths.append(source_file_path)
        return original_path_open(source_file_path, *open_positional_arguments, **open_keyword_arguments)

    monkeypatch.setattr(Path, "open", record_source_open)
    with patch.object(
        media_runtime_service.database_transaction_manager,
        "open_write_transaction",
        wraps=media_runtime_service.database_transaction_manager.open_write_transaction,
    ) as recorded_write_transactions:
        media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
    import_receipt_record = read_import_receipt(media_runtime_service, media_operation_id)
    assert import_receipt_record.operation_status_kind == "completed" and import_receipt_record.created_asset_count == 10
    assert sorted(opened_source_paths) == sorted(expected_source_paths)
    assert recorded_write_transactions.call_count <= 16


def test_single_image_import_registers_native_node_source(media_runtime_factory, tmp_path, service_select_recorder):
    """Resolve the managed matrix as a node source and verify its HWC samples."""
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_file_path = tmp_path / "ramp.fit"
    source_pixel_array = numpy.arange(21, dtype=numpy.uint16).reshape(3, 7)
    fits.writeto(source_file_path, source_pixel_array)
    import_preview_result = build_import_preview(
        media_runtime_service,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
    )
    planned_import_item = import_preview_result.import_plan_item_records[0]
    assert planned_import_item.planned_action_kind == "to_zarr"
    media_operation_id = commit_import_plan(
        media_runtime_service, import_preview_result.import_preview_identifier, "matrix-import"
    ).media_operation_identifier
    media_operation_runner.run_queued_operation(media_operation_id)
    assert read_import_receipt(media_runtime_service, media_operation_id).operation_status_kind == "completed"
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        managed_file_record = database_read_session.scalars(select(ManagedFileRecord)).one()
        imported_asset_id = managed_file_record.media_asset_id
        registered_file_id = managed_file_record.managed_file_id
        assert managed_file_record.managed_file_format == "zarr"
        assert managed_file_record.managed_file_stored_filename == planned_import_item.stored_file_name
        registered_image_bytes = managed_file_record.managed_file_size_bytes
        asset_directory_path = media_runtime_service.managed_media_paths.resolve_asset_directory(
            "image", planned_import_item.planned_asset_name
        )
        stored_matrix_path = asset_directory_path / managed_file_record.managed_file_stored_filename
    source_input_locator = f"asset:{media_runtime_service.database_transaction_manager.library_instance_id}:{imported_asset_id}"
    read_database_engine = media_runtime_service.database_transaction_manager._database_read_engine
    with service_select_recorder(read_database_engine, "from assets", "from managed_files") as matrix_source_queries:
        selected_source_record = resolve_asset_node_source(media_runtime_service, imported_asset_id, None)
    assert selected_source_record.registered_node_type == "AstroPhotoFileSource"
    assert selected_source_record.source_input_locator == source_input_locator
    assert selected_source_record.source_display_title == planned_import_item.planned_asset_name
    _, resolved_file_id, matrix_source_file = resolve_matrix_source_record(media_runtime_service, source_input_locator)
    assert resolved_file_id == registered_file_id and matrix_source_file.is_managed_source
    assert matrix_source_file.read_verified_source_path() == stored_matrix_path
    assert registered_image_bytes == sum(image_part_path.stat().st_size for image_part_path in stored_matrix_path.iterdir())
    stored_pixel_matrix = zarr.open_array(stored_matrix_path, mode="r")[:]
    numpy.testing.assert_array_equal(stored_pixel_matrix, source_pixel_array[:, :, None], strict=True)
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.get_one(ManagedFileRecord, registered_file_id).is_file_excluded = True
    with pytest.raises(AstroPhotoError) as excluded_source_error:
        resolve_matrix_source_record(media_runtime_service, source_input_locator)
    assert excluded_source_error.value.application_error_code == ApplicationErrorCode.INVALID_REQUEST
    assert len(matrix_source_queries) == 2
    assert "asset_exposure_seconds" not in matrix_source_queries[0]
    assert "managed_file_conversion" not in matrix_source_queries[1]


def test_sequence_rejects_inaccessible_second_parent(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that sequence rejects inaccessible second parent."""
    media_runtime_service, media_operation_runner = media_runtime_factory(RuntimeMediaSettings())
    source_file_paths = [tmp_path / "a" / "p0.fit", tmp_path / "b" / "p1.fit"]
    for source_file_path in source_file_paths:
        source_file_path.parent.mkdir()
        write_source_frame(source_file_path, 1)
    media_import_request = MediaImportInput(
        media_type="sequence",
        source=HostPathsSource(kind="host_paths", paths=list(map(str, source_file_paths))),
    )
    import_preview_result = build_import_preview(media_runtime_service, media_import_request)
    media_operation_id = commit_import_plan(
        media_runtime_service, import_preview_result.import_preview_identifier, "mixed-parents"
    ).media_operation_identifier
    original_path_open = Path.open

    def raise_on_second_source_open(source_file_path, *open_positional_arguments, **open_keyword_arguments):
        """Reject the second sequence source while allowing the first source to open.

        Args:
            source_file_path: Filesystem path of the source file.
            *open_positional_arguments: Positional arguments forwarded to the wrapped path open.
            **open_keyword_arguments: Keyword arguments forwarded to the wrapped path open.
        """
        if source_file_path == source_file_paths[1]:
            raise PermissionError("Second parent inaccessible")
        return original_path_open(source_file_path, *open_positional_arguments, **open_keyword_arguments)

    monkeypatch.setattr(Path, "open", raise_on_second_source_open)
    media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
    import_receipt_record = read_import_receipt(media_runtime_service, media_operation_id)
    assert import_receipt_record.operation_status_kind == "failed" and import_receipt_record.failed_unit_count == 1
    assert import_receipt_record.remaining_unit_count == import_receipt_record.created_asset_count == 0
    assert not list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.zarr"))


@pytest.mark.parametrize("failure_scenario_kind", ["stage_identity", "publish_parent"])
def test_batch_preparation_failure_discards_all_owned_stages(media_runtime_factory, tmp_path, monkeypatch, failure_scenario_kind):
    """Verify that batch preparation failure discards all owned stages."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(media_runtime_factory, tmp_path, "image", 2)
    operation_staging_root = media_runtime_service.managed_media_paths.resolve_library_path(
        "staging", "operations", str(media_operation_id)
    )
    observed_stage_counts = []
    if failure_scenario_kind == "stage_identity":
        persist_operation_item = import_publish_service._set_operation_item

        def record_stage_identity_failure(*publish_positional_arguments, **publish_keyword_arguments):
            """Simulate failure while persisting an image stage identity.

            Args:
                *publish_positional_arguments: Positional arguments forwarded to the wrapped publisher.
                **publish_keyword_arguments: Keyword arguments forwarded to the wrapped publisher.
            """
            if "asset_stage_identity" in publish_keyword_arguments.get("operation_item_intent", {}):
                observed_stage_counts.append(len(list(operation_staging_root.iterdir())))
                raise OSError("Cannot save directory identity")
            return persist_operation_item(*publish_positional_arguments, **publish_keyword_arguments)

        monkeypatch.setattr(import_publish_service, "_set_operation_item", record_stage_identity_failure)
    else:
        asset_storage_parent = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "p0").parent
        ensure_media_directory = type(media_runtime_service.managed_media_paths).ensure_media_directory

        def prepare_destination_parent(managed_media_paths, media_directory_path):
            """Simulate destination-parent preparation failure while recording staged files.

            Args:
                managed_media_paths: Storage layout for this library.
                media_directory_path: Directory requested by publication or staging.
            """
            if media_directory_path == asset_storage_parent:
                observed_stage_counts.append(len(list(operation_staging_root.rglob("*.zarr"))))
                raise PermissionError("Cannot prepare destination")
            ensure_media_directory(managed_media_paths, media_directory_path)

        monkeypatch.setattr(type(media_runtime_service.managed_media_paths), "ensure_media_directory", prepare_destination_parent)
    import_operation_job(MediaOperationControlState(Event(), Event()))
    import_receipt_record = read_import_receipt(media_runtime_service, media_operation_id)
    assert observed_stage_counts == [2]
    assert import_receipt_record.operation_status_kind == "failed" and import_receipt_record.failed_unit_count == 2
    assert not import_receipt_record.is_cleanup_pending and not import_receipt_record.created_asset_count
    assert not operation_staging_root.exists()
    assert len(list((tmp_path / "sky").glob("*.fit"))) == 2


def test_source_replaced_after_preview_is_rejected_before_conversion(media_runtime_factory, tmp_path):
    """Verify that source replaced after preview is rejected before conversion."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(
        media_runtime_factory, tmp_path, source_file_count=1
    )
    source_file_path = tmp_path / "sky" / "p0.fit"
    initial_file_stat = source_file_path.stat()
    replacement_file_path = tmp_path / "replacement.fit"
    write_source_frame(replacement_file_path, 1)
    os.utime(replacement_file_path, ns=(initial_file_stat.st_atime_ns, initial_file_stat.st_mtime_ns))
    replacement_file_path.replace(source_file_path)
    replaced_file_stat = source_file_path.stat()
    assert (replaced_file_stat.st_size, replaced_file_stat.st_mtime_ns) == (initial_file_stat.st_size, initial_file_stat.st_mtime_ns)
    assert replaced_file_stat.st_ino != initial_file_stat.st_ino
    with patch("astrophoto.services.media.imports.prepare.read_media_pixels") as source_decoder_mock:
        import_operation_job(MediaOperationControlState(Event(), Event()))
        source_decoder_mock.assert_not_called()
    assert read_import_receipt(media_runtime_service, media_operation_id).operation_status_kind == "failed"
    assert not media_runtime_service.managed_media_paths.resolve_asset_directory("sequence", "sky").exists()


@pytest.mark.parametrize("is_after_move", [False, True])
def test_replacement_blocks_registration_and_remains_in_place(media_runtime_factory, tmp_path, monkeypatch, is_after_move):
    """Verify that replacement blocks registration and remains in place."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(
        media_runtime_factory, tmp_path, source_file_count=2
    )
    replacement_file_path = tmp_path / "replacement"
    replacement_file_path.write_bytes(b"belongs to user")
    if is_after_move:
        rename_without_replacement = directories.rename_without_replacement

        def move_stage_with_replacement(rename_source_path, rename_target_path):
            """Replace a renamed stage file to exercise in-place recovery protection.

            Args:
                rename_source_path: Existing stage-directory name before renaming.
                rename_target_path: Target stage-directory name for the checked rename.
            """
            rename_without_replacement(rename_source_path, rename_target_path)
            if replacement_file_path.exists():
                replacement_file_path.replace(rename_target_path / "p0.zarr" / "c.0.0.0")

        monkeypatch.setattr(directories, "rename_without_replacement", move_stage_with_replacement)
    else:
        publish_asset_stage = publication.publish_asset_stage

        def replace_staged_file_before_registration(managed_media_paths, staged_asset_directory, expected_identities_by_name):
            """Replace a staged file before publication to test rollback preservation.

            Args:
                managed_media_paths: Storage layout for this library.
                staged_asset_directory: Private operation-owned directory receiving staged files.
                expected_identities_by_name: Physical identities before the external replacement.
            """
            replacement_file_path.replace(
                managed_media_paths.resolve_asset_stage_path(staged_asset_directory.directory_stage_key) / "p0.zarr" / "c.0.0.0"
            )
            return publish_asset_stage(managed_media_paths, staged_asset_directory, expected_identities_by_name)

        monkeypatch.setattr(publication, "publish_asset_stage", replace_staged_file_before_registration)
    import_operation_job(MediaOperationControlState(Event(), Event()))
    import_receipt_record = read_import_receipt(media_runtime_service, media_operation_id)
    assert import_receipt_record.operation_status_kind == "failed" and import_receipt_record.is_cleanup_pending
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        assert database_read_session.scalar(select(ManagedFileRecord)) is None
    asset_storage_directory = media_runtime_service.managed_media_paths.resolve_asset_directory("sequence", "sky")
    assert asset_storage_directory.exists() is is_after_move
    retained_file_path = (
        asset_storage_directory / "p0.zarr" / "c.0.0.0"
        if is_after_move
        else next(media_runtime_service.managed_media_paths.library_storage_root.rglob("p0.zarr/c.0.0.0"))
    )
    assert retained_file_path.read_bytes() == b"belongs to user"


def test_retry_preview_rejects_new_import_commit(media_runtime_factory, tmp_path):
    """Verify that retry preview rejects new import commit."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(media_runtime_factory, tmp_path, "image", 1)
    with patch.object(publication, "publish_asset_stage", side_effect=OSError("publication failed")):
        import_operation_job(MediaOperationControlState(Event(), Event()))
    media_import_request = MediaImportInput(
        media_type="image",
        source=HostDirectorySource(kind="host_directory", directory=str(tmp_path / "sky")),
        retry_for={"operation_id": media_operation_id, "unit_index": 0},
    )
    retry_preview_result = build_import_preview(media_runtime_service, media_import_request)
    assert retry_preview_result.is_import_allowed
    with pytest.raises(AstroPhotoError) as raised_operation_error:
        commit_import_plan(media_runtime_service, retry_preview_result.import_preview_identifier, "ordinary-commit")
    assert raised_operation_error.value.application_error_code == ApplicationErrorCode.INVALID_REQUEST
    assert raised_operation_error.value.public_error_details["reason"] == "retry_plan_requires_retry"


def test_recovery_of_committed_members_without_final_receipt(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that recovery of committed members without final receipt."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(media_runtime_factory, tmp_path, "image", 2)
    monkeypatch.setattr(
        import_commit_service,
        "_finish_import_operation",
        lambda *finish_positional_arguments, **finish_keyword_arguments: None,
    )
    import_operation_job(MediaOperationControlState(Event(), Event()))
    media_runtime_service, _ = media_runtime_factory()
    recover_startup_operations(media_runtime_service)
    import_receipt_record = read_import_receipt(media_runtime_service, media_operation_id)
    assert import_receipt_record.operation_status_kind == "completed" and import_receipt_record.created_asset_count == 2
    assert len(list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.zarr"))) == 2


@pytest.mark.parametrize("claiming_asset_type", [None, "image", "sequence"])
def test_interruption_after_directory_rename_reconciles_from_checkpoints(media_runtime_factory, tmp_path, monkeypatch, claiming_asset_type):
    """Reclaim a published directory only if its typed name is still free."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(media_runtime_factory, tmp_path)
    publish_asset_stage = publication.publish_asset_stage

    def emit_publication_interrupt(*publication_positional_arguments):
        """Delegate publication and then raise the interruption selected by the test.

        Args:
            *publication_positional_arguments: Positional arguments forwarded to the wrapped publication.
        """
        publish_asset_stage(*publication_positional_arguments)
        raise KeyboardInterrupt

    monkeypatch.setattr(publication, "publish_asset_stage", emit_publication_interrupt)
    with pytest.raises(KeyboardInterrupt):
        import_operation_job(MediaOperationControlState(Event(), Event()))
    published_directory_path = media_runtime_service.managed_media_paths.resolve_asset_directory("sequence", "sky")
    database_transaction_manager = media_runtime_service.database_transaction_manager
    if claiming_asset_type is not None:
        with database_transaction_manager.open_write_transaction() as database_write_transaction:
            database_write_transaction.database_write_session.add(
                MediaAssetRecord(
                    asset_media_type=claiming_asset_type,
                    media_asset_origin="imported",
                    media_asset_name="SKY",
                    asset_name_key=normalize_search_name_key("SKY"),
                )
            )
    media_runtime_service, _ = media_runtime_factory(RuntimeMediaSettings(max_plan_items=1))
    recover_startup_operations(media_runtime_service)
    recovered_import_receipt = read_import_receipt(media_runtime_service, media_operation_id)
    assert recovered_import_receipt.created_asset_count == 0 and recovered_import_receipt.operation_status_kind == "blocked"
    assert recovered_import_receipt.is_cleanup_pending == (claiming_asset_type == "sequence")
    if claiming_asset_type == "sequence":
        assert len(list(published_directory_path.iterdir())) == 5
    else:
        assert not published_directory_path.exists()


@pytest.mark.parametrize(("windows_error_code", "expected_task_status"), [(None, "failed"), (112, "paused")])
def test_write_failure_drains_siblings_and_discards_only_owned_files(
    media_runtime_factory, tmp_path, monkeypatch, windows_error_code, expected_task_status
):
    """Preserve the failure code when clearing a failed array stage and its siblings."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(media_runtime_factory, tmp_path)
    original_stream_writer = staging._write_stage_stream

    def raise_chunk_write_error(stage_file_path, stage_write_callback, stage_budget_bytes):
        """Raise the selected disk error after the array descriptor is durable.

        Args:
            stage_file_path: Stage destination.
            stage_write_callback: Original file writer.
            stage_budget_bytes: Maximum output length.
        """
        if stage_file_path.name == "c.0.0.0":
            flush_failure_error = OSError("Image flush failed")
            if windows_error_code is not None:
                flush_failure_error.winerror = windows_error_code
            raise flush_failure_error
        return original_stream_writer(stage_file_path, stage_write_callback, stage_budget_bytes)

    monkeypatch.setattr(staging, "_write_stage_stream", raise_chunk_write_error)
    import_operation_job(MediaOperationControlState(Event(), Event()))
    import_receipt_record = read_import_receipt(media_runtime_service, media_operation_id)
    assert import_receipt_record.operation_status_kind == expected_task_status and not import_receipt_record.is_cleanup_pending
    if expected_task_status == "paused":
        assert import_receipt_record.can_resume_import and not import_receipt_record.failed_unit_results
        assert import_receipt_record.operation_error_record.application_error_code == "insufficient_space"
    else:
        assert import_receipt_record.failed_unit_results[0].application_error_code == "import_failed"
    assert not list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.zarr"))
    assert len(list((tmp_path / "sky").glob("*.fit"))) == 5
