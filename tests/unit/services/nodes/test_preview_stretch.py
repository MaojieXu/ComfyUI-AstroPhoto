from types import SimpleNamespace

import imagecodecs
import numpy as np
import pytest
from PIL import Image

from astrophoto.nodes.fits.samples import SampleScale
from astrophoto.schemas.node_preview import NodeRenderRequest
from astrophoto.services.nodes.preview.display import _overview, render_pixels
from astrophoto.services.nodes.preview.frames import DisplayCache, MatrixFrame
from astrophoto.services.nodes.preview.observation import encode_png
from astrophoto.services.nodes.preview.stretch import LINEAR, render_panel


@pytest.mark.parametrize("shape", [(1335, 2000, 3), (2667, 3001)])
def test_overview_matches_full_box_across_partial_bands(shape):
    data = np.random.default_rng(17).integers(0, 256, shape, dtype=np.uint8)
    expected = Image.fromarray(data).resize((331, 245), Image.Resampling.BOX)
    np.testing.assert_array_equal(_overview(data, 331, 245), np.asarray(expected))


@pytest.mark.parametrize("mode", ["none", "normal", "strong"])
@pytest.mark.parametrize("channels", [1, 3])
def test_roi_preserves_global_stretch_and_last_pixel(mode, channels):
    values = np.random.default_rng(9).random((1, 71, 95, channels), dtype=np.float32)
    values.flags.writeable = False
    tensor = SimpleNamespace(detach=lambda: SimpleNamespace(numpy=lambda: values))
    full, _ = render_pixels(MatrixFrame(tensor), mode=mode, linked=False)
    rect, _ = render_pixels(MatrixFrame(tensor), mode=mode, linked=False, viewport=[44, 18, 51, 53])
    assert (rect.width, rect.height) == (51, 53)
    expected = np.frombuffer(full.data, np.uint8).reshape(71, 95, channels)[18:, 44:]
    assert rect.data == expected.tobytes()


@pytest.mark.parametrize("viewport", [[], [2], [2, 0], [1, 2, 3], [-1, 0, 2, 3], [0, 0, 0, 3], [True, 2]])
def test_bad_viewport_rejected(viewport):
    with pytest.raises(ValueError, match="viewport|positive dimensions"):
        NodeRenderRequest.model_validate(
            dict(source=dict(canvas_id=1, node_id="1", generation=1, port="out"), mode="none", linked=True, viewport=viewport)
        )


@pytest.mark.parametrize("channels", [1, 3])
@pytest.mark.parametrize("top_down", [True, False])
def test_png_preserves_every_display_code(channels, top_down):
    ramp = np.arange(65536, dtype=np.uint16).reshape(256, 256)
    codes = np.stack([ramp, ramp.T, ramp[::-1]][:channels])
    planes = (codes / 65535).astype(">f4")
    result = render_panel(planes, (LINEAR,), top_down, SampleScale(1, 0, None), (256, 256))
    expected = codes[0] if channels == 1 else np.moveaxis(codes, 0, -1)
    encoded = encode_png(result)
    assert encoded[24] == 16
    np.testing.assert_array_equal(imagecodecs.png_decode(encoded), expected if top_down else expected[::-1])


@pytest.mark.parametrize("channels", [1, 3])
def test_native_image_quantizes_once_at_display(channels):
    planes = np.array([[[-1, 0, 0.5, 1, 2]]] * channels, dtype=np.float32)
    result = render_panel(planes, (LINEAR,), True, SampleScale(1, 0, None), (5, 1), byte_pixels=True)
    encoded = encode_png(result)
    assert encoded[24:26] == bytes([8, 0 if channels == 1 else 2])
    expected = np.array([[0, 0, 128, 255, 255]], dtype=np.uint8)
    np.testing.assert_array_equal(imagecodecs.png_decode(encoded), expected if channels == 1 else np.repeat(expected[..., None], 3, axis=2))
    assert planes.min() == -1 and planes.max() == 2


@pytest.mark.parametrize("channels", [1, 3])
def test_packed_linear_matches_general_path(channels):
    half = ((np.arange(255) + 0.5) / 255).astype(np.float32)
    edges = np.array([-1, np.nan, np.inf, -np.inf, 0, 1, 2], dtype=np.float32)
    ramp = np.concatenate((edges, half, np.nextafter(half, 0), np.nextafter(half, 1)))
    rgb = np.resize(ramp, (17, 37, channels))
    rgb.flags.writeable = False
    planes = rgb.transpose(2, 0, 1)
    scale = SampleScale(1, 0, None)
    expected = render_panel(planes, (LINEAR,), False, scale, (37, 17), byte_pixels=True)[::-1]
    actual = render_panel(planes, (LINEAR,), True, scale, (37, 17), byte_pixels=True)
    np.testing.assert_array_equal(actual, expected)


def test_parallel_rgb_preserves_row_boundaries():
    rgb = np.random.default_rng(3).random((1335, 2000, 3), dtype=np.float32)
    rgb.flags.writeable = False
    result = render_panel(rgb.transpose(2, 0, 1), (LINEAR,), True, SampleScale(1, 0, None), (2000, 1335), byte_pixels=True)
    np.testing.assert_array_equal(result, np.rint(rgb.astype(np.float64) * 255).astype(np.uint8))


def test_resize_retains_sub_byte_contrast():
    planes = np.array([[[10, 10, 40, 40]]], dtype=np.float32) / 65535
    result = render_panel(planes, (LINEAR,), True, SampleScale(1, 0, None), (2, 1))
    assert 0 < result[0, 0] < result[0, 1] < 256


@pytest.mark.parametrize("mode", ["none", "normal", "strong"])
def test_pyramid_matches_global_box_at_seams_and_odd_edges(mode):
    source = np.random.default_rng(51).random((1, 137, 1031, 3), dtype=np.float32)
    source.flags.writeable = False
    tensor = SimpleNamespace(detach=lambda: SimpleNamespace(numpy=lambda: source))
    cache = DisplayCache()

    def get(area=None, level=0):
        frame, _ = render_pixels(MatrixFrame(tensor, cache, 3), mode=mode, linked=True, viewport=area, level=level)
        return np.frombuffer(frame.data, np.uint8).reshape(frame.height, frame.width, 3)

    full = get()
    for level in range(7):
        step = 1 << level
        w, h = (1030 // step + 1, 136 // step + 1)
        tiles = [get([x, 0, min(256, w - x), h], level) for x in range(0, w, 256)]
        expected = Image.fromarray(full).resize((w, h), Image.Resampling.BOX)
        np.testing.assert_array_equal(np.concatenate(tiles, axis=1), expected)
    cache.discard(3)
    assert not cache.used and not cache.curves


def test_extreme_increases_faint_background_contrast_and_clips_highlights():
    source = np.linspace(0.097, 0.103, 101, dtype=np.float32).reshape(1, 1, 101, 1)
    source[0, 0, -1, 0] = 0.7
    tensor = SimpleNamespace(detach=lambda: SimpleNamespace(numpy=lambda: source))
    codes = [render_pixels(MatrixFrame(tensor), mode=mode, linked=True)[0].data for mode in ("none", "normal", "strong")]
    linear, normal, extreme = [row[60] - row[40] for row in codes]
    assert linear < normal < extreme
    assert codes[-1][-1] == 255


def test_display_bytes_budget_excludes_oversize_and_evicts_oldest():
    cache = DisplayCache(8)
    for gen, size in enumerate([4, 4, 5, 9]):
        cache.put((gen,), np.zeros(size, dtype=np.uint8))
    assert list(cache.entries) == [(2,)]
    assert cache.used == 5
