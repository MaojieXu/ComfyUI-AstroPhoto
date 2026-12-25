"""Verify managed asset sources and sequence selections through resource nodes."""

import asyncio

import numpy
import pytest
from astropy.io import fits
from sqlalchemy import select
from tests.support.application import open_test_application
from tests.support.nodes.canvas import bind_resource_canvas_nodes, create_resource_test_application, write_constant_fits_frame
from tests.support.nodes.resources import build_file_source_node, build_folder_source_node, register_fixture_resource_nodes

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import ManagedFileRecord
from astrophoto.host.nodes.views import build_execution_receipt
from astrophoto.schemas.media import HostPathsSource, MediaImportInput
from astrophoto.services.media.decoding.ser import SerFrameLayout, write_ser_stream
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.nodes.resources import list_source_file_members, resolve_asset_node_source


def test_video_asset_resolves_as_single_file_node_source(tmp_path):
    video_source_path = tmp_path / "capture.ser"
    with video_source_path.open("wb") as video_output_stream:
        write_ser_stream(
            video_output_stream,
            SerFrameLayout(2, 1, 1, 8, 1),
            iter([memoryview(b"12")]),
            lambda: None,
        )
    resource_node_entries = register_fixture_resource_nodes(build_file_source_node(), build_folder_source_node())

    async def run_video_asset_scenario():
        """Verify that a video is delivered as a single resource."""
        resource_host_application = create_resource_test_application(tmp_path, resource_node_entries)
        await resource_host_application.start_application_lifecycle()
        try:
            with resource_host_application.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                media_library_runtime = library_service_binding.active_library_services.library_media_runtime
                import_preview_plan = build_import_preview(
                    media_library_runtime,
                    MediaImportInput(
                        media_type="video",
                        source=HostPathsSource(
                            kind="host_paths",
                            paths=[str(video_source_path)],
                        ),
                    ),
                )
                scheduled_import_jobs = []
                committed_import_operation = commit_import_plan(
                    media_library_runtime,
                    import_preview_plan.import_preview_identifier,
                    "video-source",
                    operation_scheduled_callback=scheduled_import_jobs.append,
                )
                await asyncio.wrap_future(scheduled_import_jobs[0])
                completed_import_outcome = read_import_receipt(
                    media_library_runtime,
                    committed_import_operation.media_operation_identifier,
                )
                assert completed_import_outcome.operation_status_kind == "completed"
                imported_asset_record = media_library_runtime.asset_record_service.read_asset_detail(
                    completed_import_outcome.created_unit_results[
                        0
                    ].created_asset_identifier
                )
                selected_source_record = resolve_asset_node_source(
                    media_library_runtime,
                    imported_asset_record.asset_record_identifier,
                    None,
                )
                assert (
                    selected_source_record.registered_node_type,
                    selected_source_record.source_display_title,
                ) == (
                    "AstroPhotoFileSource",
                    imported_asset_record.asset_display_name,
                )
                source_input_locator = selected_source_record.source_input_locator
                run_fixture_node, node_result_store, *_ = bind_resource_canvas_nodes(
                    resource_host_application,
                    media_library_runtime,
                    resource_node_entries,
                )
                published_file_result = run_fixture_node(
                    "TestFileSource",
                    source=source_input_locator,
                )
                execution_receipt_payload = build_execution_receipt(
                    resource_node_entries["TestFileSource"],
                    node_result_store,
                    published_file_result,
                    {"source": source_input_locator},
                )
                assert execution_receipt_payload["ports"][0]["previewable"] is False
                with node_result_store.acquire_result_path(published_file_result.execution_result_references[0]) as stored_managed_path:
                    assert stored_managed_path == (
                        media_library_runtime.managed_media_paths.resolve_asset_directory(
                            "video",
                            imported_asset_record.asset_display_name,
                        )
                        / "capture.ser"
                    )
                    assert stored_managed_path.read_bytes() == video_source_path.read_bytes()
                stored_managed_path.write_bytes(video_source_path.read_bytes() + b"x")
                with pytest.raises(ValueError, match="Node source changed"):
                    with node_result_store.acquire_result_path(published_file_result.execution_result_references[0]):
                        pytest.fail("Used a modified managed file")
                async with open_test_application(tmp_path / "second-library" / ".astrophoto") as second_application_instance:
                    with second_application_instance.library_storage_manager.acquire_library_service_binding() as second_storage_binding:
                        second_media_runtime = second_storage_binding.active_library_services.library_media_runtime
                        second_import_plan = build_import_preview(
                            second_media_runtime,
                            MediaImportInput(
                                media_type="video",
                                source=HostPathsSource(
                                    kind="host_paths",
                                    paths=[str(video_source_path)],
                                ),
                            ),
                        )
                        second_import_jobs = []
                        second_import_operation = commit_import_plan(
                            second_media_runtime,
                            second_import_plan.import_preview_identifier,
                            "same-id",
                            operation_scheduled_callback=second_import_jobs.append,
                        )
                        await asyncio.wrap_future(second_import_jobs[0])
                        assert (
                            read_import_receipt(
                                second_media_runtime,
                                second_import_operation.media_operation_identifier,
                            )
                            .created_unit_results[0]
                            .created_asset_identifier
                            == imported_asset_record.asset_record_identifier
                        )
                        with pytest.raises(AstroPhotoError) as changed_source_error:
                            list_source_file_members(
                                second_media_runtime,
                                source_input_locator,
                                False,
                            )
                        assert changed_source_error.value.public_error_details == {"reason": "reselect_source"}
                with pytest.raises(AstroPhotoError) as rejected_folder_error:
                    run_fixture_node("TestFolderSource", source=source_input_locator)
                assert rejected_folder_error.value.public_error_details == {"reason": "reselect_source"}
        finally:
            await resource_host_application.close_application_lifecycle()

    asyncio.run(run_video_asset_scenario())


def test_file_source_resolves_the_selected_sequence_member(tmp_path):
    frame_source_paths = [
        write_constant_fits_frame(tmp_path / frame_source_filename, pixel_fill_value)
        for frame_source_filename, pixel_fill_value in (("A.fit", 11), ("B.fit", 29))
    ]
    resource_node_entries = register_fixture_resource_nodes(build_file_source_node(), build_folder_source_node())

    async def run_sequence_member_scenario():
        """Resolve a selected member and compare it with its original file."""
        resource_host_application = create_resource_test_application(tmp_path, resource_node_entries)
        await resource_host_application.start_application_lifecycle()
        try:
            with resource_host_application.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                media_library_runtime = library_service_binding.active_library_services.library_media_runtime
                import_preview_plan = build_import_preview(
                    media_library_runtime,
                    MediaImportInput(
                        media_type="sequence",
                        name="Frames",
                        source=HostPathsSource(
                            kind="host_paths",
                            paths=list(map(str, frame_source_paths)),
                        ),
                    ),
                )
                scheduled_import_jobs = []
                committed_import_operation = commit_import_plan(
                    media_library_runtime,
                    import_preview_plan.import_preview_identifier,
                    "sequence-member",
                    operation_scheduled_callback=scheduled_import_jobs.append,
                )
                await asyncio.wrap_future(scheduled_import_jobs[0])
                completed_import_outcome = read_import_receipt(
                    media_library_runtime,
                    committed_import_operation.media_operation_identifier,
                )
                assert completed_import_outcome.operation_status_kind == "completed"
                imported_asset_identifier = (
                    completed_import_outcome.created_unit_results[
                        0
                    ].created_asset_identifier
                )
                with media_library_runtime.database_transaction_manager.open_read_session() as database_read_session:
                    managed_file_records = list(
                        database_read_session.scalars(
                            select(ManagedFileRecord)
                            .where(ManagedFileRecord.media_asset_id == imported_asset_identifier)
                            .order_by(ManagedFileRecord.managed_file_position)
                        )
                    )
                    first_managed_file_id, second_managed_file_id = (
                        managed_file_record.managed_file_id for managed_file_record in managed_file_records
                    )
                run_fixture_node, node_result_store, *_ = bind_resource_canvas_nodes(
                    resource_host_application,
                    media_library_runtime,
                    resource_node_entries,
                )
                resolved_folder_source = resolve_asset_node_source(
                    media_library_runtime,
                    imported_asset_identifier,
                    None,
                )
                assert (
                    resolved_folder_source.registered_node_type,
                    resolved_folder_source.source_display_title,
                ) == ("AstroPhotoFolderSource", "Frames")
                folder_source_publication = run_fixture_node(
                    "TestFolderSource",
                    source=resolved_folder_source.source_input_locator,
                )
                assert node_result_store.list_member_filenames(folder_source_publication.execution_result_references[0]) == [
                    "A.fits",
                    "B.fits",
                ]
                for (
                    selected_file_identifier,
                    selected_member_title,
                    expected_pixel_value,
                ) in (
                    (second_managed_file_id, "B.fit", 29),
                    (first_managed_file_id, "A.fit", 11),
                ):
                    selected_source_record = resolve_asset_node_source(
                        media_library_runtime,
                        imported_asset_identifier,
                        selected_file_identifier,
                    )
                    assert (
                        selected_source_record.registered_node_type,
                        selected_source_record.source_display_title,
                    ) == ("AstroPhotoFileSource", selected_member_title)
                    for is_trial_execution in (True, False):
                        published_member_result = run_fixture_node(
                            "TestFileSource",
                            is_trial_execution,
                            source=selected_source_record.source_input_locator,
                        )
                        assert len(published_member_result.execution_result_references) == 1
                        with node_result_store.acquire_result_path(
                            published_member_result.execution_result_references[0],
                            is_formal_lease=not is_trial_execution,
                        ) as leased_member_path:
                            assert numpy.all(fits.getdata(leased_member_path) == expected_pixel_value)
                with media_library_runtime.database_transaction_manager.open_write_transaction() as database_write_transaction:
                    database_write_transaction.database_write_session.get_one(
                        ManagedFileRecord,
                        first_managed_file_id,
                    ).is_file_excluded = True
                with pytest.raises(AstroPhotoError) as rejected_source_error:
                    resolve_asset_node_source(
                        media_library_runtime,
                        imported_asset_identifier,
                        first_managed_file_id,
                    )
                assert rejected_source_error.value.application_error_code == "RESOURCE_NOT_FOUND"
                with pytest.raises(AstroPhotoError):
                    run_fixture_node(
                        "TestFileSource",
                        source=f"{resolved_folder_source.source_input_locator}:0",
                    )
                with pytest.raises(AstroPhotoError):
                    run_fixture_node(
                        "TestFolderSource",
                        source=f"{resolved_folder_source.source_input_locator}:{second_managed_file_id}",
                    )
        finally:
            await resource_host_application.close_application_lifecycle()

    asyncio.run(run_sequence_member_scenario())
