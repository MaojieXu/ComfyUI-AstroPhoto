"""Check HSV saturation, NaN preservation, and finite color validation."""

from pathlib import Path

import numpy as np
import pytest

from astrophoto.node_sdk import NodeContext, Slider
from astrophoto_software.basic_nodes.nodes.color.saturation import (
    IMAGE,
    NODE,
    RESULT,
    SATURATION,
    execute,
    process,
)


class _Env:
    def __init__(self, pixels, header=None):
        self.pixels = pixels
        self.source_header = {} if header is None else header
        self.saved = None
        self.header = None

    def load(self, source):
        return self.pixels.copy(), dict(self.source_header)

    def save(self, pixels, header, destination):
        self.saved = pixels
        self.header = header


def _context(env, saturation=1.0):
    return NodeContext(
        values={IMAGE: Path("input.fits"), SATURATION: saturation},
        paths={RESULT: (Path("result.fits"),)},
        env=env,
        compute_factor=1,
        checkpoint=lambda: None,
    )


def test_saturation_uses_hsv_and_default_preserves_rgb():
    pixels = np.array([[[1.0, 0.2]], [[0.0, 0.2]], [[0.0, 0.2]]], dtype=np.float32)

    grayscale = process(pixels, 0.0)

    np.testing.assert_allclose(grayscale[:, 0, 0], [1.0, 1.0, 1.0], atol=1e-6)
    np.testing.assert_allclose(grayscale[:, 0, 1], [0.2, 0.2, 0.2], atol=1e-6)
    np.testing.assert_allclose(process(pixels), pixels, atol=1e-6)


def test_saturation_preserves_nan_pixels():
    pixels = np.full((3, 1, 2), 0.25, dtype=np.float32)
    pixels[:, 0, 0] = [0.4, np.nan, 0.2]

    result = process(pixels, 0.0)

    assert np.isnan(result[:, 0, 0]).all()
    np.testing.assert_allclose(result[:, 0, 1], [0.25, 0.25, 0.25], atol=1e-6)


@pytest.mark.parametrize("value", [-0.01, 1.01, np.inf])
def test_saturation_rejects_non_unit_finite_colors(value):
    pixels = np.full((3, 2, 2), value, dtype=np.float32)
    with pytest.raises(ValueError, match="finite RGB"):
        process(pixels)


def test_saturation_rejects_monochrome_and_bayer_inputs():
    with pytest.raises(ValueError, match="RGB"):
        process(np.full((2, 2), 0.5, dtype=np.float32))

    pixels = np.full((3, 2, 2), 0.5, dtype=np.float32)
    with pytest.raises(ValueError, match="Debayer"):
        execute(_context(_Env(pixels, {"BAYERPAT": "RGGB"})))


def test_saturation_execute_wires_parameter_and_saves_header():
    pixels = np.array([[[1.0]], [[0.0]], [[0.0]]], dtype=np.float32)
    env = _Env(pixels, {"EXPTIME": 30})
    execute(_context(env, 0.0))

    np.testing.assert_allclose(env.saved, process(pixels, 0.0), atol=1e-6)
    assert env.header["EXPTIME"] == 30
    assert NODE.node_id == "AstroPhotoSaturationV2"
    assert (NODE.category.en, NODE.category.zh) == ("Color Adjustment", "调色")
    assert SATURATION.default == 1.0
    assert NODE.execution.source is IMAGE
    assert isinstance(NODE.components[0], Slider)
