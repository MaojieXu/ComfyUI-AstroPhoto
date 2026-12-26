"""Exercise resource-node imports across queue failures, cache cleanup, and reopen."""

import asyncio
import json
from threading import Event
from unittest.mock import patch

import numpy
import pytest
from astropy.io import fits
from sqlalchemy import select
from tests.support.application import open_test_application
from tests.support.nodes.canvas import bind_resource_canvas_nodes, create_resource_test_application, write_constant_fits_frame
from tests.support.nodes.resources import (
    build_collect_folder_node,
    build_collect_image_node,
    build_extract_files_node,
    build_file_source_node,
    build_folder_source_node,
    register_fixture_resource_nodes,
)

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.schemas.media import RetryImportInput
from astrophoto.services.media.imports.retry import retry_import_operation
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.media.runner import MediaQueueFullError
from astrophoto.services.nodes import resources
from astrophoto.services.nodes.resources import list_source_file_members, resolve_asset_node_source


def test_queued_workflow_retry_requires_fresh_source_for_temporary_file(tmp_path, monkeypatch):
    source_folder_path = tmp_path / "frames"
    source_folder_path.mkdir()
    write_constant_fits_frame(source_folder_path / "A.fits", 1)
    resource_node_entries = register_fixture_resource_nodes(
        build_folder_source_node(),
        build_extract_files_node(),
        build_collect_folder_node(),
    )

    async def run_retry_invalidation_scenario():
        """Retry after temporary input invalidation and inspect the outcome."""
        resource_host_application = create_resource_test_application(tmp_path, resource_node_entries)
        await resource_host_application.start_application_lifecycle()
        try:
            with resource_host_application.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                media_library_runtime = library_service_binding.active_library_services.library_media_runtime
                run_fixture_node, *_ = bind_resource_canvas_nodes(
                    resource_host_application,
                    media_library_runtime,
                    resource_node_entries,
                )
                folder_source_result = run_fixture_node(
                    "TestFolderSource",
                    source=str(source_folder_path),
                )
                extracted_folder_result = run_fixture_node(
                    "TestExtractFiles",
                    folder_path=folder_source_result.execution_result_references,
                    selection='["A.fits"]',
                )

                def raise_queue_full_error(*operation_submission_arguments):
                    """Simulate a saturated operation queue during import."""
                    raise MediaQueueFullError

                def submit_folder_import():
                    """Submit the same ordered selection with a stable prompt key."""
                    return run_fixture_node(
                        "TestCollectFolder",
                        workflow_prompt_identifier="job",
                        source=extracted_folder_result.execution_result_references,
                        catalog='{"catalog":{"name":"Sequence","role":"result"}}',
                    )

                with (
                    patch.object(resources, "commit_import_plan", side_effect=RuntimeError("Before submission")),
                    patch.object(resources, "cancel_import_plan", wraps=resources.cancel_import_plan) as preview_cancel_spy,
                    pytest.raises(RuntimeError, match="Before submission"),
                ):
                    submit_folder_import()
                preview_cancel_spy.assert_called_once()

                commit_import_plan = resources.commit_import_plan

                def commit_without_acknowledgement(*commit_call_arguments, **commit_call_options):
                    """Lose the reply after persisting the blocked operation.

                    Args:
                        *commit_call_arguments: Library, preview and idempotency key supplied by the node.
                        **commit_call_options: Worker callback that controls publication leases.
                    """
                    commit_import_plan(*commit_call_arguments, **commit_call_options)
                    raise AstroPhotoError(ApplicationErrorCode.WRITE_UNCONFIRMED)

                with (
                    monkeypatch.context() as temporary_monkeypatch_context,
                    patch.object(resources, "commit_import_plan", side_effect=commit_without_acknowledgement) as import_commit_spy,
                    patch.object(resources, "cancel_import_plan", wraps=resources.cancel_import_plan) as preview_cancel_spy,
                ):
                    temporary_monkeypatch_context.setattr(
                        media_library_runtime.media_operation_runner,
                        "submit_media_operation",
                        raise_queue_full_error,
                    )
                    blocked_import_id = submit_folder_import()
                    assert submit_folder_import() == blocked_import_id
                import_commit_spy.assert_called_once()
                preview_cancel_spy.assert_not_called()
                assert (
                    read_import_receipt(
                        media_library_runtime,
                        blocked_import_id,
                    ).operation_status_kind
                    == "blocked"
                )
                with pytest.raises(AstroPhotoError) as retry_rejection_error:
                    retry_import_operation(
                        media_library_runtime,
                        blocked_import_id,
                        RetryImportInput(
                            unit_indices=[0],
                            idempotency_key="retry",
                        ),
                        operation_caller_scope="workbench",
                    )
                assert retry_rejection_error.value.public_error_details == {"reason": "retry_source_reselection_required"}
                assert (
                    read_import_receipt(
                        media_library_runtime,
                        blocked_import_id,
                    ).operation_status_kind
                    == "blocked"
                )
        finally:
            await resource_host_application.close_application_lifecycle()

    asyncio.run(run_retry_invalidation_scenario())


def _assert_invalid_imports_leave_library_empty(
    run_fixture_node,
    first_file_result,
    selected_folder_result,
    media_library_runtime,
):
    """Reject preview, obsolete catalogs and invalid roles before queueing any work.

    Args:
        run_fixture_node: Callback executing one fixture resource node.
        first_file_result: Published result for the first single-file source node.
        selected_folder_result: Published result for the selected folder node.
        media_library_runtime: Managed media runtime queried after validation.
    """
    with pytest.raises(ValueError, match="formal run"):
        run_fixture_node(
            "TestCollectImage",
            True,
            source=first_file_result.execution_result_references[0],
            catalog='{"catalog":{"name":"Preview","role":"result"}}',
        )
    for invalid_catalog_name in (None, 3, "  "):
        with pytest.raises(ValueError, match="Enter the asset name"):
            run_fixture_node(
                "TestCollectImage",
                workflow_prompt_identifier="invalid-name",
                source=first_file_result.execution_result_references[0],
                catalog=json.dumps({"catalog": {"name": invalid_catalog_name}}),
            )
    for obsolete_catalog_text in (
        '{"name":"Flat"}',
        '{"catalog":{"name":"Master","asset_type":"master_frame","master_type":"dark"}}',
    ):
        with pytest.raises(ValueError, match="Edit import settings"):
            run_fixture_node(
                "TestCollectImage",
                workflow_prompt_identifier="obsolete",
                source=first_file_result.execution_result_references[0],
                catalog=obsolete_catalog_text,
            )
    invalid_catalog_roles = ("capture", "unknown", None, "invalid")
    for (
        resource_node_type,
        source_reference_values,
        catalog_role_values,
    ) in (
        (
            "TestCollectImage",
            first_file_result.execution_result_references[0],
            invalid_catalog_roles,
        ),
        (
            "TestCollectFolder",
            selected_folder_result.execution_result_references,
            (*invalid_catalog_roles, "master"),
        ),
    ):
        for catalog_role_value in catalog_role_values:
            invalid_catalog_text = json.dumps({"catalog": {"name": "Invalid", "role": catalog_role_value}})
            with pytest.raises(ValueError, match="Edit import settings"):
                run_fixture_node(
                    resource_node_type,
                    workflow_prompt_identifier="invalid",
                    source=source_reference_values,
                    catalog=invalid_catalog_text,
                )
    with media_library_runtime.database_transaction_manager.open_read_session() as database_read_session:
        assert list(database_read_session.scalars(select(MediaAssetRecord))) == []


def test_formal_import_survives_canvas_close_and_uses_durable_operation(tmp_path):
    source_folder_path = tmp_path / "frames"
    source_folder_path.mkdir()
    input_frame_path = write_constant_fits_frame(source_folder_path / "A.fits", 11)
    write_constant_fits_frame(source_folder_path / "B.fits", 12)
    resource_node_entries = register_fixture_resource_nodes(
        build_file_source_node(),
        build_folder_source_node(),
        build_extract_files_node(),
        build_collect_image_node(),
        build_collect_folder_node(),
    )

    async def run_durable_import_scenario():
        """Close the canvas and verify the import can still be reconciled."""
        resource_host_application = create_resource_test_application(tmp_path, resource_node_entries)
        import_release_event = Event()
        try:
            await resource_host_application.start_application_lifecycle()
            with resource_host_application.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                media_library_runtime = library_service_binding.active_library_services.library_media_runtime
                (
                    run_fixture_node,
                    node_result_store,
                    canvas_scope_identifier,
                    canvas_node_ids_by_type,
                    _,
                ) = bind_resource_canvas_nodes(
                    resource_host_application,
                    media_library_runtime,
                    resource_node_entries,
                )
                first_file_result = run_fixture_node(
                    "TestFileSource",
                    source=str(input_frame_path),
                )
                folder_source_result = run_fixture_node(
                    "TestFolderSource",
                    source=str(source_folder_path),
                )
                selected_folder_result = run_fixture_node(
                    "TestExtractFiles",
                    folder_path=folder_source_result.execution_result_references,
                    selection='["B.fits","A.fits"]',
                )
                _assert_invalid_imports_leave_library_empty(
                    run_fixture_node,
                    first_file_result,
                    selected_folder_result,
                    media_library_runtime,
                )
                queue_barrier_future = media_library_runtime.media_operation_runner.submit_media_operation(
                    -1,
                    lambda _: import_release_event.wait(20),
                )
                sequence_catalog_text = '{"catalog":{"name":"Sequence"}}'
                sequence_import_id = run_fixture_node(
                    "TestCollectFolder",
                    workflow_prompt_identifier="job",
                    source=selected_folder_result.execution_result_references,
                    catalog=sequence_catalog_text,
                )
                assert sequence_import_id == run_fixture_node(
                    "TestCollectFolder",
                    workflow_prompt_identifier="job",
                    source=selected_folder_result.execution_result_references,
                    catalog=sequence_catalog_text,
                )
                master_import_id = run_fixture_node(
                    "TestCollectImage",
                    workflow_prompt_identifier="job",
                    source=first_file_result.execution_result_references[0],
                    catalog='{"catalog":{"name":"Master","role":"master","frame_type":"dark"}}',
                )
                assert sequence_import_id != master_import_id
                result_import_id = run_fixture_node(
                    "TestCollectImage",
                    workflow_prompt_identifier="result",
                    source=first_file_result.execution_result_references[0],
                    catalog='{"catalog":{"name":"Result"}}',
                )
                intermediate_import_id = run_fixture_node(
                    "TestCollectImage",
                    workflow_prompt_identifier="stage",
                    source=first_file_result.execution_result_references[0],
                    catalog='{"catalog":{"name":"Stage","role":"intermediate"}}',
                )
                with node_result_store.acquire_result_path(selected_folder_result.execution_result_references[0]) as copied_member_path:
                    assert copied_member_path.is_file()
                canvas_closing_task = asyncio.create_task(
                    asyncio.to_thread(
                        resource_host_application.canvas_result_cache.remove_canvas_cache,
                        "Resource Fixture",
                    )
                )
                for _ in range(100):
                    if (
                        canvas_scope_identifier,
                        canvas_node_ids_by_type["TestExtractFiles"],
                    ) not in node_result_store.node_states_by_identifier:
                        break
                    await asyncio.sleep(0.01)
                assert (
                    (
                        canvas_scope_identifier,
                        canvas_node_ids_by_type["TestExtractFiles"],
                    )
                    not in node_result_store.node_states_by_identifier
                    and not canvas_closing_task.done()
                    and copied_member_path.is_file()
                )
                import_release_event.set()
                await asyncio.wait_for(canvas_closing_task, 20)
                assert queue_barrier_future.done() and not copied_member_path.exists()
                for import_operation_identifier in (
                    sequence_import_id,
                    master_import_id,
                    result_import_id,
                    intermediate_import_id,
                ):
                    completed_import_outcome = read_import_receipt(
                        media_library_runtime,
                        import_operation_identifier,
                    )
                    assert completed_import_outcome.operation_status_kind == "completed", completed_import_outcome
                with media_library_runtime.database_transaction_manager.open_write_transaction() as database_write_transaction:
                    database_write_session = database_write_transaction.database_write_session
                    imported_assets_by_name = {
                        imported_asset_record.media_asset_name: imported_asset_record
                        for imported_asset_record in database_write_session.execute(
                            select(
                                MediaAssetRecord.media_asset_name,
                                MediaAssetRecord.media_asset_id,
                                MediaAssetRecord.media_asset_origin,
                                MediaAssetRecord.media_asset_role,
                                MediaAssetRecord.asset_frame_type,
                            )
                        )
                    }
                    sequence_asset_record = imported_assets_by_name["Sequence"]
                    assert sequence_asset_record.media_asset_origin == "workflow"
                    assert sequence_asset_record.media_asset_role == "intermediate"
                    assert imported_assets_by_name["Stage"].media_asset_role == "intermediate"
                    assert imported_assets_by_name["Result"].media_asset_role == "result"
                    assert imported_assets_by_name["Master"].media_asset_role == "master"
                    assert imported_assets_by_name["Master"].asset_frame_type == "dark"
                    managed_frame_records = list(
                        database_write_session.scalars(
                            select(ManagedFileRecord)
                            .where(ManagedFileRecord.media_asset_id == sequence_asset_record.media_asset_id)
                            .order_by(ManagedFileRecord.managed_file_position)
                        )
                    )
                    assert [managed_frame_record.managed_file_original_filename for managed_frame_record in managed_frame_records] == [
                        "B.fits",
                        "A.fits",
                    ]
                    managed_frame_records[0].is_file_excluded = True
                    imported_asset_identifier = sequence_asset_record.media_asset_id
                    remaining_stored_filename = managed_frame_records[1].managed_file_stored_filename
                assert [
                    source_member_record.member_display_filename
                    for source_member_record in list_source_file_members(
                        media_library_runtime,
                        f"asset:{library_service_binding.library_instance_identifier}:{imported_asset_identifier}",
                        True,
                    )
                ] == [remaining_stored_filename]
        finally:
            import_release_event.set()
            await resource_host_application.close_application_lifecycle()

        async with open_test_application(tmp_path / ".astrophoto") as reopened_application_instance:
            with reopened_application_instance.library_storage_manager.acquire_library_service_binding() as reopened_service_binding:
                selected_source_record = resolve_asset_node_source(
                    reopened_service_binding.active_library_services.library_media_runtime,
                    imported_asset_identifier,
                    None,
                )
                assert (
                    selected_source_record.registered_node_type,
                    selected_source_record.source_display_title,
                ) == ("AstroPhotoFolderSource", "Sequence")
                source_member_records = list_source_file_members(
                    reopened_service_binding.active_library_services.library_media_runtime,
                    selected_source_record.source_input_locator,
                    True,
                )
                assert [source_member_record.member_display_filename for source_member_record in source_member_records] == [
                    remaining_stored_filename
                ]
                numpy.testing.assert_array_equal(
                    fits.getdata(source_member_records[0].node_result_reference.read_verified_source_path()),
                    numpy.full((8, 8), 11, dtype=numpy.int16),
                )

    asyncio.run(run_durable_import_scenario())
