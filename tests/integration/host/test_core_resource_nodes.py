"""Exercise core resource node execution, HTTP previews, and source identity."""

import asyncio

import numpy
import pytest
from astropy.io import fits
from tests.support.application import (
    INSTANCE_IDENTIFIER_HEADER,
    LOCAL_AUTHENTICATION_HEADERS,
    RUNTIME_IDENTIFIER_HEADER,
    open_test_application,
)
from tests.support.http import create_route_test_client, send_http_test_request
from tests.support.nodes.canvas import (
    bind_resource_canvas_nodes,
    build_node_reference_payload,
    create_resource_test_application,
    write_constant_fits_frame,
)
from tests.support.nodes.examples import SDK_EXAMPLE_BUNDLE, SDK_TRANSFORM_DEFINITION
from tests.support.nodes.resources import (
    build_aggregate_resource_node,
    build_extract_file_node,
    build_extract_files_node,
    build_file_source_node,
    build_folder_source_node,
    register_fixture_resource_nodes,
)

from astrophoto.api.registry import build_http_routes
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.host.nodes.views import build_execution_receipt
from astrophoto.nodes import register_software_bundles
from astrophoto.services.nodes.execution import run_node_operation
from astrophoto.services.nodes.preview.display import render_preview_pixels


def test_resource_nodes_keep_trial_and_formal_paths_and_http(tmp_path):
    resource_node_entries = register_fixture_resource_nodes(
        build_file_source_node(),
        build_folder_source_node(),
        build_aggregate_resource_node(),
        build_extract_file_node(),
        build_extract_files_node(),
    )
    source_folder_path = tmp_path / "sources"
    source_folder_path.mkdir()
    standalone_frame_path = write_constant_fits_frame(tmp_path / "A.fit", 1)
    first_frame_path = write_constant_fits_frame(source_folder_path / "A.fit", 2)
    reserve_frame_path = write_constant_fits_frame(source_folder_path / "A_2.fit", 3)
    nested_subfolder_path = source_folder_path / "nested"
    nested_subfolder_path.mkdir()
    write_constant_fits_frame(nested_subfolder_path / "ignore.fit", 4)

    async def run_resource_http_scenario():
        """Compare resource execution in trial and formal runs through the HTTP boundary."""
        resource_host_application = create_resource_test_application(tmp_path, resource_node_entries)
        await resource_host_application.start_application_lifecycle()
        try:
            with resource_host_application.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                run_fixture_node, node_result_store, canvas_scope_identifier, *_ = bind_resource_canvas_nodes(
                    resource_host_application,
                    library_service_binding.active_library_services.library_media_runtime,
                    resource_node_entries,
                )
                folder_source_result = run_fixture_node(
                    "TestFolderSource",
                    source=str(source_folder_path),
                )
                file_source_result = run_fixture_node(
                    "TestFileSource",
                    source=str(standalone_frame_path),
                )
                aggregate_node_inputs = {
                    "files": {
                        "file0": file_source_result.execution_result_references[0],
                        "file1": file_source_result.execution_result_references[0],
                    },
                    "folders": {"folder0": folder_source_result.execution_result_references},
                }
                trial_aggregate_result = run_fixture_node(
                    "TestAggregate",
                    True,
                    **aggregate_node_inputs,
                )
                assert node_result_store.list_member_filenames(trial_aggregate_result.execution_result_references[0]) == [
                    "A.fit",
                    "A_3.fit",
                    "A_2.fit",
                ]
                assert not list(resource_host_application.canvas_result_cache.cache_storage_root.rglob("*.fit"))
                assert node_result_store.used_cache_bytes == 0
                with pytest.raises(RuntimeError, match="incompatible|output"):
                    with node_result_store.acquire_result_path(trial_aggregate_result.execution_result_references[0]):
                        pytest.fail("Trial reference used formally")
                with pytest.raises(ValueError, match="Formal execution requires formal input"):
                    run_fixture_node(
                        "TestExtractFiles",
                        folder_path=trial_aggregate_result.execution_result_references,
                        selection='["A.fit"]',
                    )
                selected_extract_result = run_fixture_node(
                    "TestExtractFiles",
                    True,
                    folder_path=trial_aggregate_result.execution_result_references,
                    selection='["A_2.fit","A.fit"]',
                )
                assert node_result_store.list_member_filenames(selected_extract_result.execution_result_references[0]) == [
                    "A_2.fit",
                    "A.fit",
                ]
                assert not list(resource_host_application.canvas_result_cache.cache_storage_root.rglob("*.fit"))
                execution_receipt_payload = build_execution_receipt(
                    resource_node_entries["TestExtractFiles"],
                    node_result_store,
                    selected_extract_result,
                    {
                        "folder_path": trial_aggregate_result.execution_result_references,
                        "selection": '["A_2.fit","A.fit"]',
                    },
                )
                assert execution_receipt_payload["ports"] == [{"id": "folder_path", "count": 2, "sequence": True}]
                request_header_values = {
                    **LOCAL_AUTHENTICATION_HEADERS,
                    "Sec-Fetch-Site": "same-origin",
                    RUNTIME_IDENTIFIER_HEADER: resource_host_application.application_runtime_context.application_runtime_identifier,
                    INSTANCE_IDENTIFIER_HEADER: resource_host_application.library_storage_manager.library_instance_identifier,
                }
                async with create_route_test_client(
                    *build_http_routes(
                        resource_host_application,
                        selected_group_names=("canvas_cache",),
                    ),
                    application_runtime_context=resource_host_application.application_runtime_context,
                ) as test_http_client:
                    selected_node_reference_payload = build_node_reference_payload(selected_extract_result.execution_result_references[0])
                    member_listing_payload = await send_http_test_request(
                        test_http_client,
                        request_header_values,
                        "POST",
                        "/nodes/members",
                        json=selected_node_reference_payload,
                    )
                    assert member_listing_payload["names"] == ["A_2.fit", "A.fit"]
                    async with test_http_client.post(
                        "/astrophoto/v1/nodes/render",
                        headers=request_header_values,
                        json={
                            "source": selected_node_reference_payload,
                            "mode": "none",
                            "linked": True,
                        },
                    ) as render_http_response:
                        assert render_http_response.status == 200
                        assert render_http_response.headers["Content-Type"] == "application/octet-stream"
                        assert render_http_response.headers["X-AstroPhoto-Width"] == "8"
                        assert render_http_response.headers["X-AstroPhoto-Height"] == "8"
                        assert render_http_response.headers["X-AstroPhoto-Channels"] == "1"
                        assert render_http_response.headers["X-AstroPhoto-Pixel-Format"] == "uint16le"
                        assert len(await render_http_response.read()) == 8 * 8 * 2
                    await send_http_test_request(
                        test_http_client,
                        {**request_header_values, "Sec-Fetch-Site": "cross-site"},
                        "POST",
                        "/nodes/pick-source",
                        403,
                        json={"kind": "folder"},
                    )
                formal_aggregate_result = run_fixture_node(
                    "TestAggregate",
                    **aggregate_node_inputs,
                )
                extracted_file_result = run_fixture_node(
                    "TestExtractFile",
                    folder_path=folder_source_result.execution_result_references,
                    selection="A.fit",
                )
                with node_result_store.acquire_result_path(extracted_file_result.execution_result_references[0]) as leased_result_path:
                    assert leased_result_path == first_frame_path
                single_member_result = run_fixture_node(
                    "TestExtractFiles",
                    folder_path=formal_aggregate_result.execution_result_references,
                    selection='["A_3.fit"]',
                )
                assert (
                    single_member_result.resolve_output_port(resource_node_entries["TestExtractFiles"].registered_output_ports[0])
                    == single_member_result.execution_result_references
                )
                with node_result_store.acquire_result_path(single_member_result.execution_result_references[0]) as leased_result_path:
                    assert leased_result_path.name == "A_3.fit" and leased_result_path.read_bytes() == first_frame_path.read_bytes()
                    assert leased_result_path.parent.is_dir() and leased_result_path.is_relative_to(
                        resource_host_application.canvas_result_cache.cache_storage_root
                    )
                with pytest.raises(FileNotFoundError):
                    run_fixture_node(
                        "TestExtractFiles",
                        folder_path=formal_aggregate_result.execution_result_references,
                        selection='["missing.fit"]',
                    )
                assert first_frame_path.exists() and reserve_frame_path.exists() and standalone_frame_path.exists()
                assert all(
                    (canvas_scope_identifier, str(canvas_position_index)) in node_result_store.node_states_by_identifier
                    for canvas_position_index in range(1, len(resource_node_entries) + 1)
                )
        finally:
            await resource_host_application.close_application_lifecycle()

        async with open_test_application(tmp_path / ".astrophoto") as reopened_application_instance:
            assert reopened_application_instance.library_storage_manager.library_lifecycle_status == "ready"
            assert first_frame_path.exists() and reserve_frame_path.exists() and standalone_frame_path.exists()

    asyncio.run(run_resource_http_scenario())


def test_sources_and_copied_directories_keep_preview_and_formal_in_sync(tmp_path):
    resource_node_entries = register_fixture_resource_nodes(
        build_file_source_node(),
        build_folder_source_node(),
        build_aggregate_resource_node(),
        build_extract_files_node(),
    )
    source_directory_path = tmp_path / "frames"
    source_directory_path.mkdir()
    sample_frame_path = write_constant_fits_frame(source_directory_path / "A.fits", 32767)
    write_constant_fits_frame(source_directory_path / "B.fits", 12000)
    multiplier_node_registration = next(
        registered_node_entry
        for registered_node_entry in register_software_bundles(SDK_EXAMPLE_BUNDLE)
        if registered_node_entry.declared_node_definition is SDK_TRANSFORM_DEFINITION and not registered_node_entry.is_batch_variant
    )

    async def run_source_sync_scenario():
        """Compare source and copied-directory behavior across both execution modes."""
        resource_host_application = create_resource_test_application(tmp_path, resource_node_entries)
        await resource_host_application.start_application_lifecycle()
        try:
            with resource_host_application.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                (
                    run_fixture_node,
                    node_result_store,
                    canvas_scope_identifier,
                    _,
                    extra_node_positions,
                ) = bind_resource_canvas_nodes(
                    resource_host_application,
                    library_service_binding.active_library_services.library_media_runtime,
                    resource_node_entries,
                    (multiplier_node_registration, multiplier_node_registration),
                )
                trial_source_result = run_fixture_node(
                    "TestFileSource",
                    True,
                    source=str(sample_frame_path),
                )
                trial_multiplier_result = run_node_operation(
                    multiplier_node_registration,
                    node_result_store,
                    canvas_scope_identifier,
                    extra_node_positions[0],
                    {
                        "image": trial_source_result.execution_result_references[0],
                        "factor": 1,
                    },
                    True,
                )
                chained_preview_result = run_node_operation(
                    multiplier_node_registration,
                    node_result_store,
                    canvas_scope_identifier,
                    extra_node_positions[1],
                    {
                        "image": trial_multiplier_result.execution_result_references[0],
                        "factor": 1,
                    },
                    True,
                )
                with node_result_store.acquire_result_path(
                    chained_preview_result.execution_result_references[0],
                    is_formal_lease=False,
                ) as leased_result_path:
                    assert fits.getdata(leased_result_path).shape == (8, 8)
                formal_source_result = run_fixture_node(
                    "TestFileSource",
                    source=str(sample_frame_path),
                )
                formal_image_result = run_node_operation(
                    multiplier_node_registration,
                    node_result_store,
                    canvas_scope_identifier,
                    extra_node_positions[0],
                    {
                        "image": formal_source_result.execution_result_references[0],
                        "factor": 1,
                    },
                    False,
                )
                with node_result_store.acquire_result_path(formal_image_result.execution_result_references[0]) as formal_result_path:
                    assert fits.getdata(formal_result_path).shape == (8, 8)
                    rendered_preview_pixels, _ = render_preview_pixels(
                        formal_result_path,
                        requested_stretch_mode="none",
                        is_channel_linked=True,
                        display_value_bounds=node_result_store.read_result_metadata(
                            formal_image_result.execution_result_references[0]
                        ).display_value_bounds,
                    )
                    original_preview_pixels, _ = render_preview_pixels(
                        sample_frame_path,
                        requested_stretch_mode="none",
                        is_channel_linked=True,
                    )
                    assert rendered_preview_pixels == original_preview_pixels

                folder_source_result = run_fixture_node(
                    "TestFolderSource",
                    source=str(source_directory_path),
                )
                # Preview a selection before its materialized directory exists.
                selection_json_text = '["A.fits"]'
                selected_files_result = run_fixture_node(
                    "TestExtractFiles",
                    True,
                    folder_path=folder_source_result.execution_result_references,
                    selection=selection_json_text,
                )
                preview_aggregate_inputs = {
                    "folders": {
                        "folder0": folder_source_result.execution_result_references,
                        "folder1": selected_files_result.execution_result_references,
                    }
                }
                merged_preview_result = run_fixture_node(
                    "TestAggregate",
                    True,
                    **preview_aggregate_inputs,
                )
                assert node_result_store.list_member_filenames(merged_preview_result.execution_result_references[0]) == ["A.fits", "B.fits"]
                copied_folder_result = run_fixture_node(
                    "TestExtractFiles",
                    folder_path=folder_source_result.execution_result_references,
                    selection=selection_json_text,
                )
                formal_aggregate_inputs = {
                    "folders": {
                        "folder0": folder_source_result.execution_result_references,
                        "folder1": copied_folder_result.execution_result_references,
                    }
                }
                combined_aggregate_result = run_fixture_node(
                    "TestAggregate",
                    **formal_aggregate_inputs,
                )
                assert node_result_store.list_member_filenames(combined_aggregate_result.execution_result_references[0]) == [
                    "A.fits",
                    "B.fits",
                ]
                assert (
                    run_fixture_node(
                        "TestExtractFiles",
                        True,
                        folder_path=folder_source_result.execution_result_references,
                        selection=selection_json_text,
                    )
                    == copied_folder_result
                )
                assert (
                    run_fixture_node(
                        "TestAggregate",
                        True,
                        **formal_aggregate_inputs,
                    )
                    == combined_aggregate_result
                )
                with node_result_store.acquire_result_path(copied_folder_result.execution_result_references[0]) as internal_result_path:
                    with pytest.raises(AstroPhotoError) as invalid_source_error:
                        run_fixture_node(
                            "TestFileSource",
                            source=str(internal_result_path),
                        )
                    assert invalid_source_error.value.public_error_details == {"reason": "invalid_external_source"}

                fits.writeto(
                    sample_frame_path,
                    numpy.zeros((64, 64), dtype=numpy.int16),
                    overwrite=True,
                )
                with pytest.raises(ValueError, match="Node source changed"):
                    with node_result_store.acquire_result_path(formal_source_result.execution_result_references[0]):
                        pytest.fail("Used the previous source identity")
                assert (
                    run_fixture_node(
                        "TestFileSource",
                        source=str(sample_frame_path),
                    ).execution_result_references
                    != formal_source_result.execution_result_references
                )
        finally:
            await resource_host_application.close_application_lifecycle()

    asyncio.run(run_source_sync_scenario())
