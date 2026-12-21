"""Validate RGB matrix order, channel weights, and optional channel matching."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from astrophoto.node_sdk import NodeContext, Slider, Toggle
from astrophoto_software.basic_nodes import normalization
from astrophoto_software.basic_nodes.nodes.color.merge_rgb import (
    BLUE,
    BLUE_WEIGHT,
    GREEN,
    GREEN_WEIGHT,
    MATCH_CHANNELS,
    NODE,
    RED,
    RED_WEIGHT,
    RESULT,
    execute,
    process,
)


def test_merge_preserves_channel_rows():
    red = np.array([[1, 2], [3, 4]], dtype=np.float32)
    green = red + 10
    blue = red + 20
    result = process(red, green[::-1], blue)
    np.testing.assert_array_equal(result[0], red)
    np.testing.assert_array_equal(result[1], green[::-1])
    np.testing.assert_array_equal(result[2], blue)


def test_merge_rejects_non_monochrome_and_shape_mismatch():
    image = np.zeros((2, 3), dtype=np.float32)
    with pytest.raises(ValueError, match="monochrome"):
        process(image, np.zeros((3, 2, 3), dtype=np.float32), image)
    with pytest.raises(ValueError, match="differs"):
        process(image, np.zeros((3, 2), dtype=np.float32), image)


def test_weights_scale_each_channel_after_merging():
    red = np.array([[1, 2]], dtype=np.float32)
    green = np.array([[3, 4]], dtype=np.float32)
    blue = np.array([[5, 6]], dtype=np.float32)
    result = process(red, green, blue, 2.0, 0.5, 1.5)
    np.testing.assert_allclose(result[0], [[2, 4]])
    np.testing.assert_allclose(result[1], [[1.5, 2]])
    np.testing.assert_allclose(result[2], [[7.5, 9]])


def test_channel_matching_maps_each_channel_to_the_shared_range():
    red = np.array([[100, 200]], dtype=np.float32)
    green = np.array([[1000, 3000]], dtype=np.float32)
    blue = np.array([[-500, 500]], dtype=np.float32)
    ranges = ((100.0, 200.0), (1000.0, 3000.0), (-500.0, 500.0))

    matched = process(red, green, blue, match_channels=True, channel_ranges=ranges)
    for channel in matched:
        np.testing.assert_allclose(channel, [[100, 200]])

    weighted = process(red, green, blue, 2.0, 0.5, 1.0, match_channels=True, channel_ranges=ranges)
    np.testing.assert_allclose(weighted[0], [[200, 400]])
    np.testing.assert_allclose(weighted[1], [[50, 100]])
    np.testing.assert_allclose(weighted[2], [[100, 200]])

    inferred = process(red, green, blue, match_channels=True)
    np.testing.assert_allclose(inferred, matched)


def test_matching_uses_minmax_ranges_and_updates_the_display_range(monkeypatch):
    sources = {
        RED: Path("red.fits"),
        GREEN: Path("green.fits"),
        BLUE: Path("blue.fits"),
    }
    images = {
        sources[RED]: np.array([[100, 200]], dtype=np.float32),
        sources[GREEN]: np.array([[1000, 3000]], dtype=np.float32),
        sources[BLUE]: np.array([[-500, 500]], dtype=np.float32),
    }
    calls = []

    def fake_image_range(ctx, field, pixels, mode="input", **kwargs):
        calls.append((field, mode))
        return {
            RED: (100.0, 200.0),
            GREEN: (1000.0, 3000.0),
            BLUE: (-500.0, 500.0),
        }[field]

    saved = {}

    class Env:
        def load(self, source):
            return images[source], {}

        def save(self, pixels, header, destination):
            saved["pixels"] = pixels
            saved["header"] = header
            saved["destination"] = destination

    monkeypatch.setattr(normalization, "image_range", fake_image_range)
    values = {
        RED: sources[RED],
        GREEN: sources[GREEN],
        BLUE: sources[BLUE],
        RED_WEIGHT: 2.0,
        GREEN_WEIGHT: 0.5,
        BLUE_WEIGHT: 1.0,
        MATCH_CHANNELS: True,
    }
    geometry = {field: SimpleNamespace(original_size=(2, 1)) for field in (RED, GREEN, BLUE)}
    ctx = NodeContext(
        values=values,
        paths={RESULT: (Path("result.fits"),)},
        env=Env(),
        compute_factor=1,
        checkpoint=lambda: None,
        geometry=geometry,
    )

    execute(ctx)

    assert calls == [(RED, "minmax"), (GREEN, "minmax"), (BLUE, "minmax")]
    np.testing.assert_allclose(saved["pixels"][0], [[200, 400]])
    np.testing.assert_allclose(saved["pixels"][1], [[50, 100]])
    np.testing.assert_allclose(saved["pixels"][2], [[100, 200]])
    assert saved["header"]["CTYPE3"] == "RGB"
    assert ctx.input_ranges[RED] == (100.0, 200.0)
    display_range = RESULT.display_range
    assert callable(display_range)
    assert display_range(ctx) == (50.0, 400.0)

    values[MATCH_CHANNELS] = False
    assert display_range(ctx) is None


def test_declaration_appends_weights_and_advanced_channel_matching():
    assert tuple(parameter.id for parameter in NODE.parameters) == (
        "red_weight",
        "green_weight",
        "blue_weight",
        "match_channels",
    )
    components = NODE.components
    assert [component.bind for component in components[:4]] == [
        RED_WEIGHT,
        GREEN_WEIGHT,
        BLUE_WEIGHT,
        MATCH_CHANNELS,
    ]
    assert all(isinstance(component, Slider) for component in components[:3])
    assert isinstance(components[3], Toggle) and components[3].advanced
