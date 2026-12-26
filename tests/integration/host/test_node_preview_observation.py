"""Exercise node preview observation, rendering, and panel composition."""

import asyncio
from base64 import b64decode
from contextlib import ExitStack
from io import BytesIO
from unittest.mock import patch

import imagecodecs
import numpy
import pytest
from astropy.io import fits
from PIL import Image
from tests.support.nodes.service_parameter_trials import build_native_tensor_proxy

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.mcp.discovery import ToolImageResponse
from astrophoto.mcp.entrypoints import PublicToolEntry
from astrophoto.schemas.node_preview import (
    ComparisonPreviewRequest,
    CroppedPreviewRequest,
    FullPreviewRequest,
    TiledPreviewRequest,
)
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord, CanvasResultCache
from astrophoto.services.nodes.preview import observation
from astrophoto.services.nodes.preview.frames import PublishedMatrixFrameRecord, open_fits_image
from astrophoto.services.nodes.preview.observation import ObservedPreviewFrameRecord, _render_observed_preview, render_published_preview
from astrophoto.services.nodes.results import NodeResultStore, PublishedNodeReference, PublishedResultMetadata


def test_mcp_keeps_png_pixels_and_metadata(tmp_path):
    canvas_result_cache = CanvasResultCache(tmp_path, RuntimeCacheSettings(minimum_free_bytes=0))
    canvas_result_cache.start_canvas_cache(frozenset({"Test"}))
    try:
        canvas_scope_identifier = canvas_result_cache.sync_canvas_cache(
            CanvasCacheSnapshotRecord(canvas="Preview", nodes=[CanvasCacheNodeRecord(name="Test", id="1", type="Test")])
        ).scope_canvas_identifier
        with canvas_result_cache.node_result_store.begin_result_stage(
            canvas_scope_identifier,
            "1",
            "preview",
            (),
            0,
            registered_node_type="Test",
        ) as result_execution_session:
            fits.writeto(
                result_execution_session.staged_result_store.allocate_output_file_path(
                    "image",
                    "frame.fits",
                ),
                numpy.array([[0, 1], [1, 1 / 65535]], dtype=numpy.float32),
            )
        published_image_reference = result_execution_session.create_node_reference("image")
        encoded_png_bytes, preview_panel_records = render_published_preview(
            canvas_result_cache.node_result_store,
            [published_image_reference],
            FullPreviewRequest(
                canvas_id=canvas_scope_identifier,
                node_id=1,
                stretch="none",
            ),
        )
        mcp_tool_entry = PublicToolEntry(
            name="call_tool",
            parameters={},
            parameter_field_provider=lambda _: frozenset(),
            request_handler_callback=lambda _: ToolImageResponse(
                encoded_png_bytes,
                {"generation": preview_panel_records[0].result_generation_identifier},
            ),
        )
        mcp_tool_reply = asyncio.run(mcp_tool_entry.run({}))
        assert mcp_tool_reply.structured_content == {"generation": published_image_reference.result_publication_generation}
        image_content_record = mcp_tool_reply.content[0]
        assert image_content_record.type == "image" and image_content_record.mime_type == "image/png"
        with Image.open(BytesIO(b64decode(image_content_record.data))) as decoded_png_image:
            assert decoded_png_image.format == "PNG" and encoded_png_bytes[24] == 16
            numpy.testing.assert_array_equal(
                numpy.asarray(decoded_png_image),
                [[65535, 1], [0, 65535]],
            )
    finally:
        canvas_result_cache.close_canvas_cache()


def test_preview_panel_geometry_and_pixels(tmp_path):
    source_pixel_array = numpy.arange(64, dtype=numpy.float32).reshape(8, 8) / 63
    preview_source_paths = [tmp_path / preview_source_filename for preview_source_filename in ("before.fits", "after.fits")]
    for preview_source_path in preview_source_paths:
        fits.writeto(preview_source_path, source_pixel_array[::-1])
    with ExitStack() as resource_exit_stack:
        observed_preview_frames = [
            ObservedPreviewFrameRecord(
                PublishedNodeReference(1, str(source_node_id), 1, "result"),
                "preview",
                PublishedResultMetadata(original_pixel_dimensions=(8, 8)),
                resource_exit_stack.enter_context(open_fits_image(observed_frame_path)),
            )
            for source_node_id, observed_frame_path in enumerate(
                preview_source_paths,
                1,
            )
        ]
        rendered_preview_image, rendered_panel_records = _render_observed_preview(
            observed_preview_frames[:1],
            CroppedPreviewRequest(
                canvas_id=1,
                node_id=1,
                center=[0, 0],
                size=[4, 4],
                stretch="none",
            ),
        )
        assert rendered_panel_records[0].render_region_bounds == (0, 0, 4, 4)
        numpy.testing.assert_array_equal(
            rendered_preview_image,
            numpy.rint(source_pixel_array[:4, :4].astype(numpy.float64) * 65535).astype(numpy.uint16),
        )
        for comparison_scale_name in ("native", "matched"):
            rendered_preview_image, rendered_panel_records = _render_observed_preview(
                observed_preview_frames,
                ComparisonPreviewRequest(
                    canvas_id=1,
                    before={"node_id": 1},
                    after={"node_id": 2},
                    scale=comparison_scale_name,
                    size=[4, 4],
                    stretch="none",
                ),
            )
            assert rendered_preview_image.shape[1::-1] == (8, 4)
            assert [observed_panel_record.comparison_panel_name for observed_panel_record in rendered_panel_records] == ["before", "after"]
        rendered_preview_image, rendered_panel_records = _render_observed_preview(
            observed_preview_frames[:1],
            TiledPreviewRequest(
                canvas_id=1,
                node_id=1,
                tile_size=2,
                layout="grid_3x3",
            ),
        )
        assert rendered_preview_image.shape[1::-1] == (6, 6)
        assert rendered_panel_records[-1].render_region_bounds == (6, 6, 2, 2)


@pytest.mark.parametrize("stretch_pairing_scope", ["independent", "shared"])
def test_tiled_matrix_reuses_display_scale_and_keeps_overview_position(stretch_pairing_scope):
    """Use the full image scale for every panel, including the fitted bottom-right overview."""
    source_pixel_values = numpy.arange(35, dtype=numpy.float32).reshape(1, 5, 7, 1) / 34
    observed_matrix_frame = ObservedPreviewFrameRecord(
        PublishedNodeReference(1, "1", 4, "image"),
        "preview",
        PublishedResultMetadata(),
        PublishedMatrixFrameRecord(build_native_tensor_proxy(source_pixel_values)),
    )
    with patch.object(observation, "_resolve_display_sample_scale", wraps=observation._resolve_display_sample_scale) as display_scale_spy:
        rendered_grid_pixels, tile_panel_records = _render_observed_preview(
            [observed_matrix_frame],
            TiledPreviewRequest(canvas_id=1, node_id=1, tile_size=2, layout="corners_center", stretch_scope=stretch_pairing_scope),
        )
    assert rendered_grid_pixels.shape == (4, 6)
    assert rendered_grid_pixels.dtype == numpy.uint8
    assert [tile_panel_record.comparison_panel_name for tile_panel_record in tile_panel_records] == [
        "top_left",
        "top_right",
        "center",
        "bottom_left",
        "bottom_right",
        "overview",
    ]
    assert tile_panel_records[-1].rendered_image_position == (4, 2)
    assert tile_panel_records[-1].rendered_image_dimensions == (2, 1)
    assert tile_panel_records[-1].render_region_bounds == (0, 0, 7, 5)
    assert not rendered_grid_pixels[-1, 4:].any()
    assert display_scale_spy.call_count == 1


def test_shared_unlinked_curves_require_matching_color_layouts():
    """An unlinked stretch cannot map separate RGB curves to a mono image."""
    observed_preview_frames = [
        ObservedPreviewFrameRecord(
            PublishedNodeReference(1, str(source_node_id), 1, "result"),
            "preview",
            PublishedResultMetadata(),
            fits.PrimaryHDU(numpy.ones(source_pixel_shape, dtype=numpy.float32)),
        )
        for source_node_id, source_pixel_shape in enumerate(((3, 5, 7), (5, 7)), 1)
    ]
    comparison_request_fields = dict(canvas_id=1, before={"node_id": 1}, after={"node_id": 2}, stretch_scope="shared")
    with pytest.raises(ValueError, match="PREVIEW_CHANNEL_MISMATCH"):
        _render_observed_preview(observed_preview_frames, ComparisonPreviewRequest(**comparison_request_fields, linked=False))
    linked_preview_pixels, _ = _render_observed_preview(observed_preview_frames, ComparisonPreviewRequest(**comparison_request_fields))
    assert linked_preview_pixels.shape == (5, 14, 3)
    numpy.testing.assert_array_equal(linked_preview_pixels[:, :7], linked_preview_pixels[:, 7:])


def test_compare_defaults_to_independent_curves():
    compare_preview_request = ComparisonPreviewRequest(
        canvas_id=1,
        before={"node_id": 1},
        after={"node_id": 2},
    )
    assert compare_preview_request.stretch_pairing_scope == "independent"
    assert (
        TiledPreviewRequest(
            canvas_id=1,
            node_id=2,
        ).stretch_pairing_scope
        == "shared"
    )


@pytest.mark.parametrize("stretch_mode_name", ["none", "normal", "strong"])
def test_shared_curve_uses_each_frames_display_range(tmp_path, stretch_mode_name):
    integer_pixel_values = numpy.array(
        [[0, 8192, 32768, 65535], [0, 4096, 16384, 49152]],
        dtype=numpy.uint16,
    )
    frame_file_paths = [tmp_path / frame_source_filename for frame_source_filename in ("raw.fits", "normalized.fits")]
    fits.writeto(frame_file_paths[0], integer_pixel_values)
    fits.writeto(
        frame_file_paths[1],
        (integer_pixel_values / 65535).astype(numpy.float32),
    )
    with ExitStack() as resource_exit_stack:
        observed_preview_frames = [
            ObservedPreviewFrameRecord(
                PublishedNodeReference(1, str(source_node_id), 1, "result"),
                "preview",
                PublishedResultMetadata(display_value_bounds=display_bounds_values),
                resource_exit_stack.enter_context(open_fits_image(observed_frame_path)),
            )
            for source_node_id, (observed_frame_path, display_bounds_values) in enumerate(
                zip(frame_file_paths, ((0, 65535), (0, 1)), strict=True),
                1,
            )
        ]
        rendered_preview_image, _ = _render_observed_preview(
            observed_preview_frames,
            ComparisonPreviewRequest(
                canvas_id=1,
                before={"node_id": 1},
                after={"node_id": 2},
                size=[4, 2],
                stretch_scope="shared",
                stretch=stretch_mode_name,
            ),
        )
        left_half_pixels, right_half_pixels = numpy.split(rendered_preview_image, 2, axis=1)
        numpy.testing.assert_allclose(left_half_pixels, right_half_pixels, atol=1)
        assert right_half_pixels.max() == 65535


@pytest.mark.parametrize("crop_origin_coordinate", [0, 3, 7])
@pytest.mark.parametrize("is_top_down", [False, True])
def test_matched_crop_returns_actual_pixels_and_public_sequence_port(
    tmp_path,
    crop_origin_coordinate,
    is_top_down,
):
    source_pixel_values = numpy.arange(64, dtype=numpy.float32).reshape(8, 8) / 64
    frame_fits_path = tmp_path / "frame.fits"
    if is_top_down:
        fits.writeto(frame_fits_path, source_pixel_values, header=fits.Header({"ROWORDER": "top-down"}))
    else:
        fits.writeto(frame_fits_path, source_pixel_values[::-1])
    with open_fits_image(frame_fits_path) as opened_fits_hdu:
        observed_frame_record = ObservedPreviewFrameRecord(
            PublishedNodeReference(1, "1", 5, "result.2"),
            "preview",
            PublishedResultMetadata(original_pixel_dimensions=(8, 8)),
            opened_fits_hdu,
        )
        cropped_preview_image, rendered_panel_records = _render_observed_preview(
            [observed_frame_record],
            CroppedPreviewRequest(
                canvas_id=1,
                node_id=1,
                center=[(crop_origin_coordinate + 0.5) / 8] * 2,
                size=[1, 1],
                scale="matched",
                stretch="none",
            ),
        )
        assert rendered_panel_records[0].render_region_bounds == (
            crop_origin_coordinate,
            crop_origin_coordinate,
            1,
            1,
        )
        assert rendered_panel_records[0].output_port_name == "result" and rendered_panel_records[0].output_frame_index == 2
        assert rendered_panel_records[0].result_generation_identifier == 5
        assert cropped_preview_image[0, 0] == round(float(source_pixel_values[crop_origin_coordinate, crop_origin_coordinate]) * 65535)


@pytest.mark.parametrize("is_rgb_image", [False, True])
def test_observation_png16_retains_panel_samples_and_placement(tmp_path, is_rgb_image):
    node_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    base_pixel_values = numpy.arange(36, dtype=numpy.uint16).reshape(6, 6) + 12345
    if is_rgb_image:
        observed_pixel_values = numpy.stack(
            [base_pixel_values, base_pixel_values + 5000, base_pixel_values + 10000],
            axis=-1,
        )
    else:
        observed_pixel_values = base_pixel_values
    published_result_references = []
    for source_node_id, (frame_width_pixels, output_placement_rect) in enumerate(
        ((6, None), (6, None), (6, (1, 0, 6, 6)), (5, None)),
        1,
    ):
        node_cache_root = tmp_path / str(source_node_id)
        node_cache_root.mkdir()
        node_result_store.attach_node_cache(
            1,
            str(source_node_id),
            node_cache_root,
            "Test",
        )
        with node_result_store.begin_result_stage(
            1,
            str(source_node_id),
            "preview",
            (),
            0,
            registered_node_type="Test",
        ) as result_execution_session:
            float_preview_values = observed_pixel_values[::-1, :frame_width_pixels].astype(numpy.float32) / 65535
            fits.writeto(
                result_execution_session.staged_result_store.allocate_output_file_path(
                    "image",
                    "image.fits",
                ),
                numpy.moveaxis(float_preview_values, -1, 0) if is_rgb_image else float_preview_values,
            )
            result_execution_session.result_metadata_by_port["image"] = PublishedResultMetadata(
                (frame_width_pixels, 6),
                output_placement_rect=output_placement_rect,
            )
        published_result_references.append(result_execution_session.create_node_reference("image"))

    preview_target_options = dict(
        canvas_id=1,
        node_id=1,
        stretch="none",
    )
    compare_preview_request = ComparisonPreviewRequest(
        canvas_id=1,
        before={"node_id": 1},
        after={"node_id": 2},
        stretch="none",
        scale="matched",
    )
    for preview_render_request, selected_target_references in [
        (
            FullPreviewRequest(**preview_target_options),
            published_result_references[:1],
        ),
        (
            TiledPreviewRequest(
                **preview_target_options,
                layout="grid_3x3",
                tile_size=2,
            ),
            published_result_references[:1],
        ),
        (compare_preview_request, published_result_references[:2]),
    ]:
        encoded_png_bytes, rendered_panel_records = render_published_preview(
            node_result_store,
            selected_target_references,
            preview_render_request,
        )
        decoded_png_image = imagecodecs.png_decode(encoded_png_bytes)
        assert decoded_png_image.dtype == numpy.uint16 and encoded_png_bytes[24] == 16
        for rendered_panel_record in rendered_panel_records:
            (
                region_x_pixels,
                region_y_pixels,
                region_width_pixels,
                region_height_pixels,
            ) = rendered_panel_record.render_region_bounds
            (
                placed_left_pixels,
                placed_top_pixels,
            ) = rendered_panel_record.rendered_image_position
            assert rendered_panel_record.original_pixel_dimensions == rendered_panel_record.source_pixel_dimensions == (6, 6)
            assert rendered_panel_record.rendered_image_dimensions == (
                region_width_pixels,
                region_height_pixels,
            )
            numpy.testing.assert_array_equal(
                decoded_png_image[
                    placed_top_pixels : placed_top_pixels + region_height_pixels,
                    placed_left_pixels : placed_left_pixels + region_width_pixels,
                ],
                observed_pixel_values[
                    region_y_pixels : region_y_pixels + region_height_pixels,
                    region_x_pixels : region_x_pixels + region_width_pixels,
                ],
            )
    for mismatched_result_reference in published_result_references[2:]:
        with pytest.raises(ValueError, match="PREVIEW_GEOMETRY_MISMATCH"):
            render_published_preview(
                node_result_store,
                [published_result_references[0], mismatched_result_reference],
                compare_preview_request,
            )
    _, small_preview_panels = render_published_preview(
        node_result_store,
        published_result_references[:1],
        FullPreviewRequest(
            **preview_target_options,
            max_edge=3,
        ),
    )
    assert small_preview_panels[0].rendered_image_dimensions == (3, 3)
    assert small_preview_panels[0].source_pixel_dimensions == (6, 6)
    assert small_preview_panels[0].result_generation_identifier == published_result_references[0].result_publication_generation
