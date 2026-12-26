"""Integration and finite property coverage for import retry eligibility."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import numpy
import pytest
from astropy.io import fits
from hypothesis import given, settings
from hypothesis import strategies as hypothesis_strategy_catalog
from tests.support.media import prepare_uploaded_media_input

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.media_operations import MediaOperationItemRecord, MediaOperationRecord
from astrophoto.schemas.media import HostPathsSource, MediaImportInput, RetryImportInput
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.imports.retry import retry_import_operation
from astrophoto.services.media.imports.uploads import release_unclaimed_uploads
from astrophoto.services.media.operations import _check_import_retry_units, _list_all_operation_items, cancel_media_operation
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.storage.media.uploads import prepare_upload_path

IMPORT_UNIT_STATES = ("committed", "empty", "retryable_failure", "terminal_failure")
RETRYABLE_IMPORT_STATUSES = ("failed", "partial", "blocked", "cancelled")


def _build_media_operation(media_operation_status, *, is_cleanup_pending, is_retired_project, has_queue_error):
    """Construct an operation model with parameterized retry state.

    Args:
        media_operation_status: Durable operation status to persist or inspect.
        is_cleanup_pending: Whether cleanup state is already pending on the operation.
        is_retired_project: Whether request metadata names a retired project target.
        has_queue_error: Whether the receipt contains a queue rejection reason.
    """
    return MediaOperationRecord(
        media_operation_kind="import",
        media_operation_status=media_operation_status,
        is_cleanup_pending=is_cleanup_pending,
        media_operation_receipt={
            "request_metadata": {
                "project_target": {"project_id": 1} if is_retired_project else None,
            }
        },
        media_operation_error=({"reason_code": "operation_queue_unavailable"} if has_queue_error else None),
    )


def _build_unit_items(import_unit_states):
    """Construct grouped operation items for parameterized unit states.

    Args:
        import_unit_states: Unit outcomes used by the property test.
    """
    import_unit_groups_by_index = {}
    for import_unit_index, import_unit_state in enumerate(import_unit_states):
        operation_item_receipt = None
        operation_error_payload = None
        if import_unit_state == "committed":
            operation_item_receipt = {"asset_id": import_unit_index + 1}
        elif import_unit_state == "retryable_failure":
            operation_error_payload = {"retryable": True}
        elif import_unit_state == "terminal_failure":
            operation_item_receipt = {"relative_key": f"unit-{import_unit_index}"}
            operation_error_payload = {"retryable": False}
        import_unit_groups_by_index[import_unit_index] = [
            MediaOperationItemRecord(
                operation_item_index=import_unit_index,
                operation_unit_index=import_unit_index,
                operation_item_receipt=operation_item_receipt,
                media_operation_item_error=operation_error_payload,
            )
        ]
    return import_unit_groups_by_index


@given(
    media_operation_status=hypothesis_strategy_catalog.sampled_from([*RETRYABLE_IMPORT_STATUSES, "queued", "completed"]),
    is_cleanup_pending=hypothesis_strategy_catalog.booleans(),
    is_retired_project=hypothesis_strategy_catalog.booleans(),
    has_queue_error=hypothesis_strategy_catalog.booleans(),
    import_unit_states=hypothesis_strategy_catalog.lists(
        hypothesis_strategy_catalog.sampled_from(IMPORT_UNIT_STATES), min_size=1, max_size=5
    ),
)
@settings(max_examples=48, derandomize=True, deadline=None)
def test_import_retry_eligibility_excludes_committed_units(
    media_operation_status,
    is_cleanup_pending,
    is_retired_project,
    has_queue_error,
    import_unit_states,
):
    """Group unit states under one retry decision without reserving committed work."""
    media_operation_record = _build_media_operation(
        media_operation_status,
        is_cleanup_pending=is_cleanup_pending,
        is_retired_project=is_retired_project,
        has_queue_error=has_queue_error,
    )
    import_unit_groups_by_index = _build_unit_items(import_unit_states)
    expected_unit_indices = []
    if media_operation_status in RETRYABLE_IMPORT_STATUSES and not is_cleanup_pending and not is_retired_project:
        is_queue_blocked = media_operation_status == "blocked" and has_queue_error
        for import_unit_index, import_unit_state in enumerate(import_unit_states):
            if import_unit_state == "committed":
                continue
            if is_queue_blocked or import_unit_state in ("empty", "retryable_failure"):
                expected_unit_indices.append(import_unit_index)

    retry_eligibility_decision = _check_import_retry_units(media_operation_record, import_unit_groups_by_index=import_unit_groups_by_index)

    assert retry_eligibility_decision.retryable_unit_indices == tuple(expected_unit_indices)
    assert (retry_eligibility_decision.operation_refusal_reason is None) is bool(expected_unit_indices)


def test_cancelled_upload_is_protected_until_retry_completes(media_runtime_factory, fixture_fits_probe):
    """Keep a cancelled operation's upload available for its retry."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    media_import_request = prepare_uploaded_media_input(library_media_runtime, 1)
    browser_upload_id = media_import_request.import_source_spec.uploaded_file_items[0].source_upload_id
    upload_preview_plan = build_import_preview(library_media_runtime, media_import_request)
    accepted_operation_receipt = commit_import_plan(library_media_runtime, upload_preview_plan.import_preview_identifier, "cancel-upload")
    cancel_media_operation(
        library_media_runtime,
        accepted_operation_receipt.media_operation_identifier,
        operation_caller_scope="workbench",
        media_operation_kind="import",
    )
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    cancelled_import_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
    upload_file_path = prepare_upload_path(library_media_runtime.managed_media_paths, browser_upload_id)

    release_unclaimed_uploads(library_media_runtime, {browser_upload_id}, operation_caller_scope="workbench")

    assert cancelled_import_receipt.operation_status_kind == "cancelled" and cancelled_import_receipt.retryable_unit_indices == [0]
    assert upload_file_path.exists() and browser_upload_id in library_media_runtime._browser_uploads_by_id
    retry_import_operation(
        library_media_runtime,
        accepted_operation_receipt.media_operation_identifier,
        RetryImportInput(unit_indices=[0], idempotency_key="cancel-upload-retry"),
        operation_caller_scope="workbench",
    )
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    assert (
        read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier).operation_status_kind
        == "completed"
    )
    assert not upload_file_path.exists() and browser_upload_id not in library_media_runtime._browser_uploads_by_id


def test_cancelled_preview_expiry_requires_new_preview_before_retry(media_runtime_factory, tmp_path):
    """Expire the original retry authority without extending its lifetime."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    source_file_path = tmp_path / "capture.fit"
    fits.writeto(source_file_path, numpy.ones((2, 2), dtype=numpy.uint16))
    host_paths_source = HostPathsSource(kind="host_paths", paths=[str(source_file_path)])
    import_preview_plan = build_import_preview(library_media_runtime, MediaImportInput(media_type="image", source=host_paths_source))
    original_preview_id = import_preview_plan.import_preview_identifier
    accepted_operation_receipt = commit_import_plan(library_media_runtime, original_preview_id, "expired-cancel")
    cancel_media_operation(
        library_media_runtime,
        accepted_operation_receipt.media_operation_identifier,
        operation_caller_scope="workbench",
        media_operation_kind="import",
    )
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    original_operation_job = media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier]
    original_import_plan = library_media_runtime._import_plans_by_id[original_preview_id]
    expired_preview_created_at = datetime.now(UTC) - timedelta(seconds=library_media_runtime.media_runtime_settings.preview_ttl_seconds + 1)
    library_media_runtime._import_plans_by_id[original_preview_id] = replace(
        original_import_plan, preview_created_at=expired_preview_created_at
    )

    with pytest.raises(AstroPhotoError) as expired_preview_error:
        retry_import_operation(
            library_media_runtime,
            accepted_operation_receipt.media_operation_identifier,
            RetryImportInput(unit_indices=[0], idempotency_key="expired-retry"),
            operation_caller_scope="workbench",
        )

    assert expired_preview_error.value.public_error_details == {"reason": "retry_source_reselection_required"}
    assert original_preview_id not in library_media_runtime._import_plans_by_id
    assert media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier] is original_operation_job
    replacement_import_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="image",
            source=host_paths_source,
            retry_for={"operation_id": accepted_operation_receipt.media_operation_identifier, "unit_index": 0},
        ),
    )
    assert replacement_import_plan.import_preview_identifier != original_preview_id
    assert (
        library_media_runtime._import_plans_by_id[replacement_import_plan.import_preview_identifier].preview_created_at
        > expired_preview_created_at
    )
    retry_import_operation(
        library_media_runtime,
        accepted_operation_receipt.media_operation_identifier,
        RetryImportInput(
            unit_indices=[0],
            preview_id=replacement_import_plan.import_preview_identifier,
            idempotency_key="fresh-preview-retry",
        ),
        operation_caller_scope="workbench",
    )
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    assert (
        read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier).operation_status_kind
        == "completed"
    )


def test_partial_image_import_releases_only_completed_upload(media_runtime_factory, fixture_fits_probe, second_publication_failure):
    """Keep a retry and another operation's queued unit even when unit indices overlap."""
    library_media_runtime, media_operation_runner = media_runtime_factory()
    media_import_request = prepare_uploaded_media_input(library_media_runtime, 2)
    browser_upload_ids = [
        uploaded_file_item.source_upload_id for uploaded_file_item in media_import_request.import_source_spec.uploaded_file_items
    ]
    upload_preview_plan = build_import_preview(library_media_runtime, media_import_request)
    accepted_operation_receipt = commit_import_plan(library_media_runtime, upload_preview_plan.import_preview_identifier, "partial-upload")
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    media_operation_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
    upload_file_paths = [
        prepare_upload_path(library_media_runtime.managed_media_paths, browser_upload_id) for browser_upload_id in browser_upload_ids
    ]

    queued_import_request = prepare_uploaded_media_input(library_media_runtime, 1)
    queued_upload_id = queued_import_request.import_source_spec.uploaded_file_items[0].source_upload_id
    queued_preview_plan = build_import_preview(library_media_runtime, queued_import_request)
    queued_import_receipt = commit_import_plan(library_media_runtime, queued_preview_plan.import_preview_identifier, "queued-upload")
    release_unclaimed_uploads(library_media_runtime, {*browser_upload_ids, queued_upload_id}, operation_caller_scope="workbench")

    assert media_operation_receipt.operation_status_kind == "partial" and media_operation_receipt.retryable_unit_indices == [1]
    assert not upload_file_paths[0].exists() and browser_upload_ids[0] not in library_media_runtime._browser_uploads_by_id
    assert upload_file_paths[1].exists() and browser_upload_ids[1] in library_media_runtime._browser_uploads_by_id
    assert prepare_upload_path(library_media_runtime.managed_media_paths, queued_upload_id).is_file()
    retry_import_operation(
        library_media_runtime,
        accepted_operation_receipt.media_operation_identifier,
        RetryImportInput(unit_indices=[1], idempotency_key="partial-upload-retry"),
        operation_caller_scope="workbench",
    )
    media_operation_runner.run_queued_operation(accepted_operation_receipt.media_operation_identifier)
    completed_operation_receipt = read_import_receipt(library_media_runtime, accepted_operation_receipt.media_operation_identifier)
    assert completed_operation_receipt.operation_status_kind == "completed" and completed_operation_receipt.created_asset_count == 2
    assert second_publication_failure.call_count == 3
    assert not upload_file_paths[1].exists() and set(library_media_runtime._browser_uploads_by_id) == {queued_upload_id}
    media_operation_runner.run_queued_operation(queued_import_receipt.media_operation_identifier)
    assert read_import_receipt(library_media_runtime, queued_import_receipt.media_operation_identifier).created_asset_count == 1
    assert not library_media_runtime._browser_uploads_by_id


def test_operation_items_retain_order_across_pages(media_runtime_factory, tmp_path):
    """Yield every item across repository pages for recovery reuse."""
    library_media_runtime, _ = media_runtime_factory(RuntimeMediaSettings(max_plan_items=2))
    source_file_paths = [tmp_path / f"frame-{source_offset_index}.fit" for source_offset_index in range(2)]
    for source_file_path in source_file_paths:
        fits.writeto(source_file_path, numpy.ones((2, 2), dtype=numpy.uint16))
    import_preview_plan = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="image",
            source=HostPathsSource(kind="host_paths", paths=[str(source_file_path) for source_file_path in source_file_paths]),
        ),
    )
    accepted_operation_receipt = commit_import_plan(library_media_runtime, import_preview_plan.import_preview_identifier, "paged-items")
    library_media_runtime.media_runtime_settings = library_media_runtime.media_runtime_settings.model_copy(update={"max_plan_items": 1})

    with library_media_runtime.database_transaction_manager.open_read_session() as database_read_session:
        operation_work_items = _list_all_operation_items(
            library_media_runtime, database_read_session, accepted_operation_receipt.media_operation_identifier
        )
        operation_item_indices = [operation_work_item.operation_item_index for operation_work_item in operation_work_items]

    assert operation_item_indices == [0, 1]
