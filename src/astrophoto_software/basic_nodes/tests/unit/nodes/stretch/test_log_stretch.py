"""Check direct log transfer, domain bounds, and NaN propagation."""

import numpy as np
import pytest

from astrophoto.node_sdk import Batch, Preview, Slider
from astrophoto_software.basic_nodes.nodes.stretch.log_stretch import (
    IMAGE,
    NODE,
    RESULT,
    STRENGTH,
    process,
)


def test_uses_raw_pixels_without_clipping_and_preserves_nan():
    pixels = np.array([np.nan, -0.5, 0.0, 1.0, 4.0], dtype=np.float32)
    actual = process(pixels, 1.0)
    assert np.isnan(actual[0])
    expected = np.log1p(pixels[1:].astype(np.float64)) / np.log(2.0)
    np.testing.assert_allclose(actual[1:], expected, atol=1e-6)
    assert actual.dtype == np.float32
    assert actual[1] < 0.0
    assert actual[-1] > 1.0


@pytest.mark.parametrize("pixel", [-0.25, -0.5])
def test_rejects_pixels_at_or_below_the_log_domain_boundary(pixel):
    with pytest.raises(ValueError, match="domain"):
        process(np.array([np.nan, pixel], dtype=np.float32), 4.0)


def test_rejects_invalid_strength():
    for strength in (0.0, -1.0, np.nan, np.inf):
        with pytest.raises(ValueError, match="strength"):
            process(np.array([0.5], dtype=np.float32), strength)


def test_declaration_uses_strength_and_linear_display():
    assert NODE.node_id == "AstroPhotoLogStretchV2"
    assert (NODE.category.en, NODE.category.zh) == ("Stretch", "拉伸")
    assert NODE.execution == Batch(IMAGE)
    assert tuple(parameter.id for parameter in NODE.parameters) == ("strength",)
    assert STRENGTH.default == 100.0
    assert NODE.components[0].bind == STRENGTH
    assert isinstance(NODE.components[0], Slider)
    preview = NODE.components[1]
    assert isinstance(preview, Preview) and preview.linear_display is True
    assert RESULT.display_range == (0.0, 1.0)
