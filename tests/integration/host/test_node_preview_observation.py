import asyncio
from base64 import b64decode
from contextlib import ExitStack
from io import BytesIO

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image

from astrophoto.core.config.cache import CacheSettings
from astrophoto.mcp.discovery import ImageReply
from astrophoto.mcp.entrypoints import Entry
from astrophoto.schemas.node_preview import ComparePreview, CropPreview, FullPreview, InspectPreview
from astrophoto.services.nodes.cache import CacheNode, CanvasCache, CanvasSnapshot
from astrophoto.services.nodes.preview.frames import open_image
from astrophoto.services.nodes.preview.observation import Frame, _observe, observe
from astrophoto.services.nodes.results import NodeResult, ResultInfo


def test_mcp_keeps_png_pixels_and_metadata(tmp_path):
    cache = CanvasCache(tmp_path, CacheSettings(minimum_free_bytes=0))
    cache.start(frozenset({"Test"}))
    try:
        canvas = cache.sync(CanvasSnapshot(canvas="Preview", nodes=[CacheNode(name="Test", id="1", type="Test")])).canvas_id
        with cache.results.begin(canvas, "1", "preview", (), 0, node_type="Test") as run:
            fits.writeto(run.work.output("image", "frame.fits"), np.array([[0, 1], [1, 1 / 65535]], dtype=np.float32))
        png, panels = observe(cache.results, [run.ref("image")], FullPreview(canvas_id=canvas, node_id=1, stretch="none"))
        entry = Entry(
            name="call_tool",
            parameters={},
            parameter_fields=lambda _: frozenset(),
            invoke=lambda _: ImageReply(png, {"generation": panels[0].generation}),
        )
        reply = asyncio.run(entry.run({}))
        assert reply.structured_content == {"generation": run.ref("image").generation}
        image = reply.content[0]
        assert image.type == "image" and image.mime_type == "image/png"
        with Image.open(BytesIO(b64decode(image.data))) as decoded:
            assert decoded.format == "PNG" and png[24] == 16
            np.testing.assert_array_equal(np.asarray(decoded), [[65535, 1], [0, 65535]])
    finally:
        cache.close()


def test_preview_panel_geometry_and_pixels(tmp_path):
    source = np.arange(64, dtype=np.float32).reshape(8, 8) / 63
    paths = [tmp_path / name for name in ("before.fits", "after.fits")]
    fits.writeto(paths[0], source[::-1])
    fits.writeto(paths[1], source[::2, ::2][::-1])
    with ExitStack() as stack:
        frames = [
            Frame(
                NodeResult(1, str(index), 1, "result"), "preview", ResultInfo(original_size=(8, 8)), stack.enter_context(open_image(path))
            )
            for index, path in enumerate(paths, 1)
        ]
        image, panels = _observe(frames[:1], CropPreview(canvas_id=1, node_id=1, center=[0, 0], size=[4, 4], stretch="none"))
        assert panels[0].region == (0, 0, 4, 4)
        np.testing.assert_array_equal(np.asarray(image), np.rint(source[:4, :4].astype(np.float64) * 65535).astype(np.uint16))
        for scale, expected in (("native", (8, 4)), ("matched", (4, 2))):
            image, panels = _observe(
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
            assert image.shape[1::-1] == expected
            assert [panel.panel for panel in panels] == ["before", "after"]
        image, panels = _observe(frames[:1], InspectPreview(canvas_id=1, node_id=1, tile_size=2, layout="grid_3x3"))
        assert image.shape[1::-1] == (6, 6)
        assert panels[-1].region == (6, 6, 2, 2)


@pytest.mark.parametrize("stretch", ["none", "normal", "strong"])
def test_shared_curve_uses_each_frames_display_range(tmp_path, stretch):
    pixels = np.array([[0, 8192, 32768, 65535], [0, 4096, 16384, 49152]], dtype=np.uint16)
    paths = [tmp_path / name for name in ("raw.fits", "normalized.fits")]
    fits.writeto(paths[0], pixels)
    fits.writeto(paths[1], (pixels / 65535).astype(np.float32))
    with ExitStack() as stack:
        frames = [
            Frame(NodeResult(1, str(i), 1, "result"), "preview", ResultInfo(display_range=bounds), stack.enter_context(open_image(path)))
            for i, (path, bounds) in enumerate(zip(paths, ((0, 65535), (0, 1)), strict=True), 1)
        ]
        image, _ = _observe(
            frames,
            ComparePreview(
                canvas_id=1,
                before={"node_id": 1},
                after={"node_id": 2},
                size=[4, 2],
                stretch=stretch,
            ),
        )
        left, right = np.split(np.asarray(image), 2, axis=1)
        np.testing.assert_allclose(left, right, atol=1)
        assert right.max() == 65535


@pytest.mark.parametrize(("factor", "origin", "expected"), [(2, 3, 1), (4, 3, 0), (2, 7, 3), (4, 7, 1)])
def test_matched_crop_preserves_coverage_and_returns_public_sequence_port(tmp_path, factor, origin, expected):
    size = 8 // factor
    pixels = np.arange(size**2, dtype=np.float32).reshape(size, size) / 16
    path = tmp_path / "frame.fits"
    fits.writeto(path, pixels[::-1])
    with open_image(path) as hdu:
        frame = Frame(NodeResult(1, "1", 5, "result.2"), "preview", ResultInfo(original_size=(8, 8)), hdu)
        img, panels = _observe(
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
        assert panels[0].region == (expected, expected, 1, 1)
        assert panels[0].port == "result" and panels[0].frame == 2
        assert panels[0].generation == 5
        assert img[0, 0] == round(float(pixels[expected, expected]) * 65535)
