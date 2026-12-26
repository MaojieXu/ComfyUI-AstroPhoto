"""Check direct log transfer, domain bounds, and NaN propagation."""

import numpy
import pytest

from astrophoto_software.basic_nodes.nodes.stretch.log_stretch import stretch_log_image


def test_uses_raw_pixels_without_clipping_and_preserves_nan():
    """Apply the unclipped log transfer while preserving NaN samples."""
    source_image_pixels = numpy.array(
        [numpy.nan, -0.5, 0.0, 1.0, 4.0], dtype=numpy.float32
    )
    actual_stretched_pixels = stretch_log_image(source_image_pixels, 1.0)
    assert numpy.isnan(actual_stretched_pixels[0])
    expected_stretched_pixels = numpy.log1p(
        source_image_pixels[1:].astype(numpy.float64)
    ) / numpy.log(2.0)
    numpy.testing.assert_allclose(
        actual_stretched_pixels[1:],
        expected_stretched_pixels,
        atol=1e-6,
    )
    assert actual_stretched_pixels.dtype == numpy.float32
    assert actual_stretched_pixels[1] < 0.0
    assert actual_stretched_pixels[-1] > 1.0


@pytest.mark.parametrize("invalid_pixel_value", [-0.25, -0.5])
def test_rejects_pixels_at_or_below_the_log_domain_boundary(
    invalid_pixel_value,
):
    """Reject pixels at or below the log-domain lower boundary.

    Args:
        invalid_pixel_value: Sample value expected to fail domain validation.
    """
    with pytest.raises(ValueError, match="domain"):
        stretch_log_image(
            numpy.array(
                [numpy.nan, invalid_pixel_value], dtype=numpy.float32
            ),
            4.0,
        )


def test_rejects_invalid_strength():
    """Reject non-positive or non-finite log strength values."""
    for invalid_strength_value in (0.0, -1.0, numpy.nan, numpy.inf):
        with pytest.raises(ValueError, match="strength"):
            stretch_log_image(
                numpy.array([0.5], dtype=numpy.float32),
                invalid_strength_value,
            )
