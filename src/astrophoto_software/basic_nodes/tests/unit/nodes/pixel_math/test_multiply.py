"""Check scaling in the input's physical range."""

from pathlib import Path

import numpy as np
import pytest
from astrophoto.node_sdk import NodeContext

from astrophoto_software.basic_nodes.nodes.pixel_math import multiply
from astrophoto_software.basic_nodes.nodes.pixel_math.multiply import FACTOR, IMAGE, OFFSET, RESULT, execute, process


class _Env:
    def __init__(self, pixels):
        self.pixels = pixels
        self.saved = None

    def load(self, path):
        return self.pixels.copy(), {}

    def save(self, pixels, header, destination):
        self.saved = pixels


@pytest.mark.parametrize("factor", [0.0, 0.5, 2.0])
def test_unclipped_scaling(factor):
    pixels = np.array([[-3, 0, 0.5], [1, 2, 65535]], dtype=np.float32)
    original = pixels.copy()
    result = process(pixels, factor)
    np.testing.assert_array_equal(result, original * factor)
    np.testing.assert_array_equal(pixels, original)


def test_default_offset_avoids_extra_addition(monkeypatch):
    pixels = np.array([-3, 0, 0.5, 2], dtype=np.float32)

    def unexpected_add(*args, **kwargs):
        raise AssertionError("zero offset should not add another full image")

    with monkeypatch.context() as patch:
        patch.setattr(multiply.np, "add", unexpected_add)
        result = process(pixels, 1.5)
    np.testing.assert_array_equal(result, pixels * 1.5)


def test_offset_is_applied_after_scaling():
    pixels = np.array([[-3, 0, 0.5], [1, 2, 65535]], dtype=np.float32)
    original = pixels.copy()
    result = process(pixels, 1.5, offset=-2.25)
    np.testing.assert_array_equal(result, original * 1.5 - 2.25)
    assert result.dtype == np.float32
    np.testing.assert_array_equal(pixels, original)


def test_execute_records_input_range_and_applies_offset(monkeypatch):
    pixels = np.array([[-3, 0, 0.5], [1, 2, 5]], dtype=np.float32)
    input_path, result_path = Path("input.fits"), Path("result.fits")
    env = _Env(pixels)
    ctx = NodeContext(
        values={IMAGE: input_path, FACTOR: 2.0, OFFSET: -1.5},
        paths={RESULT: (result_path,)},
        env=env,
        compute_factor=1,
        checkpoint=lambda: None,
    )
    calls = []

    def image_range(node_ctx, field, loaded):
        calls.append((field, loaded))
        node_ctx.input_ranges[field] = (float(loaded.min()), float(loaded.max()))
        return node_ctx.input_ranges[field]

    monkeypatch.setattr(multiply.normalization, "image_range", image_range)
    execute(ctx)
    assert [field for field, _ in calls] == [IMAGE]
    np.testing.assert_array_equal(calls[0][1], pixels)
    np.testing.assert_array_equal(env.saved, pixels * 2.0 - 1.5)
