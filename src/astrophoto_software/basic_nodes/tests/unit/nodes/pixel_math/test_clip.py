"""Check clipping bounds, NaN handling, and execution."""

from pathlib import Path

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from astrophoto.nodes import NodeContext, NumberField
from astrophoto_software.basic_nodes.nodes.pixel_math.clip import (
    IMAGE,
    MAXIMUM,
    MINIMUM,
    NODE,
    RESULT,
    execute,
    process,
)


class _Env:
    def __init__(self, pixels):
        self.pixels = pixels
        self.saved = None

    def load(self, source):
        return self.pixels.copy(), {"EXPTIME": 15}

    def save(self, pixels, header, destination):
        self.saved = pixels


@settings(derandomize=True, max_examples=48)
@given(st.lists(st.floats(-100, 100, width=32), min_size=1, max_size=40), st.integers(-10, 10), st.integers(-10, 10))
def test_clip_obeys_both_bounds_and_preserves_the_source(values, a, b):
    lower, upper = sorted((a, b))
    original = np.array(values, dtype=np.float32)
    expected = [max(lower, min(upper, value)) for value in values]

    actual = process(original, lower, upper)

    assert actual.dtype == np.float32
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(original, values)


def test_clip_defaults_and_custom_bounds_preserve_nan():
    pixels = np.array([-2.0, -0.1, 0.0, 0.25, 1.0, 1.5, np.nan], dtype=np.float32)

    clipped = process(pixels)
    custom = process(pixels, -1.0, 2.0)

    np.testing.assert_allclose(clipped, [0.0, 0.0, 0.0, 0.25, 1.0, 1.0, np.nan], equal_nan=True)
    np.testing.assert_allclose(custom, [-1.0, -0.1, 0.0, 0.25, 1.0, 1.5, np.nan], equal_nan=True)
    assert clipped.dtype == custom.dtype == np.float32
    with pytest.raises(ValueError, match="must not exceed"):
        process(pixels, 2.0, 1.0)


def test_clip_execute_and_declaration():
    pixels = np.array([[-3.0, 0.5], [4.0, np.nan]], dtype=np.float32)
    env = _Env(pixels)
    ctx = NodeContext(
        values={IMAGE: Path("input.fits"), MINIMUM: -1.0, MAXIMUM: 2.0},
        paths={RESULT: (Path("result.fits"),)},
        env=env,
        checkpoint=lambda: None,
    )

    execute(ctx)

    np.testing.assert_allclose(env.saved, [[-1.0, 0.5], [2.0, np.nan]], equal_nan=True)
    assert NODE.node_id == "AstroPhotoClip"
    assert (NODE.category.en, NODE.category.zh) == ("Channels & Math", "通道与运算")
    assert MINIMUM.default == 0.0
    assert MAXIMUM.default == 1.0
    assert [type(component) for component in NODE.components[:2]] == [NumberField, NumberField]
    assert NODE.execution.source is IMAGE
