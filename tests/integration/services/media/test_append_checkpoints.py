"""Integration coverage for append checkpoints, rollback, and startup recovery."""

from threading import Event
from unittest.mock import patch

import pytest
from sqlalchemy import select
from tests.support.media import create_asset_file, read_fixture_pixels

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import ManagedFileRecord
from astrophoto.database.models.media_operations import MediaOperationItemRecord
from astrophoto.schemas.media import HostPathsSource, MediaImportInput, SequenceAppendTarget
from astrophoto.services.media.imports import append
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_import_receipt, read_operation_detail
from astrophoto.services.media.recovery.startup import recover_startup_operations
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import publication, reading


@pytest.fixture
def queued_append_scenario(media_runtime_factory, isolated_transaction_manager, tmp_path, fixture_fits_probe, request):
    """Prepare an append operation with parameterized item count and checkpoint size.

    Args:
        media_runtime_factory: Factory creating an isolated runtime and inline operation runner.
        isolated_transaction_manager: Isolated database manager shared by the test runtime.
        tmp_path: Pytest temporary filesystem directory.
        fixture_fits_probe: Fixture replacing FITS probing with deterministic metadata.
        request: Pytest request exposing the active indirect parameter.
    """
    appended_frame_count, files_per_checkpoint = getattr(request, "param", (5, 2))
    library_media_runtime, media_operation_runner = media_runtime_factory(
        RuntimeMediaSettings(import_checkpoint_files=files_per_checkpoint)
    )
    media_asset_id, _, asset_row_version = create_asset_file(
        isolated_transaction_manager, library_media_runtime.managed_media_paths, asset_media_type="sequence"
    )
    source_file_paths = [tmp_path / f"extra{source_frame_index}.fit" for source_frame_index in range(appended_frame_count)]
    for source_file_path in source_file_paths:
        source_file_path.write_bytes(b"FITS-CONTENT")
    append_preview_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(source_file_path) for source_file_path in source_file_paths]),
            append_to=SequenceAppendTarget(asset_id=media_asset_id, expected_version=asset_row_version),
            order="explicit",
        ),
    )
    media_operation_id = commit_import_plan(
        library_media_runtime, append_preview_plan.import_preview_identifier, "checkpoint-append"
    ).media_operation_identifier
    return (
        library_media_runtime,
        media_operation_runner.media_jobs_by_id[media_operation_id],
        media_operation_id,
        media_asset_id,
        asset_row_version,
    )


@pytest.mark.parametrize(
    ("queued_append_scenario", "appended_frame_count", "checkpoint_batch_count"),
    [((5, 2), 5, 3), ((64, 64), 64, 1)],
    indirect=["queued_append_scenario"],
)
def test_append_writes_three_checkpoints_per_batch_and_registers_once(
    queued_append_scenario, isolated_transaction_manager, appended_frame_count, checkpoint_batch_count, service_select_recorder
):
    """Verify that append writes three checkpoints per batch and registers once."""
    library_media_runtime, media_operation_job, media_operation_id, media_asset_id, asset_row_version = queued_append_scenario
    with (
        patch.object(
            isolated_transaction_manager, "open_write_transaction", wraps=isolated_transaction_manager.open_write_transaction
        ) as recorded_write_transactions,
        patch.object(reading, "list_asset_entries", wraps=reading.list_asset_entries) as recorded_manifest_scans,
        service_select_recorder(isolated_transaction_manager._database_write_engine, "from managed_files ") as target_file_queries,
    ):
        media_operation_job(MediaOperationControlState(Event(), Event()))
    media_operation_receipt = read_import_receipt(library_media_runtime, media_operation_id)
    assert media_operation_receipt.added_file_count == appended_frame_count
    assert media_operation_receipt.asset_file_count == appended_frame_count + 1
    assert library_media_runtime.asset_record_service.read_asset_detail(media_asset_id).asset_row_version == asset_row_version + 1
    assert recorded_write_transactions.call_count == 3 * checkpoint_batch_count + 2  # Atomic registration and task completion.
    assert recorded_manifest_scans.call_count == 2
    assert len(target_file_queries) == 1


def test_append_after_frame_deletion_uses_last_position(media_runtime_factory, isolated_transaction_manager, tmp_path, fixture_fits_probe):
    """A sequence with only position 4 left must append at 5 and report two files."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    media_asset_id, existing_file_id, asset_row_version = create_asset_file(
        isolated_transaction_manager, library_media_runtime.managed_media_paths, asset_media_type="sequence"
    )
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.get(ManagedFileRecord, existing_file_id).managed_file_position = 4
    next_frame_path = tmp_path / "new.fit"
    next_frame_path.write_bytes(b"FITS-CONTENT")
    append_preview_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(next_frame_path)]),
            append_to=SequenceAppendTarget(asset_id=media_asset_id, expected_version=asset_row_version),
        ),
    )
    append_operation_id = commit_import_plan(
        library_media_runtime, append_preview_plan.import_preview_identifier, "sparse-sequence"
    ).media_operation_identifier
    media_operation_runner.media_jobs_by_id.pop(append_operation_id)(MediaOperationControlState(Event(), Event()))
    append_operation_receipt = read_import_receipt(library_media_runtime, append_operation_id)
    assert append_operation_receipt.added_file_count == 1 and append_operation_receipt.asset_file_count == 2
    with isolated_transaction_manager.open_read_session() as database_read_session:
        stored_frame_positions = database_read_session.scalars(
            select(ManagedFileRecord.managed_file_position)
            .where(ManagedFileRecord.media_asset_id == media_asset_id)
            .order_by(ManagedFileRecord.managed_file_position)
        )
        assert list(stored_frame_positions) == [4, 5]


def test_registration_failure_after_flush_rolls_back_all_batches(queued_append_scenario):
    """Verify that registration failure after flush rolls back all batches."""
    library_media_runtime, media_operation_job, media_operation_id, media_asset_id, asset_row_version = queued_append_scenario
    with patch.object(append, "append_asset_sources", side_effect=ValueError("registration failed")) as register_append_sources:
        media_operation_job(MediaOperationControlState(Event(), Event()))
    register_append_sources.assert_called_once()
    assert read_import_receipt(library_media_runtime, media_operation_id).operation_status_kind == "failed"
    assert not read_operation_detail(library_media_runtime, media_operation_id).is_cleanup_pending
    asset_detail_snapshot = library_media_runtime.asset_record_service.read_asset_detail(media_asset_id)
    assert asset_detail_snapshot.asset_file_count == 1 and asset_detail_snapshot.asset_row_version == asset_row_version
    assert {
        stored_file_path.name
        for stored_file_path in library_media_runtime.managed_media_paths.resolve_asset_directory("sequence", "Source").iterdir()
    } == {"source.zarr"}


@pytest.mark.parametrize("failure_scenario_kind", ["ordinary", "interruption", "replacement"])
def test_failure_after_rename_before_publication_checkpoint(
    queued_append_scenario, media_runtime_factory, isolated_transaction_manager, failure_scenario_kind
):
    """Roll back only owned files if a successful move has no publication receipt."""
    library_media_runtime, media_operation_job, media_operation_id, media_asset_id, asset_row_version = queued_append_scenario
    asset_storage_directory = library_media_runtime.managed_media_paths.resolve_asset_directory("sequence", "Source")
    publish_staged_frame = publication.publish_staged_file

    def emit_publication_interrupt(*publication_positional_arguments, **publication_keyword_arguments):
        """Delegate publication and then raise the interruption selected by the test.

        Args:
            *publication_positional_arguments: Positional arguments forwarded to the wrapped publication.
            **publication_keyword_arguments: Keyword arguments forwarded to the wrapped publication.
        """
        published_media_file = publish_staged_frame(*publication_positional_arguments, **publication_keyword_arguments)
        if published_media_file.stored_media_filename == "extra2.zarr":
            if failure_scenario_kind == "ordinary":
                raise OSError("lost publication return")
            raise AstroPhotoError(ApplicationErrorCode.WRITE_UNCONFIRMED)
        return published_media_file

    with patch.object(publication, "publish_staged_file", emit_publication_interrupt):
        media_operation_job(MediaOperationControlState(Event(), Event()))
    expected_file_names = {"source.zarr"}
    if failure_scenario_kind != "ordinary":
        with isolated_transaction_manager.open_read_session() as database_read_session:
            operation_work_item = database_read_session.get(MediaOperationItemRecord, (media_operation_id, 2))
            assert operation_work_item.media_operation_item_stage == "staged"
            assert operation_work_item.operation_item_receipt[
                "relative_key"
            ] == library_media_runtime.managed_media_paths.build_asset_relative_key("sequence", "Source", "extra2.zarr")
            assert (
                operation_work_item.operation_item_receipt["fingerprint"]
                == reading.read_managed_file_identity(
                    library_media_runtime.managed_media_paths, operation_work_item.operation_item_receipt["relative_key"]
                ).encode_file_identity()
            )
        if failure_scenario_kind == "replacement":
            replacement_file_path = asset_storage_directory / "extra0.zarr" / "c.0.0.0"
            replacement_file_path.write_bytes(b"replacement")
            expected_file_names.add(replacement_file_path.parent.name)
        library_media_runtime, _ = media_runtime_factory(library_media_runtime.media_runtime_settings)
        recover_startup_operations(library_media_runtime)
        recovered_append_detail = read_operation_detail(library_media_runtime, media_operation_id)
        assert recovered_append_detail.operation_status_kind == "blocked"
        assert recovered_append_detail.is_cleanup_pending == (failure_scenario_kind == "replacement")
        if failure_scenario_kind == "replacement":
            assert replacement_file_path.read_bytes() == b"replacement"
    else:
        assert read_import_receipt(library_media_runtime, media_operation_id).operation_status_kind == "failed"
    assert {directory_entry_path.name for directory_entry_path in asset_storage_directory.iterdir()} == expected_file_names
    asset_detail_snapshot = library_media_runtime.asset_record_service.read_asset_detail(media_asset_id)
    assert asset_detail_snapshot.asset_file_count == 1 and asset_detail_snapshot.asset_row_version == asset_row_version


def test_recovery_preserves_stage_without_checkpointed_identity(queued_append_scenario, media_runtime_factory):
    """Verify that recovery preserves stage without checkpointed identity."""
    library_media_runtime, media_operation_job, media_operation_id, _, _ = queued_append_scenario
    prepare_append_frame = append.prepare_import_file
    staged_media_file_records = []

    def emit_interrupt_after_prepare(*prepare_positional_arguments, **prepare_keyword_arguments):
        """Record a staged file and raise an unconfirmed error before publication.

        Args:
            *prepare_positional_arguments: Positional arguments forwarded to the wrapped file preparer.
            **prepare_keyword_arguments: Keyword arguments forwarded to the wrapped file preparer.
        """
        staged_media_file_records.append(prepare_append_frame(*prepare_positional_arguments, **prepare_keyword_arguments)[0])
        raise AstroPhotoError(ApplicationErrorCode.WRITE_UNCONFIRMED)

    with patch.object(append, "prepare_import_file", emit_interrupt_after_prepare):
        media_operation_job(MediaOperationControlState(Event(), Event()))
    library_media_runtime, _ = media_runtime_factory(library_media_runtime.media_runtime_settings)
    recover_startup_operations(library_media_runtime)
    assert read_operation_detail(library_media_runtime, media_operation_id).is_cleanup_pending
    staged_image_path = library_media_runtime.managed_media_paths.resolve_operation_stage_path(
        staged_media_file_records[0].storage_relative_key
    )
    assert read_fixture_pixels(staged_image_path)[0, 0, 0] == ord("F")
