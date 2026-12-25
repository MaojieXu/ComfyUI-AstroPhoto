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
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models import ManagedFileRecord, MediaOperationItemRecord
from astrophoto.schemas.media import HostDirectorySource, HostPathsSource, MediaImportInput
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.media.recovery.imports import _recover_import_operation
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import directories, publication, staging
from astrophoto.storage.media import identity as media_file_identity


def schedule_import_operation(media_runtime_factory, temporary_directory_path, media_operation_kind="sequence", item_record_count=5):
    """Create and enqueue one import operation over controlled test files.

    Args:
        media_runtime_factory: Factory creating an isolated runtime and inline operation runner.
        temporary_directory_path: Per-test temporary filesystem directory.
        media_operation_kind: Kind of media operation accepted by this call.
        item_record_count: Number of planned item records in the test scenario.
    """
    media_runtime_service, media_operation_runner = media_runtime_factory(
        RuntimeMediaSettings(import_checkpoint_files=2, conversion_workers=2)
    )
    source_input_directory = temporary_directory_path / "sky"
    source_input_directory.mkdir()
    for i in range(item_record_count):
        fits.writeto(source_input_directory / f"p{i}.fit", numpy.full((3, 7), i, dtype=numpy.uint16), header=fits.Header({"OBJECT": "strip"}))
    import_request_model = MediaImportInput(
        media_type=media_operation_kind, source=HostDirectorySource(kind="host_directory", directory=str(source_input_directory))
    )
    import_plan_snapshot = build_import_preview(media_runtime_service, import_request_model)
    media_operation_id = commit_import_plan(
        media_runtime_service, import_plan_snapshot.import_preview_identifier, "fast-import"
    ).media_operation_identifier
    return media_runtime_service, media_operation_id, media_operation_runner.media_jobs_by_id[media_operation_id]


def test_import_without_content_digest_and_durable_manifest(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that import without content digest and durable manifest."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(media_runtime_factory, tmp_path)
    publication_stage_function = publication.publish_asset_stage

    def verify_durable_manifest(source_file_paths, staged_asset_directory, expected_file_identity):
        """Assert durable item fingerprints before delegating verified directory publication.

        Args:
            source_file_paths: Filesystem paths of the source files.
            staged_asset_directory: Private operation-owned directory receiving staged files.
            expected_file_identity: Expected physical identity for the handled file.
        """
        with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
            operation_work_items = list(database_read_session.scalars(select(MediaOperationItemRecord)))
            assert len(operation_work_items) == len(expected_file_identity) == 5
            assert all(
                i.operation_item_receipt
                == {"fingerprint": expected_file_identity[i.media_operation_item_intent["stored_filename"]].encode_file_identity()}
                for i in operation_work_items
            )
            assert all(
                set(i.media_operation_item_intent["source_fingerprint"]) == {"size_bytes", "modified_ns", "device", "inode"}
                for i in operation_work_items
            )
            assert all(
                "source_sha256" not in i.media_operation_item_intent and "source_size_bytes" not in i.media_operation_item_intent
                for i in operation_work_items
            )
            assert all("stage_key" not in i.media_operation_item_intent for i in operation_work_items)
        return publication_stage_function(source_file_paths, staged_asset_directory, expected_file_identity)

    monkeypatch.setattr(publication, "publish_asset_stage", verify_durable_manifest)
    with (
        patch("hashlib.file_digest") as recorded_plan_digest,
        patch.object(
            media_runtime_service.database_transaction_manager,
            "open_write_transaction",
            wraps=media_runtime_service.database_transaction_manager.open_write_transaction,
        ) as recorded_write_transactions,
    ):
        import_operation_job(MediaOperationControlState(Event(), Event()))
        recorded_plan_digest.assert_not_called()
        # 3 member checkpoints, up to 4 fixed transactions for preparation, registration and completion.
        assert recorded_write_transactions.call_count <= 7
    assert read_import_receipt(media_runtime_service, media_operation_id).operation_status_kind == "completed"
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        for i, managed_file_record in enumerate(
            database_read_session.scalars(select(ManagedFileRecord).order_by(ManagedFileRecord.managed_file_position))
        ):
            source_file_path = (
                media_runtime_service.managed_media_paths.resolve_asset_directory("sequence", "sky")
                / managed_file_record.managed_file_stored_filename
            )
            assert (
                managed_file_record.managed_file_registered_fingerprint
                == media_file_identity.read_media_file_identity(source_file_path, is_single_link_required=True).encode_file_identity()
            )
            assert (
                managed_file_record.managed_file_conversion["source_size_bytes"]
                == (tmp_path / "sky" / managed_file_record.managed_file_original_filename).stat().st_size
            )
            assert "source_sha256" not in managed_file_record.managed_file_conversion
            assert numpy.all(fits.getdata(source_file_path) == i)


def test_independent_image_batch_checks_each_read_once_and_batches_commits(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that independent image batch checks each read once and batches commits."""
    media_runtime_service, media_operation_runner = media_runtime_factory(
        RuntimeMediaSettings(import_checkpoint_files=4, conversion_workers=4)
    )
    source_input_directory = tmp_path / "batch"
    source_input_directory.mkdir()
    for loop_position_index in range(10):
        fits.writeto(
            source_input_directory / f"p{loop_position_index:02d}.fit",
            numpy.full((3, 7), loop_position_index, dtype=numpy.uint16),
            header=fits.Header({"OBJECT": "strip"}),
        )
    media_import_request = MediaImportInput(
        media_type="image",
        source=HostDirectorySource(kind="host_directory", directory=str(source_input_directory)),
    )
    import_plan_snapshot = build_import_preview(media_runtime_service, media_import_request)
    media_operation_id = commit_import_plan(
        media_runtime_service, import_plan_snapshot.import_preview_identifier, "batched-images"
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
    operation_result_payload = read_import_receipt(media_runtime_service, media_operation_id)
    assert (
        operation_result_payload.operation_status_kind == "completed"
        and operation_result_payload.created_asset_count == 10
    )
    assert sorted(opened_source_paths) == sorted(expected_source_paths)
    assert recorded_write_transactions.call_count <= 16


def test_sequence_rejects_inaccessible_second_parent(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that sequence rejects inaccessible second parent."""
    media_runtime_service, media_operation_runner = media_runtime_factory(RuntimeMediaSettings())
    source_file_paths = [tmp_path / "a" / "p0.fit", tmp_path / "b" / "p1.fit"]
    for source_file_path in source_file_paths:
        source_file_path.parent.mkdir()
        fits.writeto(source_file_path, numpy.ones((3, 7), dtype=numpy.uint16), header=fits.Header({"OBJECT": "strip"}))
    media_import_request = MediaImportInput(
        media_type="sequence",
        source=HostPathsSource(kind="host_paths", paths=list(map(str, source_file_paths))),
    )
    import_plan_snapshot = build_import_preview(media_runtime_service, media_import_request)
    media_operation_id = commit_import_plan(
        media_runtime_service, import_plan_snapshot.import_preview_identifier, "mixed-parents"
    ).media_operation_identifier
    original_path_open = Path.open

    def validate_second_source_open(source_file_path, *open_positional_arguments, **open_keyword_arguments):
        """Reject the second sequence source while allowing the first source to open.

        Args:
            source_file_path: Filesystem path of the source file.
            *open_positional_arguments: Positional arguments forwarded to the wrapped path open.
            **open_keyword_arguments: Keyword arguments forwarded to the wrapped path open.
        """
        if source_file_path == source_file_paths[1]:
            raise PermissionError("Second parent inaccessible")
        return original_path_open(source_file_path, *open_positional_arguments, **open_keyword_arguments)

    monkeypatch.setattr(Path, "open", validate_second_source_open)
    media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
    operation_result_payload = read_import_receipt(media_runtime_service, media_operation_id)
    assert (
        operation_result_payload.operation_status_kind == "failed"
        and operation_result_payload.failed_unit_count == 1
    )
    assert operation_result_payload.remaining_unit_count == operation_result_payload.created_asset_count == 0
    assert not list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.fits"))


@pytest.mark.parametrize("failure_scenario_kind", ["stage_identity", "publish_parent"])
def test_batch_preparation_failure_discards_all_owned_stages(media_runtime_factory, tmp_path, monkeypatch, failure_scenario_kind):
    """Verify that batch preparation failure discards all owned stages."""
    from astrophoto.services.media.imports import publish as import_publish_service

    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(media_runtime_factory, tmp_path, "image", 2)
    operation_staging_root = media_runtime_service.managed_media_paths.resolve_library_path(
        "runtime", "staging", "operations", str(media_operation_id)
    )
    observed_stage_sizes = []
    if failure_scenario_kind == "stage_identity":
        set_operation_item_function = import_publish_service._set_operation_item

        def record_stage_identity_failure(*publish_positional_arguments, **publish_keyword_arguments):
            """Simulate failure while persisting an image stage identity.

            Args:
                *publish_positional_arguments: Positional arguments forwarded to the wrapped publisher.
                **publish_keyword_arguments: Keyword arguments forwarded to the wrapped publisher.
            """
            if "asset_stage_identity" in publish_keyword_arguments.get("operation_item_intent", {}):
                observed_stage_sizes.append(len(list(operation_staging_root.iterdir())))
                raise OSError("Cannot save directory identity")
            return set_operation_item_function(*publish_positional_arguments, **publish_keyword_arguments)

        monkeypatch.setattr(import_publish_service, "_set_operation_item", record_stage_identity_failure)
    else:
        asset_storage_parent = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "p0").parent
        ensure_directory_function = type(media_runtime_service.managed_media_paths).ensure_media_directory

        def prepare_destination_parent(managed_file_records, source_file_path):
            """Simulate destination-parent preparation failure while recording staged files.

            Args:
                managed_file_records: Managed-file rows or paths available to the operation.
                source_file_path: Filesystem path of the source file.
            """
            if source_file_path == asset_storage_parent:
                observed_stage_sizes.append(len(list(operation_staging_root.rglob("*.fits"))))
                raise PermissionError("Cannot prepare destination")
            ensure_directory_function(managed_file_records, source_file_path)

        monkeypatch.setattr(type(media_runtime_service.managed_media_paths), "ensure_media_directory", prepare_destination_parent)
    import_operation_job(MediaOperationControlState(Event(), Event()))
    operation_result_payload = read_import_receipt(media_runtime_service, media_operation_id)
    assert observed_stage_sizes == [2]
    assert (
        operation_result_payload.operation_status_kind == "failed"
        and operation_result_payload.failed_unit_count == 2
    )
    assert not operation_result_payload.is_cleanup_pending and not operation_result_payload.created_asset_count
    assert not operation_staging_root.exists()
    assert len(list((tmp_path / "sky").glob("*.fit"))) == 2


def test_source_replaced_after_preview_is_rejected_before_conversion(media_runtime_factory, tmp_path):
    """Verify that source replaced after preview is rejected before conversion."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(
        media_runtime_factory, tmp_path, item_record_count=1
    )
    source_file_path = tmp_path / "sky" / "p0.fit"
    initial_file_stat = source_file_path.stat()
    replacement_file_path = tmp_path / "replacement.fit"
    fits.writeto(replacement_file_path, numpy.ones((3, 7), dtype=numpy.uint16), header=fits.Header({"OBJECT": "strip"}))
    os.utime(replacement_file_path, ns=(initial_file_stat.st_atime_ns, initial_file_stat.st_mtime_ns))
    replacement_file_path.replace(source_file_path)
    operation_page_cursor = source_file_path.stat()
    assert (operation_page_cursor.st_size, operation_page_cursor.st_mtime_ns) == (initial_file_stat.st_size, initial_file_stat.st_mtime_ns)
    assert operation_page_cursor.st_ino != initial_file_stat.st_ino
    with patch("astrophoto.services.media.decoding.convert_to_fits") as conversion_service_function:
        import_operation_job(MediaOperationControlState(Event(), Event()))
        conversion_service_function.assert_not_called()
    assert read_import_receipt(media_runtime_service, media_operation_id).operation_status_kind == "failed"
    assert not media_runtime_service.managed_media_paths.resolve_asset_directory("sequence", "sky").exists()


@pytest.mark.parametrize("is_after_move", [False, True])
def test_replacement_blocks_registration_and_remains_in_place(media_runtime_factory, tmp_path, monkeypatch, is_after_move):
    """Verify that replacement blocks registration and remains in place."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(
        media_runtime_factory, tmp_path, item_record_count=2
    )
    replacement_file_path = tmp_path / "replacement"
    replacement_file_path.write_bytes(b"belongs to user")
    if is_after_move:
        original_operation_callable = directories.rename_without_replacement

        def move_stage_with_replacement(rename_source_path, rename_target_path):
            """Replace a renamed stage file to exercise in-place recovery protection.

            Args:
                rename_source_path: Existing stage-directory name before renaming.
                rename_target_path: Target stage-directory name for the checked rename.
            """
            original_operation_callable(rename_source_path, rename_target_path)
            if replacement_file_path.exists():
                replacement_file_path.replace(rename_target_path / "p0.fits")

        monkeypatch.setattr(directories, "rename_without_replacement", move_stage_with_replacement)
    else:
        original_operation_callable = publication.publish_asset_stage

        def replace_staged_file_before_registration(source_file_paths, staged_asset_directory, expected_file_identity):
            """Replace a staged file before publication to test rollback preservation.

            Args:
                source_file_paths: Filesystem paths of the source files.
                staged_asset_directory: Private operation-owned directory receiving staged files.
                expected_file_identity: Expected physical identity for the handled file.
            """
            replacement_file_path.replace(
                source_file_paths.resolve_asset_stage_path(staged_asset_directory.directory_stage_key) / "p0.fits"
            )
            return original_operation_callable(source_file_paths, staged_asset_directory, expected_file_identity)

        monkeypatch.setattr(publication, "publish_asset_stage", replace_staged_file_before_registration)
    import_operation_job(MediaOperationControlState(Event(), Event()))
    operation_result_payload = read_import_receipt(media_runtime_service, media_operation_id)
    assert operation_result_payload.operation_status_kind == "failed" and operation_result_payload.is_cleanup_pending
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
    import_plan_snapshot = build_import_preview(media_runtime_service, media_import_request)
    assert import_plan_snapshot.is_import_allowed
    with pytest.raises(AstroPhotoError) as raised_operation_error:
        commit_import_plan(media_runtime_service, import_plan_snapshot.import_preview_identifier, "ordinary-commit")
    assert raised_operation_error.value.application_error_code == ApplicationErrorCode.INVALID_REQUEST
    assert raised_operation_error.value.public_error_details["reason"] == "retry_plan_requires_retry"


def test_recovery_of_committed_members_without_final_receipt(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that recovery of committed members without final receipt."""
    from importlib import import_module

    patched_service_instance = import_module("astrophoto.services.media.imports.commit")
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(media_runtime_factory, tmp_path, "image", 2)
    monkeypatch.setattr(
        patched_service_instance,
        "_finish_import_operation",
        lambda *finish_positional_arguments, **finish_keyword_arguments: None,
    )
    import_operation_job(MediaOperationControlState(Event(), Event()))
    _recover_import_operation(media_runtime_service, media_operation_id)
    operation_result_payload = read_import_receipt(media_runtime_service, media_operation_id)
    assert (
        operation_result_payload.operation_status_kind == "completed"
        and operation_result_payload.created_asset_count == 2
    )
    assert len(list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.fits"))) == 2


def test_interruption_after_directory_rename_reconciles_from_checkpoints(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that interruption after directory rename reconciles from checkpoints."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(media_runtime_factory, tmp_path)
    original_operation_callable = publication.publish_asset_stage

    def emit_publication_interrupt(*publication_positional_arguments):
        """Delegate publication and then raise the interruption selected by the test.

        Args:
            *publication_positional_arguments: Positional arguments forwarded to the wrapped publication.
        """
        original_operation_callable(*publication_positional_arguments)
        raise KeyboardInterrupt

    monkeypatch.setattr(publication, "publish_asset_stage", emit_publication_interrupt)
    with pytest.raises(KeyboardInterrupt):
        import_operation_job(MediaOperationControlState(Event(), Event()))
    _recover_import_operation(media_runtime_service, media_operation_id)
    assert not media_runtime_service.managed_media_paths.resolve_asset_directory("sequence", "sky").exists()
    assert read_import_receipt(media_runtime_service, media_operation_id).created_asset_count == 0


def test_truncated_image_is_discarded_before_publication(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that truncated image is discarded before publication."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(
        media_runtime_factory, tmp_path, item_record_count=1
    )
    write_import_callback = staging.write_image_payload
    monkeypatch.setattr(
        staging,
        "write_image_payload",
        lambda managed_file_records, operation_stage_key, image_file_payload, **optional_write_keywords: write_import_callback(
            managed_file_records,
            operation_stage_key,
            image_file_payload[:-1],
            **optional_write_keywords,
        ),
    )
    import_operation_job(MediaOperationControlState(Event(), Event()))
    operation_result_payload = read_import_receipt(media_runtime_service, media_operation_id)
    assert operation_result_payload.operation_status_kind == "failed" and not operation_result_payload.is_cleanup_pending
    assert not list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.fits"))


def test_write_failure_drains_siblings_and_discards_only_owned_files(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that write failure drains siblings and discards only owned files."""
    media_runtime_service, media_operation_id, import_operation_job = schedule_import_operation(media_runtime_factory, tmp_path)
    original_operation_callable = staging.os.fsync

    def flush_fits_with_failure(open_file_descriptor):
        """Fail FITS fsync for the configured staged file size.

        Args:
            open_file_descriptor: Open descriptor passed to filesystem fsync.
        """
        if staging.os.fstat(open_file_descriptor).st_size == 5760:
            raise OSError("FITS flush failed")
        original_operation_callable(open_file_descriptor)

    monkeypatch.setattr(staging.os, "fsync", flush_fits_with_failure)
    import_operation_job(MediaOperationControlState(Event(), Event()))
    operation_result_payload = read_import_receipt(media_runtime_service, media_operation_id)
    assert operation_result_payload.operation_status_kind == "failed" and not operation_result_payload.is_cleanup_pending
    assert not list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.fits"))
    assert len(list((tmp_path / "sky").glob("*.fit"))) == 5
