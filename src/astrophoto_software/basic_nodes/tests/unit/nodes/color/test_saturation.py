"""Check saturation luminance handling and highlight protection."""

import numpy as np
import pytest

from astrophoto.node_sdk import Slider, Toggle
from astrophoto_software.basic_nodes.nodes.color.saturation import (
    HIGHLIGHT_PROTECTION,
    NODE,
    PRESERVE_LUMINOSITY,
    SATURATION,
    process,
)


@pytest.mark.parametrize("amount", [0.0, 1.0, 2.0])
def test_saturation(rgb, amount):
    luminance = np.average(rgb, axis=0, weights=[0.2126, 0.7152, 0.0722])
    np.testing.assert_allclose(process(rgb, amount), rgb * amount + luminance * (1 - amount), atol=1e-6)


def test_reject_monochrome(sky):
    with pytest.raises(ValueError, match="RGB"):
        process(sky, 1.0)


def test_disabling_luminosity_preservation_uses_the_channel_mean(rgb):
    mean = rgb.mean(axis=0)
    expected = mean + 2.0 * (rgb - mean)
    result = process(rgb, 2.0, preserve_luminosity=False)
    np.testing.assert_allclose(result, expected, atol=1e-6)

    weights = np.array([0.2126, 0.7152, 0.0722])[:, None, None]
    assert not np.allclose((result * weights).sum(axis=0), (rgb * weights).sum(axis=0))


def test_highlight_protection_reduces_bright_changes_and_keeps_luminance():
    pixels = np.zeros((3, 2, 1), dtype=np.float32)
    pixels[:, 0, 0] = [0.2, 0.1, 0.0]
    pixels[:, 1, 0] = [1.0, 0.8, 0.6]
    raw = process(pixels, 0.0, input_range=(0.0, 1.0))
    protected = process(pixels, 0.0, highlight_protection=1.0, input_range=(0.0, 1.0))

    assert np.abs(protected[:, 1] - pixels[:, 1]).sum() < np.abs(raw[:, 1] - pixels[:, 1]).sum()
    weights = np.array([0.2126, 0.7152, 0.0722])[:, None, None]
    np.testing.assert_allclose((protected * weights).sum(axis=0), (pixels * weights).sum(axis=0), atol=1e-6)


def test_declaration_appends_luminosity_and_highlight_controls():
    assert tuple(parameter.id for parameter in NODE.parameters) == (
        "saturation",
        "preserve_luminosity",
        "highlight_protection",
    )
    components = NODE.components
    assert [component.bind for component in components[:3]] == [
        SATURATION,
        PRESERVE_LUMINOSITY,
        HIGHLIGHT_PROTECTION,
    ]
    assert isinstance(components[0], Slider)
    assert isinstance(components[1], Toggle) and not components[1].advanced
    assert isinstance(components[2], Slider) and components[2].advanced
