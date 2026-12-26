"""Check unsharp masking, input parameters, and execution guards."""

import numpy
from scipy.ndimage import gaussian_filter

from astrophoto_software.basic_nodes.nodes.detail.unsharp_mask import (
    UNSHARP_MASK_NODE_DEFINITION,
    apply_unsharp_mask,
)


def test_unsharp_mask_matches_independent_spatial_formula_without_clipping():
    """Match an independent spatial unsharp formula without clipping samples."""
    base_pixel_values = numpy.zeros((9, 9), dtype=numpy.float32)
    base_pixel_values[:, 4:] = 10.0
    source_image_pixels = numpy.stack(
        [base_pixel_values - 3.0, base_pixel_values, base_pixel_values + 7.0]
    )

    actual_sharpened_pixels = apply_unsharp_mask(source_image_pixels, 1.0, 0.5)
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


def test_execute_preserves_unsharp_parameter(run_image_filter):
    """Pass unsharp radius and amount defaults through node execution."""
    source_image_pixels = numpy.random.default_rng(13).normal(
        size=(11, 11)
    ).astype(numpy.float32)

    actual_sharpened_pixels = run_image_filter(UNSHARP_MASK_NODE_DEFINITION, source_image_pixels)

    numpy.testing.assert_allclose(
        actual_sharpened_pixels,
        apply_unsharp_mask(source_image_pixels, 1.0, 0.5),
        rtol=0,
        atol=1e-5,
    )
    assert not numpy.allclose(
        actual_sharpened_pixels,
        apply_unsharp_mask(source_image_pixels, 0.5, 0.5),
    )
