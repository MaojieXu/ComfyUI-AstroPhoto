"""Check threshold inclusion, binary masks and retained values."""

from pathlib import Path

import numpy as np
import pytest
from astrophoto.node_sdk import NodeContext

from astrophoto_software.basic_nodes.nodes.pixel_math import threshold
from astrophoto_software.basic_nodes.nodes.pixel_math.threshold import (
    IMAGE,
    INCLUSIVE,
    INVERT,
    LEVEL,
    MODE,
    PHYSICAL_LEVEL,
    RESULT,
    UNITS,
    UPPER,
    USE_UPPER,
    execute,
    process,
    resolve_levels,
)


class _Env:
    def __init__(self, pixels):
        self.pixels = pixels
        self.saved = None

    def load(self, path):
        return self.pixels.copy(), {}

    def save(self, pixels, header, destination):
        self.saved = pixels


def _context(env, units="relative"):
    values = {
        IMAGE: Path("input.fits"),
        LEVEL: 0.5,
        MODE: "binary",
        INCLUSIVE: True,
        UNITS: units,
        PHYSICAL_LEVEL: 5.0,
        USE_UPPER: False,
        UPPER: 1.0,
        INVERT: False,
    }
    return NodeContext(
        values=values,
        paths={RESULT: (Path("result.fits"),)},
        env=env,
        compute_factor=1,
        checkpoint=lambda: None,
    )


def test_binary_and_keep_modes():
    pixels = np.array([-1.0, 0.0, 0.5, 1.0], dtype=np.float32)
    np.testing.assert_array_equal(process(pixels, 0.5, "binary", True), [0, 0, 1, 1])
    np.testing.assert_array_equal(process(pixels, 0.5, "binary", False), [0, 0, 0, 1])
    np.testing.assert_array_equal(process(pixels, 0.5, "keep", True), [0, 0, 0.5, 1])
    assert process(pixels, 0.5, "keep", False).dtype == np.float32


def test_optional_upper_bound_respects_inclusivity():
    pixels = np.array([-2.0, -1.0, 0.0, 1.0, 2.0, 3.0, 4.0, 6.0], dtype=np.float32)
    np.testing.assert_array_equal(
        process(pixels, 0.0, "binary", True, upper=4.0),
        [0, 0, 1, 1, 1, 1, 1, 0],
    )
    np.testing.assert_array_equal(
        process(pixels, 0.0, "binary", False, upper=4.0),
        [0, 0, 0, 1, 1, 1, 0, 0],
    )


def test_upper_bound_rejects_inverted_limits():
    pixels = np.array([0.0, 1.0], dtype=np.float32)
    with pytest.raises(ValueError, match="upper"):
        process(pixels, 2.0, "binary", True, upper=1.0)


def test_invert_applies_to_binary_and_keep_modes():
    pixels = np.array([-1.0, 0.0, 2.0, 5.0], dtype=np.float32)
    np.testing.assert_array_equal(
        process(pixels, 0.0, "binary", True, upper=2.0, invert=True),
        [1, 0, 0, 1],
    )
    np.testing.assert_array_equal(
        process(pixels, 0.0, "keep", True, upper=2.0, invert=True),
        [-1, 0, 0, 5],
    )


def test_invert_keeps_invalid_pixels_out_of_binary_mask():
    pixels = np.array([np.nan, -1.0, 0.0, 2.0, np.inf], dtype=np.float32)
    np.testing.assert_array_equal(
        process(pixels, 0.0, "binary", True, upper=2.0, invert=True),
        [0, 1, 0, 0, 0],
    )
    np.testing.assert_array_equal(process(pixels, 0.0, "binary", True), [0, 0, 1, 1, 0])
    np.testing.assert_array_equal(process(pixels, 0.0, "keep", True), [np.nan, 0, 0, 2, np.inf])


def test_resolve_levels_uses_relative_bounds_or_physical_values():
    pixels = np.arange(8, dtype=np.float32).reshape(2, 4)
    level, upper = resolve_levels(
        pixels,
        level=0.25,
        units="relative",
        physical_level=0.0,
        use_upper=True,
        upper=0.75,
        input_range=(10.0, 30.0),
    )
    assert level == 15.0
    assert upper == 25.0

    level, upper = resolve_levels(
        pixels,
        level=0.25,
        units="physical",
        physical_level=12.0,
        use_upper=True,
        upper=42.0,
        input_range=(10.0, 30.0),
    )
    assert level == 12.0
    assert upper == 42.0


@pytest.mark.parametrize("upper", [-0.1, 1.1])
def test_relative_upper_bound_is_limited_to_unit_interval(upper):
    pixels = np.arange(8, dtype=np.float32).reshape(2, 4)
    with pytest.raises(ValueError, match="between 0 and 1"):
        resolve_levels(
            pixels,
            level=0.5,
            units="relative",
            physical_level=0.0,
            use_upper=True,
            upper=upper,
            input_range=(10.0, 30.0),
        )


def test_execute_scans_image_range_in_relative_mode(monkeypatch):
    pixels = np.array([-2.0, 0.0, 5.0, 10.0, 12.0], dtype=np.float32)
    env = _Env(pixels)
    ctx = _context(env)
    calls = []

    def image_range(node_ctx, field, loaded):
        calls.append((field, loaded))
        node_ctx.input_ranges[field] = (0.0, 10.0)
        return node_ctx.input_ranges[field]

    monkeypatch.setattr(threshold.normalization, "image_range", image_range)
    execute(ctx)
    assert [field for field, _ in calls] == [IMAGE]
    np.testing.assert_array_equal(calls[0][1], pixels)
    np.testing.assert_array_equal(env.saved, [0, 0, 1, 1, 1])


def test_execute_skips_range_scan_in_physical_mode(monkeypatch):
    pixels = np.array([-2.0, 0.0, 5.0, 10.0, 12.0], dtype=np.float32)
    env = _Env(pixels)
    ctx = _context(env, units="physical")

    def image_range(*args, **kwargs):
        raise AssertionError("physical thresholds should not scan the image range")

    monkeypatch.setattr(threshold.normalization, "image_range", image_range)
    execute(ctx)
    np.testing.assert_array_equal(env.saved, [0, 0, 1, 1, 1])
