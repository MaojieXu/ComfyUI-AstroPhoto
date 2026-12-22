"""Check four image operations, broadcasting, zero division, and execute wiring."""

from pathlib import Path

import numpy as np
import pytest

from astrophoto.node_sdk import NodeContext, Select
from astrophoto_software.basic_nodes.nodes.pixel_math.image_math import (
    LEFT,
    NODE,
    OPERATION,
    RESULT,
    RIGHT,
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


@pytest.mark.parametrize(
    ("operation", "expected"),
    [
        ("add", [[-1.5, -2.0], [3.0, np.nan]]),
        ("subtract", [[-2.5, 6.0], [3.0, np.nan]]),
        ("multiply", [[-1.0, -8.0], [0.0, np.nan]]),
        ("divide", [[-4.0, -0.5], [np.nan, np.nan]]),
    ],
)
def test_image_math_operations_and_zero_division(operation, expected):
    left = np.array([[-2.0, 2.0], [3.0, 0.0]], dtype=np.float32)
    right = np.array([[0.5, -4.0], [0.0, np.nan]], dtype=np.float32)

    result = process(left, right, operation)

    np.testing.assert_allclose(result, expected, equal_nan=True)
    assert result.dtype == np.float32


def test_image_math_broadcasts_rgb_and_same_size_monochrome():
    rgb = np.array(
        [
            [[1.0, 2.0], [3.0, 4.0]],
            [[10.0, 20.0], [30.0, 40.0]],
            [[100.0, 200.0], [300.0, 400.0]],
        ],
        dtype=np.float32,
    )
    mono = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32)

    added = process(rgb, mono, "add")
    subtracted = process(mono, rgb, "subtract")

    assert added.shape == subtracted.shape == (3, 2, 2)
    np.testing.assert_allclose(added, rgb + mono)
    np.testing.assert_allclose(subtracted, mono - rgb)


def test_image_math_rejects_incompatible_shapes_and_operations():
    for left, right in (
        (np.zeros((2, 2)), np.zeros((2, 3))),
        (np.zeros((3, 2, 3)), np.zeros((3, 2))),
        (np.zeros((1, 2, 2)), np.zeros((2, 2))),
    ):
        with pytest.raises(ValueError, match="matching shapes"):
            process(left.astype(np.float32), right.astype(np.float32), "add")
    with pytest.raises(ValueError, match="Unsupported"):
        process(np.ones((2, 2)), np.ones((2, 2)), "power")


def test_image_math_execute_and_declaration():
    left_path, right_path = Path("left.fits"), Path("right.fits")
    images = {
        left_path: np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32),
        right_path: np.array(
            [
                [[10.0, 20.0], [30.0, 40.0]],
                [[50.0, 60.0], [70.0, 80.0]],
                [[90.0, 100.0], [110.0, 120.0]],
            ],
            dtype=np.float32,
        ),
    }
    headers = {left_path: {"EXPTIME": 20}, right_path: {"EXPTIME": 30, "CTYPE3": "RGB"}}
    env = _Env(images, headers)
    ctx = NodeContext(
        values={LEFT: left_path, RIGHT: right_path, OPERATION: "add"},
        paths={RESULT: (Path("result.fits"),)},
        env=env,
        compute_factor=1,
        checkpoint=lambda: None,
    )

    execute(ctx)

    np.testing.assert_allclose(env.saved, images[right_path] + images[left_path])
    assert env.header["EXPTIME"] == 30
    assert env.header["CTYPE3"] == "RGB"
    assert NODE.node_id == "AstroPhotoImageMath"
    assert (NODE.category.en, NODE.category.zh) == ("Channels & Math", "通道与运算")
    assert OPERATION.default == "add"
    assert isinstance(NODE.components[0], Select)
    assert NODE.execution is None
