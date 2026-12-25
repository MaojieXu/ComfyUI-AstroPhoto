"""Independent image import isolation, cancellation and recovery."""

import _winapi
from pathlib import Path
from threading import Event

import numpy
import pytest
from astropy.io import fits
from sqlalchemy import select
from sqlalchemy.orm import Session

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.database.models import ManagedFileRecord, MediaAssetRecord, MediaOperationItemRecord
from astrophoto.schemas.media import MediaImportInput, RetryImportInput
from astrophoto.services.media.imports import commit as import_commit_service
from astrophoto.services.media.imports import prepare as import_prepare_service
from astrophoto.services.media.imports import publish as import_publish_service
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.imports.retry import retry_import_operation
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.media.recovery.startup import recover_startup_operations
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import publication, staging


def schedule_image_imports(media_runtime_factory, temporary_directory_path, requested_asset_names=("a", "b")):
    """Create and enqueue an image import for parameterized asset names.

    Args:
        media_runtime_factory: Factory creating an isolated runtime and inline operation runner.
        temporary_directory_path: Per-test temporary filesystem directory.
        requested_asset_names: Target asset names requested by the scenario.
    """
    media_runtime_service, media_operation_runner = media_runtime_factory(
        RuntimeMediaSettings(import_checkpoint_files=2, conversion_workers=1)
    )
    source_input_directory = temporary_directory_path / "input"
    source_input_directory.mkdir()
    source_file_paths = []
    for loop_position_index, source_file_name in enumerate(requested_asset_names):
        source_file_path = source_input_directory / f"{source_file_name}.fit"
        fits.writeto(source_file_path, numpy.full((3, 7), loop_position_index, dtype=numpy.uint16), header=fits.Header({"OBJECT": "strip"}))
        source_file_paths.append(str(source_file_path))
    media_import_request = MediaImportInput(media_type="image", source={"kind": "host_paths", "paths": source_file_paths})
    import_plan_snapshot = build_import_preview(media_runtime_service, media_import_request)
    media_operation_id = import_commit_service.commit_import_plan(
        media_runtime_service, import_plan_snapshot.import_preview_identifier, "image-batch"
    ).media_operation_identifier
    return media_runtime_service, media_operation_runner, media_operation_id


def list_registered_asset_names(media_runtime_service):
    """Return ordered asset names currently registered in the test library.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        return list(
            database_read_session.scalars(
                select(MediaAssetRecord.media_asset_name).join(ManagedFileRecord).order_by(MediaAssetRecord.media_asset_id)
            )
        )


def test_stage_redirect_during_conversion_never_writes_outside(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that stage redirect during conversion never writes outside."""
    media_runtime_service, media_operation_runner, media_operation_id = schedule_image_imports(media_runtime_factory, tmp_path, ("a",))
    external_test_directory = tmp_path / "outside"
    external_test_directory.mkdir()
    conversion_service_function = import_prepare_service.decoding.convert_to_fits
    created_junction_paths = []

    def change_stage_directory_during_conversion(*conversion_positional_arguments, **conversion_keyword_arguments):
        """Replace the operation stage directory with a junction after conversion.

        Args:
            *conversion_positional_arguments: Positional arguments forwarded to the wrapped converter.
            **conversion_keyword_arguments: Keyword arguments forwarded to the wrapped converter.
        """
        operation_result_payload = conversion_service_function(*conversion_positional_arguments, **conversion_keyword_arguments)
        asset_storage_directory = next(
            media_runtime_service.managed_media_paths.resolve_library_path(
                "runtime", "staging", "operations", str(media_operation_id)
            ).iterdir()
        )
        asset_storage_directory.rename(tmp_path / "original")
        _winapi.CreateJunction(str(external_test_directory), str(asset_storage_directory))
        created_junction_paths.append(asset_storage_directory)
        return operation_result_payload

    monkeypatch.setattr(import_prepare_service.decoding, "convert_to_fits", change_stage_directory_during_conversion)
    try:
        media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
        media_operation_receipt = read_import_receipt(media_runtime_service, media_operation_id)
        assert (
            created_junction_paths
            and media_operation_receipt.operation_status_kind == "failed"
            and media_operation_receipt.is_cleanup_pending
        )
        assert not list(external_test_directory.iterdir()) and not list_registered_asset_names(media_runtime_service)
    finally:
        for created_junction_path in created_junction_paths:
            created_junction_path.rmdir()


def test_source_redirect_after_admission_rejects_same_file(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that source redirect after admission rejects same file."""
    media_runtime_service, media_operation_runner, media_operation_id = schedule_image_imports(media_runtime_factory, tmp_path)
    original_operation_callable = import_prepare_service._convert_import_source
    source_input_directory = tmp_path / "input"
    moved_source_directory = tmp_path / "moved"

    def change_source_path_during_conversion(media_runtime_settings, import_entry_snapshot, operation_control_state):
        """Redirect the second source parent while the first conversion runs.

        Args:
            media_runtime_settings: Effective media conversion and admission limits.
            import_entry_snapshot: One immutable import entry.
            operation_control_state: Shared cancellation and stop state for worker execution.
        """
        if import_entry_snapshot.source_file_path.stem == "b":
            source_input_directory.rename(moved_source_directory)
            _winapi.CreateJunction(str(moved_source_directory), str(source_input_directory))
        return original_operation_callable(media_runtime_settings, import_entry_snapshot, operation_control_state)

    monkeypatch.setattr(import_prepare_service, "_convert_import_source", change_source_path_during_conversion)
    try:
        media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
        assert moved_source_directory.exists() and list_registered_asset_names(media_runtime_service) == ["a"]
        assert read_import_receipt(media_runtime_service, media_operation_id).retryable_unit_indices == [1]
    finally:
        if source_input_directory.is_junction():
            source_input_directory.rmdir()


@pytest.mark.parametrize("fault_injection_moment", ["last_write", "first_publish", "registration"])
def test_cancel_preserves_previous_batch_only(media_runtime_factory, tmp_path, monkeypatch, fault_injection_moment):
    """Verify that cancel preserves previous batch only."""
    media_runtime_service, media_operation_runner, media_operation_id = schedule_image_imports(
        media_runtime_factory, tmp_path, ("a", "b", "c", "d")
    )
    operation_control_state = MediaOperationControlState(Event(), Event())
    patched_service_instance, source_file_name, fault_call_index = {
        "last_write": (staging, "write_image_payload", 4),
        "first_publish": (publication, "publish_asset_stage", 3),
        "registration": (import_publish_service, "_register_imported_asset", 3),
    }[fault_injection_moment]
    original_operation_callable = getattr(patched_service_instance, source_file_name)
    recorded_callback_calls = 0

    def request_operation_cancel(*callback_positional_arguments, **callback_keyword_arguments):
        """Request cancellation after a configured intercepted callback.

        Args:
            *callback_positional_arguments: Positional arguments forwarded to the wrapped callback.
            **callback_keyword_arguments: Keyword arguments forwarded to the wrapped callback.
        """
        nonlocal recorded_callback_calls
        operation_result_payload = original_operation_callable(*callback_positional_arguments, **callback_keyword_arguments)
        recorded_callback_calls += 1
        if recorded_callback_calls == fault_call_index:
            operation_control_state.operation_cancel_event.set()
        return operation_result_payload

    monkeypatch.setattr(patched_service_instance, source_file_name, request_operation_cancel)
    media_operation_runner.media_jobs_by_id[media_operation_id](operation_control_state)
    media_operation_receipt = read_import_receipt(media_runtime_service, media_operation_id)
    assert media_operation_receipt.operation_status_kind == "cancelled" and not media_operation_receipt.is_cleanup_pending
    assert media_operation_receipt.remaining_unit_indices == media_operation_receipt.retryable_unit_indices == [2, 3]
    assert list_registered_asset_names(media_runtime_service) == ["a", "b"]
    assert sorted(
        published_file_path.name for published_file_path in media_runtime_service.managed_media_paths.library_storage_root.rglob("*.fits")
    ) == ["a.fits", "b.fits"]


def test_cancel_preserves_previous_conversion_error(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that cancel preserves previous conversion error."""
    media_runtime_service, media_operation_runner, media_operation_id = schedule_image_imports(media_runtime_factory, tmp_path)
    operation_control_state = MediaOperationControlState(Event(), Event())
    original_operation_callable = import_prepare_service._convert_import_source

    def publish_second_then_cancel(media_runtime_settings, import_entry_snapshot, operation_control_state):
        """Fail the first image and cancel while converting the second.

        Args:
            media_runtime_settings: Effective media conversion and admission limits.
            import_entry_snapshot: One immutable import entry.
            operation_control_state: Shared cancellation and stop state for worker execution.
        """
        if import_entry_snapshot.source_file_path.stem == "a":
            raise ValueError("Conversion failed")
        operation_control_state.operation_cancel_event.set()
        return original_operation_callable(media_runtime_settings, import_entry_snapshot, operation_control_state)

    monkeypatch.setattr(import_prepare_service, "_convert_import_source", publish_second_then_cancel)
    media_operation_runner.media_jobs_by_id[media_operation_id](operation_control_state)
    media_operation_receipt = read_import_receipt(media_runtime_service, media_operation_id)
    assert media_operation_receipt.operation_status_kind == "cancelled" and media_operation_receipt.remaining_unit_indices == [1]
    assert (
        media_operation_receipt.failed_unit_count == 1
        and media_operation_receipt.failed_unit_results[0].operation_unit_index == 0
    )
    assert (
        media_operation_receipt.failed_unit_results[0].failure_observation_stage == "preparing"
        and media_operation_receipt.retryable_unit_indices == [0, 1]
    )


def test_names_use_database_normalization(media_runtime_factory, tmp_path):
    """Verify that names use database normalization."""
    media_runtime_service, media_operation_runner, media_operation_id = schedule_image_imports(media_runtime_factory, tmp_path, ("a", " a"))
    media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
    assert read_import_receipt(media_runtime_service, media_operation_id).created_asset_count == 2
    assert list_registered_asset_names(media_runtime_service) == ["a", "a (2)"]


def test_successful_batch_never_needs_savepoint(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that successful batch never needs savepoint."""
    media_runtime_service, media_operation_runner, media_operation_id = schedule_image_imports(media_runtime_factory, tmp_path)

    def assert_no_savepoint(*savepoint_positional_arguments, **savepoint_keyword_arguments):
        """Fail the test when a savepoint is opened on a conflict-free batch.

        Args:
            *savepoint_positional_arguments: Positional arguments accepted by the savepoint hook.
            **savepoint_keyword_arguments: Keyword arguments accepted by the savepoint hook.
        """
        pytest.fail("A successful batch used a savepoint")

    monkeypatch.setattr(Session, "begin_nested", assert_no_savepoint)
    media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
    assert list_registered_asset_names(media_runtime_service) == ["a", "b"]


def test_unique_conflict_rolls_back_only_one_image(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that unique conflict rolls back only one image."""
    media_runtime_service, media_operation_runner, media_operation_id = schedule_image_imports(media_runtime_factory, tmp_path)
    recorded_callback_calls = []
    original_operation_callable = publication.publish_asset_stage

    def record_publication_attempt(*publication_positional_arguments, **publication_keyword_arguments):
        """Record each published asset name before delegating to publication.

        Args:
            *publication_positional_arguments: Positional arguments forwarded to the wrapped publication.
            **publication_keyword_arguments: Keyword arguments forwarded to the wrapped publication.
        """
        recorded_callback_calls.append(publication_positional_arguments[1].media_asset_name)
        return original_operation_callable(*publication_positional_arguments, **publication_keyword_arguments)

    monkeypatch.setattr(publication, "publish_asset_stage", record_publication_attempt)
    monkeypatch.setattr(import_publish_service, "normalize_search_name_key", lambda asset_name_key: "a")
    media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
    media_operation_receipt = read_import_receipt(media_runtime_service, media_operation_id)
    assert media_operation_receipt.operation_status_kind == "partial" and media_operation_receipt.retryable_unit_indices == [1]
    assert recorded_callback_calls == ["a", "b"]
    assert not media_operation_receipt.is_cleanup_pending and list_registered_asset_names(media_runtime_service) == ["a"]
    assert not media_runtime_service.managed_media_paths.resolve_asset_directory("image", "b").exists()


@pytest.mark.parametrize("bad_asset_name", ["a", "b"])
def test_target_redirect_is_local_to_one_image(media_runtime_factory, tmp_path, bad_asset_name):
    """Verify that target redirect is local to one image."""
    media_runtime_service, media_operation_runner, media_operation_id = schedule_image_imports(media_runtime_factory, tmp_path)
    external_test_directory = tmp_path / "outside"
    external_test_directory.mkdir()
    target_asset_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", bad_asset_name)
    target_asset_path.parent.mkdir(exist_ok=True, parents=True)
    _winapi.CreateJunction(str(external_test_directory), str(target_asset_path))
    try:
        media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
        media_operation_receipt = read_import_receipt(media_runtime_service, media_operation_id)
        assert media_operation_receipt.operation_status_kind == "partial" and media_operation_receipt.failed_unit_count == 1
        assert list_registered_asset_names(media_runtime_service) == (["b"] if bad_asset_name == "a" else ["a"])
        assert target_asset_path.is_junction() and not list(external_test_directory.iterdir())
    finally:
        target_asset_path.rmdir()


def test_recovered_batch_can_reselect_and_retry_each_uncommitted_image(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that recovered batch can reselect and retry each uncommitted image."""
    media_runtime_service, media_operation_runner, media_operation_id = schedule_image_imports(
        media_runtime_factory, tmp_path, ("a", "b", "c", "d")
    )
    original_operation_callable = publication.publish_asset_stage

    def publish_then_interrupt_batch(
        managed_file_records,
        staged_asset_directory,
        *publication_positional_arguments,
        **publication_keyword_arguments,
    ):
        """Publish a unit and raise KeyboardInterrupt to exercise batch recovery.

        Args:
            managed_file_records: Managed-file rows or paths available to the operation.
            staged_asset_directory: Private operation-owned directory receiving staged files.
            *publication_positional_arguments: Positional arguments forwarded to the wrapped publication.
            **publication_keyword_arguments: Keyword arguments forwarded to the wrapped publication.
        """
        operation_result_payload = original_operation_callable(
            managed_file_records,
            staged_asset_directory,
            *publication_positional_arguments,
            **publication_keyword_arguments,
        )
        if staged_asset_directory.media_asset_name == "c":
            raise KeyboardInterrupt
        return operation_result_payload

    with monkeypatch.context() as test_monkeypatch_scope:
        test_monkeypatch_scope.setattr(publication, "publish_asset_stage", publish_then_interrupt_batch)
        with pytest.raises(KeyboardInterrupt):
            media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
    recover_startup_operations(media_runtime_service)
    media_operation_receipt = read_import_receipt(media_runtime_service, media_operation_id)
    assert not media_operation_receipt.is_cleanup_pending and media_operation_receipt.remaining_unit_indices == media_operation_receipt.retryable_unit_indices == [
        2,
        3,
    ]
    assert list_registered_asset_names(media_runtime_service) == ["a", "b"]
    for loop_position_index, source_file_name in enumerate(("c", "d"), start=2):
        media_import_request = MediaImportInput(
            media_type="image",
            source={"kind": "host_paths", "paths": [str(tmp_path / "input" / f"{source_file_name}.fit")]},
            retry_for={"operation_id": media_operation_id, "unit_index": loop_position_index},
        )
        import_plan_snapshot = build_import_preview(media_runtime_service, media_import_request)
        retry_import_request = RetryImportInput(
            unit_indices=[loop_position_index],
            preview_id=import_plan_snapshot.import_preview_identifier,
            idempotency_key=f"retry-{loop_position_index}",
        )
        assert (
            retry_import_operation(
                media_runtime_service,
                media_operation_id,
                retry_import_request,
                operation_caller_scope="workbench",
            ).media_operation_identifier
            == media_operation_id
        )
        media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
    assert list_registered_asset_names(media_runtime_service) == ["a", "b", "c", "d"]
    assert read_import_receipt(media_runtime_service, media_operation_id).operation_status_kind == "completed"


def test_cancel_with_unrecorded_cleanup_is_recovered_on_startup(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that cancel with unrecorded cleanup is recovered on startup."""
    media_runtime_service, media_operation_runner, media_operation_id = schedule_image_imports(media_runtime_factory, tmp_path)
    operation_control_state = MediaOperationControlState(Event(), Event())
    original_operation_callable = publication.publish_asset_stage

    def request_cancel_after_publication(*publication_positional_arguments, **publication_keyword_arguments):
        """Cancel the operation after an image publication returns.

        Args:
            *publication_positional_arguments: Positional arguments forwarded to the wrapped publication.
            **publication_keyword_arguments: Keyword arguments forwarded to the wrapped publication.
        """
        operation_result_payload = original_operation_callable(*publication_positional_arguments, **publication_keyword_arguments)
        operation_control_state.operation_cancel_event.set()
        return operation_result_payload

    def record_failed_cleanup_update(*update_positional_arguments, **update_keyword_arguments):
        """Fail cleanup-state writes to exercise recovery-required handling.

        Args:
            *update_positional_arguments: Positional arguments accepted by the wrapped updater.
            **update_keyword_arguments: Keyword arguments accepted by the wrapped updater.
        """
        raise OSError("Cannot record cleanup")

    with monkeypatch.context() as test_monkeypatch_scope:
        test_monkeypatch_scope.setattr(publication, "publish_asset_stage", request_cancel_after_publication)
        test_monkeypatch_scope.setattr(import_publish_service, "_update_operation_item", record_failed_cleanup_update)
        test_monkeypatch_scope.setattr(import_publish_service, "_mark_cleanup_pending", record_failed_cleanup_update)
        with pytest.raises(import_publish_service._BatchRecoveryRequiredError):
            media_operation_runner.media_jobs_by_id[media_operation_id](operation_control_state)
    assert read_import_receipt(media_runtime_service, media_operation_id).operation_status_kind == "running"
    assert media_runtime_service.managed_media_paths.resolve_asset_directory("image", "a").exists()
    recover_startup_operations(media_runtime_service)
    media_operation_receipt = read_import_receipt(media_runtime_service, media_operation_id)
    assert not media_operation_receipt.is_cleanup_pending and media_operation_receipt.retryable_unit_indices == [0, 1]
    assert not list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.fits")) and not list_registered_asset_names(
        media_runtime_service
    )


def test_stage_intents_are_durable_before_any_directory_is_created(media_runtime_factory, tmp_path, monkeypatch):
    """Verify that stage intents are durable before any directory is created."""
    media_runtime_service, media_operation_runner, media_operation_id = schedule_image_imports(media_runtime_factory, tmp_path)
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        operation_work_items = list(database_read_session.scalars(select(MediaOperationItemRecord)))
        allocated_stage_keys = {
            operation_work_item.media_operation_item_intent["asset_stage_key"] for operation_work_item in operation_work_items
        }
        assert len(allocated_stage_keys) == 2 and all(
            operation_work_item.media_operation_item_stage == "queued" for operation_work_item in operation_work_items
        )
    assert all(
        not media_runtime_service.managed_media_paths.resolve_asset_stage_path(asset_stage_key).exists()
        for asset_stage_key in allocated_stage_keys
    )
    create_stage_function = publication.create_asset_stage

    def record_stage_key_creation(*create_positional_arguments, **create_keyword_arguments):
        """Remove each allocated stage key when its asset directory is created.

        Args:
            *create_positional_arguments: Positional arguments forwarded to the wrapped stage creator.
            **create_keyword_arguments: Keyword arguments forwarded to the wrapped stage creator.
        """
        allocated_stage_keys.remove(create_keyword_arguments["requested_stage_key"])
        return create_stage_function(*create_positional_arguments, **create_keyword_arguments)

    monkeypatch.setattr(publication, "create_asset_stage", record_stage_key_creation)
    media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
    assert not allocated_stage_keys and read_import_receipt(media_runtime_service, media_operation_id).created_asset_count == 2


@pytest.mark.parametrize("is_copy_scenario", [True, False])
def test_parent_redirect_between_check_and_open_is_rejected(media_runtime_factory, tmp_path, monkeypatch, is_copy_scenario):
    """Verify that parent redirect between check and open is rejected."""
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_input_directory = tmp_path / "source"
    source_input_directory.mkdir()
    expected_source_file_path = source_input_directory / "a.fit"
    moved_source_directory = tmp_path / "moved"
    fits_file_header = None if is_copy_scenario else fits.Header({"OBJECT": "strip"})
    fits.writeto(expected_source_file_path, numpy.ones((3, 7), dtype=numpy.uint16), header=fits_file_header)
    media_import_request = MediaImportInput(
        media_type="image",
        source={"kind": "host_paths", "paths": [str(expected_source_file_path)]},
    )
    import_plan_snapshot = build_import_preview(media_runtime_service, media_import_request)
    assert import_plan_snapshot.import_plan_item_records[0].planned_action_kind == (
        "copy" if is_copy_scenario else "to_fits"
    )
    media_operation_id = import_commit_service.commit_import_plan(
        media_runtime_service, import_plan_snapshot.import_preview_identifier, "redirect"
    ).media_operation_identifier
    if is_copy_scenario:
        original_copy_stat = staging.read_regular_file_stat

        def change_source_during_copy_stat(source_file_path, *stat_positional_arguments, **stat_keyword_arguments):
            """Redirect the source parent after copy-stat verification returns.

            Args:
                source_file_path: Filesystem path of the source file.
                *stat_positional_arguments: Positional arguments forwarded to the wrapped stat reader.
                **stat_keyword_arguments: Keyword arguments forwarded to the wrapped stat reader.
            """
            operation_result_payload = original_copy_stat(source_file_path, *stat_positional_arguments, **stat_keyword_arguments)
            if source_file_path == expected_source_file_path and not moved_source_directory.exists():
                source_input_directory.rename(moved_source_directory)
                _winapi.CreateJunction(str(moved_source_directory), str(source_input_directory))
            return operation_result_payload

        monkeypatch.setattr(staging, "read_regular_file_stat", change_source_during_copy_stat)
    else:
        original_path_open = Path.open

        def change_source_before_open(source_file_path, *open_positional_arguments, **open_keyword_arguments):
            """Redirect the source parent immediately before opening the source.

            Args:
                source_file_path: Filesystem path of the source file.
                *open_positional_arguments: Positional arguments forwarded to the wrapped path open.
                **open_keyword_arguments: Keyword arguments forwarded to the wrapped path open.
            """
            if source_file_path == expected_source_file_path and not moved_source_directory.exists():
                source_input_directory.rename(moved_source_directory)
                _winapi.CreateJunction(str(moved_source_directory), str(source_input_directory))
            return original_path_open(source_file_path, *open_positional_arguments, **open_keyword_arguments)

        monkeypatch.setattr(Path, "open", change_source_before_open)
    try:
        media_operation_runner.media_jobs_by_id[media_operation_id](MediaOperationControlState(Event(), Event()))
        assert (
            moved_source_directory.exists()
            and read_import_receipt(media_runtime_service, media_operation_id).failed_unit_count == 1
        )
        assert not list_registered_asset_names(media_runtime_service) and not list(
            media_runtime_service.managed_media_paths.library_storage_root.rglob("*.fits")
        )
    finally:
        if source_input_directory.is_junction():
            source_input_directory.rmdir()
