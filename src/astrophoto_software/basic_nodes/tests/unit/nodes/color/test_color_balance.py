"""Check channel gains, luminosity preservation, and highlight protection."""

import numpy as np
import pytest

from astrophoto.node_sdk import Slider, Toggle
from astrophoto_software.basic_nodes.nodes.color.color_balance import (
    BLUE_GAIN,
    GREEN_GAIN,
    HIGHLIGHT_PROTECTION,
    NODE,
    PRESERVE_LUMINOSITY,
    RED_GAIN,
    process,
)


def test_independent_channel_gains(rgb):
    expected = rgb * np.array([2.0, 0.5, 1.0])[:, None, None]
    np.testing.assert_allclose(process(rgb, 2.0, 0.5, 1.0), expected)


def test_reject_monochrome(sky):
    with pytest.raises(ValueError, match="RGB"):
        process(sky, 1.0, 1.0, 1.0)


def test_preserve_luminosity_keeps_weighted_luminance(rgb):
    result = process(rgb, 2.0, 0.5, 1.0, preserve_luminosity=True)
    weights = np.array([0.2126, 0.7152, 0.0722])[:, None, None]
    np.testing.assert_allclose((result * weights).sum(axis=0), (rgb * weights).sum(axis=0), atol=1e-6)
    assert not np.allclose(result, rgb * np.array([2.0, 0.5, 1.0])[:, None, None])


def test_highlight_protection_reduces_bright_adjustments():
    pixels = np.zeros((3, 2, 1), dtype=np.float32)
    pixels[:, 0, 0] = 0.1
    pixels[:, 1, 0] = 1.0
    raw = process(pixels, 2.0, 1.0, 1.0, input_range=(0.0, 1.0))
    protected = process(pixels, 2.0, 1.0, 1.0, highlight_protection=1.0, input_range=(0.0, 1.0))

    np.testing.assert_allclose(protected[:, 1], pixels[:, 1])
    assert np.abs(protected[:, 0] - pixels[:, 0]).sum() < np.abs(raw[:, 0] - pixels[:, 0]).sum()


def test_declaration_appends_luminosity_and_highlight_controls():
    assert tuple(parameter.id for parameter in NODE.parameters) == (
        "red_gain",
        "green_gain",
        "blue_gain",
        "preserve_luminosity",
        "highlight_protection",
    )
    components = NODE.components
    assert [component.bind for component in components[:5]] == [
        RED_GAIN,
        GREEN_GAIN,
        BLUE_GAIN,
        PRESERVE_LUMINOSITY,
        HIGHLIGHT_PROTECTION,
    ]
    assert isinstance(components[0], Slider)
    assert isinstance(components[3], Toggle) and not components[3].advanced
    assert isinstance(components[4], Slider) and components[4].advanced
