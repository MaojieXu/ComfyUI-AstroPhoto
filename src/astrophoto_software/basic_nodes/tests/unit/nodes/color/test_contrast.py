"""Check contrast pivots, range handling, and highlight/shadow protection."""

import numpy as np
import pytest

from astrophoto.node_sdk import NumberField, Select, Slider
from astrophoto_software.basic_nodes.nodes.color.contrast import (
    CONTRAST,
    HIGHLIGHT_PROTECTION,
    NODE,
    PHYSICAL_PIVOT,
    PIVOT,
    PIVOT_MODE,
    SHADOW_PROTECTION,
    process,
)


@pytest.mark.parametrize("amount", [0.0, 1.0, 2.0])
def test_channel_contrast(rgb, amount):
    expected = rgb * amount + 0.25 * (1 - amount)
    np.testing.assert_allclose(process(rgb, amount, pivot=0.25, input_range=(0.0, 1.0)), expected, atol=1e-6)


def test_relative_pivot_uses_physical_input_bounds():
    pixels = np.array([100.0, 125.0, 150.0], dtype=np.float32)
    result = process(pixels, 2.0, pivot=0.25, input_range=(100.0, 200.0))
    np.testing.assert_allclose(result, [75.0, 125.0, 175.0])


def test_physical_pivot_keeps_the_legacy_formula(rgb):
    expected = (rgb - 0.25) * 2.0 + 0.25
    result = process(
        rgb,
        2.0,
        pivot=0.9,
        pivot_mode="physical",
        physical_pivot=0.25,
        input_range=(-10.0, 15.0),
    )
    np.testing.assert_allclose(result, expected, atol=1e-6)


def test_protection_preserves_extremes_and_reduces_near_edge_changes():
    pixels = np.array([0.0, 0.25, 0.5, 0.75, 1.0], dtype=np.float32)
    raw = process(pixels, 3.0, pivot=0.5, input_range=(0.0, 1.0))

    shadow = process(pixels, 3.0, pivot=0.5, shadow_protection=1.0, input_range=(0.0, 1.0))
    assert shadow[0] == 0.0
    np.testing.assert_allclose(shadow[-1], raw[-1])
    assert abs(shadow[1] - pixels[1]) < abs(raw[1] - pixels[1])

    highlight = process(pixels, 3.0, pivot=0.5, highlight_protection=1.0, input_range=(0.0, 1.0))
    assert highlight[-1] == 1.0
    np.testing.assert_allclose(highlight[0], raw[0])
    assert abs(highlight[-2] - pixels[-2]) < abs(raw[-2] - pixels[-2])

    protected = process(
        pixels,
        3.0,
        pivot=0.5,
        shadow_protection=1.0,
        highlight_protection=1.0,
        input_range=(0.0, 1.0),
    )
    np.testing.assert_allclose(protected[[0, -1]], pixels[[0, -1]])


def test_unknown_pivot_mode_is_rejected():
    with pytest.raises(ValueError, match="pivot mode"):
        process(np.ones(2, dtype=np.float32), 2.0, pivot=0.5, pivot_mode="other")


def test_declaration_appends_controls_and_marks_protection_advanced():
    assert tuple(parameter.id for parameter in NODE.parameters) == (
        "contrast",
        "pivot",
        "pivot_mode",
        "physical_pivot",
        "shadow_protection",
        "highlight_protection",
    )
    components = NODE.components
    assert isinstance(components[0], Slider) and components[0].bind is CONTRAST
    assert isinstance(components[1], Slider) and components[1].bind is PIVOT
    assert components[1].visible_when == (PIVOT_MODE, ("relative",))
    assert isinstance(components[2], Select) and components[2].bind is PIVOT_MODE
    assert isinstance(components[3], NumberField) and components[3].bind is PHYSICAL_PIVOT
    assert components[3].visible_when == (PIVOT_MODE, ("physical",))
    assert isinstance(components[4], Slider) and components[4].bind is SHADOW_PROTECTION
    assert components[4].advanced
    assert isinstance(components[5], Slider) and components[5].bind is HIGHLIGHT_PROTECTION
    assert components[5].advanced
