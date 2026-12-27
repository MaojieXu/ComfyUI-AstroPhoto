"""Check native node-result pixel rendering and baseline HTTP contracts."""

import asyncio
from collections.abc import Callable
from pathlib import Path

import numpy
from astropy.io import fits
from numpy.typing import NDArray
from tests.support.application import (
    INSTANCE_IDENTIFIER_HEADER,
    LOCAL_AUTHENTICATION_HEADERS,
    RUNTIME_IDENTIFIER_HEADER,
)
from tests.support.http import create_route_test_client
from tests.support.nodes.canvas import build_node_reference_payload

from astrophoto.api.registry import build_http_routes
from astrophoto.api.router import HTTP_API_BASE_PATH
from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.config.system import RuntimeCacheSettings, RuntimeSystemSettings
from astrophoto.services import LibraryServiceRegistry
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord
from astrophoto.services.nodes.results import NodePublicationKind, NodeResultStore, PublishedNodeReference, PublishedResultMetadata

NODE_RENDER_PATH = "/nodes/render"
write_fits_file_callback: Callable[[Path, NDArray[numpy.float32]], None] = fits.writeto


def _publish_node_result(
    node_result_store: NodeResultStore,
    scope_canvas_identifier: int,
    publication_kind_value: NodePublicationKind,
    result_array_values: NDArray[numpy.float32],
    published_result_metadata: PublishedResultMetadata | None = None,
) -> PublishedNodeReference:
    """Publish one renderable result fixture to the node result store.

    Args:
        node_result_store: Node result store receiving the staged publication.
        scope_canvas_identifier: Canvas scope owning the published result.
        publication_kind_value: Publication kind to register for the output.
        result_array_values: Float pixel matrix written into the staged FITS file.
        published_result_metadata: Optional metadata stored for the image port.

    Returns:
        Published node reference for the newly committed image port.
    """
    staged_publication_metadata = PublishedResultMetadata() if published_result_metadata is None else published_result_metadata
    with node_result_store.begin_result_stage(
        scope_canvas_identifier,
        "1",
        publication_kind_value,
        (),
        0,
        registered_node_type="Registered",
    ) as result_stage_run:
        write_fits_file_callback(
            result_stage_run.staged_result_store.allocate_output_file_path("image.2", "result.fits"),
            result_array_values,
        )
        result_stage_run.result_metadata_by_port["image.2"] = staged_publication_metadata
    return result_stage_run.create_node_reference("image.2")


def test_node_render_exact_preview_and_formal_baseline(tmp_path: Path) -> None:
    """Compare preview pixels and formal output in the same isolated library."""

    async def verify_node_render_http_contract() -> None:
        """Exercise preview, monochrome, formal, and invalid node-render requests."""
        runtime_application_settings = RuntimeAppSettings(
            library_root_path=tmp_path,
            runtime_system_settings=RuntimeSystemSettings(cache=RuntimeCacheSettings(minimum_free_bytes=0)),
        )
        bound_application_instance = AstroPhotoApplication[LibraryServiceRegistry](
            runtime_application_settings,
            is_trusted_local_host=True,
        )
        bound_application_instance.registered_node_types = frozenset({"Registered"})
        await bound_application_instance.start_application_lifecycle()
        try:
            canvas_result_cache = bound_application_instance.canvas_result_cache
            canvas_result_scope = canvas_result_cache.sync_canvas_cache(
                CanvasCacheSnapshotRecord(
                    canvas="Render",
                    nodes=[CanvasCacheNodeRecord(id="1", name="Image", type="Registered")],
                )
            )
            assert canvas_result_scope.scope_canvas_identifier is not None
            scope_canvas_identifier = canvas_result_scope.scope_canvas_identifier
            source_pixel_matrix = numpy.arange(1200 * 600, dtype=numpy.float32).reshape(600, 1200)
            baseline_published_reference = _publish_node_result(
                canvas_result_cache.node_result_store,
                scope_canvas_identifier,
                "output",
                numpy.stack(
                    [
                        source_pixel_matrix,
                        source_pixel_matrix,
                        source_pixel_matrix,
                    ]
                ),
            )
            source_published_reference = _publish_node_result(
                canvas_result_cache.node_result_store,
                scope_canvas_identifier,
                "preview",
                source_pixel_matrix,
                PublishedResultMetadata(
                    original_pixel_dimensions=(1200, 600),
                    output_placement_rect=(3, 5, 1200, 600),
                    member_frame_count=3,
                ),
            )
            library_instance_identifier = bound_application_instance.library_storage_manager.library_instance_identifier
            assert library_instance_identifier is not None
            authorized_request_headers = {
                **LOCAL_AUTHENTICATION_HEADERS,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                INSTANCE_IDENTIFIER_HEADER: library_instance_identifier,
            }
            source_reference_payload = build_node_reference_payload(source_published_reference)
            baseline_reference_payload = build_node_reference_payload(baseline_published_reference)
            render_request_payload = {
                "source": source_reference_payload,
                "baseline": baseline_reference_payload,
                "mode": "normal",
                "linked": True,
            }
            async with create_route_test_client(
                *build_http_routes(
                    bound_application_instance,
                    selected_group_names=("canvas_cache",),
                ),
                application_runtime_context=bound_application_instance.application_runtime_context,
            ) as http_test_client:
                async with http_test_client.post(
                    HTTP_API_BASE_PATH + NODE_RENDER_PATH,
                    headers=authorized_request_headers,
                    json=render_request_payload,
                ) as preview_http_response:
                    assert preview_http_response.status == 200, await preview_http_response.text()
                    assert preview_http_response.headers["Content-Type"] == "application/octet-stream"
                    assert preview_http_response.headers["Cache-Control"] == "no-store"
                    assert (
                        preview_http_response.headers[RUNTIME_IDENTIFIER_HEADER]
                        == bound_application_instance.application_runtime_context.application_runtime_identifier
                    )
                    assert preview_http_response.headers["X-AstroPhoto-Width"] == "1200"
                    assert preview_http_response.headers["X-AstroPhoto-Height"] == "600"
                    assert preview_http_response.headers["X-AstroPhoto-Channels"] == "1"
                    assert preview_http_response.headers["X-AstroPhoto-Original-Width"] == "1200"
                    assert preview_http_response.headers["X-AstroPhoto-Original-Height"] == "600"
                    assert preview_http_response.headers["X-AstroPhoto-Placement"] == "3,5,1200,600"
                    assert preview_http_response.headers["X-AstroPhoto-Independent"] == "1"
                    assert "X-AstroPhoto-Frame-Count" not in preview_http_response.headers
                    preview_response_bytes = await preview_http_response.read()
                    assert preview_http_response.headers["X-AstroPhoto-Pixel-Format"] == "uint8"
                    assert len(preview_response_bytes) == 1200 * 600
                    decoded_pixel_array = numpy.frombuffer(preview_response_bytes, dtype=numpy.uint8).reshape(600, 1200)
                    assert decoded_pixel_array[0, 0] > decoded_pixel_array[-1, 0]

                monochrome_render_payload = {
                    "source": source_reference_payload,
                    "mode": "none",
                    "linked": True,
                }
                async with http_test_client.post(
                    HTTP_API_BASE_PATH + NODE_RENDER_PATH,
                    headers=authorized_request_headers,
                    json=monochrome_render_payload,
                ) as monochrome_http_response:
                    assert monochrome_http_response.status == 200, await monochrome_http_response.text()
                    assert monochrome_http_response.headers["Content-Type"] == "application/octet-stream"
                    assert monochrome_http_response.headers["X-AstroPhoto-Width"] == "1200"
                    assert monochrome_http_response.headers["X-AstroPhoto-Height"] == "600"
                    assert monochrome_http_response.headers["X-AstroPhoto-Channels"] == "1"
                    assert monochrome_http_response.headers["X-AstroPhoto-Original-Width"] == "1200"
                    assert monochrome_http_response.headers["X-AstroPhoto-Original-Height"] == "600"
                    assert monochrome_http_response.headers["X-AstroPhoto-Placement"] == "3,5,1200,600"
                    assert monochrome_http_response.headers["X-AstroPhoto-Independent"] == "0"
                    monochrome_response_bytes = await monochrome_http_response.read()
                    assert monochrome_http_response.headers["X-AstroPhoto-Pixel-Format"] == "uint8"
                    assert len(monochrome_response_bytes) == 1200 * 600
                    monochrome_pixel_array = numpy.frombuffer(monochrome_response_bytes, dtype=numpy.uint8).reshape(600, 1200)
                    numpy.testing.assert_array_equal(monochrome_pixel_array[0], 255)
                    assert monochrome_pixel_array[-1, 0] == 0
                    numpy.testing.assert_array_equal(monochrome_pixel_array[-1, 1:], 255)

                formal_render_payload = {
                    "source": baseline_reference_payload,
                    "mode": "none",
                    "linked": False,
                }
                async with http_test_client.post(
                    HTTP_API_BASE_PATH + NODE_RENDER_PATH,
                    headers=authorized_request_headers,
                    json=formal_render_payload,
                ) as formal_http_response:
                    assert formal_http_response.status == 200, await formal_http_response.text()
                    assert formal_http_response.headers["Content-Type"] == "application/octet-stream"
                    assert formal_http_response.headers["X-AstroPhoto-Width"] == "1200"
                    assert formal_http_response.headers["X-AstroPhoto-Height"] == "600"
                    assert formal_http_response.headers["X-AstroPhoto-Channels"] == "3"
                    assert formal_http_response.headers["X-AstroPhoto-Independent"] == "0"
                    assert formal_http_response.headers["X-AstroPhoto-Original-Width"] == "1200"
                    assert formal_http_response.headers["X-AstroPhoto-Original-Height"] == "600"
                    assert "X-AstroPhoto-Placement" not in formal_http_response.headers
                    formal_response_bytes = await formal_http_response.read()
                    assert formal_http_response.headers["X-AstroPhoto-Pixel-Format"] == "uint8"
                    assert len(formal_response_bytes) == 1200 * 600 * 3
                    formal_pixel_array = numpy.frombuffer(formal_response_bytes, dtype=numpy.uint8).reshape(600, 1200, 3)
                    numpy.testing.assert_array_equal(
                        formal_pixel_array[0, 0],
                        [255, 255, 255],
                    )
                    numpy.testing.assert_array_equal(formal_pixel_array[-1, 0], [0, 0, 0])
                    numpy.testing.assert_array_equal(
                        formal_pixel_array[-1, 1],
                        [255, 255, 255],
                    )
                    numpy.testing.assert_array_equal(
                        formal_pixel_array[:, :, 0],
                        formal_pixel_array[:, :, 1],
                    )
                    numpy.testing.assert_array_equal(
                        formal_pixel_array[:, :, 0],
                        formal_pixel_array[:, :, 2],
                    )

                for (
                    request_route_path,
                    request_header_values,
                    request_body_payload,
                    expected_status_code,
                    expected_error_code,
                ) in [
                    (
                        NODE_RENDER_PATH,
                        {
                            **authorized_request_headers,
                            "Sec-Fetch-Site": "cross-site",
                        },
                        render_request_payload,
                        403,
                        "UNAUTHORIZED_LIBRARY_OPERATION",
                    ),
                    (
                        NODE_RENDER_PATH,
                        {
                            **authorized_request_headers,
                            "X-AstroPhoto-Agent": "1",
                        },
                        render_request_payload,
                        403,
                        "UNAUTHORIZED_LIBRARY_OPERATION",
                    ),
                    (
                        NODE_RENDER_PATH,
                        {
                            **authorized_request_headers,
                            RUNTIME_IDENTIFIER_HEADER: "other",
                        },
                        render_request_payload,
                        409,
                        "TARGET_INSTANCE_MISMATCH",
                    ),
                    (
                        NODE_RENDER_PATH,
                        {
                            **authorized_request_headers,
                            INSTANCE_IDENTIFIER_HEADER: "other",
                        },
                        render_request_payload,
                        409,
                        "TARGET_INSTANCE_MISMATCH",
                    ),
                    (
                        NODE_RENDER_PATH,
                        {
                            **LOCAL_AUTHENTICATION_HEADERS,
                            "Sec-Fetch-Site": "same-origin",
                        },
                        render_request_payload,
                        422,
                        "INVALID_REQUEST",
                    ),
                    (
                        NODE_RENDER_PATH + "?edge=2",
                        authorized_request_headers,
                        render_request_payload,
                        422,
                        "INVALID_REQUEST",
                    ),
                    (
                        NODE_RENDER_PATH,
                        authorized_request_headers,
                        {
                            **render_request_payload,
                            "linked": 1,
                        },
                        422,
                        "INVALID_REQUEST",
                    ),
                    (
                        NODE_RENDER_PATH,
                        authorized_request_headers,
                        {
                            **render_request_payload,
                            "baseline": {
                                **baseline_reference_payload,
                                "canvas_id": scope_canvas_identifier + 1,
                            },
                        },
                        422,
                        "INVALID_REQUEST",
                    ),
                    (
                        NODE_RENDER_PATH,
                        authorized_request_headers,
                        {
                            **render_request_payload,
                            "source": {
                                **source_reference_payload,
                                "port": "image.0",
                            },
                        },
                        404,
                        "RESOURCE_NOT_FOUND",
                    ),
                    (
                        NODE_RENDER_PATH,
                        authorized_request_headers,
                        {
                            **render_request_payload,
                            "baseline": {
                                **baseline_reference_payload,
                                "port": "missing",
                            },
                        },
                        404,
                        "RESOURCE_NOT_FOUND",
                    ),
                ]:
                    async with http_test_client.post(
                        HTTP_API_BASE_PATH + request_route_path,
                        headers=request_header_values,
                        json=request_body_payload,
                    ) as error_http_response:
                        assert error_http_response.status == expected_status_code, await error_http_response.text()
                        assert error_http_response.headers["X-AstroPhoto-Error-Code"] == expected_error_code

                with canvas_result_cache.node_result_store.acquire_result_path(
                    source_published_reference, is_formal_lease=False
                ) as previous_result_path:
                    _publish_node_result(
                        canvas_result_cache.node_result_store,
                        scope_canvas_identifier,
                        "preview",
                        source_pixel_matrix,
                    )
                    assert previous_result_path.is_file()
                    async with http_test_client.post(
                        HTTP_API_BASE_PATH + NODE_RENDER_PATH,
                        headers=authorized_request_headers,
                        json=render_request_payload,
                    ) as stale_http_response:
                        assert stale_http_response.status == 404, await stale_http_response.text()
                        assert stale_http_response.headers["X-AstroPhoto-Error-Code"] == "RESOURCE_NOT_FOUND"
                assert not previous_result_path.exists()
        finally:
            await bound_application_instance.close_application_lifecycle()

    asyncio.run(verify_node_render_http_contract())
