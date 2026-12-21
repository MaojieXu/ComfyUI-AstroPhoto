"""Check the log stretch transfer function and clipping."""

import numpy as np
import pytest

from astrophoto.node_sdk import NumberField, Preview, Select, Slider
from astrophoto_software.basic_nodes.nodes.stretch.log_stretch import (
    BLACK_POINT,
    HIGHLIGHT_PROTECTION,
    MANUAL_HIGH,
    MANUAL_LOW,
    MIDTONE,
    NODE,
    PERCENTILE_HIGH,
    PERCENTILE_LOW,
    RANGE_MODE,
    STRENGTH,
    WHITE_POINT,
    process,
)


@pytest.mark.parametrize("strength", [1.0, 2.2])
def test_transfer_curve(curve, strength):
    data = curve.clip(0, 1)
    actual = process(curve.copy(), strength=strength)
    expected = np.log1p(strength * data) / np.float32(np.log1p(strength))
    np.testing.assert_allclose(actual, expected, atol=1e-6)
    assert (np.diff(actual) >= 0).all()


def test_normalized_black_white_and_midtone_control_the_curve():
    normalized = np.array([0.0, 0.1, 0.5, 0.9, 1.0], dtype=np.float32)
    samples = normalized * 65535.0
    mapped = (normalized - 0.1) / 0.8
    stretched = np.clip(np.log1p(2.0 * np.maximum(mapped, 0.0)) / np.float32(np.log1p(2.0)), 0.0, 1.0)
    expected = 0.75 * stretched / (0.25 + 0.5 * stretched)
    actual = process(
        samples,
        strength=2.0,
        black_point=0.1,
        white_point=0.9,
        midtone=0.25,
        input_range=(0.0, 65535.0),
    )
    np.testing.assert_allclose(actual, expected, atol=1e-6)


def test_highlight_protection_compresses_bright_values_before_clipping():
    pixels = np.array([0.5, 1.0, 2.0, 10.0], dtype=np.float32)
    raw = np.log1p(10.0 * pixels) / np.float32(np.log1p(10.0))
    knee = 0.8
    scaled = (raw[raw > knee] - knee) / 0.2
    expected = raw.copy()
    expected[expected > knee] = knee + 0.2 * (1.0 - 1.0 / (1.0 + scaled))
    actual = process(pixels, strength=10.0, highlight_protection=0.2, input_range=(0.0, 1.0))
    np.testing.assert_allclose(actual, expected, atol=1e-6)
    assert actual[0] == pytest.approx(raw[0])
    assert np.all((actual >= 0.0) & (actual < 1.0))
    assert (np.diff(actual) > 0.0).all()


def test_declaration_appends_curve_and_range_controls():
    assert tuple(parameter.id for parameter in NODE.parameters) == (
        "strength",
        "black_point",
        "white_point",
        "midtone",
        "highlight_protection",
        "range_mode",
        "percentile_low",
        "percentile_high",
        "manual_low",
        "manual_high",
    )
    components = NODE.components
    assert [component.bind for component in components[:10]] == [
        STRENGTH,
        BLACK_POINT,
        WHITE_POINT,
        MIDTONE,
        HIGHLIGHT_PROTECTION,
        RANGE_MODE,
        PERCENTILE_LOW,
        PERCENTILE_HIGH,
        MANUAL_LOW,
        MANUAL_HIGH,
    ]
    assert all(isinstance(component, Slider) and not component.advanced for component in components[:4])
    assert isinstance(components[4], Slider) and components[4].advanced
    assert isinstance(components[5], Select) and components[5].advanced
    assert all(isinstance(component, NumberField) and component.advanced for component in components[6:10])
    assert components[6].visible_when == (RANGE_MODE, ("percentile",))
    assert components[7].visible_when == (RANGE_MODE, ("percentile",))
    assert components[8].visible_when == (RANGE_MODE, ("manual",))
    assert components[9].visible_when == (RANGE_MODE, ("manual",))
    assert isinstance(components[10], Preview)
