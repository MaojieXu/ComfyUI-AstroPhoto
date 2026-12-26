"""Integration coverage for upload ownership, expiry, protection, and cleanup."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import event
from tests.support.media import prepare_uploaded_media_input

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview, cancel_import_plan
from astrophoto.services.media.imports.uploads import (
    _release_expired_media_uploads,
    begin_media_upload,
    finish_media_upload,
    release_unclaimed_uploads,
)
from astrophoto.services.media.receipts import lookup_operation_receipt, read_import_receipt, read_operation_detail
from astrophoto.services.media.recovery.startup import recover_startup_operations
from astrophoto.storage.media import uploads as media_upload_storage


def test_demo_upload_is_session_scoped_and_regular_upload_stays_durable(database_free_media_factory, monkeypatch):
    """Verify that demo upload is session scoped and regular upload stays durable."""
    library_media_runtime, _ = database_free_media_factory()
    library_media_runtime.is_image_demo_enabled = True
    with monkeypatch.context() as test_monkeypatch_scope:
        recorded_fsync_calls = []
        test_monkeypatch_scope.setattr(media_upload_storage.os, "fsync", recorded_fsync_calls.append)
        media_import_request = prepare_uploaded_media_input(library_media_runtime, 1)
        assert not recorded_fsync_calls
        library_media_runtime.is_image_demo_enabled = False
        prepare_uploaded_media_input(library_media_runtime, 1)
        assert len(recorded_fsync_calls) == 1
    restarted_media_runtime, _ = database_free_media_factory()
    restarted_media_runtime.is_image_demo_enabled = True
    assert media_upload_storage.prepare_upload_path(
        restarted_media_runtime.managed_media_paths,
        media_import_request.import_source_spec.uploaded_file_items[0].source_upload_id,
    ).exists()
    with pytest.raises(AstroPhotoError) as missing_upload_error:
        build_import_preview(restarted_media_runtime, media_import_request)
    assert missing_upload_error.value.public_error_details["reason"] == "upload_expired_or_unavailable"


@pytest.mark.parametrize("uploaded_file_count", [1, 8])
def test_completed_upload_release_queries(
    media_runtime_factory, isolated_transaction_manager, monkeypatch, uploaded_file_count, fixture_fits_probe, service_select_recorder
):
    """Check all unclaimed uploads in one query when an import completes."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    media_import_request = prepare_uploaded_media_input(library_media_runtime, uploaded_file_count)
    upload_preview_plan = build_import_preview(library_media_runtime, media_import_request)
    accepted_operation_receipt = commit_import_plan(library_media_runtime, upload_preview_plan.import_preview_identifier, "upload-series")
    media_operation_id = accepted_operation_receipt.media_operation_identifier
    assert read_operation_detail(library_media_runtime, media_operation_id, operation_caller_scope="workbench").is_operation_cancellable
    assert not read_operation_detail(library_media_runtime, media_operation_id, operation_caller_scope="agent").is_operation_cancellable
    with pytest.raises(AstroPhotoError):
        cancel_import_plan(library_media_runtime, upload_preview_plan.import_preview_identifier, operation_caller_scope="workbench")
    recorded_release_queries = []

    from astrophoto.services.media.imports import commit as import_commit_service

    release_completed_uploads = import_commit_service._release_completed_uploads

    def measure_upload_release(media_runtime_service, media_operation_id, browser_upload_ids):
        """Measure the database reads caused by completed-upload release.

        Args:
            media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
            media_operation_id: Identifier of the durable media operation.
            browser_upload_ids: Set of upload identifiers eligible for cleanup.
        """
        with service_select_recorder(isolated_transaction_manager._database_read_engine, "asset_operation") as upload_release_queries:
            release_completed_uploads(media_runtime_service, media_operation_id, browser_upload_ids)
        recorded_release_queries.extend(upload_release_queries)

    monkeypatch.setattr(import_commit_service, "_release_completed_uploads", measure_upload_release)
    media_operation_runner.run_queued_operation(media_operation_id)
    assert len(recorded_release_queries) == 1
    assert read_import_receipt(library_media_runtime, media_operation_id).created_asset_count == uploaded_file_count
    assert not library_media_runtime._browser_uploads_by_id
    assert upload_preview_plan.import_preview_identifier not in library_media_runtime._import_plans_by_id
    assert (
        commit_import_plan(library_media_runtime, upload_preview_plan.import_preview_identifier, "upload-series").media_operation_identifier
        == media_operation_id
    )
    replayed_operation_detail = lookup_operation_receipt(
        library_media_runtime, "import", "upload-series", operation_caller_scope="workbench"
    )
    assert "request_metadata" not in replayed_operation_detail.operation_result_payload


def test_cancel_previews_preserves_shared_upload(empty_query_media_factory, tmp_path, fixture_fits_probe):
    """Verify that cancel previews preserves shared upload."""
    library_media_runtime, _ = empty_query_media_factory()
    media_import_request = prepare_uploaded_media_input(library_media_runtime, 1)
    browser_upload_id = media_import_request.import_source_spec.uploaded_file_items[0].source_upload_id
    first_import_plan = build_import_preview(library_media_runtime, media_import_request)
    second_import_plan = build_import_preview(library_media_runtime, media_import_request)
    with pytest.raises(AstroPhotoError):
        cancel_import_plan(library_media_runtime, first_import_plan.import_preview_identifier, operation_caller_scope="agent")
    cancel_import_plan(library_media_runtime, first_import_plan.import_preview_identifier, operation_caller_scope="workbench")
    with pytest.raises(AstroPhotoError):
        commit_import_plan(library_media_runtime, first_import_plan.import_preview_identifier, "revoked")
    release_unclaimed_uploads(library_media_runtime, {browser_upload_id}, operation_caller_scope="workbench")
    assert browser_upload_id in library_media_runtime._browser_uploads_by_id
    cancel_import_plan(library_media_runtime, second_import_plan.import_preview_identifier, operation_caller_scope="workbench")
    release_unclaimed_uploads(library_media_runtime, {browser_upload_id}, operation_caller_scope="workbench")
    assert not list(tmp_path.rglob("*.upload"))


def test_batch_release_checks_owners_before_cleanup_and_reads_protection_once(
    empty_query_media_factory, empty_query_manager, tmp_path
):
    """Verify that batch release checks owners before cleanup and reads protection once."""
    library_media_runtime, _ = empty_query_media_factory()
    media_import_request = prepare_uploaded_media_input(library_media_runtime, 8)
    selected_upload_ids = {
        uploaded_file_item.source_upload_id for uploaded_file_item in media_import_request.import_source_spec.uploaded_file_items
    }
    with pytest.raises(AstroPhotoError):
        release_unclaimed_uploads(library_media_runtime, selected_upload_ids, operation_caller_scope="agent")
    assert set(library_media_runtime._browser_uploads_by_id) == selected_upload_ids
    read_transaction_connections = []

    def record_read_transaction_start(observed_database_connection):
        """Record each begin event on the isolated read engine.

        Args:
            observed_database_connection: SQLAlchemy connection supplied by the SQLAlchemy event.
        """
        read_transaction_connections.append(observed_database_connection)

    event.listen(empty_query_manager._database_read_engine, "begin", record_read_transaction_start)
    try:
        release_unclaimed_uploads(
            library_media_runtime,
            set(sorted(selected_upload_ids)[:4]),
            operation_caller_scope="workbench",
        )
        assert len(read_transaction_connections) == 1 and len(library_media_runtime._browser_uploads_by_id) == 4
        _release_expired_media_uploads(library_media_runtime, datetime.now(UTC) + timedelta(days=1))
        assert len(read_transaction_connections) == 2 and not library_media_runtime._browser_uploads_by_id
    finally:
        event.remove(empty_query_manager._database_read_engine, "begin", record_read_transaction_start)
    assert not list(tmp_path.rglob("*.upload"))


def test_mixed_owner_uploads_are_rejected_before_any_file_is_removed(database_free_media_factory):
    """A foreign upload in a batch protects the caller's own file from partial deletion."""
    library_media_runtime, _ = database_free_media_factory()
    media_import_request = prepare_uploaded_media_input(library_media_runtime, 1)
    workbench_upload_id = media_import_request.import_source_spec.uploaded_file_items[0].source_upload_id
    agent_upload_id = str(uuid4())
    agent_upload_writer = begin_media_upload(library_media_runtime, agent_upload_id)
    agent_upload_writer.write_upload_chunk(b"agent")
    finish_media_upload(library_media_runtime, agent_upload_writer, operation_caller_scope="agent")
    selected_upload_ids = {workbench_upload_id, agent_upload_id}
    with pytest.raises(AstroPhotoError) as foreign_upload_error:
        release_unclaimed_uploads(library_media_runtime, selected_upload_ids, operation_caller_scope="workbench")
    assert foreign_upload_error.value.application_error_code == "RESOURCE_NOT_FOUND"
    assert set(library_media_runtime._browser_uploads_by_id) == selected_upload_ids
    for browser_upload_id in selected_upload_ids:
        assert media_upload_storage.prepare_upload_path(library_media_runtime.managed_media_paths, browser_upload_id).is_file()


def test_preview_expiry_protects_queued_upload_until_completion(media_runtime_factory, fixture_fits_probe):
    """The preview expires after its last valid instant, while the queued operation still owns the file."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    media_import_request = prepare_uploaded_media_input(library_media_runtime, 1)
    browser_upload_id = media_import_request.import_source_spec.uploaded_file_items[0].source_upload_id
    upload_file_path = media_upload_storage.prepare_upload_path(library_media_runtime.managed_media_paths, browser_upload_id)
    upload_preview_plan = build_import_preview(library_media_runtime, media_import_request)
    import_preview_id = upload_preview_plan.import_preview_identifier
    accepted_import_receipt = commit_import_plan(library_media_runtime, import_preview_id, "queued-expiry")
    queued_plan_snapshot = library_media_runtime._import_plans_by_id[import_preview_id]
    last_valid_instant = queued_plan_snapshot.preview_created_at + timedelta(
        seconds=library_media_runtime.media_runtime_settings.preview_ttl_seconds
    )
    _release_expired_media_uploads(library_media_runtime, last_valid_instant)
    assert import_preview_id in library_media_runtime._import_plans_by_id
    _release_expired_media_uploads(library_media_runtime, last_valid_instant + timedelta(microseconds=1))
    assert import_preview_id not in library_media_runtime._import_plans_by_id
    assert browser_upload_id in library_media_runtime._browser_uploads_by_id and upload_file_path.is_file()
    media_operation_runner.run_queued_operation(accepted_import_receipt.media_operation_identifier)
    assert read_import_receipt(library_media_runtime, accepted_import_receipt.media_operation_identifier).created_asset_count == 1
    assert browser_upload_id not in library_media_runtime._browser_uploads_by_id and not upload_file_path.exists()


def test_startup_recovery_uses_the_ttl_expired_upload_cutoff(empty_query_media_factory, monkeypatch):
    """Verify that startup recovery uses the ttl expired upload cutoff."""
    library_media_runtime, _ = empty_query_media_factory()
    observed_expiration_cutoffs = []

    def record_expired_upload_cleanup(managed_media_paths, *, expiration_cutoff_time):
        """Capture the expiry cutoff passed to upload cleanup.

        Args:
            managed_media_paths: Checked storage path service for the active library.
            expiration_cutoff_time: Expiry cutoff used by upload cleanup.
        """
        observed_expiration_cutoffs.append(expiration_cutoff_time)
        return 0, 0

    monkeypatch.setattr(media_upload_storage, "remove_expired_uploads", record_expired_upload_cleanup)
    recover_startup_operations(library_media_runtime)

    assert observed_expiration_cutoffs
    assert observed_expiration_cutoffs[0] <= datetime.now(UTC) - timedelta(
        seconds=library_media_runtime.media_runtime_settings.preview_ttl_seconds - 1
    )
