"""Check three-channel merge order, shape validation, and header output."""

from pathlib import Path

import numpy as np
import pytest

from astrophoto.node_sdk import NodeContext
from astrophoto_software.basic_nodes.nodes.pixel_math.merge_rgb import (
    BLUE,
    GREEN,
    NODE,
    RED,
    RESULT,
    execute,
    process,
)


class _Env:
    def __init__(self, images, headers):
        self.images = images
        self.headers = headers
        self.saved = None
        self.header = None

    def load(self, source):
        return self.images[source].copy(), dict(self.headers[source])

    def save(self, pixels, header, destination):
        self.saved = pixels
        self.header = header


def _context(env):
    return NodeContext(
        values={RED: Path("red.fits"), GREEN: Path("green.fits"), BLUE: Path("blue.fits")},
        paths={RESULT: (Path("result.fits"),)},
        env=env,
        compute_factor=1,
        checkpoint=lambda: None,
    )


def test_merge_rgb_stacks_channels_in_order_and_preserves_values():
    red = np.array([[-1.0, 2.0]], dtype=np.float32)
    green = np.array([[0.5, np.nan]], dtype=np.float32)
    blue = np.array([[3.0, 4.0]], dtype=np.float32)

    result = process(red, green, blue)

    np.testing.assert_array_equal(result[0], red)
    np.testing.assert_allclose(result[1], green, equal_nan=True)
    np.testing.assert_array_equal(result[2], blue)
    assert result.dtype == np.float32
    with pytest.raises(ValueError, match="monochrome"):
        process(red, np.zeros((1, 1, 2), dtype=np.float32), blue)
    with pytest.raises(ValueError, match="differs"):
        process(red, np.zeros((2, 1), dtype=np.float32), blue)


def test_merge_rgb_execute_sets_rgb_header_and_rejects_bayer():
    red_path, green_path, blue_path = Path("red.fits"), Path("green.fits"), Path("blue.fits")
    images = {
        red_path: np.array([[1.0, 2.0]], dtype=np.float32),
        green_path: np.array([[3.0, 4.0]], dtype=np.float32),
        blue_path: np.array([[5.0, 6.0]], dtype=np.float32),
    }
    headers = {red_path: {"FILTER": "R", "EXPTIME": 30}, green_path: {}, blue_path: {}}
    env = _Env(images, headers)
    execute(_context(env))

    np.testing.assert_array_equal(env.saved, np.stack(list(images.values())))
    assert env.header["CTYPE3"] == "RGB"
    assert "FILTER" not in env.header
    assert env.header["EXPTIME"] == 30

    headers[blue_path] = {"BAYERPAT": "RGGB"}
    with pytest.raises(ValueError, match="Debayer"):
        execute(_context(_Env(images, headers)))


def test_merge_rgb_declaration_has_no_parameters():
    assert NODE.node_id == "AstroPhotoMergeRGBV2"
    assert (NODE.category.en, NODE.category.zh) == ("Channels & Math", "通道与运算")
    assert tuple(field.id for field in NODE.inputs) == ("red", "green", "blue")
    assert tuple(parameter.id for parameter in NODE.parameters) == ()
    assert NODE.execution is None
