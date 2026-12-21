"""Check the asinh stretch transfer function and clipping."""

import numpy as np
import pytest

from astrophoto.node_sdk import NumberField, Preview, Select, Slider, Toggle
from astrophoto_software.basic_nodes.nodes.stretch.asinh_stretch import (
    BLACK_POINT,
    HIGHLIGHT_PROTECTION,
    LINKED_RANGE,
    LUMINANCE_MODE,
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
from astrophoto_software.basic_nodes.nodes.stretch.controls import apply_midtone, protect_highlights


@pytest.mark.parametrize("strength", [1.0, 2.2])
def test_transfer_curve(curve, strength):
    data = curve.clip(0, 1)
    actual = process(curve.copy(), strength=strength)
    expected = np.arcsinh(strength * data) / np.float32(np.arcsinh(strength))
    np.testing.assert_allclose(actual, expected, atol=1e-6)
    assert (np.diff(actual) >= 0).all()


def test_uint16_scale_survives_conversion_to_float():
    samples = np.array([944, 1888, 32768, 65535], dtype=np.float32)
    actual = process(samples, strength=0.1, input_range=(0.0, 65535.0))
    expected = np.arcsinh(0.1 * samples / 65535) / np.float32(np.arcsinh(0.1))
    np.testing.assert_allclose(actual, expected, atol=1e-6)
    assert 0 < actual[0] < actual[1] < actual[2] < actual[3]


def test_black_point_remaps_unsigned_background_before_stretch():
    samples = np.array([0, 1000, 1500, 65535], dtype=np.float32)
    actual = process(samples, strength=10, black_point=1000 / 65535, input_range=(0.0, 65535.0))
    expected = np.arcsinh(10 * np.array([0, 0, 500 / 64535, 1])) / np.float32(np.arcsinh(10))
    np.testing.assert_allclose(actual, expected, atol=1e-6)


def test_midtone_brightens_dark_signal_and_preserves_black_and_white():
    samples = np.array([0, 655, 944, 1500, 65535], dtype=np.float32)
    options = {"strength": 100, "black_point": 655 / 65535, "input_range": (0.0, 65535.0)}
    baseline = process(samples, **options)
    actual = process(samples, midtone=0.2, **options)
    np.testing.assert_allclose(actual[[0, 1, -1]], [0, 0, 1], atol=1e-6)
    assert np.all(actual[2:4] > baseline[2:4])
    assert np.all(np.diff(actual) >= 0)


def test_normalized_white_point_and_midtone_control_the_curve():
    normalized = np.array([0.0, 0.1, 0.5, 0.9, 1.0], dtype=np.float32)
    samples = normalized * 65535.0
    mapped = (normalized - 0.1) / 0.8
    stretched = np.arcsinh(2.0 * np.maximum(mapped, 0.0)) / np.float32(np.arcsinh(2.0))
    expected = apply_midtone(protect_highlights(stretched, 0.0), 0.25)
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
    pixels = np.array([0.75, 0.8, 1.0, 10.0], dtype=np.float32)
    actual = process(pixels, strength=1.0, highlight_protection=0.2, input_range=(0.0, 1.0))
    stretched = np.arcsinh(np.maximum(pixels, 0.0)) / np.float32(np.arcsinh(1.0))
    expected = protect_highlights(stretched, 0.2)
    np.testing.assert_allclose(actual, expected, atol=1e-6)
    assert expected[0] == pytest.approx(stretched[0])
    assert expected[1] < stretched[1]
    assert expected[2] > expected[1]
    assert expected[3] > expected[2]
    assert np.all((actual >= 0.0) & (actual < 1.0))
    assert (np.diff(actual) > 0.0).all()


def test_process_applies_one_resolved_range_to_rgb_channels():
    rgb = np.array([[[0.0, 50.0]], [[100.0, 200.0]], [[50.0, 25.0]]], dtype=np.float32)
    stretched = np.arcsinh(2.0 * np.maximum(rgb / 100.0, 0.0)) / np.float32(np.arcsinh(2.0))
    expected = protect_highlights(stretched, 0.0)
    actual = process(rgb, strength=2.0, input_range=(0.0, 100.0))
    np.testing.assert_allclose(actual, expected, atol=1e-6)


def test_declaration_appends_curve_color_and_range_controls():
    assert tuple(parameter.id for parameter in NODE.parameters) == (
        "strength",
        "black_point",
        "midtone",
        "white_point",
        "highlight_protection",
        "luminance_mode",
        "linked_range",
        "range_mode",
        "percentile_low",
        "percentile_high",
        "manual_low",
        "manual_high",
    )
    components = NODE.components
    assert [component.bind for component in components[:12]] == [
        STRENGTH,
        BLACK_POINT,
        MIDTONE,
        WHITE_POINT,
        HIGHLIGHT_PROTECTION,
        LUMINANCE_MODE,
        LINKED_RANGE,
        RANGE_MODE,
        PERCENTILE_LOW,
        PERCENTILE_HIGH,
        MANUAL_LOW,
        MANUAL_HIGH,
    ]
    assert all(isinstance(component, Slider) and not component.advanced for component in components[:4])
    assert isinstance(components[4], Slider) and components[4].advanced
    assert isinstance(components[5], Toggle) and components[5].advanced
    assert isinstance(components[6], Toggle) and components[6].advanced
    assert isinstance(components[7], Select) and components[7].advanced
    assert all(isinstance(component, NumberField) and component.advanced for component in components[8:12])
    assert components[8].visible_when == (RANGE_MODE, ("percentile",))
    assert components[9].visible_when == (RANGE_MODE, ("percentile",))
    assert components[10].visible_when == (RANGE_MODE, ("manual",))
    assert components[11].visible_when == (RANGE_MODE, ("manual",))
    assert isinstance(components[12], Preview)
