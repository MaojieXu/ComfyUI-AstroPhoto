"""Check direct asinh transfer, unclipped range, and NaN propagation."""

import numpy as np
import pytest

from astrophoto.node_sdk import Batch, Preview, Slider
from astrophoto_software.basic_nodes.nodes.stretch.asinh_stretch import (
    IMAGE,
    NODE,
    RESULT,
    STRENGTH,
    process,
)


def test_applies_direct_asinh_without_clipping_and_preserves_nan():
    pixels = np.array([np.nan, -2.0, 0.0, 0.5, 3.0], dtype=np.float32)
    actual = process(pixels, STRENGTH.default)
    assert np.isnan(actual[0])
    expected = np.arcsinh(10.0 * pixels[1:].astype(np.float64)) / np.arcsinh(10.0)
    np.testing.assert_allclose(actual[1:], expected, atol=1e-6)
    assert actual.dtype == np.float32
    assert actual[1] < 0.0
    assert actual[-1] > 1.0


@pytest.mark.parametrize("strength", [0.0, -1.0, np.nan, np.inf])
def test_rejects_invalid_strength(strength):
    with pytest.raises(ValueError, match="strength"):
        process(np.array([0.5], dtype=np.float32), strength)


def test_declaration_uses_strength_and_linear_display():
    assert NODE.node_id == "AstroPhotoAsinhStretchV2"
    assert (NODE.category.en, NODE.category.zh) == ("Stretch", "拉伸")
    assert NODE.execution == Batch(IMAGE)
    assert tuple(parameter.id for parameter in NODE.parameters) == ("strength",)
    assert STRENGTH.default == 10.0
    assert NODE.components[0].bind == STRENGTH
    assert isinstance(NODE.components[0], Slider)
    preview = NODE.components[1]
    assert isinstance(preview, Preview) and preview.linear_display is True
    assert RESULT.display_range == (0.0, 1.0)
