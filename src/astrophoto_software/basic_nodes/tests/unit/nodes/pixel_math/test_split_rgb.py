"""Check RGB channel separation, output ports, and headers."""

from pathlib import Path

import numpy as np
import pytest

from astrophoto.node_sdk import NodeContext
from astrophoto_software.basic_nodes.nodes.pixel_math.split_rgb import (
    BLUE,
    GREEN,
    IMAGE,
    NODE,
    RED,
    execute,
    process,
)


class _Env:
    def __init__(self, pixels, header=None):
        self.pixels = pixels
        self.source_header = {} if header is None else header
        self.saved = {}

    def load(self, source):
        return self.pixels.copy(), dict(self.source_header)

    def save(self, pixels, header, destination):
        self.saved[destination.name] = (pixels.copy(), header)


def _context(env):
    return NodeContext(
        values={IMAGE: Path("rgb.fits")},
        paths={
            RED: (Path("red.fits"),),
            GREEN: (Path("green.fits"),),
            BLUE: (Path("blue.fits"),),
        },
        env=env,
        compute_factor=1,
        checkpoint=lambda: None,
    )


def test_split_rgb_preserves_channels_nan_and_unclipped_values():
    pixels = np.array(
        [
            [[-1.0, 2.0], [3.0, 4.0]],
            [[0.5, np.nan], [8.0, 16.0]],
            [[10.0, 20.0], [30.0, 40.0]],
        ],
        dtype=np.float32,
    )

    red, green, blue = process(pixels)

    np.testing.assert_array_equal(red, pixels[0])
    np.testing.assert_allclose(green, pixels[1], equal_nan=True)
    np.testing.assert_array_equal(blue, pixels[2])
    assert red.dtype == green.dtype == blue.dtype == np.float32
    with pytest.raises(ValueError, match="RGB"):
        process(np.zeros((2, 2), dtype=np.float32))


def test_split_rgb_execute_writes_three_outputs_and_rejects_bayer():
    pixels = np.arange(12, dtype=np.float32).reshape(3, 2, 2)
    env = _Env(pixels, {"EXPTIME": 30, "CTYPE3": "RGB", "CRPIX1": 1.5})
    execute(_context(env))

    assert list(env.saved) == ["red.fits", "green.fits", "blue.fits"]
    for output, expected in zip(env.saved.values(), pixels, strict=True):
        np.testing.assert_array_equal(output[0], expected)
        assert output[1] == {"EXPTIME": 30, "CRPIX1": 1.5}

    with pytest.raises(ValueError, match="Debayer"):
        execute(_context(_Env(pixels, {"BAYERPAT": "RGGB"})))


def test_split_rgb_declaration():
    assert NODE.node_id == "AstroPhotoSplitRGB"
    assert (NODE.category.en, NODE.category.zh) == ("Channels & Math", "通道与运算")
    assert tuple(port.id for port in NODE.outputs) == ("red", "green", "blue")
    assert NODE.execution.source is IMAGE
