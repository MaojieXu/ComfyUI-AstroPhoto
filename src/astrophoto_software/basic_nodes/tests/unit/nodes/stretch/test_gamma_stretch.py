"""Check direct gamma curve, domain validation, and NaN propagation."""

import numpy
import pytest

from astrophoto_software.basic_nodes.nodes.stretch.gamma_stretch import (
    GAMMA_STRETCH_FACTOR_PARAMETER,
    stretch_gamma_image,
)


def test_uses_reciprocal_gamma_and_preserves_nan_negatives_and_highlights():
    """Apply reciprocal gamma while preserving NaN, negative, and highlight values."""
    identity_source_pixels = numpy.array(
        [numpy.nan, -2.0, 0.25, 4.0], dtype=numpy.float32
    )
    numpy.testing.assert_array_equal(
        stretch_gamma_image(
            identity_source_pixels.copy(),
            GAMMA_STRETCH_FACTOR_PARAMETER.default_parameter_value,
        ),
        identity_source_pixels,
    )

    source_image_pixels = numpy.array(
        [numpy.nan, 0.25, 4.0], dtype=numpy.float32
    )
    actual_stretched_pixels = stretch_gamma_image(source_image_pixels, 4.0)
    assert numpy.isnan(actual_stretched_pixels[0])
    numpy.testing.assert_allclose(
        actual_stretched_pixels[1:],
        numpy.power(source_image_pixels[1:].astype(numpy.float64), 0.25),
        atol=1e-6,
    )
    assert actual_stretched_pixels.dtype == numpy.float32
    assert actual_stretched_pixels[-1] > 1.0

    integer_power_pixels = stretch_gamma_image(
        numpy.array([-2.0, 4.0], dtype=numpy.float32), 0.5
    )
    numpy.testing.assert_allclose(
        integer_power_pixels, [4.0, 16.0], atol=1e-6
    )


def test_rejects_negative_pixels_for_noninteger_exponent_and_invalid_gamma():
    """Reject invalid gamma values and negative pixels for fractional powers."""
    with pytest.raises(ValueError, match="domain"):
        stretch_gamma_image(
            numpy.array([numpy.nan, -1.0, 4.0], dtype=numpy.float32),
            2.0,
        )
    for invalid_gamma_value in (0.0, -1.0, numpy.nan, numpy.inf):
        with pytest.raises(ValueError, match="gamma"):
            stretch_gamma_image(
                numpy.array([0.5], dtype=numpy.float32),
                invalid_gamma_value,
            )
