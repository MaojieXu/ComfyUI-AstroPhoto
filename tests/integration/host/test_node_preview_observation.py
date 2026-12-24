import asyncio
from base64 import b64decode
from contextlib import ExitStack
from io import BytesIO

import imagecodecs
import numpy as np
import pytest
from astropy.io import fits
from PIL import Image

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.mcp.discovery import ImageReply
from astrophoto.mcp.entrypoints import Entry
from astrophoto.schemas.node_preview import ComparePreview, CropPreview, FullPreview, InspectPreview
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord, CanvasResultCache
from astrophoto.services.nodes.preview.frames import open_fits_image
from astrophoto.services.nodes.preview.observation import ObservedPreviewFrameRecord, _render_observed_preview, render_published_preview
from astrophoto.services.nodes.results import PublishedNodeReference, PublishedResultMetadata


def test_mcp_keeps_png_pixels_and_metadata(tmp_path):
    cache = CanvasResultCache(tmp_path, RuntimeCacheSettings(minimum_free_bytes=0))
    cache.start_canvas_cache(frozenset({"Test"}))
    try:
        canvas = cache.sync_canvas_cache(
            CanvasCacheSnapshotRecord(canvas="Preview", nodes=[CanvasCacheNodeRecord(name="Test", id="1", type="Test")])
        ).scope_canvas_identifier
        with cache.node_result_store.begin_result_stage(canvas, "1", "preview", (), 0, registered_node_type="Test") as run:
            fits.writeto(
                run.staged_result_store.allocate_output_file_path("image", "frame.fits"),
                np.array([[0, 1], [1, 1 / 65535]], dtype=np.float32),
            )
        png, panels = render_published_preview(
            cache.node_result_store, [run.create_node_reference("image")], FullPreview(canvas_id=canvas, node_id=1, stretch="none")
        )
        entry = Entry(
            name="call_tool",
            parameters={},
            parameter_fields=lambda _: frozenset(),
            invoke=lambda _: ImageReply(png, {"generation": panels[0].generation}),
        )
        reply = asyncio.run(entry.run({}))
        assert reply.structured_content == {"generation": run.create_node_reference("image").result_publication_generation}
        image = reply.content[0]
        assert image.type == "image" and image.mime_type == "image/png"
        with Image.open(BytesIO(b64decode(image.data))) as decoded:
            assert decoded.format == "PNG" and png[24] == 16
            np.testing.assert_array_equal(np.asarray(decoded), [[65535, 1], [0, 65535]])
    finally:
        cache.close_canvas_cache()


def test_preview_panel_geometry_and_pixels(tmp_path):
    source = np.arange(64, dtype=np.float32).reshape(8, 8) / 63
    paths = [tmp_path / name for name in ("before.fits", "after.fits")]
    fits.writeto(paths[0], source[::-1])
    fits.writeto(paths[1], source[::-1])
    with ExitStack() as stack:
        frames = [
            ObservedPreviewFrameRecord(
                PublishedNodeReference(1, str(index), 1, "result"),
                "preview",
                PublishedResultMetadata(original_pixel_dimensions=(8, 8)),
                stack.enter_context(open_fits_image(path)),
            )
            for index, path in enumerate(paths, 1)
        ]
        image, panels = _render_observed_preview(
            frames[:1], CropPreview(canvas_id=1, node_id=1, center=[0, 0], size=[4, 4], stretch="none")
        )
        assert panels[0].region == (0, 0, 4, 4)
        np.testing.assert_array_equal(np.asarray(image), np.rint(source[:4, :4].astype(np.float64) * 65535).astype(np.uint16))
        for scale in ("native", "matched"):
            image, panels = _render_observed_preview(
                frames,
                ComparePreview(
                    canvas_id=1,
                    before={"node_id": 1},
                    after={"node_id": 2},
                    scale=scale,
                    size=[4, 4],
                    stretch="none",
                ),
            )
            assert image.shape[1::-1] == (8, 4)
            assert [panel.panel for panel in panels] == ["before", "after"]
        image, panels = _render_observed_preview(frames[:1], InspectPreview(canvas_id=1, node_id=1, tile_size=2, layout="grid_3x3"))
        assert image.shape[1::-1] == (6, 6)
        assert panels[-1].region == (6, 6, 2, 2)


def test_compare_defaults_to_independent_curves():
    compare = ComparePreview(canvas_id=1, before={"node_id": 1}, after={"node_id": 2})
    assert compare.stretch_scope == "independent"
    assert InspectPreview(canvas_id=1, node_id=2).stretch_scope == "shared"


@pytest.mark.parametrize("stretch", ["none", "normal", "strong"])
def test_shared_curve_uses_each_frames_display_range(tmp_path, stretch):
    pixels = np.array([[0, 8192, 32768, 65535], [0, 4096, 16384, 49152]], dtype=np.uint16)
    paths = [tmp_path / name for name in ("raw.fits", "normalized.fits")]
    fits.writeto(paths[0], pixels)
    fits.writeto(paths[1], (pixels / 65535).astype(np.float32))
    with ExitStack() as stack:
        frames = [
            ObservedPreviewFrameRecord(
                PublishedNodeReference(1, str(i), 1, "result"),
                "preview",
                PublishedResultMetadata(display_value_bounds=bounds),
                stack.enter_context(open_fits_image(path)),
            )
            for i, (path, bounds) in enumerate(zip(paths, ((0, 65535), (0, 1)), strict=True), 1)
        ]
        image, _ = _render_observed_preview(
            frames,
            ComparePreview(
                canvas_id=1,
                before={"node_id": 1},
                after={"node_id": 2},
                size=[4, 2],
                stretch_scope="shared",
                stretch=stretch,
            ),
        )
        left, right = np.split(np.asarray(image), 2, axis=1)
        np.testing.assert_allclose(left, right, atol=1)
        assert right.max() == 65535


@pytest.mark.parametrize("origin", [0, 3, 7])
def test_matched_crop_returns_actual_pixels_and_public_sequence_port(tmp_path, origin):
    pixels = np.arange(64, dtype=np.float32).reshape(8, 8) / 64
    path = tmp_path / "frame.fits"
    fits.writeto(path, pixels[::-1])
    with open_fits_image(path) as hdu:
        frame = ObservedPreviewFrameRecord(
            PublishedNodeReference(1, "1", 5, "result.2"), "preview", PublishedResultMetadata(original_pixel_dimensions=(8, 8)), hdu
        )
        img, panels = _render_observed_preview(
            [frame],
            CropPreview(
                canvas_id=1,
                node_id=1,
                center=[(origin + 0.5) / 8] * 2,
                size=[1, 1],
                scale="matched",
                stretch="none",
            ),
        )
        assert panels[0].region == (origin, origin, 1, 1)
        assert panels[0].port == "result" and panels[0].frame == 2
        assert panels[0].generation == 5
        assert img[0, 0] == round(float(pixels[origin, origin]) * 65535)


@pytest.mark.parametrize("rgb", [False, True])
def test_observation_png16_retains_panel_samples_and_placement(tmp_path, rgb):
    from astrophoto.services.nodes.results import NodeResultStore

    cache = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    pixels = np.arange(36, dtype=np.uint16).reshape(6, 6) + 12345
    if rgb:
        pixels = np.stack([pixels, pixels + 5000, pixels + 10000], axis=-1)
    refs = []
    for index, (width, placement) in enumerate(((6, None), (6, None), (6, (1, 0, 6, 6)), (5, None)), 1):
        root = tmp_path / str(index)
        root.mkdir()
        cache.attach_node_cache(1, str(index), root, "Test")
        with cache.begin_result_stage(1, str(index), "preview", (), 0, registered_node_type="Test") as run:
            values = pixels[::-1, :width].astype(np.float32) / 65535
            fits.writeto(
                run.staged_result_store.allocate_output_file_path("image", "image.fits"), np.moveaxis(values, -1, 0) if rgb else values
            )
            run.result_metadata_by_port["image"] = PublishedResultMetadata((width, 6), output_placement_rect=placement)
        refs.append(run.create_node_reference("image"))

    options = dict(canvas_id=1, node_id=1, stretch="none")
    compare = ComparePreview(canvas_id=1, before={"node_id": 1}, after={"node_id": 2}, stretch="none", scale="matched")
    for request, targets in [
        (FullPreview(**options), refs[:1]),
        (InspectPreview(**options, layout="grid_3x3", tile_size=2), refs[:1]),
        (compare, refs[:2]),
    ]:
        png, panels = render_published_preview(cache, targets, request)
        decoded = imagecodecs.png_decode(png)
        assert decoded.dtype == np.uint16 and png[24] == 16
        for panel in panels:
            x, y, w, h = panel.region
            left, top = panel.position
            assert panel.original_size == panel.source_size == (6, 6)
            assert panel.image_size == (w, h)
            np.testing.assert_array_equal(decoded[top : top + h, left : left + w], pixels[y : y + h, x : x + w])
    for other in refs[2:]:
        with pytest.raises(ValueError, match="PREVIEW_GEOMETRY_MISMATCH"):
            render_published_preview(cache, [refs[0], other], compare)
    _, small = render_published_preview(cache, refs[:1], FullPreview(**options, max_edge=3))
    assert small[0].image_size == (3, 3) and small[0].source_size == (6, 6)
    assert small[0].generation == refs[0].result_publication_generation
