"""Check constant arithmetic, default multiplication by one, and execution."""

from pathlib import Path

import numpy as np
import pytest

from astrophoto.node_sdk import NodeContext, NumberField, Select
from astrophoto_software.basic_nodes.nodes.pixel_math.pixel_math import (
    CONSTANT,
    IMAGE,
    NODE,
    OPERATION,
    RESULT,
    execute,
    process,
)


class _Env:
    def __init__(self, pixels):
        self.pixels = pixels
        self.saved = None
        self.header = None

    def load(self, source):
        return self.pixels.copy(), {"EXPTIME": 30}

    def save(self, pixels, header, destination):
        self.saved = pixels
        self.header = header


@pytest.mark.parametrize(
    ("operation", "expected"),
    [
        ("add", [[0.0, 2.5], [5.0, np.nan]]),
        ("subtract", [[-4.0, -1.5], [1.0, np.nan]]),
        ("multiply", [[-4.0, 1.0], [6.0, np.nan]]),
        ("divide", [[-1.0, 0.25], [1.5, np.nan]]),
    ],
)
def test_pixel_math_four_constant_operations(operation, expected):
    pixels = np.array([[-2.0, 0.5], [3.0, np.nan]], dtype=np.float32)

    result = process(pixels, operation, 2.0)

    np.testing.assert_allclose(result, expected, equal_nan=True)
    assert result.dtype == np.float32


def test_pixel_math_defaults_to_multiply_one_and_zero_division_is_nan():
    pixels = np.array([-2.0, 0.0, 3.5, np.nan], dtype=np.float32)
    np.testing.assert_allclose(process(pixels), pixels, equal_nan=True)

    result = process(pixels, "divide", 0.0)
    assert np.isnan(result).all()
    assert result.dtype == np.float32


def test_pixel_math_execute_and_declaration():
    pixels = np.array([[-1.0, 0.5], [2.0, 4.0]], dtype=np.float32)
    env = _Env(pixels)
    ctx = NodeContext(
        values={IMAGE: Path("input.fits"), OPERATION: "subtract", CONSTANT: 0.5},
        paths={RESULT: (Path("result.fits"),)},
        env=env,
        compute_factor=1,
        checkpoint=lambda: None,
    )

    execute(ctx)

    np.testing.assert_allclose(env.saved, pixels - 0.5)
    assert env.header["EXPTIME"] == 30
    assert NODE.node_id == "AstroPhotoPixelMath"
    assert (NODE.category.en, NODE.category.zh) == ("Channels & Math", "通道与运算")
    assert OPERATION.default == "multiply"
    assert CONSTANT.default == 1.0
    assert [type(component) for component in NODE.components[:2]] == [Select, NumberField]
    assert NODE.execution.source is IMAGE
