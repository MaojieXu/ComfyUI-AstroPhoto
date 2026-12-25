"""Integration coverage for import receipts, idempotency, paging, and retry."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from sqlalchemy import event, select
from tests.support.media import create_asset_file

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import ManagedFileRecord
from astrophoto.database.repositories.media_operations import get_media_operation, update_media_operation_item
from astrophoto.schemas.media import HostPathsSource, MediaImportInput, RetryImportInput
from astrophoto.services.media.deletion import read_asset_deletion_impact
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.imports.retry import retry_import_operation
from astrophoto.services.media.receipts import lookup_operation_receipt, read_import_receipt, read_operation_detail
from astrophoto.services.media.runner import MediaOperationControlState, MediaQueueFullError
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
    accepted_operation_receipt = commit_import_plan(
        media_runtime_service, import_preview_plan.import_preview_identifier, "historic-import"
    )
    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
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
    stale_operation_receipt = read_import_receipt(
        media_runtime_service, accepted_operation_receipt.media_operation_identifier
    )
    assert (
        stale_operation_receipt.operation_status_kind == "completed"
        and stale_operation_receipt.created_asset_count == 1
    )
    assert (
        media_runtime_service.asset_record_service.read_asset_detail(
            stale_operation_receipt.created_unit_results[0].created_asset_identifier
        ).asset_display_name
        == "Light"
    )

    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(
            database_write_transaction.database_write_session,
            accepted_operation_receipt.media_operation_identifier,
        )
        media_operation_record.media_operation_status = "failed"
    with pytest.raises(AstroPhotoError) as retry_import_request:
        retry_import_operation(
            media_runtime_service,
            accepted_operation_receipt.media_operation_identifier,
            RetryImportInput(unit_indices=[0], idempotency_key="retired-target"),
            operation_caller_scope="workbench",
        )
    assert retry_import_request.value.public_error_details == {"reason": "project_target_retired"}


def test_simultaneous_same_preview_commit_returns_one_operation(media_runtime_factory, tmp_path, fixture_fits_probe, monkeypatch):
    """Verify that simultaneous same preview commit returns one operation."""
    source_file_path = tmp_path / "Light.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    library_media_runtime, media_operation_runner = media_runtime_factory()
    import_plan_snapshot = build_import_preview(
        library_media_runtime,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
    )

    operation_start_barrier = Barrier(2)
    recorded_job_submissions = []
    original_submit_callback = media_operation_runner.submit_media_operation

    def record_job_submission(media_operation_id, operation_job_work):
        """Record each runner submission before delegating to the original callback.

        Args:
            media_operation_id: Identifier of the durable media operation.
            operation_job_work: Worker callback registered with the inline runner.
        """
        recorded_job_submissions.append(media_operation_id)
        return original_submit_callback(media_operation_id, operation_job_work)

    monkeypatch.setattr(media_operation_runner, "submit_media_operation", record_job_submission)

    def submit_same_import_preview():
        """Synchronize two threads committing the same import preview."""
        operation_start_barrier.wait(timeout=2)
        return commit_import_plan(
            library_media_runtime, import_plan_snapshot.import_preview_identifier, "same-action"
        )

    with ThreadPoolExecutor(max_workers=2) as operation_job_executor:
        first_accepted_operation, second_accepted_operation = list(
            operation_job_executor.map(lambda _worker_slot_index: submit_same_import_preview(), range(2))
        )

    assert (
        second_accepted_operation.media_operation_identifier
        == first_accepted_operation.media_operation_identifier
    )
    assert recorded_job_submissions == [first_accepted_operation.media_operation_identifier]
    media_operation_runner.media_jobs_by_id[first_accepted_operation.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    assert (
        read_import_receipt(
            library_media_runtime, second_accepted_operation.media_operation_identifier
        ).created_asset_count
        == 1
    )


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
    media_runtime_factory, tmp_path, monkeypatch, fixture_fits_probe, observed_item_queries
):
    """Verify that failed import unit can retry and receipt replaces stale failure."""
    source_file_path = tmp_path / "Light.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    library_media_runtime, media_operation_runner = media_runtime_factory()
    import_plan_snapshot = build_import_preview(
        library_media_runtime,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
    )
    accepted_operation_receipt = commit_import_plan(
        library_media_runtime, import_plan_snapshot.import_preview_identifier, "retryable-import"
    )
    publication_stage_function = media_publication_service.publish_asset_stage
    publication_attempt_count = 0

    def publish_then_fail_first_attempt(*publish_positional_arguments, **publish_keyword_arguments):
        """Fail the first publication attempt and delegate later attempts.

        Args:
            *publish_positional_arguments: Positional arguments forwarded to the wrapped publisher.
            **publish_keyword_arguments: Keyword arguments forwarded to the wrapped publisher.
        """
        nonlocal publication_attempt_count
        publication_attempt_count += 1
        if publication_attempt_count == 1:
            raise OSError("temporary publication failure")
        return publication_stage_function(*publish_positional_arguments, **publish_keyword_arguments)

    monkeypatch.setattr(media_publication_service, "publish_asset_stage", publish_then_fail_first_attempt)
    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    observed_item_queries.clear()
    failed_operation_receipt = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    )
    assert len(observed_item_queries) == 1 and failed_operation_receipt.retryable_unit_indices == [0]
    assert failed_operation_receipt.operation_status_kind == "failed"
    assert failed_operation_receipt.failed_unit_count == 1
    assert read_operation_detail(
        library_media_runtime,
        accepted_operation_receipt.media_operation_identifier,
        operation_caller_scope="workbench",
    ).retryable_unit_indices == [0]

    observed_item_queries.clear()
    retry_import_request = retry_import_operation(
        library_media_runtime,
        accepted_operation_receipt.media_operation_identifier,
        RetryImportInput(unit_indices=[0], idempotency_key="retry-once"),
        operation_caller_scope="workbench",
    )
    assert (
        retry_import_request.media_operation_identifier
        == accepted_operation_receipt.media_operation_identifier
    )
    assert [database_sql_engine for database_sql_engine, _ in observed_item_queries] == [
        library_media_runtime.database_transaction_manager._database_read_engine,
        library_media_runtime.database_transaction_manager._database_write_engine,
    ]
    assert all("unit_index IN" in executed_sql_statement for _, executed_sql_statement in observed_item_queries)
    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

    completed_operation_receipt = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    )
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
    import_plan_snapshot = build_import_preview(
        library_media_runtime, MediaImportInput(media_type="sequence", name="Lights", source=host_paths_source)
    )
    media_operation_id = commit_import_plan(
        library_media_runtime, import_plan_snapshot.import_preview_identifier, "sequence"
    ).media_operation_identifier

    def publish_with_failure(*publication_positional_arguments, **publication_keyword_arguments):
        """Fail publication immediately to force a retryable import unit.

        Args:
            *publication_positional_arguments: Positional arguments forwarded to the wrapped publication.
            **publication_keyword_arguments: Keyword arguments forwarded to the wrapped publication.
        """
        raise OSError("temporary publication failure")

    monkeypatch.setattr(media_publication_service, "publish_asset_stage", publish_with_failure)
    media_operation_runner.media_jobs_by_id.pop(media_operation_id)(MediaOperationControlState(Event(), Event()))
    assert read_import_receipt(library_media_runtime, media_operation_id).retryable_unit_indices == [0]
    load_plan_function = import_retry_service._load_import_plan

    def record_second_member_result(*second_member_arguments):
        """Inject a committed second result before loading the retry plan.

        Args:
            *second_member_arguments: Positional arguments forwarded to the wrapped retry-plan loader.
        """
        with library_media_runtime.database_transaction_manager.open_write_transaction() as database_write_transaction:
            update_media_operation_item(
                database_write_transaction.database_write_session, media_operation_id, 1, {"result": {"asset_id": 9}}
            )
        return load_plan_function(*second_member_arguments)

    monkeypatch.setattr(import_retry_service, "_load_import_plan", record_second_member_result)
    retry_import_request = RetryImportInput(unit_indices=[0], idempotency_key="retry-sequence")
    with pytest.raises(AstroPhotoError) as raised_operation_error:
        retry_import_operation(library_media_runtime, media_operation_id, retry_import_request, operation_caller_scope="workbench")
    assert raised_operation_error.value.application_error_code == "REVISION_CONFLICT"
    assert not media_operation_runner.media_jobs_by_id
    assert read_operation_detail(library_media_runtime, media_operation_id).retryable_unit_indices == []


def test_retryable_import_failure_does_not_reserve_completed_sibling(media_runtime_factory, tmp_path, monkeypatch, fixture_fits_probe):
    """Verify that retryable import failure does not reserve completed sibling."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    source_file_paths = [tmp_path / source_file_name for source_file_name in ("A.fit", "B.fit")]
    for source_file_path in source_file_paths:
        source_file_path.write_bytes(b"FITS-CONTENT")
    host_paths_source = HostPathsSource(kind="host_paths", paths=[str(source_file_path) for source_file_path in source_file_paths])
    import_plan_snapshot = build_import_preview(library_media_runtime, MediaImportInput(media_type="image", source=host_paths_source))
    accepted_operation_receipt = commit_import_plan(
        library_media_runtime, import_plan_snapshot.import_preview_identifier, "partial-import"
    )
    publication_stage_function = media_publication_service.publish_asset_stage
    publication_attempt_count = 0

    def publish_then_fail_second_attempt(*publish_positional_arguments, **publish_keyword_arguments):
        """Fail the second publication attempt while preserving earlier successes.

        Args:
            *publish_positional_arguments: Positional arguments forwarded to the wrapped publisher.
            **publish_keyword_arguments: Keyword arguments forwarded to the wrapped publisher.
        """
        nonlocal publication_attempt_count
        publication_attempt_count += 1
        if publication_attempt_count == 2:
            raise OSError("temporary publication failure")
        return publication_stage_function(*publish_positional_arguments, **publish_keyword_arguments)

    monkeypatch.setattr(media_publication_service, "publish_asset_stage", publish_then_fail_second_attempt)
    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    media_operation_receipt = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    )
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
    original_submit_callback = media_operation_runner.submit_media_operation

    def submit_operation_to_full_queue(*publish_positional_arguments):
        """Simulate a full operation queue during retry submission.

        Args:
            *publish_positional_arguments: Positional arguments forwarded to the wrapped publisher.
        """
        raise MediaQueueFullError

    retry_import_request = RetryImportInput(unit_indices=[1], idempotency_key="retry-b")
    monkeypatch.setattr(media_operation_runner, "submit_media_operation", submit_operation_to_full_queue)
    assert (
        retry_import_operation(
            library_media_runtime,
            accepted_operation_receipt.media_operation_identifier,
            retry_import_request,
            operation_caller_scope="workbench",
        ).operation_status_kind
        == "blocked"
    )
    media_operation_runner.media_jobs_by_id.clear()
    monkeypatch.setattr(media_operation_runner, "submit_media_operation", original_submit_callback)
    assert (
        commit_import_plan(
            library_media_runtime, import_plan_snapshot.import_preview_identifier, "partial-import"
        ).operation_status_kind
        == "blocked"
    )
    assert not media_operation_runner.media_jobs_by_id
    retry_import_operation(
        library_media_runtime,
        accepted_operation_receipt.media_operation_identifier,
        retry_import_request,
        operation_caller_scope="workbench",
    )
    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    completed_import_receipt = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    )
    assert (
        completed_import_receipt.operation_status_kind == "completed"
        and completed_import_receipt.created_asset_count == 2
    )
    assert (
        completed_import_receipt.created_unit_results[0].created_asset_identifier == media_asset_id
        and publication_attempt_count == 3
    )


def test_import_receipt_pages_units_and_keeps_global_counts(media_runtime_factory, tmp_path, fixture_fits_probe):
    """Verify that import receipt pages units and keeps global counts."""
    red_source_file_path = tmp_path / "Red.fit"
    blue_source_file_path = tmp_path / "Blue.fit"
    red_source_file_path.write_bytes(b"FITS-CONTENT-RED")
    blue_source_file_path.write_bytes(b"FITS-CONTENT-BLUE")
    library_media_runtime, media_operation_runner = media_runtime_factory()
    import_plan_snapshot = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(red_source_file_path), str(blue_source_file_path)])
        ),
    )
    accepted_operation_receipt = commit_import_plan(
        library_media_runtime, import_plan_snapshot.import_preview_identifier, "paged-import"
    )
    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )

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
    assert (
        len(first_receipt_page.created_unit_results)
        == len(second_receipt_page.created_unit_results)
        == 1
    )
    assert (
        first_receipt_page.created_unit_results[0].operation_unit_index
        != second_receipt_page.created_unit_results[0].operation_unit_index
    )
    assert second_receipt_page.next_page_cursor is None


def test_reselection_replaces_changed_source_only_after_bound_preview(media_runtime_factory, tmp_path, fixture_fits_probe, monkeypatch):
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

    def retry_import_request(upload_mapping_key, bound_import_plan=None):
        """Submit a retry for the current test operation with the supplied preview binding.

        Args:
            upload_mapping_key: Stable key identifying one browser upload or retry decision.
            bound_import_plan: Import preview bound to the retry request, when supplied.
        """
        retry_request_payload = RetryImportInput(
            unit_indices=[0],
            preview_id=bound_import_plan.import_preview_identifier if bound_import_plan else None,
            idempotency_key=upload_mapping_key,
        )
        return retry_import_operation(media_runtime_service, media_operation_id, retry_request_payload, operation_caller_scope="workbench")

    with monkeypatch.context() as test_monkeypatch_scope:

        def emit_publication_interrupt(*publish_positional_arguments, **publish_keyword_arguments):
            """Delegate publication and then raise the interruption selected by the test.

            Args:
                *publish_positional_arguments: Positional arguments forwarded to the wrapped publisher.
                **publish_keyword_arguments: Keyword arguments forwarded to the wrapped publisher.
            """
            raise OSError("publication interrupted")

        test_monkeypatch_scope.setattr(media_publication_service, "publish_asset_stage", emit_publication_interrupt)
        media_operation_runner.media_jobs_by_id.pop(media_operation_id)(MediaOperationControlState(Event(), Event()))
        original_source_file_path.write_bytes(b"changed source")
        with pytest.raises(AstroPhotoError) as raised_operation_error:
            retry_import_request("stale")
        assert raised_operation_error.value.public_error_details["reason"] == "retry_source_reselection_required"
        media_runtime_service._import_plans_by_id.clear()
        alternate_upload_path = tmp_path / "B.fit"
        alternate_upload_path.write_bytes(b"replacement")
        with pytest.raises(AstroPhotoError):
            retry_import_request("unbound", build_scanned_preview(alternate_upload_path))
        assert not media_operation_runner.media_jobs_by_id
        replacement_import_plan = build_scanned_preview(
            alternate_upload_path, retry_for={"operation_id": media_operation_id, "unit_index": 0}
        )
        with pytest.raises(AstroPhotoError):
            commit_import_plan(
                media_runtime_service, replacement_import_plan.import_preview_identifier, "ordinary"
            )
        retry_import_request("confirmed", replacement_import_plan)
        media_operation_runner.media_jobs_by_id.pop(media_operation_id)(MediaOperationControlState(Event(), Event()))
        assert read_import_receipt(media_runtime_service, media_operation_id).failed_unit_count == 1
    retry_import_request("again")
    media_operation_runner.media_jobs_by_id.pop(media_operation_id)(MediaOperationControlState(Event(), Event()))
    media_operation_receipt = read_import_receipt(media_runtime_service, media_operation_id)
    assert media_operation_receipt.created_asset_count == 1
    media_asset_record = media_runtime_service.asset_record_service.read_asset_detail(
        media_operation_receipt.created_unit_results[0].created_asset_identifier
    )
    assert media_asset_record.asset_display_name == "B" and media_asset_record.asset_notes_text == "keep this"
    assert (media_runtime_service.managed_media_paths.resolve_asset_directory("image", "B") / "B.fit").read_bytes() == b"replacement"
    assert retry_import_request("confirmed", replacement_import_plan).operation_status_kind == "completed"
    assert not media_operation_runner.media_jobs_by_id


@pytest.mark.parametrize("asset_media_type", ["image", "sequence"])
def test_reselection_keeps_unit_mapping_and_manifest_order(
    media_runtime_factory, tmp_path, fixture_fits_probe, monkeypatch, isolated_transaction_manager, asset_media_type
):
    """Verify that reselection keeps unit mapping and manifest order."""
    media_runtime_service, media_operation_runner = media_runtime_factory()

    def build_requested_import_plan(requested_asset_names, *, asset_display_name=None, **import_request_options):
        """Build an explicit-order preview for parameterized sequence or image files.

        Args:
            requested_asset_names: Target asset names requested by the scenario.
            asset_display_name: Optional requested asset display name.
            **import_request_options: Additional external fields forwarded to the import request.
        """
        host_paths_source = HostPathsSource(
            kind="host_paths", paths=[str(tmp_path / source_file_name) for source_file_name in requested_asset_names]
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

    def emit_publication_interrupt(*publish_positional_arguments, **publish_keyword_arguments):
        """Delegate publication and then raise the interruption selected by the test.

        Args:
            *publish_positional_arguments: Positional arguments forwarded to the wrapped publisher.
            **publish_keyword_arguments: Keyword arguments forwarded to the wrapped publisher.
        """
        raise OSError("interrupted")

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
    with monkeypatch.context() as test_monkeypatch_scope:
        test_monkeypatch_scope.setattr(media_publication_service, "publish_asset_stage", emit_publication_interrupt)
        media_operation_runner.media_jobs_by_id.pop(media_operation_id)(MediaOperationControlState(Event(), Event()))
        with pytest.raises(AstroPhotoError):
            build_requested_import_plan(["Z.fit"] if is_sequence_case else ["Z.fit", "C.fit"], retry_for=preview_retry_binding)
        replacement_import_plan = build_requested_import_plan(
            ["Z.fit", "C.fit"] if is_sequence_case else ["Z.fit"], retry_for=preview_retry_binding
        )
        if not is_sequence_case:
            for source_indices_by_item in ([0], [0, 1]):
                invalid_retry_selection = RetryImportInput(
                    unit_indices=source_indices_by_item,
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
        media_operation_runner.media_jobs_by_id.pop(media_operation_id)(MediaOperationControlState(Event(), Event()))
    direct_retry_request = RetryImportInput(unit_indices=[0] if is_sequence_case else [0, 1], idempotency_key="again")
    retry_import_operation(media_runtime_service, media_operation_id, direct_retry_request, operation_caller_scope="workbench")
    media_operation_runner.media_jobs_by_id.pop(media_operation_id)(MediaOperationControlState(Event(), Event()))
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


def test_retry_cannot_replace_library_reference_with_same_named_file(media_runtime_factory, isolated_transaction_manager, monkeypatch):
    """Verify that retry cannot replace library reference with same named file."""
    from astrophoto.schemas.media import LibraryImagesSource

    media_runtime_service, media_operation_runner = media_runtime_factory()

    def build_library_source(source_file_name):
        """Create a library asset fixture and return its library-images source.

        Args:
            source_file_name: Original source filename retained in the scenario.
        """
        media_asset_id, _, asset_row_version = create_asset_file(
            isolated_transaction_manager, media_runtime_service.managed_media_paths, asset_display_name=source_file_name
        )
        return LibraryImagesSource(kind="images", items=[{"asset_id": media_asset_id, "expected_version": asset_row_version}])

    original_import_plan = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="sequence", source=build_library_source("First"), name="Lights")
    )
    media_operation_id = commit_import_plan(
        media_runtime_service, original_import_plan.import_preview_identifier, "library"
    ).media_operation_identifier

    def emit_publication_interrupt(*publish_positional_arguments, **publish_keyword_arguments):
        """Delegate publication and then raise the interruption selected by the test.

        Args:
            *publish_positional_arguments: Positional arguments forwarded to the wrapped publisher.
            **publish_keyword_arguments: Keyword arguments forwarded to the wrapped publisher.
        """
        raise OSError("interrupted")

    monkeypatch.setattr(media_publication_service, "publish_asset_stage", emit_publication_interrupt)
    media_operation_runner.media_jobs_by_id.pop(media_operation_id)(MediaOperationControlState(Event(), Event()))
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
    media_runtime_factory, isolated_transaction_manager, tmp_path, fixture_fits_probe, monkeypatch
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
    with monkeypatch.context() as test_monkeypatch_scope:

        def emit_publication_interrupt(*publish_positional_arguments, **publish_keyword_arguments):
            """Delegate publication and then raise the interruption selected by the test.

            Args:
                *publish_positional_arguments: Positional arguments forwarded to the wrapped publisher.
                **publish_keyword_arguments: Keyword arguments forwarded to the wrapped publisher.
            """
            raise OSError("interrupted")

        test_monkeypatch_scope.setattr(media_publication_service, "publish_asset_stage", emit_publication_interrupt)
        media_operation_runner.media_jobs_by_id.pop(media_operation_id)(MediaOperationControlState(Event(), Event()))
    target_asset_path, _, asset_row_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths, asset_media_type="sequence", asset_display_name="Ha"
    )
    with pytest.raises(AstroPhotoError) as raised_operation_error:
        build_import_preview(
            media_runtime_service,
            MediaImportInput(
                media_type="sequence",
                source=host_paths_source,
                append_to=SequenceAppendTarget(asset_id=target_asset_path, expected_version=asset_row_version),
                retry_for={"operation_id": media_operation_id, "unit_index": 0},
            ),
        )
    assert raised_operation_error.value.public_error_details["reason"] == "retry_target_changed"
    assert (
        not media_operation_runner.media_jobs_by_id
        and media_runtime_service.asset_record_service.read_asset_detail(target_asset_path).asset_file_count == 1
    )
