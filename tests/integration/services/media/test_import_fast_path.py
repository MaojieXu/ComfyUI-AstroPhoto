"""Safety and accounting at the new-asset publish boundary."""

import os
from pathlib import Path
from threading import Event
from unittest.mock import patch

import numpy
import pytest
from astropy.io import fits
from sqlalchemy import select

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.core.constants import FITS_BLOCK_SIZE_BYTES
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models import ManagedFileRecord, MediaAssetRecord, MediaOperationItemRecord
from astrophoto.domain.assets import AssetMediaType
from astrophoto.domain.equipment import normalize_search_name_key
from astrophoto.schemas.media import HostDirectorySource, HostPathsSource, MediaImportInput
from astrophoto.services.media.imports import commit as import_commit_service
from astrophoto.services.media.imports import publish as import_publish_service
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.media.recovery.imports import _recover_import_operation
from astrophoto.services.media.runner import MediaOperationControlState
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
            assert numpy.all(fits.getdata(managed_file_path) == source_frame_index)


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


def test_prefetch_skips_failed_stage_between_copies_and_conversions(media_runtime_factory, tmp_path, monkeypatch):
    """Keep converted pixels with their planned files when a prefetched unit loses its stage."""
    media_runtime_service, media_operation_runner = media_runtime_factory(
        RuntimeMediaSettings(import_checkpoint_files=2, conversion_workers=2)
    )
    source_file_paths = [tmp_path / f"frame{source_frame_index}.fit" for source_frame_index in range(6)]
    for source_frame_index, source_file_path in enumerate(source_file_paths):
        if source_frame_index in (1, 4):
            fits.writeto(source_file_path, numpy.full((3, 7), source_frame_index, dtype=numpy.uint16))
        else:
            write_source_frame(source_file_path, source_frame_index)
    import_preview_result = build_import_preview(
        media_runtime_service,
        MediaImportInput(
            media_type="image",
            source=HostPathsSource(kind="host_paths", paths=[str(source_file_path) for source_file_path in source_file_paths]),
        ),
    )
    assert [planned_import_item.planned_action_kind for planned_import_item in import_preview_result.import_plan_item_records] == [
        "to_fits",
        "copy",
        "to_fits",
        "to_fits",
        "copy",
        "to_fits",
    ]
    media_operation_id = commit_import_plan(
        media_runtime_service, import_preview_result.import_preview_identifier, "prefetch-skip"
    ).media_operation_identifier
    create_asset_stage = publication.create_asset_stage

    def create_stage_except_third(
        managed_media_paths, import_operation_id, asset_unit_index, *asset_stage_arguments, **asset_stage_options
    ):
        """Fail before the second conversion is consumed, leaving later stages available.

        Args:
            managed_media_paths: Library layout for the staged unit.
            import_operation_id: Operation owning the stage.
            asset_unit_index: Index in the full plan, including copies.
            asset_stage_arguments: Asset type and directory name.
            asset_stage_options: Stage key and parent preparation state.
        """
        if asset_unit_index == 2:
            raise PermissionError("Stage unavailable")
        return create_asset_stage(managed_media_paths, import_operation_id, asset_unit_index, *asset_stage_arguments, **asset_stage_options)

    monkeypatch.setattr(publication, "create_asset_stage", create_stage_except_third)
    media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
    import_receipt_record = read_import_receipt(media_runtime_service, media_operation_id)
    assert import_receipt_record.operation_status_kind == "partial"
    assert [failed_unit_record.plan_source_index for failed_unit_record in import_receipt_record.failed_unit_results] == [2]
    assert [created_unit_record.plan_source_index for created_unit_record in import_receipt_record.created_unit_results] == [0, 1, 3, 4, 5]
    for created_unit_record in import_receipt_record.created_unit_results:
        source_frame_index = created_unit_record.plan_source_index
        planned_import_item = import_preview_result.import_plan_item_records[source_frame_index]
        asset_directory_path = media_runtime_service.managed_media_paths.resolve_asset_directory(
            "image", planned_import_item.planned_asset_name
        )
        assert numpy.all(fits.getdata(asset_directory_path / planned_import_item.stored_file_name) == source_frame_index)


def test_image_demo_registers_the_staged_matrix(media_runtime_factory, tmp_path, service_select_recorder):
    """Resolve the managed matrix as a node source and verify its BHWC samples."""
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_runtime_service.is_image_demo_enabled = True
    source_file_path = tmp_path / "ramp.fit"
    source_pixel_array = numpy.arange(21, dtype=numpy.uint16).reshape(3, 7)
    fits.writeto(source_file_path, source_pixel_array)
    import_preview_result = build_import_preview(
        media_runtime_service,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
    )
    planned_import_item = import_preview_result.import_plan_item_records[0]
    assert planned_import_item.planned_action_kind == "to_npy"
    media_operation_id = commit_import_plan(
        media_runtime_service, import_preview_result.import_preview_identifier, "matrix-import"
    ).media_operation_identifier
    media_operation_runner.run_queued_operation(media_operation_id)
    assert read_import_receipt(media_runtime_service, media_operation_id).operation_status_kind == "completed"
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        managed_file_record = database_read_session.scalars(select(ManagedFileRecord)).one()
        imported_asset_id = managed_file_record.media_asset_id
        registered_file_id = managed_file_record.managed_file_id
        assert managed_file_record.managed_file_format == "npy"
        assert managed_file_record.managed_file_stored_filename == planned_import_item.stored_file_name
        assert managed_file_record.managed_file_size_bytes == planned_import_item.estimated_output_bytes
        asset_directory_path = media_runtime_service.managed_media_paths.resolve_asset_directory(
            "image", planned_import_item.planned_asset_name
        )
        stored_matrix_path = asset_directory_path / managed_file_record.managed_file_stored_filename
    source_input_locator = f"asset:{media_runtime_service.database_transaction_manager.library_instance_id}:{imported_asset_id}"
    read_database_engine = media_runtime_service.database_transaction_manager._database_read_engine
    with service_select_recorder(read_database_engine, "from assets", "from managed_files") as matrix_source_queries:
        selected_source_record = resolve_asset_node_source(media_runtime_service, imported_asset_id, None)
    assert selected_source_record.registered_node_type == "AstroPhotoImageSource"
    assert selected_source_record.source_input_locator == source_input_locator
    assert selected_source_record.source_display_title == planned_import_item.planned_asset_name
    _, resolved_file_id, matrix_source_file = resolve_matrix_source_record(media_runtime_service, source_input_locator)
    assert resolved_file_id == registered_file_id and matrix_source_file.is_managed_source
    assert matrix_source_file.read_verified_source_path() == stored_matrix_path
    stored_pixel_matrix = numpy.load(stored_matrix_path, allow_pickle=False)
    numpy.testing.assert_array_equal(stored_pixel_matrix, source_pixel_array[None, :, :, None], strict=True)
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
    assert not list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.fits"))


@pytest.mark.parametrize("failure_scenario_kind", ["stage_identity", "publish_parent"])
def test_batch_preparation_failure_discards_all_owned_stages(media_runtime_factory, tmp_path, monkeypatch, failure_scenario_kind):
    """Verify that batch preparation failure discards all owned stages."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(media_runtime_factory, tmp_path, "image", 2)
    operation_staging_root = media_runtime_service.managed_media_paths.resolve_library_path(
        "runtime", "staging", "operations", str(media_operation_id)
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
                observed_stage_counts.append(len(list(operation_staging_root.rglob("*.fits"))))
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
    with patch("astrophoto.services.media.decoding.convert_to_fits") as fits_conversion_mock:
        import_operation_job(MediaOperationControlState(Event(), Event()))
        fits_conversion_mock.assert_not_called()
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
                replacement_file_path.replace(rename_target_path / "p0.fits")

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
                managed_media_paths.resolve_asset_stage_path(staged_asset_directory.directory_stage_key) / "p0.fits"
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
        asset_storage_directory / "p0.fits"
        if is_after_move
        else next(media_runtime_service.managed_media_paths.library_storage_root.rglob("p0.fits"))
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
    _recover_import_operation(media_runtime_service, media_operation_id)
    import_receipt_record = read_import_receipt(media_runtime_service, media_operation_id)
    assert import_receipt_record.operation_status_kind == "completed" and import_receipt_record.created_asset_count == 2
    assert len(list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.fits"))) == 2


@pytest.mark.parametrize("claiming_asset_type", [None, "image", "sequence"])
def test_interruption_after_directory_rename_reconciles_from_checkpoints(
    media_runtime_factory, tmp_path, monkeypatch, claiming_asset_type, service_select_recorder
):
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
    with service_select_recorder(database_transaction_manager._database_read_engine, "assets.asset_name_key =") as asset_ownership_queries:
        if claiming_asset_type == "sequence":
            with pytest.raises(ValueError, match="belongs to a registered Asset"):
                _recover_import_operation(media_runtime_service, media_operation_id)
            assert len(list(published_directory_path.iterdir())) == 5
        else:
            _recover_import_operation(media_runtime_service, media_operation_id)
            assert not published_directory_path.exists()
    assert read_import_receipt(media_runtime_service, media_operation_id).created_asset_count == 0
    assert len(asset_ownership_queries) == 1 and "media_asset_notes" not in asset_ownership_queries[0]


def test_truncated_image_is_discarded_before_publication(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that truncated image is discarded before publication."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(
        media_runtime_factory, tmp_path, source_file_count=1
    )
    write_image_payload = staging.write_image_payload
    monkeypatch.setattr(
        staging,
        "write_image_payload",
        lambda managed_media_paths, operation_stage_key, image_payload_bytes, **optional_write_keywords: write_image_payload(
            managed_media_paths,
            operation_stage_key,
            image_payload_bytes[:-1],
            **optional_write_keywords,
        ),
    )
    import_operation_job(MediaOperationControlState(Event(), Event()))
    import_receipt_record = read_import_receipt(media_runtime_service, media_operation_id)
    assert import_receipt_record.operation_status_kind == "failed" and not import_receipt_record.is_cleanup_pending
    assert not list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.fits"))


@pytest.mark.parametrize(("windows_error_code", "expected_error_code"), [(None, "import_failed"), (112, "insufficient_space")])
def test_write_failure_drains_siblings_and_discards_only_owned_files(
    media_runtime_factory, tmp_path, monkeypatch, windows_error_code, expected_error_code
):
    """Preserve the failure code when clearing a failed FITS stage and its siblings."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(media_runtime_factory, tmp_path)
    flush_file_descriptor = staging.os.fsync

    def flush_fits_with_failure(open_file_descriptor):
        """Fail FITS fsync for the configured staged file size.

        Args:
            open_file_descriptor: Open descriptor passed to filesystem fsync.
        """
        if staging.os.fstat(open_file_descriptor).st_size == 2 * FITS_BLOCK_SIZE_BYTES:
            flush_failure_error = OSError("FITS flush failed")
            if windows_error_code is not None:
                flush_failure_error.winerror = windows_error_code
            raise flush_failure_error
        flush_file_descriptor(open_file_descriptor)

    monkeypatch.setattr(staging.os, "fsync", flush_fits_with_failure)
    import_operation_job(MediaOperationControlState(Event(), Event()))
    import_receipt_record = read_import_receipt(media_runtime_service, media_operation_id)
    assert import_receipt_record.operation_status_kind == "failed" and not import_receipt_record.is_cleanup_pending
    assert import_receipt_record.failed_unit_results[0].application_error_code == expected_error_code
    assert not list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.fits"))
    assert len(list((tmp_path / "sky").glob("*.fit"))) == 5
