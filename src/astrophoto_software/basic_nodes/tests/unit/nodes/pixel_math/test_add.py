"""Check pixel-wise addition and original dimension validation inputs."""

from pathlib import Path

import numpy as np
import pytest
from astrophoto.node_sdk import Geometry, NodeContext

from astrophoto_software.basic_nodes.nodes.pixel_math import add
from astrophoto_software.basic_nodes.nodes.pixel_math.add import (
    LEFT,
    LEFT_WEIGHT,
    OFFSET,
    RESULT,
    RIGHT,
    RIGHT_WEIGHT,
    execute,
    process,
)


class _Env:
    def __init__(self, images):
        self.images = images
        self.saved = None

    def load(self, path):
        return self.images[path].copy(), {}

    def save(self, pixels, header, destination):
        self.saved = pixels


def test_add_sums_matching_images():
    left = np.arange(12, dtype=np.float32).reshape(3, 4)
    right = np.full((3, 4), 0.5, dtype=np.float32)
    np.testing.assert_array_equal(process(left, right), left + right)


def test_add_defaults_avoid_unneeded_weight_arrays(monkeypatch):
    left = np.arange(6, dtype=np.float32).reshape(2, 3)
    right = np.full((2, 3), 0.5, dtype=np.float32)

    def unexpected_multiply(*args, **kwargs):
        raise AssertionError("default Add should not multiply weighted terms")

    with monkeypatch.context() as patch:
        patch.setattr(add.np, "multiply", unexpected_multiply)
        result = process(left, right)
    np.testing.assert_array_equal(result, left + right)


def test_add_applies_weights_and_offset():
    left = np.arange(6, dtype=np.float32).reshape(2, 3)
    right = np.arange(6, dtype=np.float32).reshape(2, 3) * -0.5
    result = process(left, right, left_weight=0.25, right_weight=2.0, offset=-0.5)
    expected = left * 0.25 + right * 2.0 - 0.5
    np.testing.assert_allclose(result, expected)
    assert result.dtype == np.float32


def test_add_rejects_shape_mismatch():
    with pytest.raises(ValueError, match="matching"):
        process(np.zeros((2, 3), dtype=np.float32), np.zeros((3, 2), dtype=np.float32))


def test_execute_records_left_range_and_uses_parameters(monkeypatch):
    left = np.arange(6, dtype=np.float32).reshape(2, 3)
    right = np.full((2, 3), 0.5, dtype=np.float32)
    left_path, right_path, result_path = Path("left.fits"), Path("right.fits"), Path("result.fits")
    env = _Env({left_path: left, right_path: right})
    ctx = NodeContext(
        values={
            LEFT: left_path,
            RIGHT: right_path,
            LEFT_WEIGHT: 0.5,
            RIGHT_WEIGHT: 2.0,
            OFFSET: 1.0,
        },
        paths={RESULT: (result_path,)},
        env=env,
        compute_factor=1,
        checkpoint=lambda: None,
        geometry={LEFT: Geometry((2, 3), (2, 3)), RIGHT: Geometry((2, 3), (2, 3))},
    )
    calls = []

    def image_range(node_ctx, field, pixels):
        calls.append((field, pixels))
        node_ctx.input_ranges[field] = (float(pixels.min()), float(pixels.max()))
        return node_ctx.input_ranges[field]

    monkeypatch.setattr(add.normalization, "image_range", image_range)
    execute(ctx)
    assert [field for field, _ in calls] == [LEFT]
    np.testing.assert_array_equal(calls[0][1], left)
    np.testing.assert_array_equal(env.saved, left * 0.5 + right * 2.0 + 1.0)
