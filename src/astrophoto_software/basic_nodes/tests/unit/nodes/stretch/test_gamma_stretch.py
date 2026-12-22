"""Check direct gamma curve, domain validation, and NaN propagation."""

import numpy as np
import pytest

from astrophoto.node_sdk import Batch, Preview, Slider
from astrophoto_software.basic_nodes.nodes.stretch.gamma_stretch import (
    GAMMA,
    IMAGE,
    NODE,
    RESULT,
    process,
)


def test_uses_reciprocal_gamma_and_preserves_nan_negatives_and_highlights():
    identity_pixels = np.array([np.nan, -2.0, 0.25, 4.0], dtype=np.float32)
    np.testing.assert_array_equal(process(identity_pixels.copy(), GAMMA.default), identity_pixels)

    pixels = np.array([np.nan, 0.25, 4.0], dtype=np.float32)
    actual = process(pixels, 4.0)
    assert np.isnan(actual[0])
    np.testing.assert_allclose(actual[1:], np.power(pixels[1:].astype(np.float64), 0.25), atol=1e-6)
    assert actual.dtype == np.float32
    assert actual[-1] > 1.0

    integer_power = process(np.array([-2.0, 4.0], dtype=np.float32), 0.5)
    np.testing.assert_allclose(integer_power, [4.0, 16.0], atol=1e-6)


def test_rejects_negative_pixels_for_a_noninteger_exponent_and_invalid_gamma():
    with pytest.raises(ValueError, match="domain"):
        process(np.array([np.nan, -1.0, 4.0], dtype=np.float32), 2.0)
    for gamma in (0.0, -1.0, np.nan, np.inf):
        with pytest.raises(ValueError, match="gamma"):
            process(np.array([0.5], dtype=np.float32), gamma)


def test_declaration_uses_gamma_and_linear_display():
    assert NODE.node_id == "AstroPhotoGammaStretchV2"
    assert (NODE.category.en, NODE.category.zh) == ("Stretch", "拉伸")
    assert NODE.execution == Batch(IMAGE)
    assert tuple(parameter.id for parameter in NODE.parameters) == ("gamma",)
    assert GAMMA.default == 1.0
    assert NODE.components[0].bind == GAMMA
    assert isinstance(NODE.components[0], Slider)
    preview = NODE.components[1]
    assert isinstance(preview, Preview) and preview.linear_display is True
    assert RESULT.display_range == (0.0, 1.0)
