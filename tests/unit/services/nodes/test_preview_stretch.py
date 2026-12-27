"""Verify preview stretch curves, resampling, PNG encoding, and display cache limits."""

from unittest.mock import patch

import imagecodecs
import numpy
import pytest
from PIL import Image
from tests.support.nodes.service_parameter_trials import build_native_tensor_proxy

from astrophoto.core.config.system import RuntimePreviewLimits
from astrophoto.schemas.node_preview import NodeResultRenderRequest
from astrophoto.services.nodes.preview import display, stretch
from astrophoto.services.nodes.preview.display import (
    _render_box_overview,
    render_preview_pixels,
)
from astrophoto.services.nodes.preview.frames import (
    PreviewDisplayCache,
    PublishedMatrixFrameRecord,
    open_display_frame,
)
from astrophoto.services.nodes.preview.observation import encode_preview_png
from astrophoto.services.nodes.preview.stretch import (
    LINEAR_CHANNEL_STRETCH,
    calculate_channel_statistics,
    render_preview_panel,
)
from astrophoto.services.nodes.working_fits import FitsSampleScaleProcessor


def test_stretch_curve_ignores_missing_samples_but_requires_finite_data():
    """Calculate from available measurements and reject a channel with none."""
    source_pixel_planes = numpy.array([[[0.4, numpy.nan, 0.4]], [[numpy.inf, numpy.nan, -numpy.inf]]])
    display_sample_scale = FitsSampleScaleProcessor(1, 0, None)
    assert calculate_channel_statistics(source_pixel_planes, display_sample_scale, True, 0.25) == (LINEAR_CHANNEL_STRETCH,)
    with pytest.raises(ValueError, match="No finite FITS samples"):
        calculate_channel_statistics(source_pixel_planes, display_sample_scale, False, 0.25)


@pytest.mark.parametrize("source_image_shape", [(1335, 2000, 3), (2667, 3001)])
def test_box_overview_matches_pillow_across_partial_bands(source_image_shape):
    """Keep Pillow BOX overview pixels across horizontal band boundaries."""
    source_pixel_values = numpy.random.default_rng(17).integers(0, 256, source_image_shape, dtype=numpy.uint8)
    expected_overview_pixels = numpy.asarray(Image.fromarray(source_pixel_values).resize((331, 245), Image.Resampling.BOX))
    with patch.object(display, "ThreadPoolExecutor", wraps=display.ThreadPoolExecutor) as resize_executor_factory:
        resized_pixel_values = _render_box_overview(source_pixel_values, 331, 245, resize_worker_count=2)
        resize_executor_factory.assert_called_once_with(max_workers=2)
    numpy.testing.assert_array_equal(resized_pixel_values, expected_overview_pixels)


@pytest.mark.parametrize("requested_stretch_mode", ["none", "normal", "strong"])
@pytest.mark.parametrize("image_channel_count", [1, 3])
def test_roi_render_preserves_global_stretch_and_last_pixel(requested_stretch_mode, image_channel_count):
    """Return the cropped pixels produced by the global display curve."""
    source_pixel_values = numpy.random.default_rng(9).random((1, 71, 95, image_channel_count), dtype=numpy.float32)
    source_pixel_values.flags.writeable = False
    native_tensor_proxy = build_native_tensor_proxy(source_pixel_values)
    full_display_frame, _ = render_preview_pixels(
        PublishedMatrixFrameRecord(native_tensor_proxy),
        requested_stretch_mode=requested_stretch_mode,
        is_channel_linked=False,
    )
    cropped_display_frame, _ = render_preview_pixels(
        PublishedMatrixFrameRecord(native_tensor_proxy),
        requested_stretch_mode=requested_stretch_mode,
        is_channel_linked=False,
        viewport_pixel_bounds=[44, 18, 51, 53],
    )
    assert (cropped_display_frame.image_width_pixels, cropped_display_frame.image_height_pixels) == (51, 53)
    expected_pixel_values = numpy.frombuffer(full_display_frame.packed_pixel_bytes, numpy.uint8).reshape(71, 95, image_channel_count)[
        18:, 44:
    ]
    assert cropped_display_frame.packed_pixel_bytes == expected_pixel_values.tobytes()


def test_display_reuses_borrowed_planes_and_cached_curve_across_views():
    """Read the working view once per render and compute statistics only on the first request."""
    source_pixel_values = numpy.linspace(0, 1, 35, dtype=numpy.float32).reshape(1, 5, 7, 1)
    native_tensor_proxy = build_native_tensor_proxy(source_pixel_values)
    preview_display_cache = PreviewDisplayCache()
    published_matrix_frame = PublishedMatrixFrameRecord(native_tensor_proxy, preview_display_cache, 4)
    with (
        patch.object(display, "_read_pixel_planes", wraps=display._read_pixel_planes) as read_plane_spy,
        patch.object(display, "calculate_channel_statistics", wraps=display.calculate_channel_statistics) as channel_statistics_spy,
    ):
        full_display_frame, _ = render_preview_pixels(published_matrix_frame, requested_stretch_mode="normal", is_channel_linked=True)
        cropped_display_frame, _ = render_preview_pixels(
            published_matrix_frame, requested_stretch_mode="normal", is_channel_linked=True, viewport_pixel_bounds=[5, 4, 2, 1]
        )
    assert cropped_display_frame.packed_pixel_bytes == full_display_frame.packed_pixel_bytes[-2:]
    assert channel_statistics_spy.call_count == 1
    assert read_plane_spy.call_count == 2
    preview_display_cache.remove_generation_pixels(4)
    assert not preview_display_cache.channel_stretch_curves_by_key
    assert preview_display_cache.used_display_bytes == 0


@pytest.mark.parametrize(
    "requested_viewport_values",
    [[], [2], [2, 0], [1, 2, 3], [-1, 0, 2, 3], [0, 0, 0, 3], [True, 2]],
)
def test_render_request_rejects_invalid_viewport_values(
    requested_viewport_values,
):
    """Reject malformed, negative, zero-sized, and boolean viewport fields."""
    with pytest.raises(ValueError, match="viewport|positive dimensions"):
        NodeResultRenderRequest.model_validate(
            dict(
                source=dict(canvas_id=1, node_id="1", generation=1, port="out"),
                mode="none",
                linked=True,
                viewport=requested_viewport_values,
            )
        )


@pytest.mark.parametrize("image_channel_count", [1, 3])
@pytest.mark.parametrize("is_top_down", [True, False])
def test_png_encoding_preserves_every_display_code(image_channel_count, is_top_down):
    """Preserve all 16-bit display codes through panel rendering and PNG encoding."""
    code_ramp_values = numpy.arange(65536, dtype=numpy.uint16).reshape(256, 256)
    stacked_code_planes = numpy.stack([code_ramp_values, code_ramp_values.T, code_ramp_values[::-1]])[:image_channel_count]
    source_pixel_planes = (stacked_code_planes / 65535).astype(">f4")
    rendered_panel_pixels = render_preview_panel(
        source_pixel_planes,
        (LINEAR_CHANNEL_STRETCH,),
        is_top_down,
        FitsSampleScaleProcessor(1, 0, None),
        (256, 256),
    )
    expected_pixel_values = stacked_code_planes[0] if image_channel_count == 1 else numpy.moveaxis(stacked_code_planes, 0, -1)
    encoded_png_bytes = encode_preview_png(rendered_panel_pixels)
    assert encoded_png_bytes[24] == 16
    numpy.testing.assert_array_equal(
        imagecodecs.png_decode(encoded_png_bytes),
        expected_pixel_values if is_top_down else expected_pixel_values[::-1],
    )


@pytest.mark.parametrize("image_channel_count", [1, 3])
def test_native_image_quantizes_once_at_display_boundary(image_channel_count):
    """Clip and quantize native display values once without mutating input planes."""
    source_pixel_planes = numpy.array([[[-1, 0, 0.5, 1, 2]]] * image_channel_count, dtype=numpy.float32)
    rendered_panel_pixels = render_preview_panel(
        source_pixel_planes,
        (LINEAR_CHANNEL_STRETCH,),
        True,
        FitsSampleScaleProcessor(1, 0, None),
        (5, 1),
        is_byte_output=True,
    )
    encoded_png_bytes = encode_preview_png(rendered_panel_pixels)
    assert encoded_png_bytes[24:26] == bytes([8, 0 if image_channel_count == 1 else 2])
    expected_pixel_values = numpy.array([[0, 0, 128, 255, 255]], dtype=numpy.uint8)
    numpy.testing.assert_array_equal(
        imagecodecs.png_decode(encoded_png_bytes),
        expected_pixel_values if image_channel_count == 1 else numpy.repeat(expected_pixel_values[..., None], 3, axis=2),
    )
    assert source_pixel_planes.min() == -1 and source_pixel_planes.max() == 2


@pytest.mark.parametrize("image_channel_count", [1, 3])
def test_packed_byte_panel_matches_linear_render_pixels(
    image_channel_count,
):
    """Keep packed linear byte encoding equal to the general display path."""
    half_code_values = ((numpy.arange(255) + 0.5) / 255).astype(numpy.float32)
    edge_sample_values = numpy.array([-1, numpy.nan, numpy.inf, -numpy.inf, 0, 1, 2], dtype=numpy.float32)
    combined_sample_values = numpy.concatenate(
        (
            edge_sample_values,
            half_code_values,
            numpy.nextafter(half_code_values, 0),
            numpy.nextafter(half_code_values, 1),
        )
    )
    packed_pixel_values = numpy.resize(combined_sample_values, (17, 37, image_channel_count))
    packed_pixel_values.flags.writeable = False
    source_pixel_planes = packed_pixel_values.transpose(2, 0, 1)
    display_sample_scale = FitsSampleScaleProcessor(1, 0, None)
    expected_panel_pixels = render_preview_panel(
        source_pixel_planes,
        (LINEAR_CHANNEL_STRETCH,),
        False,
        display_sample_scale,
        (37, 17),
        is_byte_output=True,
    )[::-1]
    rendered_panel_pixels = render_preview_panel(
        source_pixel_planes,
        (LINEAR_CHANNEL_STRETCH,),
        True,
        display_sample_scale,
        (37, 17),
        is_byte_output=True,
    )
    numpy.testing.assert_array_equal(rendered_panel_pixels, expected_panel_pixels)


@pytest.mark.parametrize("is_channel_linked", [True, False])
def test_parallel_stretch_matches_scaled_rows_with_missing_samples(is_channel_linked):
    """Compare shared row blocks and independent channels against the general float64 path."""
    source_pixel_planes = numpy.random.default_rng(3).random((3, 39, 17), dtype=numpy.float32)
    source_pixel_planes[:, 8, 4] = [numpy.nan, numpy.inf, -numpy.inf]
    source_pixel_planes.flags.writeable = False
    display_sample_scale = FitsSampleScaleProcessor(1, 0, None)
    display_channel_stretches = calculate_channel_statistics(source_pixel_planes, display_sample_scale, is_channel_linked, 0.25)
    expected_panel_pixels = render_preview_panel(
        source_pixel_planes, display_channel_stretches, False, display_sample_scale, (17, 39), is_byte_output=True
    )[::-1]
    with (
        patch.object(stretch, "_PANEL_PARALLEL_MIN_SAMPLES", 1),
        patch.object(stretch, "ThreadPoolExecutor", wraps=stretch.ThreadPoolExecutor) as panel_executor_factory,
    ):
        rendered_panel_pixels = render_preview_panel(
            source_pixel_planes, display_channel_stretches, True, display_sample_scale, (17, 39), is_byte_output=True
        )
    panel_executor_factory.assert_called_once_with(max_workers=4)
    numpy.testing.assert_array_equal(rendered_panel_pixels, expected_panel_pixels)
    assert not rendered_panel_pixels[8, 4].any()


def test_parallel_rgb_panel_preserves_row_boundaries():
    """Preserve exact rounded RGB byte values across parallel row blocks."""
    rgb_pixel_values = numpy.random.default_rng(3).random((1335, 2000, 3), dtype=numpy.float32)
    rgb_pixel_values.flags.writeable = False
    rendered_panel_pixels = render_preview_panel(
        rgb_pixel_values.transpose(2, 0, 1),
        (LINEAR_CHANNEL_STRETCH,),
        True,
        FitsSampleScaleProcessor(1, 0, None),
        (2000, 1335),
        is_byte_output=True,
    )
    numpy.testing.assert_array_equal(
        rendered_panel_pixels,
        numpy.rint(rgb_pixel_values.astype(numpy.float64) * 255).astype(numpy.uint8),
    )


def test_resize_render_retains_sub_byte_contrast():
    """Preserve fractional 16-bit display contrast through bilinear resizing."""
    source_pixel_planes = numpy.array([[[10, 10, 40, 40]]], dtype=numpy.float32) / 65535
    rendered_panel_pixels = render_preview_panel(
        source_pixel_planes,
        (LINEAR_CHANNEL_STRETCH,),
        True,
        FitsSampleScaleProcessor(1, 0, None),
        (2, 1),
    )
    assert 0 < rendered_panel_pixels[0, 0] < rendered_panel_pixels[0, 1] < 256


@pytest.mark.parametrize("requested_stretch_mode", ["none", "normal", "strong"])
def test_matrix_pyramid_matches_global_box_at_seams_and_odd_edges(
    requested_stretch_mode,
):
    """Match tiled pyramid views to Pillow BOX resizing at odd image seams."""
    source_pixel_values = numpy.random.default_rng(51).random((1, 137, 1031, 3), dtype=numpy.float32)
    source_pixel_values.flags.writeable = False
    native_tensor_proxy = build_native_tensor_proxy(source_pixel_values)
    preview_display_cache = PreviewDisplayCache()

    def render_level_region(requested_viewport_bounds=None, pyramid_level_index=0):
        """Return the rendered bytes for one requested level rectangle.

        Args:
            requested_viewport_bounds: Optional crop rectangle for this tile.
            pyramid_level_index: Pyramid downsampling level to render.
        """
        rendered_display_frame, _ = render_preview_pixels(
            PublishedMatrixFrameRecord(native_tensor_proxy, preview_display_cache, 3),
            requested_stretch_mode=requested_stretch_mode,
            is_channel_linked=True,
            viewport_pixel_bounds=requested_viewport_bounds,
            pyramid_level_index=pyramid_level_index,
        )
        return numpy.frombuffer(rendered_display_frame.packed_pixel_bytes, numpy.uint8).reshape(
            rendered_display_frame.image_height_pixels, rendered_display_frame.image_width_pixels, 3
        )

    full_resolution_pixels = render_level_region()
    for pyramid_level_index in range(7):
        pyramid_step_pixels = 1 << pyramid_level_index
        target_width_pixels = 1030 // pyramid_step_pixels + 1
        target_height_pixels = 136 // pyramid_step_pixels + 1
        rendered_region_tiles = [
            render_level_region(
                [
                    tile_left_offset,
                    0,
                    min(256, target_width_pixels - tile_left_offset),
                    target_height_pixels,
                ],
                pyramid_level_index,
            )
            for tile_left_offset in range(0, target_width_pixels, 256)
        ]
        expected_pyramid_pixels = Image.fromarray(full_resolution_pixels).resize(
            (target_width_pixels, target_height_pixels), Image.Resampling.BOX
        )
        numpy.testing.assert_array_equal(numpy.concatenate(rendered_region_tiles, axis=1), expected_pyramid_pixels)
    preview_display_cache.remove_generation_pixels(3)
    assert not preview_display_cache.used_display_bytes and not preview_display_cache.channel_stretch_curves_by_key


def test_mapped_overview_tiles_share_curves_but_not_frame_pixels(tmp_path):
    """Render only the selected footprint on a miss, keeping sequence members distinct."""
    preview_display_cache = PreviewDisplayCache()
    source_pixel_values = numpy.random.default_rng(17).random((651, 1031, 3), dtype=numpy.float32)
    for frame_position_index in range(2):
        source_matrix_path = tmp_path / f"frame-{frame_position_index}.npy"
        numpy.save(source_matrix_path, source_pixel_values)
        with open_display_frame(source_matrix_path, preview_display_cache, 1, f"image.{frame_position_index}") as source_matrix_frame:
            with patch.object(display, "render_preview_panel", wraps=render_preview_panel) as render_panel_spy:
                for _ in range(2):
                    rendered_display_frame, _ = render_preview_pixels(
                        source_matrix_frame,
                        requested_stretch_mode="normal",
                        is_channel_linked=False,
                        viewport_pixel_bounds=[256, 42, 2, 11],
                        pyramid_level_index=2,
                    )
                assert render_panel_spy.call_count == 1
                assert render_panel_spy.call_args.args[0].shape == (3, 44, 8)
                assert len(rendered_display_frame.packed_pixel_bytes) == 2 * 11 * 3
            with patch.object(display, "render_preview_panel", wraps=render_preview_panel) as render_band_spy:
                overview_display_frame, _ = render_preview_pixels(
                    source_matrix_frame,
                    requested_stretch_mode="normal",
                    is_channel_linked=False,
                    viewport_pixel_bounds=[258, 163],
                )
                assert all(render_band_call.args[0].shape[1] <= 256 for render_band_call in render_band_spy.call_args_list)
            overview_pixel_values = numpy.frombuffer(overview_display_frame.packed_pixel_bytes, numpy.uint8).reshape(163, 258, 3)
            assert rendered_display_frame.packed_pixel_bytes == overview_pixel_values[42:53, 256:].tobytes()
        source_pixel_values = 1 - source_pixel_values
    assert len(preview_display_cache.channel_stretch_curves_by_key) == 2
    preview_display_cache.remove_generation_pixels(1)
    assert preview_display_cache.used_display_bytes == 0


def test_comparison_cache_releases_only_views_sharing_retired_reference():
    """Retiring a comparison baseline should not evict unrelated views of the same result."""
    shared_display_cache = PreviewDisplayCache()
    source_image_pixels = numpy.arange(64, dtype=numpy.float32).reshape(8, 8, 1) / 64
    source_display_frame = PublishedMatrixFrameRecord(source_image_pixels, shared_display_cache, 1, "image")
    baseline_display_frame = PublishedMatrixFrameRecord(source_image_pixels, shared_display_cache, 2, "image")
    for selected_baseline_frame in (baseline_display_frame, None):
        render_preview_pixels(
            source_display_frame,
            requested_stretch_mode="normal",
            is_channel_linked=True,
            baseline_frame_or_path=selected_baseline_frame,
            viewport_pixel_bounds=[4, 4],
        )
    assert shared_display_cache.used_display_bytes == 32
    shared_display_cache.remove_generation_pixels(2)
    assert shared_display_cache.used_display_bytes == 16


def test_strong_stretch_increases_background_contrast_and_clips_highlights():
    """Increase faint-background contrast from normal to strong and clip highlights."""
    source_pixel_values = numpy.linspace(0.097, 0.103, 101, dtype=numpy.float32).reshape(1, 1, 101, 1)
    source_pixel_values[0, 0, -1, 0] = 0.7
    native_tensor_proxy = build_native_tensor_proxy(source_pixel_values)
    rendered_byte_rows = [
        render_preview_pixels(
            PublishedMatrixFrameRecord(native_tensor_proxy),
            requested_stretch_mode=requested_stretch_mode,
            is_channel_linked=True,
        )[0].packed_pixel_bytes
        for requested_stretch_mode in ("none", "normal", "strong")
    ]
    (
        linear_display_contrast,
        normal_display_contrast,
        strong_display_contrast,
    ) = [rendered_byte_row[60] - rendered_byte_row[40] for rendered_byte_row in rendered_byte_rows]
    assert linear_display_contrast < normal_display_contrast < strong_display_contrast
    assert rendered_byte_rows[-1][-1] == 255


def test_preview_limits_disable_caches_and_parallel_resize(monkeypatch):
    """Skip retained entries and worker allocation with caching off and a single worker."""
    preview_runtime_limits = RuntimePreviewLimits(display_cache_bytes=0, stretch_curve_cache_entries=0, resize_workers=1)
    preview_display_cache = PreviewDisplayCache(preview_runtime_limits)
    source_pixel_values = numpy.zeros((8, 8), dtype=numpy.uint8)
    preview_display_cache.store_cached_pixels((1,), source_pixel_values)
    assert preview_display_cache.read_cached_pixels((1,)) is None
    assert preview_display_cache.get_or_compute_curve((1,), tuple) == ()
    assert not preview_display_cache.channel_stretch_curves_by_key
    monkeypatch.setattr(display, "_OVERVIEW_PARALLEL_MIN_SAMPLES", 1)
    with patch.object(display, "ThreadPoolExecutor") as resize_executor_factory:
        _render_box_overview(source_pixel_values, 2, 2, resize_worker_count=preview_runtime_limits.resize_worker_count)
        resize_executor_factory.assert_not_called()


def test_preview_curve_limit_retains_recent_entries():
    """Refresh a hit before evicting the least recently used stretch curve."""
    preview_display_cache = PreviewDisplayCache(RuntimePreviewLimits(stretch_curve_cache_entries=2))
    for publication_generation_id in (1, 2, 1, 3):
        preview_display_cache.get_or_compute_curve((publication_generation_id,), tuple)
    assert list(preview_display_cache.channel_stretch_curves_by_key) == [(1,), (3,)]


def test_display_cache_budget_excludes_oversize_and_evicts_oldest():
    """Retain only recent entries that fit the configured display byte budget."""
    preview_display_cache = PreviewDisplayCache(RuntimePreviewLimits(display_cache_bytes=8))
    for publication_generation_identifier, pixel_byte_count in enumerate([4, 4, 5, 9]):
        preview_display_cache.store_cached_pixels(
            (publication_generation_identifier,),
            numpy.zeros(pixel_byte_count, dtype=numpy.uint8),
        )
    assert list(preview_display_cache.encoded_pixel_entries_by_key) == [(2,)]
    assert preview_display_cache.used_display_bytes == 5
