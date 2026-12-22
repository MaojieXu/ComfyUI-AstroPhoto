"""Check HSV hue rotation, NaN preservation, and finite color validation."""

from pathlib import Path

import numpy as np
import pytest

from astrophoto.node_sdk import NodeContext, Slider
from astrophoto_software.basic_nodes.nodes.color.hue import HUE, IMAGE, NODE, RESULT, execute, process


class _Env:
    def __init__(self, pixels, header=None):
        self.pixels = pixels
        self.source_header = {} if header is None else header
        self.saved = None

    def load(self, source):
        return self.pixels.copy(), dict(self.source_header)

    def save(self, pixels, header, destination):
        self.saved = pixels


def _context(env, hue=0.0):
    return NodeContext(
        values={IMAGE: Path("input.fits"), HUE: hue},
        paths={RESULT: (Path("result.fits"),)},
        env=env,
        compute_factor=1,
        checkpoint=lambda: None,
    )


def test_hue_rotates_rgb_wheel_by_degrees():
    pixels = np.array([[[1.0, 0.0, 0.0]], [[0.0, 1.0, 0.0]], [[0.0, 0.0, 1.0]]], dtype=np.float32)
    expected = np.array([[[0.0, 0.0, 1.0]], [[1.0, 0.0, 0.0]], [[0.0, 1.0, 0.0]]], dtype=np.float32)

    result = process(pixels, 120.0)

    np.testing.assert_allclose(result, expected, atol=1e-6)
    np.testing.assert_allclose(process(pixels, 0.0), pixels, atol=1e-6)
    np.testing.assert_allclose(process(pixels[:, :, :1], -120.0)[:, 0, 0], [0.0, 0.0, 1.0], atol=1e-6)


def test_hue_preserves_nan_pixels_and_rejects_invalid_colors():
    pixels = np.full((3, 1, 2), 0.25, dtype=np.float32)
    pixels[:, 0, 0] = [0.4, np.nan, 0.2]
    result = process(pixels, 90.0)

    assert np.isnan(result[:, 0, 0]).all()
    assert np.isfinite(result[:, 0, 1]).all()
    with pytest.raises(ValueError, match="RGB"):
        process(np.full((2, 2), 0.5, dtype=np.float32))
    with pytest.raises(ValueError, match="finite RGB"):
        process(np.full((3, 2, 2), 1.1, dtype=np.float32))


def test_hue_execute_and_declaration():
    pixels = np.array([[[1.0]], [[0.0]], [[0.0]]], dtype=np.float32)
    env = _Env(pixels)
    execute(_context(env, 120.0))

    np.testing.assert_allclose(env.saved[:, 0, 0], [0.0, 1.0, 0.0], atol=1e-6)
    with pytest.raises(ValueError, match="Debayer"):
        execute(_context(_Env(pixels, {"BAYERPAT": "RGGB"})))
    assert NODE.node_id == "AstroPhotoHue"
    assert (NODE.category.en, NODE.category.zh) == ("Color Adjustment", "调色")
    assert HUE.default == 0.0
    assert isinstance(NODE.components[0], Slider)
    assert NODE.execution.source is IMAGE


def test_hue_does_not_mix_rows_at_strip_boundary():
    pixels = np.zeros((3, 257, 2), dtype=np.float32)
    pixels[0, 255] = 1
    pixels[1, 256] = 1
    result = process(pixels, 120)
    np.testing.assert_allclose(result[:, 255:, :], np.roll(pixels[:, 255:, :], 1, axis=0), atol=1e-6)
