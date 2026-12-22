"""Check shared-interval automatic stretching and invalid-input failure."""

import numpy as np
import pytest

from astrophoto.node_sdk import Batch, Preview
from astrophoto_software.basic_nodes.nodes.stretch.auto_stretch import (
    IMAGE,
    NODE,
    RESULT,
    process,
)


def test_uses_zscale_clip_and_asinh_while_preserving_nan():
    pixels = np.array([[-2.0, 0.0, np.nan, 8.0, 2.0]], dtype=np.float32)
    actual = process(pixels)

    mapped = np.array([0.0, 0.2, np.nan, 1.0, 0.4], dtype=np.float32)
    expected = np.arcsinh(10.0 * mapped.astype(np.float64)) / np.arcsinh(10.0)
    finite = np.isfinite(mapped)
    np.testing.assert_allclose(actual[0, finite], expected[finite], atol=1e-6)
    assert np.isnan(actual[0, 2])
    assert actual.dtype == np.float32
    assert actual[0, 0] == 0.0
    assert actual[0, 3] == 1.0


def test_rgb_channels_share_one_interval_across_all_finite_pixels():
    pixels = np.full((3, 1, 4), np.nan, dtype=np.float32)
    pixels[0, 0, 0] = -2.0
    pixels[1, 0, 1] = 0.0
    pixels[2, 0, 2] = 8.0
    pixels[2, 0, 3] = 2.0
    actual = process(pixels)

    mapped = np.full_like(pixels, np.nan)
    mapped[0, 0, 0] = 0.0
    mapped[1, 0, 1] = 0.2
    mapped[2, 0, 2] = 1.0
    mapped[2, 0, 3] = 0.4
    expected = np.arcsinh(10.0 * mapped.astype(np.float64)) / np.arcsinh(10.0)
    finite = np.isfinite(mapped)
    np.testing.assert_allclose(actual[finite], expected[finite], atol=1e-6)
    np.testing.assert_array_equal(np.isnan(actual), np.isnan(mapped))
    assert actual.shape == pixels.shape
    assert actual.dtype == np.float32


def test_rejects_images_without_valid_or_varying_finite_pixels():
    with pytest.raises(ValueError, match="finite pixel"):
        process(np.full((2, 2), np.nan, dtype=np.float32))
    with pytest.raises(ValueError, match="constant"):
        process(np.array([[3.0, np.nan], [3.0, 3.0]], dtype=np.float32))


def test_declaration_has_no_parameters_and_linear_display():
    assert NODE.node_id == "AstroPhotoAutoStretch"
    assert (NODE.category.en, NODE.category.zh) == ("Stretch", "拉伸")
    assert NODE.execution == Batch(IMAGE)
    assert NODE.parameters == ()
    assert len(NODE.components) == 1
    preview = NODE.components[0]
    assert isinstance(preview, Preview)
    assert preview.default == RESULT
    assert preview.linear_display is True
    assert RESULT.display_range == (0.0, 1.0)
