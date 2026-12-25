"""Check unsharp masking, input parameters, and execution guards."""

import numpy
import pytest
from scipy.ndimage import gaussian_filter

from astrophoto_software.basic_nodes.nodes.detail import unsharp_mask
from astrophoto_software.basic_nodes.nodes.detail.unsharp_mask import (
    filter_unsharp_image,
)


def test_unsharp_mask_matches_independent_spatial_formula_without_clipping():
    """Match an independent spatial unsharp formula without clipping samples."""
    base_pixel_values = numpy.zeros((9, 9), dtype=numpy.float32)
    base_pixel_values[:, 4:] = 10.0
    source_image_pixels = numpy.stack(
        [base_pixel_values - 3.0, base_pixel_values, base_pixel_values + 7.0]
    )

    actual_sharpened_pixels = filter_unsharp_image(
        source_image_pixels, 1.0, 0.5
    )
    blurred_image_pixels = gaussian_filter(
        source_image_pixels, sigma=1.0, axes=(-2, -1), mode="reflect"
    )
    expected_sharpened_pixels = source_image_pixels + 0.5 * (
        source_image_pixels - blurred_image_pixels
    )

    numpy.testing.assert_allclose(
        actual_sharpened_pixels,
        expected_sharpened_pixels,
        rtol=0,
        atol=1e-5,
    )
    assert actual_sharpened_pixels.dtype == numpy.float32
    assert actual_sharpened_pixels[0].min() < -3.0
    assert actual_sharpened_pixels[2].max() > 17.0


def test_execute_preserves_unsharp_parameter(detail_node_runner):
    """Pass unsharp radius and amount defaults through node execution.

    Args:
        detail_node_runner: Fixture that executes one detail node with overrides.
    """
    source_image_pixels = numpy.random.default_rng(13).normal(
        size=(11, 11)
    ).astype(numpy.float32)

    actual_sharpened_pixels = detail_node_runner(
        unsharp_mask, source_image_pixels
    )

    numpy.testing.assert_allclose(
        actual_sharpened_pixels,
        filter_unsharp_image(source_image_pixels, 1.0, 0.5),
        rtol=0,
        atol=1e-5,
    )
    assert not numpy.allclose(
        actual_sharpened_pixels,
        filter_unsharp_image(source_image_pixels, 0.5, 0.5),
    )


def test_execute_rejects_nonfinite_pixels(detail_node_runner):
    """Reject NaN source pixels before unsharp masking.

    Args:
        detail_node_runner: Fixture that executes one detail node with overrides.
    """
    source_image_pixels = numpy.zeros((5, 5), dtype=numpy.float32)
    source_image_pixels[2, 2] = numpy.nan

    with pytest.raises(ValueError, match="finite"):
        detail_node_runner(unsharp_mask, source_image_pixels)


def test_execute_rejects_bayer_mosaic(detail_node_runner):
    """Reject an undebayered Bayer mosaic before unsharp masking.

    Args:
        detail_node_runner: Fixture that executes one detail node with overrides.
    """
    with pytest.raises(ValueError, match="Bayer"):
        detail_node_runner(
            unsharp_mask,
            numpy.zeros((5, 5), dtype=numpy.float32),
            fits_header_values={"BAYERPAT": "RGGB"},
        )
