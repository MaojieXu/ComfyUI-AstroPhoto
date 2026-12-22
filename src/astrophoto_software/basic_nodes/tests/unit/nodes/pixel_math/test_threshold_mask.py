"""Check strict thresholding, inversion, permanent NaN retention, and execution."""

from pathlib import Path

import numpy as np
import pytest

from astrophoto.node_sdk import NodeContext, NumberField, Toggle
from astrophoto_software.basic_nodes.nodes.pixel_math.threshold_mask import (
    IMAGE,
    INVERT,
    NODE,
    RESULT,
    THRESHOLD,
    execute,
    process,
)


class _Env:
    def __init__(self, pixels):
        self.pixels = pixels
        self.saved = None

    def load(self, source):
        return self.pixels.copy(), {"EXPTIME": 20}

    def save(self, pixels, header, destination):
        self.saved = pixels


def test_threshold_mask_threshold_invert_and_nan_retention():
    pixels = np.array(
        [[-1.0, 0.5, 0.5001, 1.2], [np.nan, 2.0, 0.49, 1.0]],
        dtype=np.float32,
    )

    normal = process(pixels)
    inverted = process(pixels, 0.5, True)
    custom = process(pixels, 1.5, False)

    np.testing.assert_allclose(normal, [[0.0, 0.0, 1.0, 1.0], [np.nan, 1.0, 0.0, 1.0]], equal_nan=True)
    np.testing.assert_allclose(inverted, [[1.0, 1.0, 0.0, 0.0], [np.nan, 0.0, 1.0, 0.0]], equal_nan=True)
    np.testing.assert_allclose(custom, [[0.0, 0.0, 0.0, 0.0], [np.nan, 1.0, 0.0, 0.0]], equal_nan=True)
    assert normal.dtype == np.float32
    with pytest.raises(ValueError, match="monochrome"):
        process(np.zeros((3, 2, 2), dtype=np.float32))


def test_threshold_mask_execute_and_declaration():
    pixels = np.array([[np.nan, 1.0, 2.0], [0.5, 1.5, 0.2]], dtype=np.float32)
    env = _Env(pixels)
    ctx = NodeContext(
        values={IMAGE: Path("input.fits"), THRESHOLD: 1.5, INVERT: True},
        paths={RESULT: (Path("result.fits"),)},
        env=env,
        compute_factor=1,
        checkpoint=lambda: None,
    )

    execute(ctx)

    np.testing.assert_allclose(
        env.saved,
        [[np.nan, 1.0, 0.0], [1.0, 1.0, 1.0]],
        equal_nan=True,
    )
    assert NODE.node_id == "AstroPhotoThresholdMask"
    assert (NODE.category.en, NODE.category.zh) == ("Channels & Math", "通道与运算")
    assert tuple(parameter.id for parameter in NODE.parameters) == ("threshold", "invert")
    assert THRESHOLD.default == 0.5
    assert INVERT.default is False
    assert RESULT.display_range == (0.0, 1.0)
    assert [type(component) for component in NODE.components[:2]] == [NumberField, Toggle]
    assert NODE.execution.source is IMAGE
