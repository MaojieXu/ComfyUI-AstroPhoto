"""Check direct asinh transfer, unclipped range, and NaN propagation."""

import numpy
import pytest

from astrophoto_software.basic_nodes.nodes.stretch.asinh_stretch import (
    ASINH_STRETCH_STRENGTH_PARAMETER,
    stretch_asinh_image,
)


def test_applies_direct_asinh_without_clipping_and_preserves_nan():
    """Apply the unclipped asinh curve while keeping NaN samples missing."""
    source_image_pixels = numpy.array(
        [numpy.nan, -2.0, 0.0, 0.5, 3.0], dtype=numpy.float32
    )
    actual_transformed_pixels = stretch_asinh_image(
        source_image_pixels,
        ASINH_STRETCH_STRENGTH_PARAMETER.default_parameter_value,
    )
    assert numpy.isnan(actual_transformed_pixels[0])
    expected_transformed_pixels = numpy.arcsinh(
        10.0 * source_image_pixels[1:].astype(numpy.float64)
    ) / numpy.arcsinh(10.0)
    numpy.testing.assert_allclose(
        actual_transformed_pixels[1:],
        expected_transformed_pixels,
        atol=1e-6,
    )
    assert actual_transformed_pixels.dtype == numpy.float32
    assert actual_transformed_pixels[1] < 0.0
    assert actual_transformed_pixels[-1] > 1.0


@pytest.mark.parametrize("invalid_strength_value", [0.0, -1.0, numpy.nan, numpy.inf])
def test_rejects_invalid_strength(invalid_strength_value):
    """Reject non-positive or non-finite asinh strength values.

    Args:
        invalid_strength_value: Strength value expected to fail validation.
    """
    with pytest.raises(ValueError, match="strength"):
        stretch_asinh_image(
            numpy.array([0.5], dtype=numpy.float32),
            invalid_strength_value,
        )
