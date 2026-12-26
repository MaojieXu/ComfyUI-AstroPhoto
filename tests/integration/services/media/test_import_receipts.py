"""Integration coverage for import receipts, idempotency, paging, and retry."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

import pytest
from sqlalchemy import event, select
from tests.support.media import create_asset_file, read_fixture_pixels

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import ManagedFileRecord
from astrophoto.database.repositories.media_operations import get_media_operation, update_media_operation_item
from astrophoto.schemas.media import HostPathsSource, MediaImportInput, OperationListInput, RetryImportInput
from astrophoto.services.media.deletion import read_asset_deletion_impact
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.imports.retry import retry_import_operation
from astrophoto.services.media.receipts import list_operation_receipts, lookup_operation_receipt, read_import_receipt, read_operation_detail
from astrophoto.services.media.runner import MediaQueueFullError
from astrophoto.storage.media import publication as media_publication_service


def test_historical_project_import_receipt_is_readable_but_cannot_retry_to_retired_destination(
    media_runtime_factory, tmp_path, fixture_fits_probe
):
    """Verify that historical project import receipt is readable but cannot retry to retired destination."""
    source_file_path = tmp_path / "Light.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_import_request = MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)]))
    import_preview_plan = build_import_preview(media_runtime_service, media_import_request)
    accepted_operation_receipt = commit_import_plan(media_runtime_service, import_preview_plan.import_preview_identifier, "historic-import")
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(
            database_write_transaction.database_write_session,
            accepted_operation_receipt.media_operation_identifier,
        )
        saved_media_receipt = dict(media_operation_record.media_operation_receipt)
        saved_media_receipt["request_metadata"] = {
            **saved_media_receipt["request_metadata"],
            "project_target": {"project_id": 1, "folder_id": 2},
        }
        media_operation_record.media_operation_receipt = saved_media_receipt
    historical_import_receipt = read_import_receipt(media_runtime_service, accepted_operation_receipt.media_operation_identifier)
    assert historical_import_receipt.operation_status_kind == "completed" and historical_import_receipt.created_asset_count == 1
    assert (
        media_runtime_service.asset_record_service.read_asset_detail(
            historical_import_receipt.created_unit_results[0].created_asset_identifier
        ).asset_display_name
        == "Light"
    )

    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(
            database_write_transaction.database_write_session,
            accepted_operation_receipt.media_operation_identifier,
        )
        media_operation_record.media_operation_status = "failed"
    with pytest.raises(AstroPhotoError) as retired_target_error:
        retry_import_operation(
            media_runtime_service,
            accepted_operation_receipt.media_operation_identifier,
            RetryImportInput(unit_indices=[0], idempotency_key="retired-target"),
            operation_caller_scope="workbench",
        )
    assert retired_target_error.value.public_error_details == {"reason": "project_target_retired"}


def test_simultaneous_same_preview_commit_returns_one_operation(media_runtime_factory, tmp_path, fixture_fits_probe, monkeypatch):
    """Verify that simultaneous same preview commit returns one operation."""
    source_file_path = tmp_path / "Light.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    library_media_runtime, media_operation_runner = media_runtime_factory()
    import_preview_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
    )

    operation_start_barrier = Barrier(2)
    recorded_job_submissions = []
    original_submit_callback = media_operation_runner.submit_media_operation

    def record_job_submission(media_operation_id, media_work_callback):
        """Record each runner submission before delegating to the original callback.

        Args:
            media_operation_id: Identifier of the durable media operation.
            media_work_callback: Worker callback registered with the inline runner.
        """
        recorded_job_submissions.append(media_operation_id)
        return original_submit_callback(media_operation_id, media_work_callback)

    monkeypatch.setattr(media_operation_runner, "submit_media_operation", record_job_submission)

    def submit_same_import_preview():
        """Synchronize two threads committing the same import preview."""
        operation_start_barrier.wait(timeout=2)
        return commit_import_plan(library_media_runtime, import_preview_plan.import_preview_identifier, "same-action")

    with ThreadPoolExecutor(max_workers=2) as operation_job_executor:
        first_accepted_operation, second_accepted_operation = list(
            operation_job_executor.map(lambda _worker_slot_index: submit_same_import_preview(), range(2))
        )

    assert second_accepted_operation.media_operation_identifier == first_accepted_operation.media_operation_identifier
    assert recorded_job_submissions == [first_accepted_operation.media_operation_identifier]
    media_operation_runner.run_queued_operation(first_accepted_operation.media_operation_identifier)
    assert read_import_receipt(library_media_runtime, second_accepted_operation.media_operation_identifier).created_asset_count == 1


@pytest.fixture
def observed_item_queries(isolated_transaction_manager):
    """Observe operation-item SELECT queries on both isolated database engines.

    Args:
        isolated_transaction_manager: Isolated database manager shared by the test runtime.
    """
    recorded_item_queries = []

    def record_import_item_query(
        observed_database_connection,
        observed_database_cursor,
        executed_sql_statement,
        statement_sql_parameters,
        statement_execution_context,
        is_bulk_execution,
    ):
        """Record SELECT statements that target operation items.

        Args:
            observed_database_connection: SQLAlchemy connection supplied by the SQLAlchemy event.
            observed_database_cursor: SQLAlchemy cursor supplied by the query event.
            executed_sql_statement: SQL statement supplied to the SQLAlchemy event.
            statement_sql_parameters: Bound parameters supplied to the SQLAlchemy event.
            statement_execution_context: SQLAlchemy execution context supplied to the event.
            is_bulk_execution: Whether SQLAlchemy reports executemany execution.
        """
        if executed_sql_statement.startswith("SELECT") and "asset_operation_items" in executed_sql_statement:
            recorded_item_queries.append((observed_database_connection.engine, executed_sql_statement))

    database_sql_engines = (isolated_transaction_manager._database_read_engine, isolated_transaction_manager._database_write_engine)
    for database_sql_engine in database_sql_engines:
        event.listen(database_sql_engine, "before_cursor_execute", record_import_item_query)
    try:
        yield recorded_item_queries
    finally:
        for database_sql_engine in database_sql_engines:
            event.remove(database_sql_engine, "before_cursor_execute", record_import_item_query)


def test_failed_import_unit_can_retry_and_receipt_replaces_stale_failure(
    media_runtime_factory, tmp_path, fixture_fits_probe, observed_item_queries
):
    """Verify that failed import unit can retry and receipt replaces stale failure."""
    source_file_path = tmp_path / "Light.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    library_media_runtime, media_operation_runner = media_runtime_factory()
    import_preview_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
    )
    accepted_operation_receipt = commit_import_plan(
        library_media_runtime, import_preview_plan.import_preview_identifier, "retryable-import"
    )
    with patch.object(media_publication_service, "publish_asset_stage", side_effect=OSError("temporary publication failure")):
        media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    observed_item_queries.clear()
    failed_operation_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
    assert len(observed_item_queries) == 1 and failed_operation_receipt.retryable_unit_indices == [0]
    assert failed_operation_receipt.operation_status_kind == "failed"
    assert failed_operation_receipt.failed_unit_count == 1
    failed_unit_result = failed_operation_receipt.failed_unit_results[0]
    assert failed_unit_result.plan_source_index == 0 and failed_unit_result.is_unit_retryable
    foreign_import_receipt = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier, operation_caller_scope="agent"
    )
    assert not foreign_import_receipt.retryable_unit_indices and not foreign_import_receipt.failed_unit_results[0].is_unit_retryable
    assert foreign_import_receipt.failed_unit_results[0].failure_reason_code == failed_unit_result.failure_reason_code
    assert read_operation_detail(
        library_media_runtime,
        accepted_operation_receipt.media_operation_identifier,
        operation_caller_scope="workbench",
    ).retryable_unit_indices == [0]

    observed_item_queries.clear()
    accepted_retry_receipt = retry_import_operation(
        library_media_runtime,
        accepted_operation_receipt.media_operation_identifier,
        RetryImportInput(unit_indices=[0], idempotency_key="retry-once"),
        operation_caller_scope="workbench",
    )
    assert accepted_retry_receipt.media_operation_identifier == accepted_operation_receipt.media_operation_identifier
    assert [database_sql_engine for database_sql_engine, _ in observed_item_queries] == [
        library_media_runtime.database_transaction_manager._database_read_engine,
        library_media_runtime.database_transaction_manager._database_write_engine,
    ]
    assert all("unit_index IN" in executed_sql_statement for _, executed_sql_statement in observed_item_queries)
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    completed_operation_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
    assert completed_operation_receipt.operation_status_kind == "completed"
    assert completed_operation_receipt.created_asset_count == 1
    assert completed_operation_receipt.failed_unit_count == 0
    assert completed_operation_receipt.remaining_unit_indices == []
    assert (
        lookup_operation_receipt(
            library_media_runtime,
            "import",
            "retry-once",
            original_operation_id=accepted_operation_receipt.media_operation_identifier,
            operation_caller_scope="workbench",
        ).media_operation_identifier
        == accepted_operation_receipt.media_operation_identifier
    )
    observed_item_queries.clear()
    assert (
        retry_import_operation(
            library_media_runtime,
            accepted_operation_receipt.media_operation_identifier,
            RetryImportInput(unit_indices=[0], idempotency_key="retry-once"),
            operation_caller_scope="workbench",
        ).operation_status_kind
        == "completed"
    )
    assert not observed_item_queries


def test_retry_rechecks_all_sequence_members_at_write(media_runtime_factory, tmp_path, monkeypatch, fixture_fits_probe):
    """Verify that retry rechecks all sequence members at write."""
    from astrophoto.services.media.imports import retry as import_retry_service

    library_media_runtime, media_operation_runner = media_runtime_factory()
    source_file_paths = [tmp_path / source_file_name for source_file_name in ("A.fit", "B.fit")]
    for source_file_path in source_file_paths:
        source_file_path.write_bytes(b"FITS-CONTENT")
    host_paths_source = HostPathsSource(kind="host_paths", paths=[str(source_file_path) for source_file_path in source_file_paths])
    import_preview_plan = build_import_preview(
        library_media_runtime, MediaImportInput(media_type="sequence", name="Lights", source=host_paths_source)
    )
    media_operation_id = commit_import_plan(
        library_media_runtime, import_preview_plan.import_preview_identifier, "sequence"
    ).media_operation_identifier

    with patch.object(media_publication_service, "publish_asset_stage", side_effect=OSError("temporary publication failure")):
        media_operation_runner.run_queued_operation(media_operation_id, should_dequeue_job=True)
    assert read_import_receipt(library_media_runtime, media_operation_id).retryable_unit_indices == [0]
    load_import_plan = import_retry_service._load_import_plan

    def record_second_member_result(*preview_lookup_arguments):
        """Inject a committed second result before loading the retry plan.

        Args:
            *preview_lookup_arguments: Positional arguments forwarded to the wrapped retry-plan loader.
        """
        with library_media_runtime.database_transaction_manager.open_write_transaction() as database_write_transaction:
            update_media_operation_item(
                database_write_transaction.database_write_session, media_operation_id, 1, {"result": {"asset_id": 9}}
            )
        return load_import_plan(*preview_lookup_arguments)

    monkeypatch.setattr(import_retry_service, "_load_import_plan", record_second_member_result)
    retry_import_request = RetryImportInput(unit_indices=[0], idempotency_key="retry-sequence")
    with pytest.raises(AstroPhotoError) as raised_operation_error:
        retry_import_operation(library_media_runtime, media_operation_id, retry_import_request, operation_caller_scope="workbench")
    assert raised_operation_error.value.application_error_code == "REVISION_CONFLICT"
    assert not media_operation_runner.media_jobs_by_id
    assert read_operation_detail(library_media_runtime, media_operation_id).retryable_unit_indices == []
    reconciled_import_receipt = read_import_receipt(library_media_runtime, media_operation_id)
    assert reconciled_import_receipt.created_asset_count == 1 and reconciled_import_receipt.failed_unit_count == 0
    assert reconciled_import_receipt.created_unit_results[0].created_asset_identifier == 9
    assert reconciled_import_receipt.created_unit_results[0].plan_source_index == 1


def test_initial_import_propagates_unexpected_duplicate_job(media_runtime_factory, tmp_path, fixture_fits_probe):
    """A duplicate job on first admission remains a runner error."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    source_file_path = tmp_path / "Light.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    import_preview_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
    )
    with (
        patch.object(media_operation_runner, "submit_media_operation", side_effect=ValueError("already scheduled")),
        pytest.raises(ValueError, match="already scheduled"),
    ):
        commit_import_plan(library_media_runtime, import_preview_plan.import_preview_identifier, "duplicate-job")
    assert not media_operation_runner.media_jobs_by_id


@pytest.mark.parametrize("submission_error_type", [MediaQueueFullError, ValueError])
def test_retryable_import_failure_does_not_reserve_completed_sibling(
    media_runtime_factory, tmp_path, fixture_fits_probe, second_publication_failure, submission_error_type
):
    """Verify that retryable import failure does not reserve completed sibling."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    source_file_paths = [tmp_path / source_file_name for source_file_name in ("A.fit", "B.fit")]
    for source_file_path in source_file_paths:
        source_file_path.write_bytes(b"FITS-CONTENT")
    host_paths_source = HostPathsSource(kind="host_paths", paths=[str(source_file_path) for source_file_path in source_file_paths])
    import_preview_plan = build_import_preview(library_media_runtime, MediaImportInput(media_type="image", source=host_paths_source))
    accepted_operation_receipt = commit_import_plan(library_media_runtime, import_preview_plan.import_preview_identifier, "partial-import")
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier, should_dequeue_job=True)
    media_operation_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
    assert media_operation_receipt.operation_status_kind == "partial"
    assert media_operation_receipt.created_asset_count == media_operation_receipt.failed_unit_count == 1
    assert read_operation_detail(
        library_media_runtime,
        accepted_operation_receipt.media_operation_identifier,
        operation_caller_scope="workbench",
    ).retryable_unit_indices == [1]
    media_asset_id = media_operation_receipt.created_unit_results[0].created_asset_identifier
    assert library_media_runtime.asset_record_service.read_asset_detail(media_asset_id).asset_display_name == "A"
    assert read_asset_deletion_impact(library_media_runtime, media_asset_id).is_deletion_allowed
    retry_import_request = RetryImportInput(unit_indices=[1], idempotency_key="retry-b")
    with patch.object(media_operation_runner, "submit_media_operation", side_effect=submission_error_type):
        blocked_retry_receipt = retry_import_operation(
            library_media_runtime,
            accepted_operation_receipt.media_operation_identifier,
            retry_import_request,
            operation_caller_scope="workbench",
        )
    assert blocked_retry_receipt.operation_status_kind == "blocked"
    assert (
        commit_import_plan(library_media_runtime, import_preview_plan.import_preview_identifier, "partial-import").operation_status_kind
        == "blocked"
    )
    assert not media_operation_runner.media_jobs_by_id
    retry_import_operation(
        library_media_runtime,
        accepted_operation_receipt.media_operation_identifier,
        retry_import_request,
        operation_caller_scope="workbench",
    )
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    completed_import_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
    assert completed_import_receipt.operation_status_kind == "completed" and completed_import_receipt.created_asset_count == 2
    assert completed_import_receipt.created_unit_results[0].created_asset_identifier == media_asset_id
    assert second_publication_failure.call_count == 3


def test_import_receipt_pages_units_and_keeps_global_counts(media_runtime_factory, tmp_path, fixture_fits_probe):
    """Keep totals independent of the page and bind the cursor to its operation."""
    red_source_file_path = tmp_path / "Red.fit"
    blue_source_file_path = tmp_path / "Blue.fit"
    red_source_file_path.write_bytes(b"FITS-CONTENT-RED")
    blue_source_file_path.write_bytes(b"FITS-CONTENT-BLUE")
    library_media_runtime, media_operation_runner = media_runtime_factory()
    import_preview_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(red_source_file_path), str(blue_source_file_path)])
        ),
    )
    accepted_operation_receipt = commit_import_plan(library_media_runtime, import_preview_plan.import_preview_identifier, "paged-import")
    pending_import_page = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier, maximum_item_count=1
    )
    assert pending_import_page.remaining_unit_indices == [0] and pending_import_page.remaining_unit_count == 2
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)

    first_receipt_page = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier, maximum_item_count=1
    )
    second_receipt_page = read_import_receipt(
        library_media_runtime,
        accepted_operation_receipt.media_operation_identifier,
        after_page_cursor=first_receipt_page.next_page_cursor,
        maximum_item_count=1,
    )

    assert first_receipt_page.created_asset_count == second_receipt_page.created_asset_count == 2
    assert len(first_receipt_page.created_unit_results) == len(second_receipt_page.created_unit_results) == 1
    assert (
        first_receipt_page.created_unit_results[0].operation_unit_index != second_receipt_page.created_unit_results[0].operation_unit_index
    )
    assert second_receipt_page.next_page_cursor is None

    green_source_file_path = tmp_path / "Green.fit"
    green_source_file_path.write_bytes(b"FITS-CONTENT-GREEN")
    next_import_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(green_source_file_path)])),
    )
    next_import_receipt = commit_import_plan(library_media_runtime, next_import_plan.import_preview_identifier, "another-import")
    latest_operation_page = list_operation_receipts(library_media_runtime, OperationListInput(limit=1))
    assert latest_operation_page.next_page_cursor
    previous_operation_page = list_operation_receipts(
        library_media_runtime, OperationListInput(after=latest_operation_page.next_page_cursor, limit=1)
    )
    assert latest_operation_page.operation_summary_records[0].media_operation_identifier == next_import_receipt.media_operation_identifier
    assert (
        previous_operation_page.operation_summary_records[0].media_operation_identifier
        == accepted_operation_receipt.media_operation_identifier
    )
    assert previous_operation_page.next_page_cursor is None
    for invalid_page_cursor in (first_receipt_page.next_page_cursor, "bad-cursor"):
        with pytest.raises(AstroPhotoError) as invalid_import_cursor_error:
            read_import_receipt(
                library_media_runtime, next_import_receipt.media_operation_identifier, after_page_cursor=invalid_page_cursor
            )
        assert invalid_import_cursor_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}
        with pytest.raises(AstroPhotoError) as invalid_operation_cursor_error:
            list_operation_receipts(library_media_runtime, OperationListInput(after=invalid_page_cursor))
        assert invalid_operation_cursor_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}


def test_reselection_replaces_changed_source_only_after_bound_preview(media_runtime_factory, tmp_path, fixture_fits_probe):
    """Verify that reselection replaces changed source only after bound preview."""
    media_runtime_service, media_operation_runner = media_runtime_factory()

    def build_scanned_preview(source_file_path, **import_request_options):
        """Build an import preview from one source with caller-supplied request options.

        Args:
            source_file_path: Filesystem path of the source file.
            **import_request_options: Additional external fields forwarded to the import request.
        """
        host_paths_source = HostPathsSource(kind="host_paths", paths=[str(source_file_path)])
        return build_import_preview(
            media_runtime_service, MediaImportInput(media_type="image", source=host_paths_source, **import_request_options)
        )

    original_source_file_path = tmp_path / "A.fit"
    original_source_file_path.write_bytes(b"original")
    original_import_plan = build_scanned_preview(original_source_file_path, notes="keep this")
    media_operation_id = commit_import_plan(
        media_runtime_service, original_import_plan.import_preview_identifier, "first"
    ).media_operation_identifier

    def submit_import_retry(retry_idempotency_key, bound_import_plan=None):
        """Submit a retry for the current test operation with the supplied preview binding.

        Args:
            retry_idempotency_key: Stable key identifying one retry decision.
            bound_import_plan: Import preview bound to the retry request, when supplied.
        """
        retry_request_payload = RetryImportInput(
            unit_indices=[0],
            preview_id=bound_import_plan.import_preview_identifier if bound_import_plan else None,
            idempotency_key=retry_idempotency_key,
        )
        return retry_import_operation(media_runtime_service, media_operation_id, retry_request_payload, operation_caller_scope="workbench")

    with patch.object(media_publication_service, "publish_asset_stage", side_effect=OSError("publication interrupted")):
        media_operation_runner.run_queued_operation(media_operation_id, should_dequeue_job=True)
        original_source_file_path.write_bytes(b"changed source")
        with pytest.raises(AstroPhotoError) as raised_operation_error:
            submit_import_retry("stale")
        assert raised_operation_error.value.public_error_details["reason"] == "retry_source_reselection_required"
        media_runtime_service._import_plans_by_id.clear()
        replacement_source_path = tmp_path / "B.fit"
        replacement_source_path.write_bytes(b"replacement")
        with pytest.raises(AstroPhotoError):
            submit_import_retry("unbound", build_scanned_preview(replacement_source_path))
        assert not media_operation_runner.media_jobs_by_id
        replacement_import_plan = build_scanned_preview(
            replacement_source_path, retry_for={"operation_id": media_operation_id, "unit_index": 0}
        )
        with pytest.raises(AstroPhotoError):
            commit_import_plan(media_runtime_service, replacement_import_plan.import_preview_identifier, "ordinary")
        submit_import_retry("confirmed", replacement_import_plan)
        media_operation_runner.run_queued_operation(media_operation_id, should_dequeue_job=True)
        assert read_import_receipt(media_runtime_service, media_operation_id).failed_unit_count == 1
    submit_import_retry("again")
    media_operation_runner.run_queued_operation(media_operation_id, should_dequeue_job=True)
    media_operation_receipt = read_import_receipt(media_runtime_service, media_operation_id)
    assert media_operation_receipt.created_asset_count == 1
    copied_asset_detail = media_runtime_service.asset_record_service.read_asset_detail(
        media_operation_receipt.created_unit_results[0].created_asset_identifier
    )
    assert copied_asset_detail.asset_display_name == "B" and copied_asset_detail.asset_notes_text == "keep this"
    stored_image_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "B") / "B.zarr"
    assert read_fixture_pixels(stored_image_path)[0, 0, 0] == ord("r")
    assert submit_import_retry("confirmed", replacement_import_plan).operation_status_kind == "completed"
    assert not media_operation_runner.media_jobs_by_id


@pytest.mark.parametrize("asset_media_type", ["image", "sequence"])
def test_reselection_keeps_unit_mapping_and_manifest_order(
    media_runtime_factory, tmp_path, fixture_fits_probe, isolated_transaction_manager, asset_media_type
):
    """Verify that reselection keeps unit mapping and manifest order."""
    media_runtime_service, media_operation_runner = media_runtime_factory()

    def build_requested_import_plan(source_file_names, *, asset_display_name=None, **import_request_options):
        """Build an explicit-order preview for parameterized sequence or image files.

        Args:
            source_file_names: Source filenames in the requested order.
            asset_display_name: Optional requested asset display name.
            **import_request_options: Additional external fields forwarded to the import request.
        """
        host_paths_source = HostPathsSource(
            kind="host_paths", paths=[str(tmp_path / source_file_name) for source_file_name in source_file_names]
        )
        return build_import_preview(
            media_runtime_service,
            MediaImportInput(
                media_type=asset_media_type,
                source=host_paths_source,
                order="explicit",
                name=asset_display_name,
                **import_request_options,
            ),
        )

    for source_file_name in ("A.fit", "B.fit", "Z.fit", "C.fit"):
        (tmp_path / source_file_name).write_bytes(source_file_name.encode())
    is_sequence_case = asset_media_type == "sequence"
    original_import_plan = build_requested_import_plan(
        ["A.fit", "B.fit"],
        asset_display_name="Lights" if is_sequence_case else None,
    )
    media_operation_id = commit_import_plan(
        media_runtime_service, original_import_plan.import_preview_identifier, "start"
    ).media_operation_identifier
    selected_unit_index = 0 if is_sequence_case else 1
    preview_retry_binding = {"operation_id": media_operation_id, "unit_index": selected_unit_index}
    with patch.object(media_publication_service, "publish_asset_stage", side_effect=OSError("interrupted")):
        media_operation_runner.run_queued_operation(media_operation_id, should_dequeue_job=True)
        with pytest.raises(AstroPhotoError):
            build_requested_import_plan(["Z.fit"] if is_sequence_case else ["Z.fit", "C.fit"], retry_for=preview_retry_binding)
        replacement_import_plan = build_requested_import_plan(
            ["Z.fit", "C.fit"] if is_sequence_case else ["Z.fit"], retry_for=preview_retry_binding
        )
        if not is_sequence_case:
            for mismatched_unit_indices in ([0], [0, 1]):
                invalid_retry_selection = RetryImportInput(
                    unit_indices=mismatched_unit_indices,
                    preview_id=replacement_import_plan.import_preview_identifier,
                    idempotency_key="wrong",
                )
                with pytest.raises(AstroPhotoError):
                    retry_import_operation(
                        media_runtime_service, media_operation_id, invalid_retry_selection, operation_caller_scope="workbench"
                    )
        retry_import_request_payload = RetryImportInput(
            unit_indices=[selected_unit_index],
            preview_id=replacement_import_plan.import_preview_identifier,
            idempotency_key="replace",
        )
        retry_import_operation(media_runtime_service, media_operation_id, retry_import_request_payload, operation_caller_scope="workbench")
        media_operation_runner.run_queued_operation(media_operation_id, should_dequeue_job=True)
    direct_retry_request = RetryImportInput(unit_indices=[0] if is_sequence_case else [1, 0], idempotency_key="again")
    scheduled_retry_receipt = retry_import_operation(
        media_runtime_service, media_operation_id, direct_retry_request, operation_caller_scope="workbench"
    )
    queued_retry_callback = media_operation_runner.media_jobs_by_id[media_operation_id]
    ordered_retry_request = RetryImportInput(unit_indices=[0] if is_sequence_case else [0, 1], idempotency_key="again")
    assert (
        retry_import_operation(media_runtime_service, media_operation_id, ordered_retry_request, operation_caller_scope="workbench")
        == scheduled_retry_receipt
    )
    with pytest.raises(AstroPhotoError) as foreign_retry_error:
        retry_import_operation(media_runtime_service, media_operation_id, ordered_retry_request, operation_caller_scope="agent")
    assert foreign_retry_error.value.application_error_code == "RESOURCE_NOT_FOUND"
    with pytest.raises(AstroPhotoError) as conflicting_retry_error:
        retry_import_operation(
            media_runtime_service,
            media_operation_id,
            RetryImportInput(unit_indices=[1], idempotency_key="again"),
            operation_caller_scope="workbench",
        )
    assert conflicting_retry_error.value.application_error_code == "REVISION_CONFLICT"
    assert media_operation_runner.media_jobs_by_id[media_operation_id] is queued_retry_callback
    media_operation_runner.run_queued_operation(media_operation_id, should_dequeue_job=True)
    media_operation_receipt = read_import_receipt(media_runtime_service, media_operation_id)
    assert media_operation_receipt.operation_status_kind == "completed"
    assert media_operation_receipt.created_asset_count == (1 if is_sequence_case else 2)
    with isolated_transaction_manager.open_read_session() as database_read_session:
        stored_original_filenames = list(
            database_read_session.scalars(
                select(ManagedFileRecord.managed_file_original_filename).order_by(
                    ManagedFileRecord.media_asset_id, ManagedFileRecord.managed_file_position
                )
            )
        )
    assert stored_original_filenames == (["Z.fit", "C.fit"] if is_sequence_case else ["A.fit", "Z.fit"])


def test_retry_library_image_reuses_verified_compressed_parts(media_runtime_factory, isolated_transaction_manager):
    """Retry a failed publication without needing an original file or encoding the pixels again."""
    from astrophoto.schemas.media import LibraryImagesSource

    media_runtime_service, media_operation_runner = media_runtime_factory()
    managed_media_paths = media_runtime_service.managed_media_paths
    source_asset_id, _, source_asset_version = create_asset_file(isolated_transaction_manager, managed_media_paths)
    source_image_path = managed_media_paths.resolve_asset_directory("image", "Source") / "source.zarr"
    library_image_selection = LibraryImagesSource(
        kind="images", items=[{"asset_id": source_asset_id, "expected_version": source_asset_version}]
    )
    import_preview_plan = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="sequence", source=library_image_selection, name="Lights")
    )
    media_operation_id = commit_import_plan(
        media_runtime_service, import_preview_plan.import_preview_identifier, "library-copy"
    ).media_operation_identifier
    with patch.object(media_publication_service, "publish_asset_stage", side_effect=OSError("interrupted")):
        media_operation_runner.run_queued_operation(media_operation_id, should_dequeue_job=True)
    retry_import_operation(
        media_runtime_service,
        media_operation_id,
        RetryImportInput(unit_indices=[0], idempotency_key="retry-copy"),
        operation_caller_scope="workbench",
    )
    media_operation_runner.run_queued_operation(media_operation_id)
    assert read_import_receipt(media_runtime_service, media_operation_id).created_asset_count == 1
    copied_image_path = managed_media_paths.resolve_asset_directory("sequence", "Lights") / "source.zarr"
    for image_part_name in ("zarr.json", "c.0.0.0"):
        assert (copied_image_path / image_part_name).read_bytes() == (source_image_path / image_part_name).read_bytes()
        assert not (copied_image_path / image_part_name).samefile(source_image_path / image_part_name)


def test_retry_cannot_replace_library_reference_with_same_named_file(media_runtime_factory, isolated_transaction_manager):
    """Verify that retry cannot replace library reference with same named file."""
    from astrophoto.schemas.media import LibraryImagesSource

    media_runtime_service, media_operation_runner = media_runtime_factory()

    def build_library_source(source_asset_name):
        """Create a library asset fixture and return its library-images source.

        Args:
            source_asset_name: Distinct owner of the same original filename.
        """
        media_asset_id, _, asset_row_version = create_asset_file(
            isolated_transaction_manager, media_runtime_service.managed_media_paths, asset_display_name=source_asset_name
        )
        return LibraryImagesSource(kind="images", items=[{"asset_id": media_asset_id, "expected_version": asset_row_version}])

    original_import_plan = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="sequence", source=build_library_source("First"), name="Lights")
    )
    media_operation_id = commit_import_plan(
        media_runtime_service, original_import_plan.import_preview_identifier, "library"
    ).media_operation_identifier

    with patch.object(media_publication_service, "publish_asset_stage", side_effect=OSError("interrupted")):
        media_operation_runner.run_queued_operation(media_operation_id, should_dequeue_job=True)
    replacement_import_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(
            media_type="sequence", source=build_library_source("Second"), retry_for={"operation_id": media_operation_id, "unit_index": 0}
        ),
    )
    retry_import_request = RetryImportInput(
        unit_indices=[0],
        preview_id=replacement_import_plan.import_preview_identifier,
        idempotency_key="switch",
    )
    with pytest.raises(AstroPhotoError) as raised_operation_error:
        retry_import_operation(
            media_runtime_service,
            media_operation_id,
            retry_import_request,
            operation_caller_scope="workbench",
        )
    assert raised_operation_error.value.public_error_details["reason"] == "retry_library_source_changed"
    assert not media_operation_runner.media_jobs_by_id


def test_retry_cannot_redirect_new_import_to_same_named_sequence(
    media_runtime_factory, isolated_transaction_manager, tmp_path, fixture_fits_probe
):
    """Verify that retry cannot redirect new import to same named sequence."""
    from astrophoto.schemas.media import SequenceAppendTarget

    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_file_path = tmp_path / "Light.fit"
    source_file_path.write_bytes(b"frame")
    host_paths_source = HostPathsSource(kind="host_paths", paths=[str(source_file_path)])
    original_import_plan = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="sequence", name="Ha", source=host_paths_source)
    )
    media_operation_id = commit_import_plan(
        media_runtime_service, original_import_plan.import_preview_identifier, "new"
    ).media_operation_identifier
    with patch.object(media_publication_service, "publish_asset_stage", side_effect=OSError("interrupted")):
        media_operation_runner.run_queued_operation(media_operation_id, should_dequeue_job=True)
    target_sequence_id, _, asset_row_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths, asset_media_type="sequence", asset_display_name="Ha"
    )
    with pytest.raises(AstroPhotoError) as raised_operation_error:
        build_import_preview(
            media_runtime_service,
            MediaImportInput(
                media_type="sequence",
                source=host_paths_source,
                append_to=SequenceAppendTarget(asset_id=target_sequence_id, expected_version=asset_row_version),
                retry_for={"operation_id": media_operation_id, "unit_index": 0},
            ),
        )
    assert raised_operation_error.value.public_error_details["reason"] == "retry_target_changed"
    assert (
        not media_operation_runner.media_jobs_by_id
        and media_runtime_service.asset_record_service.read_asset_detail(target_sequence_id).asset_file_count == 1
    )
